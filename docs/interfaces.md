# System Interfaces Contract (`docs/interfaces.md`)

**Base URL (Local Wi-Fi Server):** `http://<BACKEND_HOST_IPV4>:8000`  
**Content-Type:** `application/json`  
**Authentication Header (when enabled in `.env`):** `X-API-Key: <BABYMON_API_KEY>`

---

## 1. Board -> Backend (Role A & C)

* **Protocol:** HTTP/HTTPS (`POST`)
* **Endpoint:** `POST /babymon/device1/readings` *(or alias `POST /readings`)*
* **Frequency:** Sent every **5 seconds**

### Request Payload (Board -> Backend)
```json
{
  "ts": 1761185000,
  "temp_c": 27.4,
  "humidity": 61.0,
  "light": 120,
  "proximity": 0,
  "motion": false,
  "cry": false,
  "device_ok": true
}
```

### Response (`201 Created`)
```json
{
  "status": "ok",
  "reading_id": 1,
  "events_triggered": []
}
```
*(Note: If the reading crosses a threshold and isn't debounced, `events_triggered` returns the list of new event types created, e.g., `["CRY", "TEMP_HIGH"]`).*

---

## 2. Audio Pipeline (Role A, B & C)

* **Sample rate:** `16000 Hz`
* **Format:** `16-bit mono PCM`
* **Window duration:** `1 second` (16,000 samples)
* **On-device vs. Backend:**
  * **Primary:** On-device classification sets `"cry": true | false` inside `POST /babymon/device1/readings`.
  * **Optional Backend Inference Endpoint:** `POST /audio/infer`
    * **Request:**
      ```json
      {
        "ts": 1761185000,
        "sample_rate": 16000,
        "features": [0.72, 0.68, 0.81, 0.75]
      }
      ```
    * **Response (`200 OK`):**
      ```json
      {
        "ts": 1761185000,
        "cry": true,
        "confidence": 0.74
      }
      ```

---

## 3. Backend -> Mobile App (Role C & D)

### 3.1 Live Telemetry & Stale-Data Indicator
* **Endpoint:** `GET /readings/latest`
* **Optional Query Param:** `?device_id=device1`
* **Response (`200 OK`):**
```json
{
  "device_id": "device1",
  "ts": 1761185000,
  "last_update": 1761185001,
  "temp_c": 27.4,
  "humidity": 61.0,
  "light": 120,
  "proximity": 0,
  "motion": false,
  "cry": false,
  "device_ok": true
}
```
* **Note for Role D (Stale Indicator):** Compare `"last_update"` (Unix timestamp in seconds when the backend last received data) with the phone's current Unix time. Since the board sends data every 5 seconds, if `current_time - last_update > 15`, mark the UI data as **STALE / OFFLINE**.

---

### 3.2 Cry & Environmental Fault Events (Alerts & History)
* **Endpoint:** `GET /events`
* **Optional Query Params:**
  * `?event_type=CRY` *(Filter by type: `CRY`, `DEVICE_FAULT`, `DEVICE_MOTION`, `TEMP_HIGH`, `TEMP_LOW`, `HUMIDITY_HIGH`, `HUMIDITY_LOW`, `OBSTRUCTION`)*
  * `?acknowledged=false` *(Get only active/unacknowledged alerts for notifications)*
  * `?limit=100` *(Default: 100, ordered newest first)*
* **Response (`200 OK`):**
```json
[
  {
    "id": 1,
    "device_id": "device1",
    "ts": 1761185000,
    "event_type": "CRY",
    "severity": "CRITICAL",
    "message": "Baby crying detected by audio classifier.",
    "acknowledged": false,
    "ack_ts": null
  },
  {
    "id": 2,
    "device_id": "device1",
    "ts": 1761184900,
    "event_type": "TEMP_HIGH",
    "severity": "WARNING",
    "message": "High room temperature: 33.2 °C",
    "acknowledged": true,
    "ack_ts": 1761184925
  }
]
```

---

### 3.3 Acknowledge an Alert Event
* **Endpoint:** `POST /events/{id}/ack`
* **Request Body:** None required
* **Response (`200 OK`):**
```json
{
  "id": 1,
  "device_id": "device1",
  "ts": 1761185000,
  "event_type": "CRY",
  "severity": "CRITICAL",
  "message": "Baby crying detected by audio classifier.",
  "acknowledged": true,
  "ack_ts": 1761185030
}
```

---

### 3.4 Alert Threshold Settings
* **Endpoint:** `GET /settings`
* **Response (`200 OK`):**
```json
{
  "temp_min_c": 20.0,
  "temp_max_c": 32.0,
  "humidity_min": 30.0,
  "humidity_max": 75.0,
  "proximity_max": 500,
  "debounce_seconds": 60
}
```

---

### 3.5 Standardized Error Format (All Endpoints)
Whenever an error occurs (`400 Bad Request`, `401 Unauthorized`, `404 Not Found`, `500 Internal Server Error`), the API always returns:
```json
{
  "error": "Descriptive error message here"
}
```