#include "lcd.h"
#include "status.h"
#include "alert.h"
#include "log.h"
#include "watchdog.h"
#include "stm32f4xx_hal.h"
#include "FreeRTOS.h"
#include "task.h"
#include <stdarg.h>
#include <stdio.h>

#define LCD_CMD_ADDR   0x68000000UL
#define LCD_DATA_ADDR  0x68040000UL     /* A18 high = data */
#define LCD_W 240
#define LCD_H 240

/* RGB565 colors */
#define COL_BG    0x0000
#define COL_TXT   0xFFFF
#define COL_TITLE 0x07FF
#define COL_DIM   0x8410
#define COL_ERR   0xF800
#define COL_GOOD  0x07E0
#define COL_YEL   0xFFE0

#define STALE_AFTER_MS  6000     /* sensor task updates every 2 s */

static inline void lcd_cmd(uint8_t c)  { *(volatile uint8_t *)LCD_CMD_ADDR = c; }
static inline void lcd_data(uint8_t d) { *(volatile uint8_t *)LCD_DATA_ADDR = d; }
static inline uint8_t lcd_read(void)   { return *(volatile uint8_t *)LCD_DATA_ADDR; }

static void lcd_hw_init(void)
{
    __HAL_RCC_GPIOD_CLK_ENABLE();
    __HAL_RCC_GPIOE_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();
    __HAL_RCC_GPIOG_CLK_ENABLE();
    __HAL_RCC_FSMC_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Mode      = GPIO_MODE_AF_PP;
    g.Pull      = GPIO_NOPULL;
    g.Speed     = GPIO_SPEED_FREQ_VERY_HIGH;
    g.Alternate = GPIO_AF12_FSMC;

    /* PD0 D2, PD1 D3, PD4 NOE, PD5 NWE, PD13 A18 (RS), PD14 D0, PD15 D1 */
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_4 | GPIO_PIN_5 |
            GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
    HAL_GPIO_Init(GPIOD, &g);
    /* PE7..PE10 = D4..D7 */
    g.Pin = GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10;
    HAL_GPIO_Init(GPIOE, &g);
    /* PG10 = NE3 chip select */
    g.Pin = GPIO_PIN_10;
    HAL_GPIO_Init(GPIOG, &g);

    /* reset (PD3) and backlight (PF9) are plain outputs */
    g.Mode      = GPIO_MODE_OUTPUT_PP;
    g.Alternate = 0;
    g.Speed     = GPIO_SPEED_FREQ_LOW;
    g.Pin = GPIO_PIN_3;
    HAL_GPIO_Init(GPIOD, &g);
    g.Pin = GPIO_PIN_9;
    HAL_GPIO_Init(GPIOF, &g);
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_9, GPIO_PIN_RESET);   /* backlight off */
    HAL_GPIO_WritePin(GPIOD, GPIO_PIN_3, GPIO_PIN_SET);     /* reset released */

    /* FSMC bank 3: 8-bit SRAM-style, separate read and write timing.
     * Timing values are the ones that worked on our board. */
    FSMC_Bank1->BTCR[5]  = 0x0FUL | (60UL << 8);                      /* read: ADDSET 15, DATAST 60 */
    FSMC_Bank1E->BWTR[4] = 0x09UL | (8UL << 8);                       /* write: ADDSET 9, DATAST 8 */
    FSMC_Bank1->BTCR[4]  = (1UL << 0) | (1UL << 12) | (1UL << 14);    /* MBKEN, WREN, EXTMOD */
}

/* ST7789 initialization: command, number of parameters, parameters */
typedef struct { uint8_t cmd; uint8_t n; uint8_t d[14]; } lcd_step_t;

