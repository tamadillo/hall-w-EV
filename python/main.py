import os
import threading
import time

from flask import Flask, jsonify, send_from_directory
from arduino.app_utils import App

WEB_PORT   = 8080
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')

web = Flask(__name__)

@web.route('/')
def index():
    return send_from_directory(STATIC_DIR, 'index.html')

@web.route('/health')
def health():
    return jsonify({'status': 'ok'})

threading.Thread(
    target=lambda: web.run(host='0.0.0.0', port=WEB_PORT, debug=False,
                           use_reloader=False, threaded=True),
    daemon=True,
).start()

# The servo sequence runs entirely on the STM32 side at boot — this loop is
# just keeping the app framework's process alive.
def loop():
    time.sleep(2)

print(f"Web UI → http://hall-w-ev.local:{WEB_PORT}/")
App.run(user_loop=loop)
