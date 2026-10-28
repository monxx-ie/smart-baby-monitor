import os
import time
from typing import List, Optional
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Request, Security, status
from fastapi.exceptions import RequestValidationError
from fastapi.security import APIKeyHeader
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import create_engine, Column, Integer, Float, Boolean, String, BigInteger, desc
from sqlalchemy.orm import declarative_base, sessionmaker, Session

# Load environment variables from .env file
load_dotenv()

# =====================================================================
# CONFIGURATION & SECRETS (No hardcoded secrets)
# =====================================================================
DATABASE_URL = os.getenv(
    "DATABASE_URL", "mysql+pymysql://root:@127.0.0.1:3306/babymon_db"
)

DEFAULT_SETTINGS = {
    "temp_min_c": float(os.getenv("TEMP_MIN_C", "20.0")),
    "temp_max_c": float(os.getenv("TEMP_MAX_C", "38.0")),
    "humidity_min": float(os.getenv("HUMIDITY_MIN", "30.0")),
    "humidity_max": float(os.getenv("HUMIDITY_MAX", "75.0")),
    "proximity_max": int(os.getenv("PROXIMITY_MAX", "900")),
    "debounce_seconds": int(os.getenv("ALERT_DEBOUNCE_SECONDS", "60")),
}
STALE_TIMEOUT_SECONDS = int(os.getenv("STALE_TIMEOUT_SECONDS", "15"))

# =====================================================================
# DATABASE SETUP (SQLAlchemy + XAMPP MySQL)
# =====================================================================
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class ReadingModel(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    device_id = Column(String(50), index=True, default="device1", nullable=False)
    ts = Column(BigInteger, index=True, nullable=False)          # Board uptime / timestamp
    received_at = Column(BigInteger, index=True, nullable=False) # Server Unix timestamp (seconds)
    temp_c = Column(Float, nullable=False)
    humidity = Column(Float, nullable=False)
    light = Column(Integer, nullable=False)
    proximity = Column(Integer, nullable=False)
    motion = Column(Boolean, nullable=False)
    cry = Column(Boolean, nullable=False)
    device_ok = Column(Boolean, nullable=False)


class EventModel(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    device_id = Column(String(50), index=True, default="device1", nullable=False)
    ts = Column(BigInteger, index=True, nullable=False)          # Server Unix timestamp when event occurred
    event_type = Column(String(50), index=True, nullable=False)  # CRY, TEMP_HIGH, DEVICE_FAULT, etc.
    severity = Column(String(20), nullable=False)                # CRITICAL, WARNING
    message = Column(String(255), nullable=False)
    acknowledged = Column(Boolean, default=False, nullable=False)
    ack_ts = Column(BigInteger, nullable=True)


class DeviceStatusModel(Base):
    __tablename__ = "device_status"

    device_id = Column(String(50), primary_key=True, index=True)
    last_update = Column(BigInteger, nullable=False)             # Server Unix timestamp of last contact
    board_uptime_s = Column(BigInteger, nullable=False)          # Latest `ts` reported by board
    device_ok = Column(Boolean, nullable=False, default=True)
    reboot_count = Column(Integer, nullable=False, default=0)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# =====================================================================
# AUTHENTICATION
# =====================================================================
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(request_key: Optional[str] = Security(api_key_header)):
    """
    Validates X-API-Key header against BABYMON_API_KEY env variable.
    """
    expected_key = os.getenv("BABYMON_API_KEY")
    if expected_key and request_key != expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
        )
    return True


# =====================================================================
# PYDANTIC SCHEMAS (Matches interfaces.md)
# =====================================================================
class ReadingPayload(BaseModel):
    """Exact payload sent by RT-Spark board every 5 seconds (interfaces.md)"""
    ts: int = Field(..., description="Board uptime or timestamp from device")
    temp_c: float = Field(..., description="Ambient temperature in Celsius (AHT10)")
    humidity: float = Field(..., description="Relative humidity % (AHT10)")
    light: int = Field(..., description="Ambient light value (AP3216C)")
    proximity: int = Field(..., description="Local obstruction proximity value (AP3216C)")
    motion: bool = Field(..., description="Device tilt/movement detected (ICM20608)")
    cry: bool = Field(..., description="Baby cry state detected")
    device_ok: bool = Field(..., description="Overall hardware/sensor health status")


class LatestReadingResponse(BaseModel):
    device_id: str
    ts: int
    last_update: int
    temp_c: float
    humidity: float
    light: int
    proximity: int
    motion: bool
    cry: bool
    device_ok: bool


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    ts: int
    event_type: str
    severity: str
    message: str
    acknowledged: bool
    ack_ts: Optional[int] = None


class DeviceStatusResponse(BaseModel):
    device_id: str
    online: bool
    device_ok: bool
    last_update: int
    board_uptime_s: int
    reboot_count: int


class SettingsResponse(BaseModel):
    temp_min_c: float
    temp_max_c: float
    humidity_min: float
    humidity_max: float
    proximity_max: int
    debounce_seconds: int


class AudioWindowPayload(BaseModel):
    ts: int
    sample_rate: int = 16000
    features: List[float]


# =====================================================================
# FASTAPI INITIALIZATION & STANDARDIZED ERROR HANDLING
# =====================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Automatically creates `readings`, `events`, and `device_status` tables in MySQL
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Smart Baby Monitor Backend API",
    description="BCA182 Project 1 - Role C Connectivity & Backend Service",
    version="1.1.0",
    lifespan=lifespan,
)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": str(exc.detail)},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = "; ".join([f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()])
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": f"Invalid request payload: {errors}"},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Internal server error occurred"},
    )