static const lcd_step_t init_steps[] = {
    { 0x36, 1,  { 0x00 } },                                  /* memory access control */
    { 0x3A, 1,  { 0x65 } },                                  /* 16-bit pixels (RGB565) */
    { 0xB2, 5,  { 0x0C, 0x0C, 0x00, 0x33, 0x33 } },
    { 0xB7, 1,  { 0x35 } },
    { 0xBB, 1,  { 0x37 } },
    { 0xC0, 1,  { 0x2C } },
    { 0xC2, 1,  { 0x01 } },
    { 0xC3, 1,  { 0x12 } },
    { 0xC4, 1,  { 0x20 } },
    { 0xC6, 1,  { 0x0F } },
    { 0xD0, 2,  { 0xA4, 0xA1 } },
    { 0xE0, 14, { 0xD0, 0x04, 0x0D, 0x11, 0x13, 0x2B, 0x3F, 0x54, 0x4C, 0x18, 0x0D, 0x0B, 0x1F, 0x23 } },
    { 0xE1, 14, { 0xD0, 0x04, 0x0C, 0x11, 0x13, 0x2C, 0x3F, 0x44, 0x51, 0x2F, 0x1F, 0x1F, 0x20, 0x23 } },
    { 0x21, 0,  { 0 } },                                     /* display inversion on */
    { 0x35, 1,  { 0x00 } },                                  /* tearing effect line on */
};

static void lcd_init(void)
{
    lcd_hw_init();

    /* hardware reset pulse */
    HAL_GPIO_WritePin(GPIOD, GPIO_PIN_3, GPIO_PIN_RESET);
    vTaskDelay(pdMS_TO_TICKS(100));
    HAL_GPIO_WritePin(GPIOD, GPIO_PIN_3, GPIO_PIN_SET);
    vTaskDelay(pdMS_TO_TICKS(100));

    /* read the display ID as a wiring check */
    lcd_cmd(0x04);
    (void)lcd_read();                       /* dummy read */
    uint8_t id0 = lcd_read();
    uint8_t id1 = lcd_read();
    uint8_t id2 = lcd_read();
    log_printf("LCD ID: %02X %02X %02X\r\n", id0, id1, id2);

    for (unsigned i = 0; i < sizeof(init_steps) / sizeof(init_steps[0]); i++) {
        lcd_cmd(init_steps[i].cmd);
        for (uint8_t j = 0; j < init_steps[i].n; j++) {
            lcd_data(init_steps[i].d[j]);
        }
    }
    lcd_cmd(0x11);                          /* sleep out */
    vTaskDelay(pdMS_TO_TICKS(120));
    lcd_cmd(0x29);                          /* display on */
}

static void lcd_window(uint16_t x0, uint16_t y0, uint16_t x1, uint16_t y1)
{
    lcd_cmd(0x2A);
    lcd_data((uint8_t)(x0 >> 8)); lcd_data((uint8_t)(x0 & 0xFF));
    lcd_data((uint8_t)(x1 >> 8)); lcd_data((uint8_t)(x1 & 0xFF));
    lcd_cmd(0x2B);
    lcd_data((uint8_t)(y0 >> 8)); lcd_data((uint8_t)(y0 & 0xFF));
    lcd_data((uint8_t)(y1 >> 8)); lcd_data((uint8_t)(y1 & 0xFF));
    lcd_cmd(0x2C);
}

static inline void lcd_pixel(uint16_t c)
{
    lcd_data((uint8_t)(c >> 8));
    lcd_data((uint8_t)(c & 0xFF));
}

static void lcd_fill(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t color)
{
    lcd_window(x, y, (uint16_t)(x + w - 1), (uint16_t)(y + h - 1));
    for (uint32_t i = 0; i < (uint32_t)w * h; i++) {
        lcd_pixel(color);
    }
}

/* Standard 5x7 font, ASCII 0x20..0x5A (upper case only),
 * 5 bytes per character, one byte per column, bit 0 = top row. */
