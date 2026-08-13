"""
Camera streaming for the UNO Q's Linux/MPU side, over a USB webcam.

Uses `arduino.app_peripherals.camera.Camera` — the framework's own unified
camera abstraction (same family as `arduino.app_peripherals.speaker.Speaker`,
already used in sounds.py), so this needs no extra system dependency beyond
OpenCV for JPEG encoding (see requirements.txt).

The camera is started once, in a background thread, at import time — camera
detection/opening can retry for a while (see Camera.start()'s own backoff),
and we don't want that blocking the wheel/sound APIs from coming up. If it
never finds a camera, status() reports why and the stream route just 404s;
there's no re-attempt after that first failure — this is a live-feed
nice-to-have, not something the wheels or sound system depend on.

No fan-out for multiple simultaneous viewers either: each request to the
stream route pulls its own frames straight from the camera via
Camera.stream(). Fine for the "one browser tab looking at it" case this is
built for; a shared frame buffer would be the fix if that ever changes.
"""

import threading

import cv2
from arduino.app_peripherals.camera import Camera

SOURCE       = "usb:0"  # first USB webcam
RESOLUTION   = (640, 480)
FPS          = 15
JPEG_QUALITY = 80

_camera = None
_error  = None


def _start():
    global _camera, _error
    try:
        cam = Camera(SOURCE, resolution=RESOLUTION, fps=FPS)
        cam.start()
        _camera = cam
    except Exception as e:
        _error = str(e)


threading.Thread(target=_start, daemon=True).start()


def status():
    """Returns (ok, error) — ok is True once the camera is up and streaming."""
    if _camera is not None:
        return True, None
    return False, _error or 'camera not ready yet'


def mjpeg_frames():
    """Generator yielding multipart/x-mixed-replace chunks, one per frame.

    Callers should check status() first — this assumes the camera already
    started successfully.
    """
    for frame in _camera.stream():
        ok, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if not ok:
            continue
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buf.tobytes() + b'\r\n')
