# firmware

Owner: A (Sandy)

STM32F407ZGT6 on the RT-Spark board. PlatformIO, STM32Cube HAL, FreeRTOS.

## Build, flash, monitor

```
cd firmware
pio run
pio run -t upload
pio device monitor
```

Use the **USB-DBG** port (onboard ST-Link).

## Current state

Working and tested on the board:

- Clock: 8 MHz HSE, PLL to 168 MHz
- FreeRTOS tasks: blink (heartbeat), log, sensor, ui, lcd, watchdog supervisor, audio, net, plus the lwIP and RW007 Wi-Fi tasks
- Serial log on USART1, 115200 8N1, shared by all tasks through a mutex
- Sensors, read every 2 s: AHT10 (temperature, humidity), AP3216C (light, proximity, IR), ICM20608 (motion flag from acceleration and rotation)
- Monitor rules: temperature (20 to 38 C), humidity (30 to 75 %, same limits as the backend), obstruction (proximity above its baseline) and motion raise alerts. A condition must be true for 2 readings in a row, and the limits have hysteresis
- Buttons, buzzer and alert: UP raises a test alert, DOWN acknowledges it (that alert stays muted for 60 s, then reminds again if still true), RIGHT records 2 s of audio. While an alert is active the buzzer beeps and the LEDs show the cause: cry = fast red blink, humidity = steady yellow, sensor fault or obstruction = slow yellow blink, anything else = steady red.
- 240x240 LCD: title bar with a Wi-Fi dot (green connected, red not), a banner (ALL OK in green, the alert text blinking red, or a yellow NO NETWORK when Wi-Fi is down, so an unreachable server never looks like "all ok"), four cards (temperature, humidity, light, proximity; the colour shows how close the value is to its limit), MOTION and CRY chips, "UPDATED n S AGO" and the button hints. Shows ERR for a failed sensor and STALE if no update for over 6 s.
- Watchdog: hardware IWDG, 8 s timeout. Sensor, ui, lcd and log tasks each check in every loop; a supervisor task feeds the watchdog only if all did, and logs which task is missing. A stuck task, stack overflow or out-of-memory ends in an automatic reset. The reset cause is printed at boot. Tested: pressing LEFT hangs the sensor task on purpose, the board resets itself and reports `WATCHDOG`.
- Wi-Fi: onboard RW007 module (SPI2), joins the network from `secrets.h`, lwIP 2.x gives it an IP by DHCP. Tested: scan, join, DHCP, DNS, TCP.
- Upload: every 5 s the board sends one JSON reading with an HTTP POST to `/babymon/device1/readings` with an `X-API-Key` header, and accepts any 2xx answer (the backend returns 201). Tested against the real backend: readings arrive in the database every 5 s.
- HTTPS: with `SERVER_TLS 1` in `secrets.h` the upload runs over TLS 1.2 (mbedTLS 3.6, ECDHE-RSA with AES-128-GCM or AES-128-CBC-SHA). The backend's self-signed certificate is pinned in `include/tls_pin.h`: the board only talks to a server that presents exactly that certificate and owns its key. Measured on the board: handshake about 600 ms, TLS memory 13.6 KB (kept in the core-coupled RAM), network task stack never below 2500 words free. Uploads pause while a 2 s audio recording is being sent, because both use the same RAM.
- Wi-Fi recovery: if the link drops or 6 uploads in a row fail, the board rejoins the network by itself. Tested by switching the hotspot off and on.
- Microphone: onboard ES8388 codec, I2S3 + DMA, 16 kHz 16-bit. The log prints the loudest 32 ms block each second in dBFS (quiet room about -75 dBFS, a clap about -20 dBFS).
- Cry classifier on the board (audio task): every second the last 1 s of audio (16 kHz mono) becomes 20 log-mel bands (FFT 512, window 400, hop 160, 80 to 7600 Hz) and goes through a small int8 CNN from the ML role, run by our own C code (`src/cry.c`, no TensorFlow). One window takes about 330 to 355 ms and needs a 40 KB scratch area in the core-coupled RAM. A window counts as cry if the probability is at least 0.70; the alert `BABY CRY` is raised when 2 of the last 3 windows are cry, and detection pauses 30 s after the caregiver acknowledges. The result is sent to the backend as `cry`. Held-out test with the board microphone (20 cry, 20 not-cry clips): all 20 cry clips found, 4 of 20 not-cry clips wrongly flagged (beeping, crickets, TV audio), see `docs/test-results-firmware.md`.
- Audio recording for the ML team: RIGHT key records 2 s (left channel, 16 kHz, 16-bit mono) into the core-coupled RAM and sends it over the serial port. `tools/record_wav.py` saves it as a .wav file.

Not done yet: saving readings while offline, real-time clock (`ts` is seconds since boot), driving the big white light plate (its pin was not identified).

## Pins confirmed on our board

| Function | Pin | Note |
|---|---|---|
| LED (red) | PF12 | alert LED |
| LED (second) | PF11 | heartbeat |
| Serial TX / RX | PA9 / PA10 (USART1) | via ST-Link virtual COM port |
| I2C bus A (bit-banged) | SCL PF1, SDA PF0 | AP3216C 0x1E, ICM20608 0x68 |
| I2C bus B (bit-banged) | SCL PE0, SDA PE1 | AHT10 0x38 |
| Buttons | UP PC5, DOWN PC1, LEFT PC0, RIGHT PC4 | UP test alert, DOWN acknowledge, LEFT watchdog test, RIGHT record audio |
| Wi-Fi (RW007) | SPI2, CS PF10, INT PG11, RST PG15 | onboard module |
| Microphone codec (ES8388) | I2S3: MCK PC7, BCLK PB3, LRCK PA15, data in PB4; control over I2C bus A (0x10) | onboard microphone, no external hardware |
| Buzzer | PB0 | |
| LCD data | PD14 PD15 PD0 PD1 PE7 PE8 PE9 PE10 | FSMC bank 3, 8-bit |
| LCD control | NOE PD4, NWE PD5, NE3 PG10, RS PD13, reset PD3, backlight PF9 | |