static const uint8_t font5x7[] = {
    0x00,0x00,0x00,0x00,0x00, 0x00,0x00,0x5F,0x00,0x00, 0x00,0x07,0x00,0x07,0x00, 0x14,0x7F,0x14,0x7F,0x14,
    0x24,0x2A,0x7F,0x2A,0x12, 0x23,0x13,0x08,0x64,0x62, 0x36,0x49,0x56,0x20,0x50, 0x00,0x08,0x07,0x03,0x00,
    0x00,0x1C,0x22,0x41,0x00, 0x00,0x41,0x22,0x1C,0x00, 0x2A,0x1C,0x7F,0x1C,0x2A, 0x08,0x08,0x3E,0x08,0x08,
    0x00,0x80,0x70,0x30,0x00, 0x08,0x08,0x08,0x08,0x08, 0x00,0x00,0x60,0x60,0x00, 0x20,0x10,0x08,0x04,0x02,
    0x3E,0x51,0x49,0x45,0x3E, 0x00,0x42,0x7F,0x40,0x00, 0x72,0x49,0x49,0x49,0x46, 0x21,0x41,0x49,0x4D,0x33,
    0x18,0x14,0x12,0x7F,0x10, 0x27,0x45,0x45,0x45,0x39, 0x3C,0x4A,0x49,0x49,0x31, 0x41,0x21,0x11,0x09,0x07,
    0x36,0x49,0x49,0x49,0x36, 0x46,0x49,0x49,0x29,0x1E, 0x00,0x00,0x14,0x00,0x00, 0x00,0x40,0x34,0x00,0x00,
    0x00,0x08,0x14,0x22,0x41, 0x14,0x14,0x14,0x14,0x14, 0x00,0x41,0x22,0x14,0x08, 0x02,0x01,0x59,0x09,0x06,
    0x3E,0x41,0x5D,0x59,0x4E, 0x7C,0x12,0x11,0x12,0x7C, 0x7F,0x49,0x49,0x49,0x36, 0x3E,0x41,0x41,0x41,0x22,
    0x7F,0x41,0x41,0x41,0x3E, 0x7F,0x49,0x49,0x49,0x41, 0x7F,0x09,0x09,0x09,0x01, 0x3E,0x41,0x41,0x51,0x73,
    0x7F,0x08,0x08,0x08,0x7F, 0x00,0x41,0x7F,0x41,0x00, 0x20,0x40,0x41,0x3F,0x01, 0x7F,0x08,0x14,0x22,0x41,
    0x7F,0x40,0x40,0x40,0x40, 0x7F,0x02,0x1C,0x02,0x7F, 0x7F,0x04,0x08,0x10,0x7F, 0x3E,0x41,0x41,0x41,0x3E,
    0x7F,0x09,0x09,0x09,0x06, 0x3E,0x41,0x51,0x21,0x5E, 0x7F,0x09,0x19,0x29,0x46, 0x26,0x49,0x49,0x49,0x32,
    0x03,0x01,0x7F,0x01,0x03, 0x3F,0x40,0x40,0x40,0x3F, 0x1F,0x20,0x40,0x20,0x1F, 0x3F,0x40,0x38,0x40,0x3F,
    0x63,0x14,0x08,0x14,0x63, 0x03,0x04,0x78,0x04,0x03, 0x61,0x59,0x49,0x4D,0x43,
};

/* draw one character, scaled s times, on a solid background */
static void lcd_char(uint16_t x, uint16_t y, char ch, int s, uint16_t fg, uint16_t bg)
{
    if (ch >= 'a' && ch <= 'z') {
        ch = (char)(ch - 32);
    }
    if (ch < 0x20 || ch > 0x5A) {
        ch = '?';
    }
    const uint8_t *glyph = &font5x7[(ch - 0x20) * 5];

    lcd_window(x, y, (uint16_t)(x + 6 * s - 1), (uint16_t)(y + 8 * s - 1));
    for (int row = 0; row < 8 * s; row++) {
        int gy = row / s;
        for (int col = 0; col < 6 * s; col++) {
            int gx = col / s;
            int on = (gx < 5 && gy < 7) ? ((glyph[gx] >> gy) & 1) : 0;
            lcd_pixel(on ? fg : bg);
        }
    }
}

