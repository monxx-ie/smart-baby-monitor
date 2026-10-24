import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Force test environment to use isolated in-memory DB before importing main
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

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


def test_ingest_and_get_latest_reading():
    payload = {
        "ts": 1761185000,
        "temp_c": 27.4,
        "humidity": 61,
        "light": 120,
        "proximity": 0,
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
    assert latest["ts"] == 1761185000
    assert latest["temp_c"] == 27.4
    assert latest["humidity"] == 61.0
    assert latest["light"] == 120
    assert latest["proximity"] == 0
    assert latest["motion"] is False
    assert latest["cry"] is False
    assert latest["device_ok"] is True
    assert "last_update" in latest


def test_cry_and_fault_event_generation_and_debouncing():
    payload_1 = {
        "ts": 1761185000,
        "temp_c": 35.0,
        "humidity": 60,
        "light": 100,
        "proximity": 10,
        "motion": False,
        "cry": True,
        "device_ok": True,
    }
    resp1 = client.post("/babymon/device1/readings", json=payload_1)
    assert resp1.status_code == 201
    assert set(resp1.json()["events_triggered"]) == {"CRY", "TEMP_HIGH"}

    # 5 seconds later -> debounced
    payload_2 = {**payload_1, "ts": 1761185005}
    resp2 = client.post("/babymon/device1/readings", json=payload_2)
    assert resp2.status_code == 201
    assert resp2.json()["events_triggered"] == []

    # 65 seconds later -> triggers again
    payload_3 = {**payload_1, "ts": 1761185065}
    resp3 = client.post("/babymon/device1/readings", json=payload_3)
    assert resp3.status_code == 201
    assert set(resp3.json()["events_triggered"]) == {"CRY", "TEMP_HIGH"}

    events_resp = client.get("/events")
    assert events_resp.status_code == 200
    assert len(events_resp.json()) == 4


def test_acknowledge_event():
    payload = {
        "ts": 1761185000,
        "temp_c": 27.4,
        "humidity": 61,
        "light": 120,
        "proximity": 0,
        "motion": False,
        "cry": True,
        "device_ok": True,
    }
    client.post("/babymon/device1/readings", json=payload)

    events = client.get("/events").json()
    event_id = events[0]["id"]
    assert events[0]["acknowledged"] is False

    ack_resp = client.post(f"/events/{event_id}/ack")
    assert ack_resp.status_code == 200
    assert ack_resp.json()["acknowledged"] is True
    assert ack_resp.json()["ack_ts"] is not None


def test_acknowledge_nonexistent_event_error_format():
    resp = client.post("/events/9999/ack")
    assert resp.status_code == 404
    assert resp.json() == {"error": "Event with id 9999 not found"}


def test_get_settings():
    resp = client.get("/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert "temp_max_c" in data
    assert "debounce_seconds" in data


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

def test_get_readings_history():
    payload_1 = {
        "ts": 1761185000,
        "temp_c": 27.4,
        "humidity": 61,
        "light": 120,
        "proximity": 0,
        "motion": False,
        "cry": False,
        "device_ok": True,
    }
    payload_2 = {**payload_1, "ts": 1761185005, "temp_c": 28.1}
    client.post("/babymon/device1/readings", json=payload_1)
    client.post("/babymon/device1/readings", json=payload_2)

    resp = client.get("/readings/history?limit=10")
    assert resp.status_code == 200
    history = resp.json()
    assert len(history) == 2
    assert history[0]["ts"] == 1761185005  # Newest first
    assert history[1]["ts"] == 1761185000