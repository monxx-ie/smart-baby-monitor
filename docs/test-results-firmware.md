# Firmware test results (role A)

Measured on 2026-11-28 with the RT-Spark board, firmware from `main`, backend running on a laptop
(FastAPI + XAMPP MySQL) on the same home Wi-Fi (2.4 GHz). All numbers below are measured, not estimated.
This is an educational prototype, not a certified infant monitor.

## 1. Cry classifier: held-out test with the board microphone

| Item | Value |
|---|---|
| Test clips | 40 new recordings made with the board microphone (ES8388, 16 kHz, mono, 2 s WAV) |
| Class balance | 20 cry (`cry_021` to `cry_040`), 20 not-cry (`not_cry_021` to `not_cry_040`) |
| Independence | Recorded after the first 40 clips were sent for training. Not used for training or threshold tuning (confirmed by role B, who scored them) |
| Conditions | Same room, sound played from a phone speaker next to the board, various videos and sounds |
| Decision threshold | 0.70 (fixed before this test) |
| Scored by | Role B, per-file results in `ml/output/final_test_predictions.csv` |

Confusion matrix (rows = true class, columns = predicted):

|  | Predicted not-cry | Predicted cry |
|---|---|---|
| True not-cry | 16 | 4 |
| True cry | 0 | 20 |

Accuracy 90.0 %, precision 83.33 %, recall 100 %, F1 90.91 %. False negatives 0, false positives 4.

Failure examples (all false positives):

| File | Sound | Cry probability |
|---|---|---|
| `not_cry_024` | beeping | 0.9844 |
| `not_cry_034` | crickets | 0.8242 |
| `not_cry_038` | TV drama audio | 0.7930 |
| `not_cry_040` | TV drama audio | 0.7852 |

Limits:
- Only 20 clips per class, one room, one microphone, so the result is a rough estimate.
- Tonal, high-pitched sounds (beeping, crickets) can be mistaken for crying.
- The table is per clip. The board needs 2 of 3 consecutive positive windows before it raises an alert, so alerts should be rarer than per-clip false positives. This was not measured separately.
- Dataset sources and licences of the training data and of the played cry audio: TODO (role B and the team).

## 2. End-to-end triggered-event trials (10 trials)

Method: cry video played next to the board. A stopwatch started when playback started and stopped when
a new `CRY` event appeared in `GET /events?event_type=CRY` on the backend (the list the app polls).
The page was refreshed by hand every 2 to 3 seconds. The board waits 30 s after an acknowledgement and the
backend ignores repeat CRY events for 60 s, so trials were spaced out.

| Trial | Capture to event (s) | Delivered |
|---|---|---|
| 1 | 126 | yes (cry was quiet, or checked late) |
| 2 | 20 | yes |
| 3 | 15 | yes |
| 4 | 5 | yes |
| 5 | 55 | yes (started inside the cooldown) |
| 6 | 10 | yes |
| 7 | 15 | yes |
| 8 | 12 | yes |
| 9 | 2 | yes |
| 10 | 10 | yes |

- Deliveries: 10 of 10, no failures.
- All trials: mean 27.0 s, median 13.5 s, min 2 s, max 126 s.
- Without trials 1 and 5: mean 11.1 s, median 11 s, range 2 to 20 s.
- Limits: includes the 2 to 3 s manual refresh and stopwatch error. Measures the board to backend part only.
  The time until the Android app shows the notification is not included (role D to measure).

## 3. Connectivity and resilience

- Wi-Fi drop and restore (photos `evidence/01_wifi_connected_all_ok.jpg`, `evidence/02_wifi_off_no_network.jpg`): Wi-Fi dot green and banner `ALL OK` when connected; Wi-Fi dot red and
  yellow banner `NO NETWORK` when Wi-Fi is off. Sensor readings kept updating on the LCD while offline.
  Time to reconnect after Wi-Fi returned: TODO (not measured yet).
- Server unreachable: the board kept sensing and retried every 5 s; the log showed `POST failed (-3)` (connect failed).
  Once the board and the backend were on the same network the uploads returned `201 Created` every 5 s.
- Backend view: `GET /device/status` returned `online: true`, `device_ok: true`, `reboot_count` increased with each reflash.
- Debounce: repeated `HUMIDITY_HIGH` events were about 65 s apart (60 s debounce), not one per 5 s reading.

## 4. Evidence files (`docs/evidence/`)

| File | Shows |
|---|---|
| `01_wifi_connected_all_ok.jpg` | LCD with Wi-Fi connected: green dot, banner ALL OK |
| `02_wifi_off_no_network.jpg` | LCD with Wi-Fi off: red dot, yellow banner NO NETWORK, readings still updating |
| `03_backend_readings_latest.png` | `GET /readings/latest` returning the board's reading (`200`, `device_ok: true`) |
| `04_backend_device_status.png` | `GET /device/status`: `online: true`, uptime, `reboot_count` |
| `05_backend_events_humidity_debounce.png` | `HUMIDITY_HIGH` events about 65 s apart (60 s debounce) |
| `06_backend_events_cry_trial1.png` | First CRY event created from the board (trial 1) |
| `07_backend_events_cry_trial10.png` | CRY events list after trial 10 |

The API key is hidden in the screenshots. Never commit the real key.

## 5. Still to do

- Reconnect time after Wi-Fi returns, Wi-Fi drop test with the app.
- Dataset provenance and licences (role B).
- App-side notification time (role D).
- Onboard sensing evidence (controlled changes of temperature/humidity, light, proximity, motion).
