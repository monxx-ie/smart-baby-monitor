#include "monitor.h"
#include <string.h>

void monitor_init(monitor_t *m)
{
    memset(m, 0, sizeof(*m));
}

const char *monitor_name(int cond)
{
    switch (cond) {
    case MON_FAULT:     return "SENSOR FAULT";
    case MON_TEMP_HIGH: return "TEMP HIGH";
    case MON_TEMP_LOW:  return "TEMP LOW";
    case MON_HUM_HIGH:  return "HUMID HIGH";
    case MON_HUM_LOW:   return "HUMID LOW";
    case MON_OBSTRUCT:  return "OBSTRUCTION";
    default:            return "UNKNOWN";
    }
}

/* raw condition with hysteresis: the threshold to clear is slightly inside
 * the threshold to set */
static int above(int32_t v, int32_t limit, int32_t hyst, int was_on)
{
    return was_on ? (v > limit - hyst) : (v > limit);
}

static int below(int32_t v, int32_t limit, int32_t hyst, int was_on)
{
    return was_on ? (v < limit + hyst) : (v < limit);
}

int monitor_eval(monitor_t *m, const status_t *s, uint32_t now_ms, int alert_active)
{
    /* the caregiver acknowledged since the last call: mute what is true now */
    if (m->prev_alert && !alert_active) {
        for (int c = 0; c < MON_COUNT; c++) {
            if (m->on[c]) {
                m->mute_until[c] = now_ms + MON_MUTE_MS;
            }
        }
    }
    m->prev_alert = alert_active;

    /* consecutive failed reads per sensor */
    m->fail[0] = s->aht_ok ? 0 : (uint8_t)(m->fail[0] < 250 ? m->fail[0] + 1 : 250);
    m->fail[1] = s->als_ok ? 0 : (uint8_t)(m->fail[1] < 250 ? m->fail[1] + 1 : 250);
    m->fail[2] = s->imu_ok ? 0 : (uint8_t)(m->fail[2] < 250 ? m->fail[2] + 1 : 250);

    uint8_t now_on[MON_COUNT] = {0};
    now_on[MON_FAULT] = (m->fail[0] >= MON_FAULT_AFTER) ||
                        (m->fail[1] >= MON_FAULT_AFTER) ||
                        (m->fail[2] >= MON_FAULT_AFTER);
    /* readings are only judged when their sensor works */
    if (s->aht_ok) {
        now_on[MON_TEMP_HIGH] = (uint8_t)above(s->t100, MON_TEMP_MAX_C100, MON_HYST_T100, m->on[MON_TEMP_HIGH]);
        now_on[MON_TEMP_LOW]  = (uint8_t)below(s->t100, MON_TEMP_MIN_C100, MON_HYST_T100, m->on[MON_TEMP_LOW]);
        now_on[MON_HUM_HIGH]  = (uint8_t)above(s->h100, MON_HUM_MAX_H100, MON_HYST_H100, m->on[MON_HUM_HIGH]);
        now_on[MON_HUM_LOW]   = (uint8_t)below(s->h100, MON_HUM_MIN_H100, MON_HYST_H100, m->on[MON_HUM_LOW]);
    }
    if (s->als_ok) {
        now_on[MON_OBSTRUCT]  = (uint8_t)above((int32_t)s->ps, MON_PS_MAX, MON_HYST_PS, m->on[MON_OBSTRUCT]);
    }

    int raise = -1;
    for (int c = 0; c < MON_COUNT; c++) {
        m->on[c] = now_on[c];
        if (now_on[c]) {
            if (m->count[c] < 250) {
                m->count[c]++;
            }
        } else {
            m->count[c] = 0;
        }
        if (raise < 0 && !alert_active &&
            m->count[c] >= (c == MON_FAULT ? 1 : MON_CONFIRM) &&   /* fault already waited MON_FAULT_AFTER reads */
            (int32_t)(now_ms - m->mute_until[c]) >= 0) {
            raise = c;
        }
    }
    return raise;
}
