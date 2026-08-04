"""
Tiny stdlib-only HTTP wrapper around espeak-ng, running inside this brick's
own container (see Dockerfile) — not reachable from outside the docker
compose network, only from the main app container.

POST /synthesize {"text": "...", "voice": "en-us+m3", "speed": 150}
  -> 200, audio/wav body
  -> 400 if text is missing/empty
  -> 500 with espeak-ng's stderr as the body if synthesis fails

GET /health -> 200 "ok"
"""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8500
MAX_TEXT_CHARS = 300


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # keep this sidecar's logs out of the main app's log stream

    def do_GET(self):
        if self.path == '/health':
            self._respond(200, b'ok', 'text/plain')
        else:
            self._respond(404, b'not found', 'text/plain')

    def do_POST(self):
        if self.path != '/synthesize':
            self._respond(404, b'not found', 'text/plain')
            return

        length = int(self.headers.get('Content-Length', 0))
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
        except json.JSONDecodeError:
            self._respond(400, b'invalid JSON body', 'text/plain')
            return

        text = (body.get('text') or '').strip()[:MAX_TEXT_CHARS]
        if not text:
            self._respond(400, b'no text given', 'text/plain')
            return

        voice = str(body.get('voice', 'en-us+m3'))
        speed = str(body.get('speed', 150))

        try:
            result = subprocess.run(
                ['espeak-ng', '--stdout', '-v', voice, '-s', speed, text],
                capture_output=True, timeout=10,
            )
        except subprocess.TimeoutExpired:
            self._respond(500, b'espeak-ng timed out', 'text/plain')
            return

        if result.returncode != 0:
            self._respond(500, result.stderr or b'espeak-ng failed', 'text/plain')
            return

        self._respond(200, result.stdout, 'audio/wav')

    def _respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with ThreadingHTTPServer(('0.0.0.0', PORT), Handler) as httpd:
        httpd.serve_forever()
