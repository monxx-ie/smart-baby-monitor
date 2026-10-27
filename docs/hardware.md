# Hardware: inventory, pins, bill of materials

Owner: A (firmware). Board: RT-Thread RT-Spark (Spark-1), STM32F407ZGT6.
Status column: **tested** = verified on our board, **planned** = to do, **check** = must be confirmed on the schematic or board before use.

## 1. Component inventory (onboard resources)

| Resource | Used? | Project function | Status |
|---|---|---|---|
| AHT10 temperature/humidity (I2C 0x38) | Yes | Room temperature and humidity: display, log, alert on documented thresholds | tested |
| AP3216C light / proximity / IR (I2C 0x1E) | Yes | Room light level. Proximity only as a local obstruction/placement indication, not infant presence | tested |
| ICM20608 accelerometer / gyro (I2C 0x68) | Yes | Movement or tilt of the monitoring DEVICE only (not infant movement or breathing) | tested |
| 240x240 ST7789 LCD (FSMC) | Yes | Local status: readings, alert reason, last update, stale/error markers | tested |
| User LEDs (PF11, PF12) | Yes | PF11 heartbeat, PF12 red alert LED | tested |
| Buzzer (PB0) | Yes | Local alarm sound | tested |
| Buttons (PC5, PC1, PC0, PC4) | Yes | UP = test alert, DOWN = acknowledge/mute, LEFT = watchdog test | tested |
| Wi-Fi module RW007 (SPI2) | Yes | Send readings and events to the backend | planned |
| ES8388 audio codec (I2C 0x10, I2S3) with onboard microphone M1 | Yes, if the onboard microphone is accepted | Audio capture for cry detection | schematic shows it; planned, needs board test |
| RTC (32.768 kHz crystal X1 on the board) | Yes | Timestamps for readings and queued events | planned |
| W25Q128 SPI flash (16 MB) | Maybe | Keep essential events during a network outage | planned |
| TF (microSD) slot (SDIO) | Maybe | Alternative event storage | check |
| Other onboard parts (RGB LED, IR, audio, camera/other connectors) | Not yet decided | Include only if they add a meaningful function | check against schematic |

Any resource marked "Maybe" or "not yet decided" will be either used or listed as excluded with a reason before submission.

## 2. Pin table (confirmed on our board)

| Function | Pin | Notes |
|---|---|---|
| LED (second, heartbeat) | PF11 | |
| LED (red, alert) | PF12 | |
| Serial TX / RX | PA9 / PA10 (USART1) | via ST-Link virtual COM port, 115200 8N1 |
| I2C bus A (software) | SCL PF1, SDA PF0 | AP3216C 0x1E, ICM20608 0x68 |
| I2C bus B (software) | SCL PE0, SDA PE1 | AHT10 0x38 |
| Buttons | UP PC5, DOWN PC1, LEFT PC0, RIGHT PC4 | pressed level detected at boot |
| Buzzer | PB0 | |
| LCD data D0..D7 | PD14, PD15, PD0, PD1, PE7, PE8, PE9, PE10 | FSMC bank 3, 8-bit |
| LCD control | NOE PD4, NWE PD5, NE3 PG10, RS (A18) PD13, reset PD3, backlight PF9 | |
| Wi-Fi RW007 (SPI2) | SCK PB13, MISO PC2, MOSI PC3, CS PD10, INT/BUSY PG11, RESET PG15 | from the Spark-1 schematic V1.0, not yet tested |
| Audio codec ES8388 control | I2C2: SCL PF1, SDA PF0, address 0x10 | same bus as AP3216C and ICM20608 |
| Audio codec ES8388 data (I2S3) | MCK PC7, SCK (BCLK) PB3, WS (LRC) PA15, SD (to codec) PB5, ext_SD (ADC data from codec) PB4 | from the schematic, not yet tested |
| Sensor interrupt lines (unused so far) | ICM20608 INT PG12, AP3216C INT PG13 | |

Why software I2C: the AHT10 bus (PE0/PE1) is not a hardware I2C bus on this chip, and the RT-Spark reference firmware also uses software I2C. Bus A could use hardware I2C2; it is kept in software for one consistent, verified driver. Timing uses the DWT cycle counter.

## 3. External parts and justification (bill of materials)

| Part | Function | Why onboard hardware cannot do it |
|---|---|---|
| Decision pending: external analog microphone module (for example MAX4466 or MAX9814) | Capture audio for cry detection | The project document asks for an external microphone. The Spark-1 schematic shows an ES8388 codec with an onboard microphone (M1), so an external module is only needed if the instructor requires it or the onboard microphone does not work on our board |
| Jumper wires | Only if an external microphone module is used | |
| USB cable | Power, ST-Link flashing and serial log | |

No other external hardware is planned. Wi-Fi uses the onboard RW007; no external Wi-Fi module is used.

## 4. Safety note

The device is an educational prototype. It is not a certified infant monitor and cannot replace adult supervision. No electronics or cables are placed on or in an infant's sleep space; testing uses a classroom fixture and prerecorded licensed audio.

## 5. Attribution

- FreeRTOS kernel (MIT license), copied into `firmware/lib/FreeRTOS`.
- Pin and timing knowledge for the LCD, I2C devices and buttons taken from the RT-Thread RT-Spark BSP README and our own earlier lab projects, then rewritten for STM32Cube HAL.
- The planned RW007 driver will be ported from RT-Thread's open-source RW007 package (Apache-2.0), with the original license and attribution kept.
