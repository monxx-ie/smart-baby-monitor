#!/usr/bin/env python3
"""Stand-in backend for testing the board without the real server.

Run on the PC that shares the board's Wi-Fi:   python tools/mock_server.py
Then put this PC's IP address in firmware/include/secrets.h as SERVER_HOST.
Prints every reading it receives and rejects a wrong X-API-Key with 401.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

API_KEY = os.environ.get("API_KEY", "put-the-key-here")
PORT = int(os.environ.get("PORT", "8000"))


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        if self.headers.get("X-API-Key") != API_KEY:
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()
            print("401 wrong or missing X-API-Key")
            return
        try:
            data = json.loads(raw)
        except ValueError:
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            print("400 bad JSON:", raw[:80])
            return
        print(self.path, data)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "11")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("listening on port", PORT, "(API_KEY env var sets the key)")
    try:
        HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
