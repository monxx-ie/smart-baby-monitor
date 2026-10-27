#include "net.h"
#include "rw007.h"
#include "log.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>
#include <stdio.h>
#include "stm32f4xx_hal.h"

#include "lwip/tcpip.h"
#include "lwip/netif.h"
#include "lwip/netifapi.h"
#include "lwip/dhcp.h"
#include "lwip/etharp.h"
#include "lwip/sockets.h"
#include "lwip/netdb.h"
#include "netif/ethernet.h"

#if defined(__has_include)
#if __has_include("secrets.h")
#include "secrets.h"      /* git-ignored: Wi-Fi name and password, server */
#define HAVE_SECRETS 1
#endif
#endif

static struct netif nif;
static volatile uint8_t ev_connect, ev_disconnect;
static volatile uint8_t ip_ready;

/* lwIP random numbers (DHCP transaction id, TCP sequence numbers) */
uint32_t lwip_port_rand(void)
{
    static uint32_t x;
    x = x * 1664525u + 1013904223u + DWT->CYCCNT + HAL_GetTick();
    return x;
}

/* ---------- netif glue ---------- */
static err_t low_level_output(struct netif *n, struct pbuf *p)
{
    static uint8_t buf[1536];               /* only the tcpip thread calls this */
    (void)n;
    if (p->tot_len > 1514) {
        return ERR_BUF;
    }
    pbuf_copy_partial(p, buf, p->tot_len, 0);
    return rw007_send_eth(buf, p->tot_len) == RW007_OK ? ERR_OK : ERR_MEM;
}

static void eth_rx(const uint8_t *frame, uint16_t len)
{
    struct pbuf *p = pbuf_alloc(PBUF_RAW, len, PBUF_POOL);
    if (p == NULL) {
        return;                             /* out of buffers: drop, TCP resends */
    }
    if (pbuf_take(p, frame, len) != ERR_OK || nif.input(p, &nif) != ERR_OK) {
        pbuf_free(p);
    }
}

static void on_event(uint32_t ev)
{
    if (ev == RW007_EVT_CONNECT) {
        ev_connect = 1;
    } else if (ev == RW007_EVT_DISCONNECT) {
        ev_disconnect = 1;
    }
}

static uint8_t mac_addr[6];

static err_t netif_setup(struct netif *n)
{
    n->name[0] = 'w';
    n->name[1] = 'f';
    n->output = etharp_output;
    n->linkoutput = low_level_output;
    n->mtu = 1500;
    n->hwaddr_len = 6;
    memcpy(n->hwaddr, mac_addr, 6);
    n->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP;
#if LWIP_NETIF_HOSTNAME
    n->hostname = "baby-monitor";
#endif
    return ERR_OK;
}

int net_is_up(void)
{
    return ip_ready;
}

static void log_ip(void)
{
    const ip4_addr_t *a = netif_ip4_addr(&nif);
    const ip4_addr_t *g = netif_ip4_gw(&nif);
    log_printf("IP %u.%u.%u.%u gateway %u.%u.%u.%u\r\n",
               ip4_addr1(a), ip4_addr2(a), ip4_addr3(a), ip4_addr4(a),
               ip4_addr1(g), ip4_addr2(g), ip4_addr3(g), ip4_addr4(g));
}