## Layout

```
platformio.ini       board and build flags
include/             FreeRTOSConfig.h, headers, secrets.example.h
lib/FreeRTOS/        FreeRTOS kernel (ARM_CM4F port)
src/main.c           clock, UART, log, tasks
src/i2c_soft.c       bit-banged I2C
src/aht10.c          temperature and humidity
src/ap3216c.c        light, proximity, IR
src/icm20608.c       accelerometer and gyro
src/ui.c             buttons, buzzer, alert LED
src/lcd.c            LCD driver and display task
src/status.c         latest readings shared between tasks
src/watchdog.c       hardware watchdog, supervisor task, reset cause
src/monitor.c        alert rules (temperature, humidity, obstruction, motion)
src/rw007.c          RW007 Wi-Fi module driver (SPI)
src/net.c            lwIP start, DHCP, JSON build, HTTP upload, Wi-Fi recovery
src/lwip/            lwIP network stack (BSD licence)
src/tls_client.c     TLS client (mbedTLS) with certificate pinning
src/tls_rng.c        hardware random numbers for TLS
src/ccm.c            shared use of the 64 KB core-coupled RAM (TLS and recording)
src/mbedtls/         mbedTLS library (Apache-2.0)
src/es8388.c         microphone codec setup
src/audio.c          I2S + DMA capture, level measurement, 2 s recording, cry decision (threshold, votes, cooldown)
src/cry.c            log-mel features and int8 CNN (own C code, no TensorFlow)
../tools/cry/        model converter, numpy reference and PC test of cry.c
../tools/mock_server.py   fake backend for testing the upload without C's server
../tools/record_wav.py    saves the 2 s recording as a .wav file
```

## Shared data

`status.h` holds the latest readings. The sensor task writes them with `status_set()`. The display, and later the Wi-Fi task, read them with `status_get()`. Alerts are raised and acknowledged through `alert.h`.

## Secrets

Copy `include/secrets.example.h` to `include/secrets.h` and fill in the Wi-Fi name and password, `SERVER_HOST` (the PC running the backend), `SERVER_PORT` (8443), `SERVER_TLS` (1 for HTTPS, 0 for plain HTTP) and `SERVER_API_KEY`. `secrets.h` is git-ignored and must never be committed.

## Interfaces

The reading sent to the backend is the backend's `ReadingPayload`:

```
{"ts":<board uptime s>,"temp_c":33.7,"humidity":78.9,"light":57,"proximity":0,"motion":false,"cry":false,"device_ok":true}
```

A sensor that fails is sent as 0 and `device_ok` becomes false. `cry` is true while the on-board classifier reports a cry.

## Test without the backend

```
python tools\mock_server.py
```

Set `SERVER_HOST` to the laptop's IP. The mock checks the `X-API-Key` header and the JSON fields and prints every reading.

## Record audio for the ML team

Close the PlatformIO monitor, then `python -m pip install pyserial` and `python tools\record_wav.py COM5`. Press RIGHT on the board, make the sound, and wait about 15 s. The .wav is saved in the current folder.

## Third-party code

| Part | Licence | Where |
|---|---|---|
| FreeRTOS kernel | MIT | `lib/FreeRTOS/` |
| lwIP 2.x (incl. contrib sys_arch) | BSD 3-clause | `src/lwip/`, `include/lwip_inc/` |
| mbedTLS 3.6.2 (TLS client) | Apache-2.0 | `src/mbedtls/`, `include/mbedtls_inc/` |
| RW007 module protocol | the vendor driver (RT-Thread, Apache-2.0) was used as a reference; `rw007.c` is our own implementation | `src/rw007.c` |
| ES8388 register settings | based on the ESPHome es8388 component (MIT) | `src/es8388.c` |
| AP3216C per-register read finding | from msyennna/rt-spark-edge-ai-consumer-product | `src/ap3216c.c` |

## Limits

- The classifier was tested with only 20 cry and 20 not-cry clips in one room with one microphone. Tonal, high-pitched sounds (beeping, crickets) and TV audio were wrongly flagged as crying in 4 of 20 not-cry clips.
- The cry detection works on single windows plus a 2-of-3 rule; the false-alarm rate of the complete rule was not measured separately.
- The humidity sensor (AHT10) can saturate near 99.9 % when it is wet; the real reading is always shown.
- Readings are not stored when the network is down; they are skipped. The LCD shows NO NETWORK and the board keeps trying to reconnect.
- `ts` is seconds since boot, not a real time; the backend stamps the arrival time. The pinned certificate is valid until 2027-10-28.
- Uploads pause for about 15 s while a 2 s audio recording is sent to the PC (shared RAM).
- The watchdog resets the board but does not record where a crash happened.
- Motion is a simple threshold (about 0.2 g from 1 g, or over 30 deg/s), not tuned for a real cot.
- Memory from the last build: RAM 77.0 % (100,916 of 131,072 bytes), flash 18.1 % (189,336 of 1,048,576 bytes), about 21.8 KB FreeRTOS heap free at run time.
- Educational prototype, not a certified infant monitor.
