#include "net.h"
#include "rw007.h"
#include "log.h"
#include "status.h"
#include "alert.h"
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

#ifndef SERVER_HOST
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
#endif /* !SERVER_HOST */

/* ---------- reading upload (HTTP POST, JSON, X-API-Key) ---------- */
#ifdef SERVER_HOST
#ifndef SERVER_PORT
#define SERVER_PORT 8000
#endif
#ifndef SERVER_PATH
#define SERVER_PATH "/babymon/device1/readings"
#endif
#ifndef POST_PERIOD_MS
#define POST_PERIOD_MS 5000      /* backend marks the device offline after 15 s */
#endif

/* value*100 -> "-12.34" (JSON number, no float printf needed) */
static void fmt100(char *out, size_t n, int32_t v)
{
    uint32_t a = v < 0 ? (uint32_t)(-v) : (uint32_t)v;
    snprintf(out, n, "%s%lu.%02lu", v < 0 ? "-" : "", (unsigned long)(a / 100),
             (unsigned long)(a % 100));
}

/* Build the JSON body in the backend's format (backend/main.py ReadingPayload):
 *   ts (board uptime, s), temp_c, humidity, light (lux), proximity, motion,
 *   cry, device_ok.
 * The backend needs a number in every field, so a sensor that failed its last
 * read is sent as 0 AND device_ok is false: the fault is reported, never
 * hidden. cry is false until the microphone classifier exists. */
static int build_json(char *out, size_t n, const status_t *st)
{
    char t[16], h[16];
    fmt100(t, sizeof(t), st->aht_ok ? st->t100 : 0);
    fmt100(h, sizeof(h), st->aht_ok ? st->h100 : 0);
    int device_ok = st->aht_ok && st->als_ok && st->imu_ok;
    return snprintf(out, n,
                    "{\"ts\":%lu,\"temp_c\":%s,\"humidity\":%s,\"light\":%lu,\"proximity\":%u,"
                    "\"motion\":%s,\"cry\":false,\"device_ok\":%s}",
                    (unsigned long)((uint32_t)xTaskGetTickCount() * portTICK_PERIOD_MS / 1000u), t, h,
                    (unsigned long)(st->als_ok ? st->lux100 / 100u : 0u),
                    (unsigned)(st->als_ok ? st->ps : 0u),
                    (st->imu_ok && st->motion) ? "true" : "false", device_ok ? "true" : "false");
}

/* One POST. Returns the HTTP status code (200..599) or a negative error:
 * -1 DNS, -2 socket, -3 connect, -4 send, -5 no answer, -6 bad answer. */
static int http_post(const char *body, int body_len)
{
    struct addrinfo hints;
    struct addrinfo *res = NULL;
    char port[8];
    snprintf(port, sizeof(port), "%d", SERVER_PORT);
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    if (lwip_getaddrinfo(SERVER_HOST, port, &hints, &res) != 0 || res == NULL) {
        return -1;
    }
    int s = lwip_socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) {
        lwip_freeaddrinfo(res);
        return -2;
    }
    struct timeval tv = { 8, 0 };
    lwip_setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    lwip_setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    int rc;
    if (lwip_connect(s, res->ai_addr, res->ai_addrlen) != 0) {
        rc = -3;
    } else {
        char head[256];
        int hn = snprintf(head, sizeof(head),
                          "POST %s HTTP/1.1\r\nHost: %s:%d\r\nContent-Type: application/json\r\n"
                          "X-API-Key: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n",
                          SERVER_PATH, SERVER_HOST, SERVER_PORT, SERVER_API_KEY, body_len);
        if (hn <= 0 || hn >= (int)sizeof(head) ||
            lwip_send(s, head, (size_t)hn, 0) != hn ||
            lwip_send(s, body, (size_t)body_len, 0) != body_len) {
            rc = -4;
        } else {
            char line[32];
            int got = lwip_recv(s, line, sizeof(line) - 1, 0);
            if (got <= 0) {
                rc = -5;
            } else {
                line[got] = 0;
                int code = 0;
                /* "HTTP/1.1 200 OK" */
                if (strncmp(line, "HTTP/1.", 7) == 0 && got >= 12) {
                    code = (line[9] - '0') * 100 + (line[10] - '0') * 10 + (line[11] - '0');
                }
                rc = (code >= 100 && code <= 599) ? code : -6;
            }
        }
    }
    lwip_close(s);
    lwip_freeaddrinfo(res);
    return rc;
}

static void upload_loop(void)
{
    uint32_t seq = 0, ok = 0, fail = 0;
    char body[256];
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        status_t st;
        status_get(&st);
        if (st.update_tick != 0) {              /* wait for the first sensor update */
            int n = build_json(body, sizeof(body), &st);
            int rc = (n > 0 && n < (int)sizeof(body)) ? http_post(body, n) : -7;
            if (rc >= 200 && rc < 300) {
                ok++;
                seq++;
            } else {
                fail++;
                log_printf("POST failed (%d), ok %lu fail %lu\r\n", rc, (unsigned long)ok,
                           (unsigned long)fail);
            }
            if (rc >= 200 && rc < 300 && (ok % 6) == 1) {
                log_printf("POST ok (%d) seq %lu, ok %lu fail %lu, stack min %u\r\n", rc,
                           (unsigned long)(seq - 1), (unsigned long)ok, (unsigned long)fail,
                           (unsigned)uxTaskGetStackHighWaterMark(NULL));
            }
        }
        /* Pace from the END of the last attempt. vTaskDelayUntil would try to
         * catch up after a slow POST and send a burst of duplicate readings. */
        TickType_t used = xTaskGetTickCount() - last;
        if (used < pdMS_TO_TICKS(POST_PERIOD_MS)) {
            vTaskDelay(pdMS_TO_TICKS(POST_PERIOD_MS) - used);
        }
        last = xTaskGetTickCount();
    }
}
#endif /* SERVER_HOST */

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

#ifdef SERVER_HOST
    log_printf("Uploading readings to %s:%d%s every %d ms\r\n", SERVER_HOST, SERVER_PORT, SERVER_PATH,
               POST_PERIOD_MS);
    upload_loop();                              /* never returns */
#else
    http_test("example.com");
    log_printf("net task stack min %u words, free heap %u\r\n",
               (unsigned)uxTaskGetStackHighWaterMark(NULL), (unsigned)xPortGetFreeHeapSize());
    vTaskDelete(NULL);
#endif
#endif
}

void net_start(void)
{
    xTaskCreate(net_task, "net", 1536, NULL, 2, NULL);
}
