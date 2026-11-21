/* Draws the LCD screens of firmware/src/lcd.c on a PC and writes them as .ppm pictures.
 * Build and run: python preview.py */
#define LCD_HOST_TEST 1
#include "../../firmware/src/lcd.c"
#include <stdio.h>

FSMC_B_t host_b; FSMC_BE_t host_be;
void log_printf(const char *f, ...) { (void)f; }
void wdg_checkin(unsigned b) { (void)b; }
void status_get(status_t *s) { (void)s; }
int alert_is_active(void) { return 0; }
const char *alert_reason(void) { return ""; }
int net_is_up(void) { return 1; }
int audio_cry_state(void) { return 0; }

static uint8_t fb[240][240][3];
static int cx0, cy0, cx1, cy1, px, py, cmd, np, win[4];
static uint8_t hi, have_hi;

void host_lcd_cmd(uint8_t c)
{
    cmd = c; np = 0; have_hi = 0;
    if (c == 0x2C) { px = cx0; py = cy0; }
}
void host_lcd_data(uint8_t d)
{
    if (cmd == 0x2A || cmd == 0x2B) {
        static int v[4];
        v[np++] = d;
        if (np == 4) {
            int a = (v[0] << 8) | v[1], b = (v[2] << 8) | v[3];
            if (cmd == 0x2A) { cx0 = a; cx1 = b; } else { cy0 = a; cy1 = b; }
        }
    } else if (cmd == 0x2C) {
        if (!have_hi) { hi = d; have_hi = 1; return; }
        uint16_t c = (uint16_t)((hi << 8) | d); have_hi = 0;
        if (px < 240 && py < 240) {
            fb[py][px][0] = (uint8_t)(((c >> 11) & 31) * 255 / 31);
            fb[py][px][1] = (uint8_t)(((c >> 5) & 63) * 255 / 63);
            fb[py][px][2] = (uint8_t)((c & 31) * 255 / 31);
        }
        if (++px > cx1) { px = cx0; py++; }
    }
}

static void dump(const char *name)
{
    FILE *f = fopen(name, "wb");
    fprintf(f, "P6\n240 240\n255\n");
    fwrite(fb, 1, sizeof fb, f);
    fclose(f);
}

int main(void)
{
    status_t s = { 1, 1, 1, 2990, 6100, 12000, 8, 3, 0, 1000 };
    screen_static();
    screen_update(&s, 1500, 0, "", 1, 0);
    dump("lcd_ok.ppm");
    s.t100 = 3750; s.h100 = 8700; s.motion = 1; s.lux100 = 45000; s.ps = 312;
    screen_update(&s, 3000, 0, "", 0, 0);
    dump("lcd_warn.ppm");
    s.t100 = 3300; s.h100 = 9990; s.motion = 0;
    screen_update(&s, 5200, 1, "HUMID HIGH", 1, 1);
    dump("lcd_alert.ppm");
    screen_update(&s, 5700, 1, "HUMID HIGH", 1, 1);
    dump("lcd_alert2.ppm");
    s.aht_ok = 0; s.imu_ok = 0; s.update_tick = 100;
    screen_update(&s, 20000, 1, "DEVICE FAULT", 0, 0);
    dump("lcd_fault.ppm");
    return 0;
}