# =====================================================================
# HELPER: EVENT GENERATION WITH SERVER-TIME DEBOUNCING
# =====================================================================
def evaluate_and_record_events(
    db: Session, device_id: str, payload: ReadingPayload, received_at: int
) -> List[EventModel]:
    """
    Evaluates sensor readings against thresholds and debounces using the
    server's `received_at` timestamp (since board `ts` is uptime that resets on reboot).
    """
    potential_events = []

    if payload.cry:
        potential_events.append(
            ("CRY", "CRITICAL", "Baby crying detected by audio classifier.")
        )

    if not payload.device_ok:
        potential_events.append(
            ("DEVICE_FAULT", "CRITICAL", "Device reported a sensor or subsystem fault.")
        )

    if payload.motion:
        potential_events.append(
            ("DEVICE_MOTION", "WARNING", "Monitoring unit movement or tilt detected.")
        )

    if payload.temp_c > DEFAULT_SETTINGS["temp_max_c"]:
        potential_events.append(
            ("TEMP_HIGH", "WARNING", f"High room temperature: {payload.temp_c:.1f} °C")
        )
    elif payload.temp_c < DEFAULT_SETTINGS["temp_min_c"]:
        potential_events.append(
            ("TEMP_LOW", "WARNING", f"Low room temperature: {payload.temp_c:.1f} °C")
        )

    if payload.humidity > DEFAULT_SETTINGS["humidity_max"]:
        potential_events.append(
            ("HUMIDITY_HIGH", "WARNING", f"High room humidity: {payload.humidity:.1f}%")
        )
    elif payload.humidity < DEFAULT_SETTINGS["humidity_min"]:
        potential_events.append(
            ("HUMIDITY_LOW", "WARNING", f"Low room humidity: {payload.humidity:.1f}%")
        )

    if payload.proximity > DEFAULT_SETTINGS["proximity_max"]:
        potential_events.append(
            ("OBSTRUCTION", "WARNING", "Local sensor obstruction detected near device.")
        )

    created_events = []
    debounce_window = DEFAULT_SETTINGS["debounce_seconds"]

    for event_type, severity, message in potential_events:
        recent_event = (
            db.query(EventModel)
            .filter(
                EventModel.device_id == device_id,
                EventModel.event_type == event_type,
                EventModel.ts >= (received_at - debounce_window),
            )
            .order_by(desc(EventModel.ts))
            .first()
        )

        if not recent_event:
            new_event = EventModel(
                device_id=device_id,
                ts=received_at,
                event_type=event_type,
                severity=severity,
                message=message,
                acknowledged=False,
            )
            db.add(new_event)
            created_events.append(new_event)

    return created_events


