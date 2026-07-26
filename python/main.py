import os
import threading
import time

from flask import Flask, jsonify, request, send_from_directory
from arduino.app_utils import App, Bridge

WEB_PORT   = 8080
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')

wheel_speeds = {1: 0, 2: 0}

web = Flask(__name__)

@web.route('/')
def index():
    return send_from_directory(STATIC_DIR, 'index.html')

@web.route('/health')
def health():
    return jsonify({'status': 'ok'})

@web.route('/api/status')
def status():
    return jsonify({'wheel1': wheel_speeds[1], 'wheel2': wheel_speeds[2]})

@web.route('/api/wheel/<int:wheel>', methods=['POST'])
def set_wheel(wheel):
    if wheel not in (1, 2):
        return jsonify({'ok': False, 'error': 'wheel must be 1 or 2'}), 400

    speed = int((request.get_json(silent=True) or {}).get('speed', 0))
    speed = max(-100, min(100, speed))

    Bridge.call(f'set_wheel{wheel}', speed)
    wheel_speeds[wheel] = speed
    return jsonify({'ok': True, 'wheel': wheel, 'speed': speed})

@web.route('/api/stop', methods=['POST'])
def stop_all():
    Bridge.call('stop')
    wheel_speeds[1] = 0
    wheel_speeds[2] = 0
    return jsonify({'ok': True})

threading.Thread(
    target=lambda: web.run(host='0.0.0.0', port=WEB_PORT, debug=False,
                           use_reloader=False, threaded=True),
    daemon=True,
).start()

# Wheel control is driven entirely by the web UI's requests above — this
# loop is just keeping the app framework's process alive.
def loop():
    time.sleep(2)

print(f"Web UI → http://hall-w-ev.local:{WEB_PORT}/")
App.run(user_loop=loop)
