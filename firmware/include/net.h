#ifndef NET_H
#define NET_H

#include <stdint.h>

/* Wi-Fi + IP connection manager (RW007 + lwIP). */

/* Creates the network task: joins the Wi-Fi from secrets.h, starts lwIP and
 * DHCP. Call after the scheduler objects exist, before vTaskStartScheduler. */
void net_start(void);

/* 1 when the board has an IP address from DHCP. */
int net_is_up(void);

#endif
