#include "ccm.h"
#include "FreeRTOS.h"
#include "semphr.h"
#include "task.h"
#include "stm32f4xx_hal.h"

static SemaphoreHandle_t lock;

static void ensure(void)
{
    if (lock == NULL) {
        taskENTER_CRITICAL();
        if (lock == NULL) {
            RCC->AHB1ENR |= RCC_AHB1ENR_CCMDATARAMEN;
            lock = xSemaphoreCreateMutex();
        }
        taskEXIT_CRITICAL();
    }
}

void *ccm_take(uint32_t wait_ms)
{
    ensure();
    if (lock == NULL) {
        return NULL;
    }
    return xSemaphoreTake(lock, pdMS_TO_TICKS(wait_ms)) == pdTRUE ? CCM_BASE : NULL;
}

void ccm_give(void)
{
    if (lock != NULL) {
        xSemaphoreGive(lock);
    }
}
