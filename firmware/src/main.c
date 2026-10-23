#include "stm32f4xx_hal.h"
#include "FreeRTOS.h"
#include "task.h"

/* Onboard LEDs: red = PF12, blue = PF11 */
#define LED_R_PORT GPIOF
#define LED_R_PIN  GPIO_PIN_12
#define LED_B_PORT GPIOF
#define LED_B_PIN  GPIO_PIN_11

extern void xPortSysTickHandler(void);

void SysTick_Handler(void)
{
    HAL_IncTick();
    if (xTaskGetSchedulerState() != taskSCHEDULER_NOT_STARTED) {
        xPortSysTickHandler();
    }
}

static void SystemClock_Config(void)
{
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};

    __HAL_RCC_PWR_CLK_ENABLE();
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState       = RCC_HSE_ON;
    osc.PLL.PLLState   = RCC_PLL_ON;
    osc.PLL.PLLSource  = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM       = 8;     /* assumes 8 MHz crystal: verify */
    osc.PLL.PLLN       = 336;
    osc.PLL.PLLP       = RCC_PLLP_DIV2;
    osc.PLL.PLLQ       = 7;
    HAL_RCC_OscConfig(&osc);

    clk.ClockType      = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK |
                         RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource   = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider  = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV4;
    clk.APB2CLKDivider = RCC_HCLK_DIV2;
    HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_5);
}

static void LedInit(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOF_CLK_ENABLE();
    g.Pin   = LED_R_PIN | LED_B_PIN;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOF, &g);

    /* start with red on, blue off, so they alternate */
    HAL_GPIO_WritePin(GPIOF, LED_R_PIN, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOF, LED_B_PIN, GPIO_PIN_RESET);
}

static void BlinkTask(void *arg)
{
    (void)arg;
    for (;;) {
        HAL_GPIO_TogglePin(GPIOF, LED_R_PIN | LED_B_PIN);
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

void vApplicationStackOverflowHook(TaskHandle_t xTask, char *pcTaskName)
{
    (void)xTask;
    (void)pcTaskName;
    taskDISABLE_INTERRUPTS();
    for (;;) { }
}

void vApplicationMallocFailedHook(void)
{
    taskDISABLE_INTERRUPTS();
    for (;;) { }
}

int main(void)
{
    HAL_Init();
    SystemClock_Config();
    LedInit();

    xTaskCreate(BlinkTask, "blink", 256, NULL, 1, NULL);
    vTaskStartScheduler();

    for (;;) { }
}