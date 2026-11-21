#include "alert.h"
#include "audio.h"
#include "log.h"
#include "watchdog.h"
#include "stm32f4xx_hal.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

#define NUM_KEYS 4

typedef struct {
    uint16_t    pin;      /* on GPIOC */
    const char *name;
} Key;

static const Key keys[NUM_KEYS] = {
    { GPIO_PIN_5, "UP"    },
    { GPIO_PIN_1, "DOWN"  },
    { GPIO_PIN_0, "LEFT"  },
    { GPIO_PIN_4, "RIGHT" },
};

#define BUZZER_PIN  GPIO_PIN_0    /* GPIOB */
#define RED_LED_PIN   GPIO_PIN_12   /* GPIOF: red channel of the big light */
#define GREEN_LED_PIN GPIO_PIN_11   /* GPIOF: green channel (the heartbeat in main.c uses it too) */

static volatile int alert_active;
static char reason_buf[24];

const char *alert_reason(void)
{
    return alert_active ? reason_buf : "";
}

void alert_raise(const char *reason)
{
    if (!alert_active) {
        unsigned i = 0;
        if (reason) {
            for (; i < sizeof(reason_buf) - 1 && reason[i]; i++) {
                reason_buf[i] = reason[i];
            }
        }
        reason_buf[i] = '\0';
        alert_active = 1;
        log_printf("ALERT raised: %s\r\n", reason ? reason : "(none)");
    }
}

void alert_ack(void)
{
    if (alert_active) {
        alert_active = 0;
        log_printf("ALERT acknowledged\r\n");
    }
}

int alert_is_active(void)
{
    return alert_active;
}

static void buzzer_set(int on)
{
    HAL_GPIO_WritePin(GPIOB, BUZZER_PIN, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

/* the big light: red on, green on; both on looks yellow */
static void light_set(int red, int green)
{
    HAL_GPIO_WritePin(GPIOF, RED_LED_PIN,   red   ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOF, GREEN_LED_PIN, green ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

/* Light colour per alert type (one place to change it):
 *   BABY CRY                 red, fast blink     (most urgent)
 *   TEMP HIGH / TEMP LOW     red, steady
 *   HUMID HIGH / HUMID LOW   yellow, steady
 *   SENSOR FAULT, OBSTRUCTION  yellow, slow blink
 *   anything else (test button)  red, steady
 * With no alert the heartbeat in main.c blinks the light green. */
static void light_for_alert(const char *reason, uint32_t phase)   /* phase counts 20 ms */
{
    if (strcmp(reason, "BABY CRY") == 0) {
        light_set(((phase / 5) & 1) == 0, 0);                     /* 100 ms on, 100 ms off */
    } else if (strncmp(reason, "HUMID", 5) == 0) {
        light_set(1, 1);
    } else if (strcmp(reason, "SENSOR FAULT") == 0 || strcmp(reason, "OBSTRUCTION") == 0) {
        int on = ((phase / 25) & 1) == 0;                         /* 500 ms on, 500 ms off */
        light_set(on, on);
    } else {
        light_set(1, 0);
    }
}

static int key_level(int i)
{
    return HAL_GPIO_ReadPin(GPIOC, keys[i].pin) == GPIO_PIN_SET;
}

static void UiTask(void *arg)
{
    (void)arg;
    int idle[NUM_KEYS];
    int stable[NUM_KEYS];     /* debounced "pressed" state */
    int count[NUM_KEYS];      /* consecutive samples differing from stable */
    uint32_t phase = 0;

    /* short boot beep */
    buzzer_set(1);
    light_set(1, 1);
    vTaskDelay(pdMS_TO_TICKS(100));
    buzzer_set(0);
    light_set(0, 0);

    /* The level a key has at boot is treated as "not pressed", so this works
     * for both active-low and active-high wiring. Do not hold a key at boot. */
    for (int i = 0; i < NUM_KEYS; i++) {
        idle[i] = key_level(i);
        stable[i] = 0;
        count[i] = 0;
    }
    log_printf("UI ready, key idle levels UP=%d DOWN=%d LEFT=%d RIGHT=%d\r\n",
               idle[0], idle[1], idle[2], idle[3]);

    TickType_t last = xTaskGetTickCount();
    for (;;) {
        /* buttons: debounce 2 samples (40 ms), act on press */
        for (int i = 0; i < NUM_KEYS; i++) {
            int pressed = (key_level(i) != idle[i]);
            if (pressed != stable[i]) {
                if (++count[i] >= 2) {
                    stable[i] = pressed;
                    count[i] = 0;
                    if (pressed) {
                        log_printf("BTN %s pressed\r\n", keys[i].name);
                        if (i == 0) {
                            alert_raise("test button");
                        } else if (i == 1) {
                            alert_ack();
                        } else if (i == 2) {
                            wdg_test_request_hang();   /* watchdog demo */
                        } else if (i == 3) {
                            audio_record_request();    /* 2 s recording for the ML team */
                        }
                    }
                }
            } else {
                count[i] = 0;
            }
        }

        /* buzzer: 200 ms on, 200 ms off, until acknowledged; the light has its own pattern */
        if (alert_active) {
            buzzer_set(((phase / 10) & 1) == 0);
            light_for_alert(reason_buf, phase);
            phase++;
        } else {
            buzzer_set(0);
            if (phase != 0) {
                light_set(0, 0);                 /* alert just ended: the heartbeat takes over */
            }
            phase = 0;
        }

        wdg_checkin(WDG_UI);
        vTaskDelayUntil(&last, pdMS_TO_TICKS(20));
    }
}

void ui_start(void)
{
    GPIO_InitTypeDef g = {0};

    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();

    g.Pin   = GPIO_PIN_5 | GPIO_PIN_1 | GPIO_PIN_0 | GPIO_PIN_4;
    g.Mode  = GPIO_MODE_INPUT;
    g.Pull  = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOC, &g);

    g.Pin   = BUZZER_PIN;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOB, &g);
    HAL_GPIO_WritePin(GPIOB, BUZZER_PIN, GPIO_PIN_RESET);

    g.Pin   = RED_LED_PIN | GREEN_LED_PIN;
    HAL_GPIO_Init(GPIOF, &g);
    HAL_GPIO_WritePin(GPIOF, RED_LED_PIN | GREEN_LED_PIN, GPIO_PIN_RESET);

    xTaskCreate(UiTask, "ui", 384, NULL, 2, NULL);
}
