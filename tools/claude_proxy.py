#!/usr/bin/env python3
"""Claude API proxy voor Figma plugin. Run: python tools/claude_proxy.py"""
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request, urllib.error, ssl

import os
PORT = int(os.environ.get('PORT', 8787))

class ProxyHandler(BaseHTTPRequestHandler):
    def _cors(self):
        origin = self.headers.get('Origin', '')
        self.send_header('Access-Control-Allow-Origin', origin if origin else '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, x-api-key, anthropic-version')

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length)
        req = urllib.request.Request(
            'https://api.anthropic.com/v1/messages', data=body,
            headers={
                'Content-Type': 'application/json',
                'x-api-key': self.headers.get('x-api-key', ''),
                'anthropic-version': '2023-06-01',
            }
        )
        ctx = ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, context=ctx) as r:
                data = r.read()
                self.send_response(200)
        except urllib.error.HTTPError as e:
            data = e.read()
            self.send_response(e.code)
        self.send_header('Content-Type', 'application/json')
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print(f'[proxy] {args[0]} {args[1]}')

if __name__ == '__main__':
    server = HTTPServer(('localhost', PORT), ProxyHandler)
    print(f'✓ Claude proxy actief op http://localhost:{PORT}')
    print('  Open Figma plugin en vertaal. Stop: Ctrl+C\n')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Proxy gestopt.')
