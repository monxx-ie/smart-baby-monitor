import os
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Force test environment to use isolated in-memory DB and calibrated defaults before importing main
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["TEMP_MAX_C"] = "38.0"
os.environ["PROXIMITY_MAX"] = "900"

from main import app, Base, get_db

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_and_teardown_db():
    """Reset test database tables before each unit test."""
    os.environ.pop("BABYMON_API_KEY", None)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def test_get_latest_readings_empty_returns_standardized_error():
    response = client.get("/readings/latest")
    assert response.status_code == 404
    assert response.json() == {"error": "No sensor readings found"}


def test_ingest_and_get_latest_reading_with_calibrated_thresholds():
    """Verify 35.0 C and proximity 600 do NOT trigger false alerts under new thresholds (38 C / 900)."""
    payload = {
        "ts": 120,
        "temp_c": 35.0,
        "humidity": 61,
        "light": 120,
        "proximity": 600,
        "motion": False,
        "cry": False,
        "device_ok": True,
    }
    post_resp = client.post("/babymon/device1/readings", json=payload)
    assert post_resp.status_code == 201
    assert post_resp.json()["status"] == "ok"
    assert post_resp.json()["events_triggered"] == []

    get_resp = client.get("/readings/latest")
    assert get_resp.status_code == 200
    latest = get_resp.json()
    assert latest["ts"] == 120
    assert latest["temp_c"] == 35.0
    assert latest["proximity"] == 600
    assert "last_update" in latest


def test_server_time_debouncing_even_when_board_reboots():
    """
    Verify debouncing uses server `received_at` time instead of payload `ts` (uptime),
    so a board reboot (ts resetting to 5) does not break debouncing.
    """
    payload_1 = {
        "ts": 500,
        "temp_c": 39.5,  # Above 38.0 C threshold
        "humidity": 60,
        "light": 100,
        "proximity": 100,
        "motion": False,
        "cry": True,
        "device_ok": True,
    }
    with patch("main.time.time", return_value=1761185000):
        resp1 = client.post("/babymon/device1/readings", json=payload_1)
        assert resp1.status_code == 201
        assert set(resp1.json()["events_triggered"]) == {"CRY", "TEMP_HIGH"}

    # 5 seconds later on server clock, board rebooted so `ts` reset to 5 -> must still be debounced!
    payload_reboot = {**payload_1, "ts": 5}
    with patch("main.time.time", return_value=1761185005):
        resp2 = client.post("/babymon/device1/readings", json=payload_reboot)
        assert resp2.status_code == 201
        assert resp2.json()["events_triggered"] == []

    # 65 seconds later on server clock -> outside 60s debounce window, triggers again
    payload_later = {**payload_1, "ts": 70}
    with patch("main.time.time", return_value=1761185065):
        resp3 = client.post("/babymon/device1/readings", json=payload_later)
        assert resp3.status_code == 201
        assert set(resp3.json()["events_triggered"]) == {"CRY", "TEMP_HIGH"}

    # Verify device_status recorded the reboot
    with patch("main.time.time", return_value=1761185066):
        status_resp = client.get("/device/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["online"] is True
        assert status_data["reboot_count"] == 1
        assert status_data["board_uptime_s"] == 70


def test_pending_notifications_and_acknowledge_event():
    payload = {
        "ts": 10,
        "temp_c": 27.4,
        "humidity": 61,
        "light": 120,
        "proximity": 0,
        "motion": False,
        "cry": True,
        "device_ok": True,
    }
    client.post("/babymon/device1/readings", json=payload)

    pending = client.get("/notifications/pending").json()
    assert len(pending) == 1
    event_id = pending[0]["id"]

    ack_resp = client.post(f"/events/{event_id}/ack")
    assert ack_resp.status_code == 200
    assert ack_resp.json()["acknowledged"] is True
    assert ack_resp.json()["ack_ts"] is not None

    # After acknowledgement, pending notifications should be empty
    assert client.get("/notifications/pending").json() == []


def test_get_readings_history_orders_by_server_time():
    payload_1 = {
        "ts": 500,
        "temp_c": 27.4,
        "humidity": 61,
        "light": 120,
        "proximity": 0,
        "motion": False,
        "cry": False,
        "device_ok": True,
    }
    # Board reboots (ts=5), sent 5 seconds later
    payload_2 = {**payload_1, "ts": 5, "temp_c": 28.1}

    with patch("main.time.time", return_value=1761185000):
        client.post("/babymon/device1/readings", json=payload_1)
    with patch("main.time.time", return_value=1761185005):
        client.post("/babymon/device1/readings", json=payload_2)

    resp = client.get("/readings/history?limit=10")
    assert resp.status_code == 200
    history = resp.json()
    assert len(history) == 2
    assert history[0]["temp_c"] == 28.1  # Newest by server time first, even though ts=5 < ts=500


def test_acknowledge_nonexistent_event_error_format():
    resp = client.post("/events/9999/ack")
    assert resp.status_code == 404
    assert resp.json() == {"error": "Event with id 9999 not found"}


def test_get_settings():
    resp = client.get("/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["temp_max_c"] == 38.0
    assert data["proximity_max"] == 900
    assert data["debounce_seconds"] == 60


def test_validation_error_uses_standardized_format():
    resp = client.post("/babymon/device1/readings", json={"ts": "bad_int"})
    assert resp.status_code == 400
    assert "error" in resp.json()


def test_api_key_authentication():
    os.environ["BABYMON_API_KEY"] = "test_secret_key_123"

    unauth_resp = client.get("/settings")
    assert unauth_resp.status_code == 401
    assert unauth_resp.json() == {"error": "Invalid or missing API Key"}

    auth_resp = client.get("/settings", headers={"X-API-Key": "test_secret_key_123"})
    assert auth_resp.status_code == 200