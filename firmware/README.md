# firmware

Owner: A (Mendoza)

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
- FreeRTOS, 6 tasks: blink (heartbeat), log, sensor, ui, lcd, watchdog supervisor
- Serial log on USART1, 115200 8N1, shared by all tasks through a mutex
- Sensors, read every 2 s: AHT10 (temperature, humidity), AP3216C (light, proximity, IR), ICM20608 (motion flag from acceleration and rotation)
- Buttons, buzzer and alert: UP raises a test alert, DOWN acknowledges it. While an alert is active the buzzer and red LED pulse.
- 240x240 LCD: shows the readings, motion, alert state and "UPDATED n S AGO". Shows ERR for a failed sensor and STALE if no update for over 6 s.

- Watchdog: hardware IWDG, 8 s timeout. Sensor, ui, lcd and log tasks each check in every loop; a supervisor task feeds the watchdog only if all did, and logs which task is missing. A stuck task, stack overflow or out-of-memory ends in an automatic reset. The reset cause is printed at boot. Tested: pressing LEFT hangs the sensor task on purpose, the board resets itself and reports `WATCHDOG`.

Not done yet: microphone capture, Wi-Fi and HTTPS upload, final timing and memory measurements.

## Pins confirmed on our board

| Function | Pin | Note |
|---|---|---|
| LED (red) | PF12 | alert LED |
| LED (second) | PF11 | heartbeat |
| Serial TX / RX | PA9 / PA10 (USART1) | via ST-Link virtual COM port |
| I2C bus A (bit-banged) | SCL PF1, SDA PF0 | AP3216C 0x1E, ICM20608 0x68 |
| I2C bus B (bit-banged) | SCL PE0, SDA PE1 | AHT10 0x38 |
| Buttons | UP PC5, DOWN PC1, LEFT PC0, RIGHT PC4 | UP test alert, DOWN acknowledge, LEFT watchdog test |
| Buzzer | PB0 | |
| LCD data | PD14 PD15 PD0 PD1 PE7 PE8 PE9 PE10 | FSMC bank 3, 8-bit |
| LCD control | NOE PD4, NWE PD5, NE3 PG10, RS PD13, reset PD3, backlight PF9 | |

Still to confirm: microphone input (needs an external mic module), Wi-Fi module.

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
```

## Shared data

`status.h` holds the latest readings. The sensor task writes them with `status_set()`. The display, and later the Wi-Fi task, read them with `status_get()`. Alerts are raised and acknowledged through `alert.h`.

## Secrets

Copy `include/secrets.example.h` to `include/secrets.h` and fill in Wi-Fi and broker values. `secrets.h` is git-ignored.

## Interfaces

The board output format (MQTT/HTTPS payload) is defined in `docs/interfaces.md` section 1. Audio format is section 2.

## Limits

- Microphone and Wi-Fi are not done yet (waiting on hardware). The agreed upload method is HTTPS.
- The watchdog resets the board but does not record where a crash happened.
- Motion is a simple threshold (about 0.2 g from 1 g, or over 30 deg/s), not tuned for a real cot.
- Memory numbers from the first build are out of date. Re-measure at the end.
