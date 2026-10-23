# Interfaces

## 1. Board -> Backend (A and C)
Protocol: MQTT (or HTTPS)
Topic/endpoint: babymon/device1/readings
Sent every: 5 seconds
Message:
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

## 2. Audio (A, B and C)
Sample rate: 16000 Hz
Format: 16-bit mono
Window: 1 second
Sent as: (raw window or features, decide as a group)

## 3. Backend -> App (C and D)
GET  /readings/latest      -> latest values + last_update time
GET  /events               -> list of cry/fault events
POST /events/{id}/ack      -> acknowledge an event
GET  /settings             -> alert thresholds
Errors: {"error": "message"}
