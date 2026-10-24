# Smart Baby Monitor — Backend Service (Role C)

This directory contains the **FastAPI** backend service and **MySQL (SQLAlchemy)** database integration for the **BCA182 Smart Baby Monitoring System**. It receives periodic sensor telemetry and cry-detection state from the RT-Spark (STM32F407) development board, evaluates alert rules with debouncing, persists records, and serves live and historical data to the Android mobile application.

---

## 1. System Data Flow (Role C)

1. **Device Acquisition (Role A & B):** The RT-Spark board acquires ambient readings (`AHT10`, `AP3216C`, `ICM20608`) and audio classification state (`cry`) every 5 seconds.
2. **Telemetry Ingestion (Board -> Backend):** The board sends an HTTP `POST` request to `/babymon/device1/readings` with a JSON payload and optional `X-API-Key` header.
3. **Persistence & Alert Evaluation (Role C):**
   - The backend validates the payload and stores raw telemetry in the MySQL `readings` table along with the server reception timestamp (`received_at`).
   - The backend checks readings against configured thresholds (`CRY`, `DEVICE_FAULT`, `DEVICE_MOTION`, `TEMP_HIGH`, `TEMP_LOW`, `HUMIDITY_HIGH`, `HUMIDITY_LOW`, `OBSTRUCTION`).
   - A **60-second debounce rule** prevents duplicate alerts from flooding the database or caregiver notifications when abnormal conditions persist across consecutive 5-second windows.
4. **Caregiver Monitoring & Acknowledgement (Backend -> App / Role D):**
   - The Android app polls `GET /readings/latest` (using `last_update` to detect stale data) and `GET /events` for alert notifications and history.
   - Caregivers acknowledge alerts via `POST /events/{id}/ack`.

---

## 2. Prerequisites & Database Setup (XAMPP MySQL)

1. Install **Python 3.9+** and **XAMPP**.
2. Open the **XAMPP Control Panel** and start **Apache** and **MySQL**.
3. Open phpMyAdmin in your browser: `http://localhost/phpmyadmin`
4. Click **New** in the left sidebar and create a blank database named:
   `babymon_db`
   *(Note: Tables do not need to be created manually. FastAPI + SQLAlchemy automatically creates the `readings` and `events` tables on startup.)*

---

## 3. Installation & Environment Setup

Open a terminal inside the `backend/` folder and run:

    # 1. Create a Python virtual environment
    python -m venv venv

    # 2. Activate the virtual environment (Windows PowerShell)
    .\venv\Scripts\Activate.ps1

    # (Or on Windows CMD: venv\Scripts\activate)
    # (Or on macOS/Linux: source venv/bin/activate)

    # 3. Install pinned dependencies
    pip install -r requirements.txt

### Environment Variables (`.env`)
Copy `.env.example` to a new file named `.env` inside `backend/` (never commit `.env` to GitHub):

    DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/babymon_db
    # BABYMON_API_KEY=replace_with_secure_random_token
    TEMP_MIN_C=20.0
    TEMP_MAX_C=32.0
    HUMIDITY_MIN=30.0
    HUMIDITY_MAX=75.0
    PROXIMITY_MAX=500
    ALERT_DEBOUNCE_SECONDS=60

---

## 4. Running the Backend Server

Start the live server bound to `0.0.0.0` so the RT-Spark board and Android phone on the same Wi-Fi network can reach it:

    uvicorn main:app --host 0.0.0.0 --port 8000 --reload

* **Interactive Swagger API Docs:** `http://localhost:8000/docs`
* **Connecting the Board (Role A) & Android App (Role D):** Find the host computer's Wi-Fi IPv4 address using `ipconfig` (Windows) or `ifconfig` (macOS/Linux) and use `http://<HOST_IPV4_ADDRESS>:8000`.

---

## 5. API Endpoints Contract (`interfaces.md`)

All errors across all routes strictly return the standardized JSON format:

    {"error": "descriptive error message"}

*(If `BABYMON_API_KEY` is set in `.env`, requests must include the header `X-API-Key: <your_key>`).*

### Board -> Backend (Role A/B to Role C)

* **`POST /babymon/device1/readings`** (or alias `POST /readings`)
  * Sent every 5 seconds by the RT-Spark board.
  * **Request Body:**
        {
          "ts": 1761185000,
          "temp_c": 27.4,
          "humidity": 61,
          "light": 120,
          "proximity": 0,
          "motion": false,
          "cry": false,
          "device_ok": true
        }
  * **Response (`201 Created`):**
        {
          "status": "ok",
          "reading_id": 1,
          "events_triggered": []
        }

* **`POST /audio/infer`** *(Optional backend audio inference endpoint for Role B)*
  * Accepts `{"ts": 1761185000, "sample_rate": 16000, "features": [...]}` and returns `{"ts": 1761185000, "cry": false, "confidence": 0.12}`.

### Backend -> Mobile App (Role C to Role D)

* **`GET /readings/latest`**
  * Returns the latest sensor readings and `"last_update"` (server Unix timestamp) for the mobile app's stale-data indicator.
  * **`GET /readings/history`**
  * Returns a chronological list of recent sensor readings (newest first) for charts/logs.
  * Optional query filters: `?device_id=device1&limit=50`
* **`GET /events`**
  * Returns a chronological list of cry, environmental, and device fault events.
  * Optional query filters: `?event_type=CRY&acknowledged=false&limit=100`
* **`POST /events/{id}/ack`**
  * Marks a specific event ID as acknowledged (`"acknowledged": true`, `"ack_ts": <timestamp>`).
* **`GET /settings`**
  * Returns current alert thresholds (`temp_min_c`, `temp_max_c`, `humidity_min`, `humidity_max`, `proximity_max`, `debounce_seconds`).

---

## 6. Running Unit Tests

Unit tests use `pytest` and run against an isolated in-memory database so test runs never alter or erase records in your local XAMPP `babymon_db` database:

    pytest -v