def update_device_status_record(
    db: Session, device_id: str, payload: ReadingPayload, received_at: int
):
    """Tracks device health, last_update, and detects board reboots when uptime resets."""
    status_row = (
        db.query(DeviceStatusModel)
        .filter(DeviceStatusModel.device_id == device_id)
        .first()
    )
    if not status_row:
        status_row = DeviceStatusModel(
            device_id=device_id,
            last_update=received_at,
            board_uptime_s=payload.ts,
            device_ok=payload.device_ok,
            reboot_count=0,
        )
        db.add(status_row)
    else:
        if payload.ts < status_row.board_uptime_s:
            status_row.reboot_count += 1
        status_row.last_update = received_at
        status_row.board_uptime_s = payload.ts
        status_row.device_ok = payload.device_ok


# =====================================================================
# ROUTES: BOARD -> BACKEND (Role A/B -> Role C)
# =====================================================================
@app.post(
    "/babymon/{device_id}/readings",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_api_key)],
)
def ingest_device_reading(
    device_id: str,
    payload: ReadingPayload,
    db: Session = Depends(get_db),
):
    """
    Ingests telemetry sent every 5 seconds from RT-Spark board.
    """
    now_ts = int(time.time())

    reading = ReadingModel(
        device_id=device_id,
        ts=payload.ts,
        received_at=now_ts,
        temp_c=payload.temp_c,
        humidity=payload.humidity,
        light=payload.light,
        proximity=payload.proximity,
        motion=payload.motion,
        cry=payload.cry,
        device_ok=payload.device_ok,
    )
    db.add(reading)

    update_device_status_record(db, device_id, payload, now_ts)
    new_events = evaluate_and_record_events(db, device_id, payload, now_ts)

    db.commit()
    db.refresh(reading)

    return {
        "status": "ok",
        "reading_id": reading.id,
        "received_at": now_ts,
        "events_triggered": [e.event_type for e in new_events],
    }


@app.post("/readings", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_api_key)])
def ingest_default_device_reading(payload: ReadingPayload, db: Session = Depends(get_db)):
    return ingest_device_reading(device_id="device1", payload=payload, db=db)


@app.post("/audio/infer", dependencies=[Depends(verify_api_key)])
def infer_audio_window(payload: AudioWindowPayload):
    if not payload.features:
        raise HTTPException(status_code=400, detail="Audio feature vector cannot be empty")

    mean_energy = sum(abs(x) for x in payload.features) / len(payload.features)
    confidence = min(1.0, max(0.0, mean_energy))
    is_cry = confidence >= 0.65

    return {
        "ts": payload.ts,
        "cry": is_cry,
        "confidence": round(confidence, 4),
    }


# =====================================================================
# ROUTES: BACKEND -> APP (Role C -> Role D)
# =====================================================================
@app.get(
    "/readings/latest",
    response_model=LatestReadingResponse,
    dependencies=[Depends(verify_api_key)],
)
def get_latest_reading(device_id: str = "device1", db: Session = Depends(get_db)):
    """
    GET /readings/latest -> Returns latest sensor values and server last_update timestamp.
    Orders by `received_at` (server clock) so board uptime resets never return old rows.
    """
    latest = (
        db.query(ReadingModel)
        .filter(ReadingModel.device_id == device_id)
        .order_by(desc(ReadingModel.received_at), desc(ReadingModel.id))
        .first()
    )

    if not latest:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No sensor readings found",
        )

    return LatestReadingResponse(
        device_id=latest.device_id,
        ts=latest.ts,
        last_update=latest.received_at,
        temp_c=latest.temp_c,
        humidity=latest.humidity,
        light=latest.light,
        proximity=latest.proximity,
        motion=latest.motion,
        cry=latest.cry,
        device_ok=latest.device_ok,
    )


