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

- Clean build and flash
- FreeRTOS scheduler running, one task toggling the two user LEDs every 500 ms
- Clock: 8 MHz HSE, PLL to 168 MHz (works on our board)
- Serial log task prints a tick line once per second (tick count, free heap, stack margin). Written but **not yet tested on the board**: it assumes USART1 on PA9/PA10 is the ST-Link virtual COM port. If `pio device monitor` shows nothing, check the schematic and change the pins in `src/main.c`.

## Pins confirmed on our board

| Function | Pin | Note |
|---|---|---|
| LED (red) | PF12 | blinks |
| LED (second) | PF11 | blinks, looks yellow on our board |

Everything else (I2C sensors, display, buttons, buzzer, mic, Wi-Fi) is still to be confirmed against the schematic and tested.

## Layout

```
platformio.ini       board and build flags
include/             FreeRTOSConfig.h, secrets.example.h
lib/FreeRTOS/        FreeRTOS kernel (ARM_CM4F port)
src/main.c           clock, LED, tasks
```

## Secrets

Copy `include/secrets.example.h` to `include/secrets.h` and fill in Wi-Fi and broker values. `secrets.h` is git-ignored.

## Interfaces

The board output format (MQTT/HTTPS payload) is defined in `docs/interfaces.md` section 1. Audio format is section 2.

## Limits

Sensors, Wi-Fi, mic and fault handling are not done yet.