/* Quick test: HTTP GET to a public site, log the first line of the answer. */
static void http_test(const char *host)
{
    struct addrinfo hints;
    struct addrinfo *res = NULL;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    int rc = lwip_getaddrinfo(host, "80", &hints, &res);
    if (rc != 0 || res == NULL) {
        log_printf("HTTP test: DNS for %s failed (%d)\r\n", host, rc);
        return;
    }
    int s = lwip_socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) {
        lwip_freeaddrinfo(res);
        log_printf("HTTP test: no socket\r\n");
        return;
    }
    struct timeval tv = { 8, 0 };
    lwip_setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    lwip_setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    if (lwip_connect(s, res->ai_addr, res->ai_addrlen) != 0) {
        log_printf("HTTP test: connect failed\r\n");
    } else {
        char req[96];
        int n = snprintf(req, sizeof(req), "GET / HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n", host);
        lwip_send(s, req, (size_t)n, 0);
        char line[64];
        int got = lwip_recv(s, line, sizeof(line) - 1, 0);
        if (got > 0) {
            line[got] = 0;
            char *e = strchr(line, '\r');
            if (e != NULL) {
                *e = 0;
            }
            log_printf("HTTP test: %s\r\n", line);
        } else {
            log_printf("HTTP test: no answer\r\n");
        }
    }
    lwip_close(s);
    lwip_freeaddrinfo(res);
}

static void net_task(void *arg)
{
    (void)arg;
    int rc = rw007_init();
    if (rc != 0) {
        log_printf("RW007 init failed %d\r\n", rc);
        vTaskDelete(NULL);
    }
    char sn[40] = {0};
    char ver[40] = {0};
    uint32_t n = 0;
    rc = rw007_command(RW007_CMD_GET_SN, NULL, 0, sn, sizeof(sn) - 1, &n, 3000);
    log_printf("RW007 sn [%s] rc %d\r\n", sn, rc);
    rc = rw007_command(RW007_CMD_GET_VSR, NULL, 0, ver, sizeof(ver) - 1, &n, 3000);
    log_printf("RW007 version [%s] rc %d\r\n", ver, rc);

#ifndef HAVE_SECRETS
    log_printf("Wi-Fi: include/secrets.h missing, join skipped\r\n");
    vTaskDelete(NULL);
#else
    rw007_set_hooks(eth_rx, on_event);
    rc = rw007_wifi_join(WIFI_SSID, WIFI_PASSWORD, 20000);
    log_printf("Wi-Fi join %s (rc %d)\r\n", rc == 0 ? "OK" : "FAILED", rc);
    if (rc != 0) {
        vTaskDelete(NULL);
    }

    memset(mac_addr, 0, sizeof(mac_addr));
    n = 0;
    rc = rw007_command(RW007_CMD_MAC_GET, NULL, 0, mac_addr, sizeof(mac_addr), &n, 3000);
    log_printf("MAC %02X:%02X:%02X:%02X:%02X:%02X rc %d\r\n", mac_addr[0], mac_addr[1], mac_addr[2],
               mac_addr[3], mac_addr[4], mac_addr[5], rc);

    tcpip_init(NULL, NULL);
    ip4_addr_t any;
    ip4_addr_set_zero(&any);
    if (netifapi_netif_add(&nif, &any, &any, &any, NULL, netif_setup, tcpip_input) != ERR_OK) {
        log_printf("lwIP: netif_add failed\r\n");
        vTaskDelete(NULL);
    }
    netifapi_netif_set_default(&nif);
    netifapi_netif_set_up(&nif);
    netifapi_netif_set_link_up(&nif);
    rw007_service_start();
    netifapi_dhcp_start(&nif);

    /* wait for an address */
    for (int i = 0; i < 300 && !ip4_addr_get_u32(netif_ip4_addr(&nif)); i++) {
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    if (ip4_addr_get_u32(netif_ip4_addr(&nif)) == 0) {
        log_printf("DHCP: no address\r\n");
        vTaskDelete(NULL);
    }
    ip_ready = 1;
    log_ip();
    log_printf("free heap %u\r\n", (unsigned)xPortGetFreeHeapSize());

    http_test("example.com");
    log_printf("net task stack min %u words, free heap %u\r\n",
               (unsigned)uxTaskGetStackHighWaterMark(NULL), (unsigned)xPortGetFreeHeapSize());
    vTaskDelete(NULL);
#endif
}

void net_start(void)
{
    xTaskCreate(net_task, "net", 1536, NULL, 2, NULL);
}
