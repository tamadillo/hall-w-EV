import os
import threading
import time

from flask import Flask, Response, jsonify, request, send_from_directory
from arduino.app_utils import App, Bridge

import camera
import sounds
import vision
from drive_mix import mix_drive

WEB_PORT   = 8080
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')

wheel_speeds = {1: 0, 2: 0}
wheel_power  = {1: False, 2: False}  # matches the STM32's own power-off boot default

web = Flask(__name__)

@web.route('/')
def index():
    return send_from_directory(STATIC_DIR, 'index.html')

@web.route('/health')
def health():
    return jsonify({'status': 'ok'})

@web.route('/api/status')
def status():
    return jsonify({
        'wheel1': wheel_speeds[1], 'wheel2': wheel_speeds[2],
        'wheel1_power': wheel_power[1], 'wheel2_power': wheel_power[2],
    })

@web.route('/api/wheel/<int:wheel>', methods=['POST'])
def set_wheel(wheel):
    if wheel not in (1, 2):
        return jsonify({'ok': False, 'error': 'wheel must be 1 or 2'}), 400

    speed = int((request.get_json(silent=True) or {}).get('speed', 0))
    speed = max(-100, min(100, speed))

    Bridge.call(f'set_wheel{wheel}', speed)
    wheel_speeds[wheel] = speed
    return jsonify({'ok': True, 'wheel': wheel, 'speed': speed})

@web.route('/api/wheel/<int:wheel>/power', methods=['POST'])
def set_wheel_power(wheel):
    if wheel not in (1, 2):
        return jsonify({'ok': False, 'error': 'wheel must be 1 or 2'}), 400

    on = bool((request.get_json(silent=True) or {}).get('on', True))
    Bridge.call(f'set_wheel{wheel}_power', 1 if on else 0)
    wheel_power[wheel] = on
    wheel_speeds[wheel] = 0  # power toggle always starts that wheel stopped
    return jsonify({'ok': True, 'wheel': wheel, 'on': on})

@web.route('/api/drive', methods=['POST'])
def drive():
    data = request.get_json(silent=True) or {}
    x = data.get('x', 0)
    y = data.get('y', 0)
    speed1, speed2 = mix_drive(x, y)

    Bridge.call('set_wheel1', speed1)
    Bridge.call('set_wheel2', speed2)
    wheel_speeds[1] = speed1
    wheel_speeds[2] = speed2
    return jsonify({'ok': True, 'wheel1': speed1, 'wheel2': speed2})

@web.route('/api/stop', methods=['POST'])
def stop_all():
    Bridge.call('stop')
    wheel_speeds[1] = 0
    wheel_speeds[2] = 0
    return jsonify({'ok': True})

# ── Camera (streamed on this Linux side, over a USB webcam) ─────────────────

@web.route('/api/camera/status')
def camera_status():
    ok, error = camera.status()
    return jsonify({'ok': ok, 'error': error, 'resolution': list(camera.RESOLUTION)})

@web.route('/api/camera/stream')
def camera_stream():
    ok, error = camera.status()
    if not ok:
        return jsonify({'ok': False, 'error': error}), 503
    return Response(camera.mjpeg_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

# ── Vision (autonomous ball-chasing via on-device object detection) ────────

@web.route('/api/vision/status')
def vision_status():
    return jsonify(vision.status())

@web.route('/api/vision/chase', methods=['POST'])
def vision_chase():
    on = bool((request.get_json(silent=True) or {}).get('on', True))
    vision.set_chase_enabled(on)
    wheel_speeds[1] = 0
    wheel_speeds[2] = 0
    return jsonify({'ok': True, 'on': on})

# ── Sound system (played on this Linux side, over a USB speaker) ────────────

@web.route('/api/sounds')
def list_sounds():
    return jsonify({
        'effects': list(sounds.EFFECTS.keys()),
        'announcements': list(sounds.ANNOUNCEMENTS.keys()),
        'music': list(sounds.MUSIC.keys()),
    })

@web.route('/api/sound/<key>', methods=['POST'])
def play_sound(key):
    ok, error = sounds.play_effect(key)
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 404)

@web.route('/api/siren', methods=['POST'])
def play_siren():
    ok, error = sounds.play_siren()
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 500)

@web.route('/api/ausalert', methods=['POST'])
def play_ausalert():
    ok, error = sounds.play_ausalert()
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 500)

@web.route('/api/announce/<key>', methods=['POST'])
def play_announcement(key):
    ok, error = sounds.play_announcement(key)
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 404)

@web.route('/api/speak', methods=['POST'])
def speak_text():
    text = (request.get_json(silent=True) or {}).get('text', '')
    if not text.strip():
        return jsonify({'ok': False, 'error': 'text required'}), 400
    ok, error = sounds.speak(text)
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 500)

@web.route('/api/music/<key>', methods=['POST'])
def play_music(key):
    ok, error = sounds.play_music(key)
    return jsonify({'ok': ok, 'error': error}), (200 if ok else 404)

@web.route('/api/silence', methods=['POST'])
def silence_all():
    sounds.silence_all()
    return jsonify({'ok': True})

@web.route('/api/volume', methods=['GET', 'POST'])
def volume():
    if request.method == 'POST':
        percent = (request.get_json(silent=True) or {}).get('percent')
        if percent is None:
            return jsonify({'ok': False, 'error': 'percent required'}), 400
        ok, error = sounds.set_volume(percent)
        return jsonify({'ok': ok, 'error': error}), (200 if ok else 500)

    percent, error = sounds.get_volume()
    if percent is None:
        return jsonify({'ok': False, 'error': error}), 500
    return jsonify({'ok': True, 'percent': percent})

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
