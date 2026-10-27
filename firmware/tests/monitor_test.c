/* Host-side unit test for the alert rules (src/monitor.c). No board needed.
 *
 *   gcc -Wall -Wextra -Iinclude tests/monitor_test.c src/monitor.c -o monitor_test
 *   ./monitor_test
 *
 * Run from the firmware/ folder. Prints PASS or the first failing check. */
#include "monitor.h"
#include <stdio.h>
#include <stdlib.h>

static int checks;

#define CHECK(cond) do { checks++; if (!(cond)) { \
    printf("FAIL line %d: %s\n", __LINE__, #cond); exit(1); } } while (0)

static status_t good(void)
{
    status_t s = {0};
    s.aht_ok = s.als_ok = s.imu_ok = 1;
    s.t100 = 2600;
    s.h100 = 5500;
    s.ps = 100;
    return s;
}

int main(void)
{
    monitor_t m;
    status_t s;
    uint32_t t = 0;

    /* normal values never raise */
    monitor_init(&m);
    s = good();
    for (int i = 0; i < 10; i++, t += 2000) {
        CHECK(monitor_eval(&m, &s, t, 0) == -1);
    }

    /* high temperature needs MON_CONFIRM readings in a row */
    monitor_init(&m);
    s = good();
    s.t100 = 3900;
    CHECK(monitor_eval(&m, &s, 0, 0) == -1);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_TEMP_HIGH);

    /* a single spike does not raise */
    monitor_init(&m);
    s = good();
    s.t100 = 3900;
    CHECK(monitor_eval(&m, &s, 0, 0) == -1);
    s.t100 = 2600;
    CHECK(monitor_eval(&m, &s, 2000, 0) == -1);
    s.t100 = 3900;
    CHECK(monitor_eval(&m, &s, 4000, 0) == -1);

    /* no second alert while one is already active */
    monitor_init(&m);
    s = good();
    s.t100 = 3900;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_TEMP_HIGH);
    CHECK(monitor_eval(&m, &s, 4000, 1) == -1);
    CHECK(monitor_eval(&m, &s, 6000, 1) == -1);

    /* after acknowledge the condition stays silent for MON_MUTE_MS,
     * then reminds again */
    CHECK(monitor_eval(&m, &s, 8000, 0) == -1);                  /* just acknowledged */
    CHECK(monitor_eval(&m, &s, 8000 + MON_MUTE_MS - 1000, 0) == -1);
    CHECK(monitor_eval(&m, &s, 8000 + MON_MUTE_MS, 0) == MON_TEMP_HIGH);

    /* hysteresis: stays "on" just under the limit, clears well below it */
    monitor_init(&m);
    s = good();
    s.t100 = 3900;
    monitor_eval(&m, &s, 0, 0);
    monitor_eval(&m, &s, 2000, 0);
    CHECK(m.on[MON_TEMP_HIGH] == 1);
    s.t100 = 3750;                                               /* 37.5, limit 38, hyst 1 */
    monitor_eval(&m, &s, 4000, 1);
    CHECK(m.on[MON_TEMP_HIGH] == 1);
    s.t100 = 3600;
    monitor_eval(&m, &s, 6000, 1);
    CHECK(m.on[MON_TEMP_HIGH] == 0);

    /* low and humidity conditions */
    monitor_init(&m);
    s = good();
    s.t100 = 1500;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_TEMP_LOW);
    monitor_init(&m);
    s = good();
    s.h100 = 8000;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_HUM_HIGH);
    monitor_init(&m);
    s = good();
    s.h100 = 2000;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_HUM_LOW);

    /* obstruction from proximity */
    monitor_init(&m);
    s = good();
    s.ps = 1000;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_OBSTRUCT);

    /* failed sensor: fault after MON_FAULT_AFTER reads, never "room is fine" */
    monitor_init(&m);
    s = good();
    s.aht_ok = 0;
    CHECK(monitor_eval(&m, &s, 0, 0) == -1);
    CHECK(monitor_eval(&m, &s, 2000, 0) == -1);
    CHECK(monitor_eval(&m, &s, 4000, 0) == MON_FAULT);

    /* a failed sensor's old numbers are ignored (no false temperature alert) */
    monitor_init(&m);
    s = good();
    s.aht_ok = 0;
    s.t100 = 9900;
    for (int i = 0; i < 2; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) != MON_TEMP_HIGH);
    }

    /* fault clears when the sensor comes back */
    monitor_init(&m);
    s = good();
    s.imu_ok = 0;
    monitor_eval(&m, &s, 0, 0);
    monitor_eval(&m, &s, 2000, 0);
    CHECK(monitor_eval(&m, &s, 4000, 0) == MON_FAULT);
    s = good();
    monitor_eval(&m, &s, 6000, 0);
    CHECK(m.on[MON_FAULT] == 0);

    printf("PASS (%d checks)\n", checks);
    return 0;
}
