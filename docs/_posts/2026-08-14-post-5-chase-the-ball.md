---
layout: post
title:  "Post 5 - Teaching it to chase a tennis ball"
date:   2026-08-14 21:30:00 +1000
categories: [post, vision, autonomy]
---

Hi again, it's [Hambreros][github-hambreros] and [Tamadillo][github-tamadillo].
Last post [gave it eyes][post-4-camera]. This one gives it something to do
with them: point a tennis ball at it and the robot drives itself towards it,
no hands.

Not what the original plan said Post 5 would be, incidentally — that had
three options queued up (better telemetry, voice commands, or hallway
corner-mapping), all safely scoped for "down to the wire." Chasing a ball
around with a camera and a pretrained neural network wasn't one of them.
Worth it anyway.

## What we've actually built

A 🎾 CHASE toggle next to the joystick. Flip it on, and:

- The robot looks for a ball in the camera feed.
- Off-center → it turns towards it.
- Small (far away) → it drives forward. Big enough (close) → it eases off
  and stops.
- Ball out of frame → it just stops, same as letting go of the joystick.
- Manual controls (joystick, keyboard, per-wheel sliders) go greyed-out and
  unresponsive while this is on, so nothing's fighting the robot for the
  wheel. The ⏻ MOTOR ON/OFF buttons still work regardless — always an
  independent kill switch, whoever's driving.

## Finding the right brick

Same move as every other feature so far: before writing a line of code,
went and read [arduino/app-bricks-py][gh-app-bricks] to see what already
exists. Turns out there's a whole family of vision bricks —
`gesture_recognition`, `mood_detector`, `image_classification`,
`object_detection`, `visual_anomaly_detection` — and the one that actually
fits is `video_objectdetection`: continuous detection off a live camera
stream, with per-label callbacks carrying a confidence score and a
bounding box.

Its `brick_config.yaml` lists:

```yaml
model_by_boards:
    - platform: ventunoq
      model: yolox-qnn-object-detection
    - platform: unoq
      model: yolox-object-detection
```

`unoq` — this exact board. Not a VENTUNO-only NPU thing, unlike the neural
TTS detour a couple posts back. Genuinely usable here.

## No training required — just check the label list

The obvious worry: does a generic pretrained model know what a tennis ball
is? Didn't want to assume, so went and checked
[`models/models-list.yaml`][gh-models-list] in the same repo before writing
any detection code — it's a YOLOX-Nano model trained on COCO's 80 classes,
and the label list includes, verbatim:

```yaml
- sports ball
```

That's the actual class name (there's no separate "tennis ball" class in
COCO, but "sports ball" covers it — it's the canonical example object for
that class in the dataset). So: zero custom training, zero Edge Impulse
model work. Just register a callback for a class that's already in the
box.

```python
from arduino.app_bricks.video_objectdetection import VideoObjectDetection

detector = VideoObjectDetection(camera=shared_camera, confidence=0.5)
detector.on_detect("sports ball", on_ball_detected)
detector.start()
```

## One camera, two features fighting over it

`video_objectdetection` wants its own `Camera` to forward frames to the
detection sidecar. We already have one open, for [last post's live
feed][post-4-camera]. Tried to hand-wave past this and it immediately
mattered: `Camera` claims its physical device the moment it's constructed
— there's an actual registry in the framework's own source specifically so
auto-selection doesn't grab something already in use — so a second,
independent `Camera("usb:0", ...)` for the same webcam wouldn't just
contend for bandwidth, it'd fail outright.

Good thing `VideoObjectDetection(camera=...)` takes an existing instance
instead of always making its own. Added a small accessor to `camera.py`:

```python
def get_camera():
    """Blocks until the startup attempt above has settled, then returns the
    shared Camera instance — or None if it never started successfully."""
    _ready.wait()
    return _camera
```

`vision.py` calls that instead of constructing its own, so both features
share the one physical connection to the one webcam instead of racing for
it.

## Steering is just proportional control

No path planning, no PID tuning, nothing fancy — just "how far off-center
is it" and "how big is it," recomputed fresh on every detection message:

```python
def _steer_towards(bbox):
    x1, y1, x2, y2 = bbox
    frame_w, frame_h = camera.RESOLUTION
    center_x = (x1 + x2) / 2
    box_h    = max(1, y2 - y1)

    offset     = (center_x - frame_w / 2) / (frame_w / 2)  # -1 .. +1
    size_ratio = box_h / frame_h                             # 0 .. 1

    turn     = max(-100, min(100, offset * TURN_GAIN))
    throttle = max(0, min(MAX_THROTTLE,
                          (TARGET_SIZE_RATIO - size_ratio) / TARGET_SIZE_RATIO * MAX_THROTTLE))
    return turn, throttle
```

`turn`/`throttle` go through the exact same `mix_drive()` the joystick
posts through from [two posts ago][post-3-joystick] — one function, one
place that knows how a turn+throttle pair becomes two wheel speeds,
whether a human or a neural network produced them. `MAX_THROTTLE` is
capped well under full speed on purpose — this thing drives itself with
nothing watching for obstacles, no reason to let it move at joystick
speeds.

## The "lost the ball" behavior that didn't need writing

Tempting to add a timeout: "if the ball hasn't been seen in N seconds,
explicitly stop." Didn't, because [Post 1][post-1-wheels]'s STM32 watchdog
already does this for free. When the ball leaves frame, our detection
callback simply stops getting called — no explicit signal, just silence —
so `vision.py` stops sending wheel commands. The same 1-second
no-command watchdog that already turns "wifi dropped" into "robot stops"
turns "ball wandered off" into the exact same thing, with zero new code.
Same trick as the joystick's held-key watchdog interval a couple posts
back, just from the other direction: there, we had to keep sending to
stay ahead of it; here, we get to just... not, and let it do the job.

## What we're not sure about yet

Being honest instead of declaring victory: **none of this has touched the
real board yet.** Every line here is written straight from Arduino's
documented API, the same as the camera post before it.

One specific thing worth watching for, more subtle than "does it work at
all": `VideoObjectDetection` gets constructed on a background thread in
`vision.py`, deliberately — same reasoning as `camera.py`'s own approach,
so a slow or missing camera can't block the wheel and sound APIs from
coming up. That means it might not exist yet at the exact moment
`App.run()` is called at the bottom of `main.py`. Whether brick instances
created *after* `App.run()` starts still get picked up by its scheduler
isn't something we could verify without the framework's own source in
front of us. If chasing never triggers despite a ball clearly sitting in
frame, that ordering is suspect number one — building `VideoObjectDetection`
synchronously before `App.run()`, and just accepting whatever startup
delay that costs, is the fallback.

## What's next

That's the plan's five posts, technically — just not in the shape the plan
originally described. Next real step is the obvious one: `mise run upload`,
find a tennis ball, and go watch whether any of this actually works.

## The codes

- [https://github.com/tamadillo/hall-w-EV](https://github.com/tamadillo/hall-w-EV)

— [Hambreros][github-hambreros] (and [Tamadillo][github-tamadillo])

[github-hambreros]: https://github.com/hambreros
[github-tamadillo]: https://github.com/tamadillo
[gh-app-bricks]: https://github.com/arduino/app-bricks-py
[gh-models-list]: https://github.com/arduino/app-bricks-py/blob/main/models/models-list.yaml
[post-1-wheels]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57131/hall-w-ev-post-1---the-wheels-are-turning-mostly
[post-3-joystick]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57174/hall-w-ev---post-3---joystick-control
[post-4-camera]: /hall-w-EV/post/camera/web-control/2026/08/14/post-4-live-camera-feed.html
