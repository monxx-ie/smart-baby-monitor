#pragma once
#include "FreeRTOS.h"
static inline void vTaskDelay(TickType_t t) { (void)t; }
static inline TickType_t xTaskGetTickCount(void) { return 0; }
static inline void vTaskDelayUntil(TickType_t *l, TickType_t t) { (void)l; (void)t; }
static inline int xTaskCreate(void (*f)(void *), const char *n, int s, void *a, int p, void *h) { (void)f;(void)n;(void)s;(void)a;(void)p;(void)h; return 1; }
