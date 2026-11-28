# Firmware report material

Owner: A (firmware). Board: RT-Spark Spark-1, STM32F407ZGT6 (168 MHz, 128 KB RAM + 64 KB core-coupled RAM, 1 MB flash).

## 1. Build environment

PlatformIO, platform ststm32 20.0.0, board black_f407zg, STM32Cube HAL (framework-stm32cubef4 1.28.3), toolchain gcc-arm-none-eabi 7.2.1, FreeRTOS 11.1.0 (ARM_CM4F port, heap_4, 56 KB heap), lwIP 2.x, mbedTLS 3.6.2. Build: `cd firmware`, `pio run`, `pio run -t upload`, `pio device monitor`. Flashing and the serial log go through the onboard ST-Link (USB-DBG).

## 2. Architecture

```
sensors (AHT10, AP3216C, ICM20608) -> sensor task -> status (latest readings) -> monitor rules -> alert (buzzer, LED)
                                                          |                                  |
                                                          +-> lcd task                       +-> ui task (buttons)
                                                          +-> net task -> JSON -> TLS -> HTTP POST -> backend
microphone (ES8388 -> I2S3 + DMA) -> audio task -> sound level, 2 s recording (serial -> .wav)
                                         +-> cry classifier (log-mel + int8 CNN, 1 s windows) -> 2-of-3 vote -> alert + `cry` field
watchdog supervisor <- check-ins from sensor, ui, lcd and log tasks
```

| Task | Priority | Stack (words) | Job |
|---|---|---|---|
| tcpip (lwIP) | 3 | lwIP default | network stack |
| rw007 | 3 | 640 | Wi-Fi module SPI pump |
| wdg | 3 | 384 | feeds the hardware watchdog only if all tasks checked in |
| sensor | 2 | 512 | read sensors every 2 s, apply alert rules |
| ui | 2 | 384 | buttons, buzzer, alert LED |
| audio | 2 | 768 | microphone blocks, level, recording, cry classifier |
| net | 2 | 3072 | Wi-Fi join, DHCP, upload every 5 s, Wi-Fi recovery |
| lcd | 1 | 640 | display |
| log | 1 | 512 | serial log |
| blink | 1 | 256 | heartbeat LED |

## 3. Memory and timing (measured on the board)

| Item | Value |
|---|---|
| RAM used (static) | 100,916 of 131,072 bytes (77.0 %) |
| Flash used | 189,336 of 1,048,576 bytes (18.1 %) |
| Free FreeRTOS heap at run time | about 21.8 KB of 56 KB (stable over minutes) |
| Cry classifier | one 1 s window takes about 330 to 355 ms; scratch area 40 KB in the core-coupled RAM |
| Log task stack, lowest free | 356 of 512 words |
| TLS memory per connection | 13.6 KB peak, kept in the core-coupled RAM (shared with the audio recording) |
| TLS handshake | about 600 ms |
| Net task stack, lowest free during uploads | about 2500 of 3072 words |
| Upload period | 5 s from the end of the previous attempt |
| Sensor read period | 2 s |
| Watchdog timeout | 8 s |
| Audio | 16 kHz, 16-bit, 32 ms blocks, no overruns in the logs |

## 4. Tests done on the board

| Test | Result |
|---|---|
| Sensors, LCD, buttons, buzzer, alert | work; ERR and STALE markers shown |
| Watchdog: LEFT key hangs the sensor task on purpose | board resets itself, reset cause `WATCHDOG` printed |
| Wi-Fi scan, join, DHCP, DNS, TCP | work |
| HTTP upload to a mock server and to the real backend | readings arrive every 5 s, backend stores them, device shown online |
| Wi-Fi drop: hotspot switched off and on | board rejoins by itself and uploads again |
| Backend unreachable | upload fails without freezing, recovers when the server returns |
| HTTPS upload (TLS 1.2, pinned certificate) | `POST ok (201)` against the real backend on port 8443 |
| HTTPS with a wrong certificate (tested on a PC with the same TLS code) | connection refused |
| Microphone | quiet room about -75 dBFS, clap about -20 dBFS |
| Cry classifier on the board | held-out test (20 cry, 20 not-cry board-microphone clips): 20 of 20 cry found, 16 of 20 not-cry correct, precision 83.33 %, recall 100 %, F1 90.91 %; details in `test-results-firmware.md` |
| End-to-end cry trials | 10 of 10 CRY events reached the backend; median 13.5 s (11 s without the two slow trials) from start of the sound, including manual refresh |
| Wi-Fi off | LCD shows a red Wi-Fi dot and the yellow banner NO NETWORK, readings keep updating, uploads resume when Wi-Fi returns |

## 5. Security design

- The reading is sent with an `X-API-Key` header over TLS 1.2 (ECDHE-RSA key exchange, AES-128-GCM or AES-128-CBC-SHA).
- The backend's self-signed certificate is pinned in `firmware/include/tls_pin.h`. The board accepts only a server that presents exactly that certificate and proves it owns its key during the handshake. This protects against a fake server on the same Wi-Fi without needing a certificate authority or a clock.
- Secrets (Wi-Fi password, API key) are in `firmware/include/secrets.h`, which is git-ignored. Only `secrets.example.h` is committed.
- Random numbers for TLS come from the hardware random number generator.

## 6. Known limits

- The board has no real-time clock set, so `ts` is seconds since boot, as the backend expects. The certificate's dates are not checked.
- Readings are not stored while the network is down.
- The pinned certificate is valid until 2027-10-28; a new one needs `tools/cert_to_c.py` and a re-flash.
- Uploads pause for about 15 s while a 2 s audio recording is sent to the PC.
- Motion detection is a simple threshold and is not tuned for a real cot. Proximity is only an obstruction hint.
- Cry classifier: tested with only 20 cry and 20 not-cry clips (one room, one microphone). Beeping, crickets and TV audio were wrongly flagged in 4 of 20 not-cry clips. The 2-of-3 rule should reduce false alarms but its rate was not measured separately.
- The humidity sensor can read 99.9 % when wet; the real value is shown and alerts follow it.
- The big white light plate on the board is not driven (pin not identified).
- Educational prototype, not a certified infant monitor.
