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
    s.h100 = 9500;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_HUM_HIGH);
    monitor_init(&m);
    s = good();
    s.h100 = 2000;
    monitor_eval(&m, &s, 0, 0);
    CHECK(monitor_eval(&m, &s, 2000, 0) == MON_HUM_LOW);

#if MON_OBSTRUCT_ENABLED
    /* obstruction: proximity rises MON_PS_DELTA above the room's normal level */
    monitor_init(&m);
    s = good();
    s.ps = 2;
    CHECK(monitor_eval(&m, &s, 0, 0) == -1);          /* first reading sets the baseline */
    s.ps = 17;                                         /* covering finger on our board */
    CHECK(monitor_eval(&m, &s, 2000, 0) == -1);
    CHECK(monitor_eval(&m, &s, 4000, 0) == MON_OBSTRUCT);

    /* lights switched off (proximity and light both fall): no alarm */
    monitor_init(&m);
    s = good();
    s.ps = 16;
    s.lux100 = 9200;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 0;
    s.lux100 = 0;
    for (int i = 1; i < 8; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) == -1);
    }

    /* lights switched on (proximity and light both rise): no alarm */
    monitor_init(&m);
    s = good();
    s.ps = 0;
    s.lux100 = 0;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 16;
    s.lux100 = 9200;
    for (int i = 1; i < 8; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) == -1);
    }

    /* finger over the sensor in a dim room: proximity rises, light stays low: alarm */
    monitor_init(&m);
    s = good();
    s.ps = 1;
    s.lux100 = 0;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 16;
    CHECK(monitor_eval(&m, &s, 2000, 0) == -1);
    CHECK(monitor_eval(&m, &s, 4000, 0) == MON_OBSTRUCT);

    /* a rise smaller than the delta does not alarm */
    monitor_init(&m);
    s = good();
    s.ps = 2;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 2 + MON_PS_DELTA - 1;
    for (int i = 1; i < 6; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) == -1);
    }

    /* a bright room (high but steady proximity) does not alarm */
    monitor_init(&m);
    s = good();
    s.ps = 450;
    for (int i = 0; i < 10; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) == -1);
    }

    /* the baseline follows slow changes, so slow drift does not alarm */
    monitor_init(&m);
    s = good();
    s.ps = 2;
    monitor_eval(&m, &s, 0, 0);
    for (int v = 3; v <= 400; v += 1) {               /* +1 per 2 s reading, like a sunrise */
        s.ps = (uint16_t)v;
        CHECK(monitor_eval(&m, &s, (uint32_t)v * 2000, 0) == -1);
    }

    /* the baseline stays frozen while obstructed (no "getting used to it") */
    monitor_init(&m);
    s = good();
    s.ps = 2;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 30;
    monitor_eval(&m, &s, 2000, 0);
    CHECK(monitor_eval(&m, &s, 4000, 0) == MON_OBSTRUCT);
    for (int i = 3; i < 40; i++) {
        monitor_eval(&m, &s, (uint32_t)i * 2000, 1);
    }
    CHECK(m.on[MON_OBSTRUCT] == 1);

#endif

    /* obstruction is disabled by default: a proximity change never alarms */
#if !MON_OBSTRUCT_ENABLED
    monitor_init(&m);
    s = good();
    s.ps = 1;
    monitor_eval(&m, &s, 0, 0);
    s.ps = 900;
    for (int i = 1; i < 6; i++) {
        CHECK(monitor_eval(&m, &s, (uint32_t)i * 2000, 0) == -1);
    }
#endif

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
