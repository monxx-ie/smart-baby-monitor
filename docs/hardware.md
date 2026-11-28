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
| Buttons (PC5, PC1, PC0, PC4) | Yes | UP = test alert, DOWN = acknowledge/mute, LEFT = watchdog test, RIGHT = record 2 s of audio for the ML team | tested (RIGHT records 2 s of audio) |
| Wi-Fi module RW007 (SPI2) | Yes | Send readings to the backend over HTTPS (TLS 1.2, pinned certificate) | tested |
| ES8388 audio codec (I2C 0x10, I2S3) with onboard microphone M1 | Yes | Audio capture for the on-board cry detector. The instructor confirmed that the onboard microphone is acceptable, so no external microphone is used | tested: microphone level measured (quiet about -75 dBFS, clap about -20 dBFS) |
| RTC (32.768 kHz crystal X1 on the board) | Yes | Not used: `ts` is seconds since boot and the backend stamps the arrival time; no offline queue yet | not used |
| W25Q128 SPI flash (16 MB) | No | Not used: readings are skipped while the network is down (the LCD shows NO NETWORK) | not used |
| TF (microSD) slot (SDIO) | No | Not used for the same reason | not used |
| Large white light plate | No | Its driver pin was not identified, so it is not used | not used |
| Other onboard parts (IR, camera and other connectors) | No | Not needed for a monitoring function | not used |

Resources marked "not used" are excluded for the reason given.

## 2. Pin table (confirmed on our board)

| Function | Pin | Notes |
|---|---|---|
| LED (second, heartbeat) | PF11 | |
| LED (red, alert) | PF12 | |
| Serial TX / RX | PA9 / PA10 (USART1) | via ST-Link virtual COM port, 115200 8N1 |
| I2C bus A (software) | SCL PF1, SDA PF0 | AP3216C 0x1E, ICM20608 0x68 |
| I2C bus B (software) | SCL PE0, SDA PE1 | AHT10 0x38 |
| Buttons | UP PC5, DOWN PC1, LEFT PC0, RIGHT PC4 | pressed level detected at boot; RIGHT starts an audio recording |
| Buzzer | PB0 | |
| LCD data D0..D7 | PD14, PD15, PD0, PD1, PE7, PE8, PE9, PE10 | FSMC bank 3, 8-bit |
| LCD control | NOE PD4, NWE PD5, NE3 PG10, RS (A18) PD13, reset PD3, backlight PF9 | |
| Wi-Fi RW007 (SPI2) | SCK PB13, MISO PC2, MOSI PC3, CS PF10, INT/BUSY PG11, RESET PG15 | from the Spark-1 schematic V1.0, tested |
| Audio codec ES8388 control | I2C2: SCL PF1, SDA PF0, address 0x10 | same bus as AP3216C and ICM20608 |
| Audio codec ES8388 data (I2S3) | MCK PC7, SCK (BCLK) PB3, WS (LRC) PA15, SD (to codec) PB5, ext_SD (ADC data from codec) PB4 | from the schematic, tested |
| Sensor interrupt lines (unused so far) | ICM20608 INT PG12, AP3216C INT PG13 | |

Why software I2C: the AHT10 bus (PE0/PE1) is not a hardware I2C bus on this chip, and the RT-Spark reference firmware also uses software I2C. Bus A could use hardware I2C2; it is kept in software for one consistent, verified driver. Timing uses the DWT cycle counter.

## 3. External parts and justification (bill of materials)

| Part | Function | Why onboard hardware cannot do it |
|---|---|---|
| None | | All functions use onboard resources. A USB cable provides power, ST-Link flashing and the serial log |

No external hardware is used. The project document mentions an external microphone because the reference description did not list one, but the Spark-1 schematic shows an ES8388 codec with an onboard microphone (M1), and the instructor confirmed that using it is acceptable. Wi-Fi uses the onboard RW007. If the onboard microphone fails on our board, an external analog microphone module on an ADC pin is the fallback.

## 4. Safety note

The device is an educational prototype. It is not a certified infant monitor and cannot replace adult supervision. No electronics or cables are placed on or in an infant's sleep space; testing uses a classroom fixture and prerecorded licensed audio.

## 5. Attribution

| Part | Licence | Use |
|---|---|---|
| FreeRTOS kernel | MIT | `firmware/lib/FreeRTOS` |
| lwIP 2.x (incl. contrib sys_arch) | BSD 3-clause | network stack, `firmware/src/lwip/` |
| mbedTLS 3.6.2 | Apache-2.0 | TLS client, `firmware/src/mbedtls/`, `firmware/include/mbedtls_inc/` |
| RT-Thread RW007 package | Apache-2.0 | used as a reference for the module protocol; `firmware/src/rw007.c` is our own implementation |
| ESPHome es8388 component | MIT | register settings for the audio codec, `firmware/src/es8388.c` |
| msyennna/rt-spark-edge-ai-consumer-product | repository of a classmate | finding that the AP3216C must be read register by register, `firmware/src/ap3216c.c` |
| RT-Thread RT-Spark BSP README and our earlier lab projects | | pin and timing knowledge for the LCD, I2C devices and buttons, rewritten for STM32Cube HAL |

The licence texts are kept with the code (`firmware/src/mbedtls/LICENSE` and the headers of the lwIP and FreeRTOS files).
