---
layout: post
title:  "Post 4 - Giving it eyes (a live camera feed)"
date:   2026-08-14 20:00:00 +1000
categories: [post, camera, web-control]
---

Hi again, it's [Hambreros][github-hambreros] and [Tamadillo][github-tamadillo].
Last post ended with [a promise][e14-post-3-joystick]: the joystick makes driving
nicer, but you're still driving blind. So a USB webcam went on, and the
control page now shows what the robot sees.

## What we've actually built

A live video feed right on the same page as the joystick — the "puppy on a
leash from your phone" post the original plan called for, minus the actual
leash. Point the robot somewhere without needing to be in the room with it.

## Checking what the framework already gives you

Same move as the [TTS detour][post-2-voice]: before writing any camera code,
went and read [arduino/app-bricks-py][gh-app-bricks] to see what Arduino
already ships. Turned out `app_peripherals/camera` is a whole unified
abstraction — one `Camera` class covering CSI, USB (V4L), IP, and even
WebSocket sources, same family as the `Speaker` peripheral the sound system
already uses:

```python
from arduino.app_peripherals.camera import Camera

camera = Camera("usb:0", resolution=(640, 480), fps=15)
camera.start()
frame = camera.capture()   # numpy array, or None
# or: for frame in camera.stream(): ...
```

Since `Speaker` was already confirmed bundled in this app's base container
with zero extra install, betting `Camera` is too — no new brick, no sidecar
container, just a normal peripheral call from our own code. The only actual
new dependency is `opencv-python-headless`, for turning each frame into a
JPEG.

While in there, also found `video_objectdetection` — Arduino's own
object-detection brick — and its `brick_config.yaml` lists `model_by_boards:
unoq: yolox-object-detection`. Worth remembering for later: unlike the
neural TTS brick, this one isn't VENTUNO-only, so real on-device object
detection is a genuine option on this exact board when we want it. Not
today though — the ask was just get a picture on the page.

## The dumbest frontend that works

The tempting-but-overbuilt version of this involves a `<canvas>`, a
WebSocket, and a JS render loop pulling frames off it. Skipped all of that:

```html
<img id="cameraFeed" src="/api/camera/stream" alt="Live camera feed">
```

That's the entire client-side video pipeline. `GET /api/camera/stream`
returns `multipart/x-mixed-replace` — a boundary-delimited stream of JPEG
frames — and browsers have known how to render that straight into an
`<img>` tag since basically forever. No JS needed for the video itself, just
a listener on the `error` event for when there's no camera to show:

```js
cameraFeed.addEventListener('error', () => {
  cameraFeed.style.display = 'none';
  fetch('/api/camera/status').then(r => r.json()).then(data => {
    cameraError.hidden = false;
    cameraError.textContent = data.error || 'camera stream unavailable';
  });
});
```

Same "surface the real reason, not a cryptic broken icon" instinct as the
sound system's error banner from a couple of posts back.

## Starting the camera without blocking everything else

`Camera.start()` has its own connection retry loop with exponential
backoff — reasonable for "give the USB device a moment to enumerate," bad
if it's sitting on the same startup path as the wheel and sound APIs. A
slow or missing camera shouldn't hold up driving the robot.

So `python/camera.py` kicks off `Camera(...).start()` on a background
thread at import time, mirroring `sounds.py`'s general shape:

```python
def _start():
    global _camera, _error
    try:
        cam = Camera(SOURCE, resolution=RESOLUTION, fps=FPS)
        cam.start()
        _camera = cam
    except Exception as e:
        _error = str(e)

threading.Thread(target=_start, daemon=True).start()
```

`status()` reports `(ok, error)` off that shared state, and the stream route
just checks it before handing back the actual `multipart` response:

```python
@web.route('/api/camera/stream')
def camera_stream():
    ok, error = camera.status()
    if not ok:
        return jsonify({'ok': False, 'error': error}), 503
    return Response(camera.mjpeg_frames(),
                     mimetype='multipart/x-mixed-replace; boundary=frame')
```

`mjpeg_frames()` itself is a small generator wrapping `Camera.stream()`,
JPEG-encoding (`cv2.imencode`) each frame as it comes.

## What we didn't build (yet)

Two things deliberately left out rather than gold-plated in:

- **No retry after the first failed start.** If the camera isn't found at
  boot, that's it until the process restarts — no periodic re-attempt.
  Fine for "plug it in before you turn it on," not fine if you want
  hot-plug support later.
- **No fan-out for multiple viewers.** Each request to `/api/camera/stream`
  pulls its own frames straight off the camera independently. Totally fine
  for one browser tab; two tabs open at once would just be two independent
  capture loops fighting over the same camera lock rather than sharing one
  feed. A shared frame buffer would be the fix if that ever actually comes
  up.

Also worth flagging honestly: this is written straight from the documented
`Camera` API, same as the rest of this post — not yet tested against the
real board and a real webcam. Next step is the same as every other feature
in this project: `mise run upload`, then actually go look at the page.

## What's next

Camera's on, joystick works — next logical step is doing something with the
two together: point-and-drive, or finally trying that on-device object
detection now that we know `unoq` actually supports it.

## The codes

- [https://github.com/tamadillo/hall-w-EV](https://github.com/tamadillo/hall-w-EV)

— [Hambreros][github-hambreros] (and [Tamadillo][github-tamadillo])

[github-hambreros]: https://github.com/hambreros
[github-tamadillo]: https://github.com/tamadillo
[gh-app-bricks]: https://github.com/arduino/app-bricks-py
[post-2-voice]: /hall-w-EV/post/sound/docker/tts/2026/08/13/post-2-giving-the-robot-a-voice.html
[e14-post-3-joystick]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57174/hall-w-ev---post-3---joystick-control
