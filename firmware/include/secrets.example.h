#ifndef SECRETS_H
#define SECRETS_H

/* Copy this file to secrets.h and fill in your own values.
 * secrets.h is git-ignored. Never commit real credentials. */

#define WIFI_SSID       "your-wifi-name"
#define WIFI_PASSWORD   "your-wifi-password"

#define BROKER_HOST     "broker.example.com"
#define BROKER_PORT     1883
#define DEVICE_ID       "device1"

/* Backend (ask the backend owner). Leave SERVER_HOST out to skip uploading.
 * The API key is a secret: never commit the real one. */
#define SERVER_HOST     "192.168.1.34"
#define SERVER_PORT     8443        /* 8000 for plain HTTP */
#define SERVER_TLS      1           /* 1 = HTTPS (certificate pinned in tls_pin.h), 0 = plain HTTP */
#define SERVER_PATH     "/babymon/device1/readings"
#define SERVER_API_KEY  "put-the-key-here"

#endif
