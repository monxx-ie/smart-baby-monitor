#pragma once
#include <stdint.h>
typedef struct { uint32_t Pin, Mode, Pull, Speed, Alternate; } GPIO_InitTypeDef;
typedef struct { volatile uint32_t BTCR[8]; } FSMC_B_t;
typedef struct { volatile uint32_t BWTR[7]; } FSMC_BE_t;
extern FSMC_B_t host_b; extern FSMC_BE_t host_be;
#define FSMC_Bank1 (&host_b)
#define FSMC_Bank1E (&host_be)
#define GPIOD ((void *)1)
#define GPIOE ((void *)2)
#define GPIOF ((void *)3)
#define GPIOG ((void *)4)
#define GPIO_PIN_0 1u
#define GPIO_PIN_1 2u
#define GPIO_PIN_3 8u
#define GPIO_PIN_4 16u
#define GPIO_PIN_5 32u
#define GPIO_PIN_7 128u
#define GPIO_PIN_8 256u
#define GPIO_PIN_9 512u
#define GPIO_PIN_10 1024u
#define GPIO_PIN_13 8192u
#define GPIO_PIN_14 16384u
#define GPIO_PIN_15 32768u
#define GPIO_MODE_AF_PP 1
#define GPIO_MODE_OUTPUT_PP 2
#define GPIO_NOPULL 0
#define GPIO_SPEED_FREQ_VERY_HIGH 3
#define GPIO_SPEED_FREQ_LOW 0
#define GPIO_AF12_FSMC 12
#define GPIO_PIN_SET 1
#define GPIO_PIN_RESET 0
#define __HAL_RCC_GPIOD_CLK_ENABLE()
#define __HAL_RCC_GPIOE_CLK_ENABLE()
#define __HAL_RCC_GPIOF_CLK_ENABLE()
#define __HAL_RCC_GPIOG_CLK_ENABLE()
#define __HAL_RCC_FSMC_CLK_ENABLE()
static inline void HAL_GPIO_Init(void *p, GPIO_InitTypeDef *g) { (void)p; (void)g; }
static inline void HAL_GPIO_WritePin(void *p, unsigned pin, int v) { (void)p; (void)pin; (void)v; }
