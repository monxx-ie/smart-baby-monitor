# Smart Baby Monitor — Backend Service (Role C)

This directory contains the **FastAPI** backend service and **MySQL (SQLAlchemy)** database integration for the **BCA182 Smart Baby Monitoring System**. It receives periodic sensor telemetry and cry-detection state from the RT-Spark (STM32F407) development board, evaluates alert rules using server-time debouncing, tracks device health/reboots, and serves live and historical data to the Android mobile application.

---

## 1. System Data Flow (Role C)

1. **Device Acquisition (Role A & B):** The RT-Spark board acquires ambient readings (`AHT10`, `AP3216C`, `ICM20608`) and audio classification state (`cry`) every 5 seconds.
2. **Telemetry Ingestion (Board -> Backend):** The board sends an authenticated HTTP/HTTPS `POST` request to `/babymon/device1/readings` with header `X-API-Key`.
3. **Persistence, Device Health & Server-Time Debouncing (Role C):**
   - Stores raw telemetry in the MySQL `readings` table with the server reception clock (`received_at`).
   - Updates the `device_status` table (`last_update`, `board_uptime_s`, `device_ok`, and increments `reboot_count` whenever board uptime `ts` resets).
   - Evaluates readings against calibrated thresholds (`CRY`, `DEVICE_FAULT`, `DEVICE_MOTION`, `TEMP_HIGH > 38°C`, `TEMP_LOW < 20°C`, `HUMIDITY_HIGH > 75%`, `HUMIDITY_LOW < 30%`, `OBSTRUCTION > 900`).
   - Uses the **server's `received_at` clock** for a **60-second debounce window** so board uptime resets on reboot never break debouncing or flood alerts.
4. **Caregiver Monitoring & Notifications (Backend -> App / Role D):**
   - The Android app polls `GET /readings/latest`, `GET /device/status`, and `GET /notifications/pending` for live values, stale/offline state, and active unacknowledged alerts.
   - Caregivers view history via `GET /events` and `GET /readings/history`, and acknowledge alerts via `POST /events/{id}/ack`.

---

## 2. Prerequisites & Database Setup (XAMPP MySQL)

1. Install **Python 3.9+** and **XAMPP**.
2. Open the **XAMPP Control Panel** and start **Apache** and **MySQL**.
3. Open phpMyAdmin in your browser: `http://localhost/phpmyadmin`
4. Click **New** in the left sidebar and create a blank database named:
   `babymon_db`
   *(Note: FastAPI + SQLAlchemy automatically creates the `readings`, `events`, and `device_status` tables on startup.)*

---

## 3. Installation & Environment Setup

Open a terminal inside the `backend/` folder and run:

    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt

### Environment Variables (`.env`)
Copy `.env.example` to a new file named `.env` inside `backend/` (never commit `.env` to GitHub):

    DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/babymon_db
    BABYMON_API_KEY=your_secret_api_key_here
    TEMP_MIN_C=20.0
    TEMP_MAX_C=38.0
    HUMIDITY_MIN=30.0
    HUMIDITY_MAX=75.0
    PROXIMITY_MAX=900
    ALERT_DEBOUNCE_SECONDS=60
    STALE_TIMEOUT_SECONDS=15

---

## 4. Running the Backend Server (HTTP & HTTPS/TLS)

### Standard Local Wi-Fi Mode:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload

### HTTPS / TLS Mode (When TLS Certificates Are Enabled):
    uvicorn main:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem

* **Interactive Swagger API Docs:** `http://localhost:8000/docs` (Click **Authorize** and enter `X-API-Key`).
* **Connecting the Board (Role A) & Android App (Role D):** Find the host computer's Wi-Fi IPv4 address using `ipconfig` and connect to `http://<HOST_IPV4_ADDRESS>:8000`.

---

## 5. API Endpoints Contract (`interfaces.md`)

All requests require header `X-API-Key: <BABYMON_API_KEY>` when configured in `.env`.  
All errors across all routes strictly return:

    {"error": "descriptive error message"}

### Board -> Backend (Role A/B to Role C)
* **`POST /babymon/device1/readings`** (or alias `POST /readings`)
  * Ingests 5-second sensor + cry payload, updates `device_status`, and evaluates debounced events using server `received_at` time.
* **`POST /audio/infer`** *(Optional backend audio inference endpoint for Role B)*

### Backend -> Mobile App (Role C to Role D)
* **`GET /readings/latest`** -> Latest sensor values + server `"last_update"` timestamp (ordered by server `received_at`).
* **`GET /readings/history?limit=50`** -> Recent historical sensor readings (newest first).
* **`GET /device/status`** -> Returns `online` boolean (`now - last_update <= 15s`), `device_ok`, `last_update`, `board_uptime_s`, and `reboot_count`.
* **`GET /notifications/pending`** -> Returns all unacknowledged events (`acknowledged == false`) for caregiver push/local notifications.
* **`GET /events`** -> Chronological list of all cry, environmental, and device fault events (supports `?event_type=CRY&acknowledged=false&limit=100`).
* **`POST /events/{id}/ack`** -> Marks event `{id}` as acknowledged (`"acknowledged": true`, `"ack_ts": <server_timestamp>`).
* **`GET /settings`** -> Returns active alert thresholds (`temp_max_c: 38.0`, `proximity_max: 900`, `debounce_seconds: 60`, etc.).

---

## 6. Running Unit Tests

Unit tests use `pytest` against an isolated in-memory database so test runs never alter your local XAMPP `babymon_db` data:

    pytest -v -W ignore::DeprecationWarning