static void lcd_text(uint16_t x, uint16_t y, const char *str, int s, uint16_t fg, uint16_t bg)
{
    while (*str) {
        lcd_char(x, y, *str++, s, fg, bg);
        x = (uint16_t)(x + 6 * s);
    }
}

/* one text line at scale 2, padded so the previous text is erased */
static void lcd_line(uint16_t y, uint16_t color, const char *fmt, ...)
{
    char tmp[40], out[40];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(tmp, sizeof(tmp), fmt, ap);
    va_end(ap);
    snprintf(out, sizeof(out), "%-19.19s", tmp);
    lcd_text(4, y, out, 2, color, COL_BG);
}

static void DisplayTask(void *arg)
{
    (void)arg;
    lcd_init();
    lcd_fill(0, 0, LCD_W, LCD_H, COL_BG);
    lcd_text(12, 8, "BABY MONITOR", 3, COL_TITLE, COL_BG);
    HAL_GPIO_WritePin(GPIOF, GPIO_PIN_9, GPIO_PIN_SET);      /* backlight on */

    TickType_t last = xTaskGetTickCount();
    for (;;) {
        status_t s;
        status_get(&s);
        TickType_t now = xTaskGetTickCount();

        if (alert_is_active()) {
            lcd_line(40, COL_ERR, "ALERT %s", alert_reason());
        } else {
            lcd_line(40, COL_GOOD, "STATUS: OK");
        }

        if (s.aht_ok) {
            int32_t t10 = s.t100 / 10;
            int32_t h10 = s.h100 / 10;
            lcd_line(64,  COL_TXT, "TEMP  %s%ld.%ld C", t10 < 0 ? "-" : "",
                     (long)(t10 < 0 ? -t10 : t10) / 10, (long)(t10 < 0 ? -t10 : t10) % 10);
            lcd_line(88,  COL_TXT, "HUMID %ld.%ld %%", (long)(h10 / 10), (long)(h10 % 10));
        } else {
            lcd_line(64,  COL_ERR, "TEMP  ERR");
            lcd_line(88,  COL_ERR, "HUMID ERR");
        }

        if (s.als_ok) {
            lcd_line(112, COL_TXT, "LIGHT %lu LUX", (unsigned long)(s.lux100 / 100));
            lcd_line(136, COL_TXT, "PROX  %u", (unsigned)s.ps);
        } else {
            lcd_line(112, COL_ERR, "LIGHT ERR");
            lcd_line(136, COL_ERR, "PROX  ERR");
        }

        if (s.imu_ok) {
            lcd_line(160, s.motion ? COL_YEL : COL_TXT, "MOTION %s", s.motion ? "YES" : "NO");
        } else {
            lcd_line(160, COL_ERR, "MOTION ERR");
        }

        if (s.update_tick == 0) {
            lcd_line(184, COL_DIM, "NO DATA YET");
        } else {
            uint32_t age_ms = (uint32_t)(now - s.update_tick);
            if (age_ms > STALE_AFTER_MS) {
                lcd_line(184, COL_ERR, "STALE %lu S", (unsigned long)(age_ms / 1000));
            } else {
                lcd_line(184, COL_GOOD, "UPDATED %lu S AGO", (unsigned long)(age_ms / 1000));
            }
        }

        lcd_line(214, COL_DIM, "UP TEST  DOWN ACK");

        wdg_checkin(WDG_LCD);
        vTaskDelayUntil(&last, pdMS_TO_TICKS(500));
    }
}

void lcd_start(void)
{
    xTaskCreate(DisplayTask, "lcd", 512, NULL, 1, NULL);
}