@app.get(
    "/readings/history",
    response_model=List[LatestReadingResponse],
    dependencies=[Depends(verify_api_key)],
)
def get_readings_history(
    device_id: str = "device1",
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """
    GET /readings/history -> Returns recent historical sensor readings (newest first).
    """
    rows = (
        db.query(ReadingModel)
        .filter(ReadingModel.device_id == device_id)
        .order_by(desc(ReadingModel.received_at), desc(ReadingModel.id))
        .limit(limit)
        .all()
    )
    return [
        LatestReadingResponse(
            device_id=r.device_id,
            ts=r.ts,
            last_update=r.received_at,
            temp_c=r.temp_c,
            humidity=r.humidity,
            light=r.light,
            proximity=r.proximity,
            motion=r.motion,
            cry=r.cry,
            device_ok=r.device_ok,
        )
        for r in rows
    ]


@app.get(
    "/device/status",
    response_model=DeviceStatusResponse,
    dependencies=[Depends(verify_api_key)],
)
def get_device_status(device_id: str = "device1", db: Session = Depends(get_db)):
    """
    GET /device/status -> Returns persisted device health, online/stale state, and reboot count.
    """
    status_row = (
        db.query(DeviceStatusModel)
        .filter(DeviceStatusModel.device_id == device_id)
        .first()
    )
    if not status_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No device status found",
        )

    now_ts = int(time.time())
    is_online = (now_ts - status_row.last_update) <= STALE_TIMEOUT_SECONDS

    return DeviceStatusResponse(
        device_id=status_row.device_id,
        online=is_online,
        device_ok=status_row.device_ok,
        last_update=status_row.last_update,
        board_uptime_s=status_row.board_uptime_s,
        reboot_count=status_row.reboot_count,
    )


@app.get(
    "/events",
    response_model=List[EventResponse],
    dependencies=[Depends(verify_api_key)],
)
def get_events(
    event_type: Optional[str] = None,
    acknowledged: Optional[bool] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """
    GET /events -> Returns a chronological list of cry or environmental/device fault events.
    """
    query = db.query(EventModel)

    if event_type is not None:
        query = query.filter(EventModel.event_type == event_type.upper())
    if acknowledged is not None:
        query = query.filter(EventModel.acknowledged == acknowledged)

    events = query.order_by(desc(EventModel.ts), desc(EventModel.id)).limit(limit).all()
    return events


@app.get(
    "/notifications/pending",
    response_model=List[EventResponse],
    dependencies=[Depends(verify_api_key)],
)
def get_pending_notifications(db: Session = Depends(get_db)):
    """
    GET /notifications/pending -> Returns unacknowledged events for caregiver push/local alerts.
    """
    return (
        db.query(EventModel)
        .filter(EventModel.acknowledged.is_(False))
        .order_by(desc(EventModel.ts), desc(EventModel.id))
        .all()
    )


@app.post(
    "/events/{id}/ack",
    response_model=EventResponse,
    dependencies=[Depends(verify_api_key)],
)
def acknowledge_event(id: int, db: Session = Depends(get_db)):
    """
    POST /events/{id}/ack -> Acknowledges a specific event by its ID.
    """
    event = db.query(EventModel).filter(EventModel.id == id).first()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event with id {id} not found",
        )

    if not event.acknowledged:
        event.acknowledged = True
        event.ack_ts = int(time.time())
        db.commit()
        db.refresh(event)

    return event


@app.get(
    "/settings",
    response_model=SettingsResponse,
    dependencies=[Depends(verify_api_key)],
)
def get_settings():
    """
    GET /settings -> Returns current alert thresholds.
    """
    return SettingsResponse(**DEFAULT_SETTINGS)