"""
Autonomous "chase the ball" driving, using on-device object detection.

Uses `arduino.app_bricks.video_objectdetection.VideoObjectDetection` — an
official Arduino brick (declared in app.yaml as `arduino:video_object_detection`)
that runs a pretrained YOLOX-Nano/COCO model in a sidecar container and
streams detections back over a WebSocket. `unoq` (this board) has its own
supported model variant — this isn't a VENTUNO-only feature like the neural
TTS brick was. The pretrained model's label list (see Arduino's own
models-list.yaml) includes "sports ball" verbatim, so a tennis ball needs no
custom training — just chase that COCO class.

Shares camera.py's *exact* Camera instance (via camera.get_camera()) rather
than opening a second connection to the same USB device — Camera claims its
physical device on construction, so two independent Camera("usb:0", ...)
instances for the same webcam would fail outright.

Steering is simple proportional control — turn from how far the ball's
bounding-box center is from the frame's horizontal center, throttle from how
small the bounding box still is relative to the frame (small/far -> drive
forward; box height approaching TARGET_SIZE_RATIO of the frame height ->
ease off, "close enough"). Both get combined by the same
drive_mix.mix_drive() the joystick uses, then sent straight over Bridge —
same wheel commands, different source.

Driving is a *pulse*, not a continuous stream: each detection triggers one
short MOVE_DURATION_SEC burst, then an explicit stop, then an
ASSESS_PAUSE_SEC pause before acting on another detection — nudge, stop,
let the camera settle, size up the *next* move from a fresh read. Reacting
to every single detection message continuously (the first version of this)
turned out to way overshoot: proportional-with-no-braking-distance chases
the ball right past itself. The pause is enforced by just sleeping inside
the detection callback — VideoObjectDetection already debounces re-entrant
calls per label with its own internal lock (a "sports ball" detection
arriving while this handler is still running is silently skipped, not
queued), so blocking here for the move+pause duration is what turns "act on
every frame" into "act, then ignore everything until ready for the next
decision," with no extra state machine of our own needed.

No explicit "ball lost" handling here: when the ball leaves the frame, this
module simply stops being called and stops sending wheel commands. The
STM32's own 1-second no-command watchdog (see sketch.ino) then stops the
wheels on its own — the same safety net that already covers a dropped wifi
connection covers a dropped ball just as well.

`VideoObjectDetection.camera_loop()`/`object_detection_loop()` are
`@brick.execute` methods, normally scheduled by `App.run()` — but on real
hardware the model-runner sidecar sat waiting for a connection that never
came, confirming this brick was built too late (on our own background
thread, after `App.run()` had already started) for the framework's own
scheduler to pick it up. `_init()` below now runs those two loops itself in
plain daemon threads instead of relying on that scheduling.
"""

import threading
import time

from arduino.app_bricks.video_objectdetection import VideoObjectDetection
from arduino.app_utils import Bridge

import camera
from drive_mix import mix_drive

TARGET_LABEL      = "sports ball"
CONFIDENCE        = 0.3   # brick's own default while we're still confirming detection works at all;
                          # raise back up once "sports ball" is reliably firing, to cut jittery false positives
TURN_GAIN         = 50    # ball at the frame edge -> +-50 turn, not a full +-100 pivot
MAX_THROTTLE      = 35    # capped low - this is a mini-move (see MOVE_DURATION_SEC), not a run at it
TARGET_SIZE_RATIO = 0.5   # bbox height reaching half the frame height counts as "close enough, stop"
MOVE_DURATION_SEC = 0.3   # how long one mini-move burst runs before stopping
ASSESS_PAUSE_SEC  = 0.5   # settle time after stopping - let the camera get a fresh, un-blurred read
                          # before the next detection is allowed to trigger another move
STALE_SEC         = 1.5   # "tracking" display freshness window - must comfortably exceed one full
                          # move+pause cycle (0.8s above) or the status would flicker to "searching"
                          # between every mini-move even while actively chasing
DECAY_SEC         = 3.0   # how long a seen object's box/list entry lingers, fading out, after it was
                          # last actually detected — per-frame confidence is naturally noisy (sensor
                          # noise/JPEG artifacts shift things enough to tip a class across the confidence
                          # threshold frame to frame even on a static scene), so a hard on/off flickers;
                          # this smooths that into a fade instead. Keep index.html's DECAY_SEC in sync.

_detector = None
_error    = None

_chase_enabled = False
_last_seen_at  = 0.0
_last_wheel1   = 0
_last_wheel2   = 0
_last_confidence = None
_last_bbox     = None

# Every object seen recently, keyed by label, decayed rather than replaced
# wholesale each frame — the page draws a fading box for each of these (dull
# grey, vs. bright for the actual chase target) plus a "recently seen" list,
# both as a "what is it actually seeing" debugging aid and so losing the
# ball isn't a dead end: you can see whether it's a real confidence drop or
# something else entirely. No per-instance tracking (two bottles in frame
# still collapse to one "bottle" entry) — the model gives per-frame
# detections, not persistent object IDs, so there's nothing to match
# multiple instances of the same label across frames by.
_last_all_seen_at = 0.0  # last time ANY detection message arrived at all, decay-independent —
                          # stays null forever if the pipeline itself never sent anything (see status())
_seen_objects = {}        # label -> {'confidence': float, 'bbox': (x1,y1,x2,y2), 'last_seen_at': float}


def _steer_towards(bbox):
    """bbox is (x1, y1, x2, y2) in the camera's configured resolution. Returns (turn, throttle)."""
    x1, y1, x2, y2 = bbox
    frame_w, frame_h = camera.RESOLUTION
    center_x = (x1 + x2) / 2
    box_h    = max(1, y2 - y1)

    offset     = (center_x - frame_w / 2) / (frame_w / 2)  # -1 (left edge) .. +1 (right edge)
    size_ratio = box_h / frame_h                             # 0 (tiny/far) .. 1 (fills the frame)

    turn     = max(-100, min(100, offset * TURN_GAIN))
    throttle = max(0, min(MAX_THROTTLE, (TARGET_SIZE_RATIO - size_ratio) / TARGET_SIZE_RATIO * MAX_THROTTLE))
    return turn, throttle


def _on_ball_detected(detection):
    global _last_seen_at, _last_wheel1, _last_wheel2, _last_confidence, _last_bbox

    if not _chase_enabled:
        return

    bbox = detection.get('bounding_box_xyxy')
    if not bbox:
        return

    turn, throttle = _steer_towards(bbox)
    speed1, speed2 = mix_drive(turn, throttle)

    Bridge.call('set_wheel1', speed1)
    Bridge.call('set_wheel2', speed2)

    _last_seen_at    = time.monotonic()
    _last_wheel1     = speed1
    _last_wheel2     = speed2
    _last_confidence = detection.get('confidence')
    _last_bbox       = bbox

    # One mini-move, then stop and hold this handler for the assess pause —
    # see the module docstring for why blocking here (rather than returning
    # immediately) is what makes this a pulse instead of a continuous chase.
    time.sleep(MOVE_DURATION_SEC)

    Bridge.call('stop')
    _last_wheel1 = 0
    _last_wheel2 = 0

    time.sleep(ASSESS_PAUSE_SEC)


def _on_any_detected(detections):
    """Fires for every detection message that has at least one label above
    the confidence threshold, ball or not — see the module docstring on why
    this exists. `detections` is {label: [{"confidence": ..., "bounding_box_xyxy": ...}, ...]}.
    Updates _seen_objects's per-label entry (highest-confidence box if a
    label somehow has more than one) rather than replacing a single
    "last frame" snapshot — status() below is what actually decays these."""
    global _last_all_seen_at
    now = time.monotonic()
    _last_all_seen_at = now
    for label, dets in detections.items():
        best = max(dets, key=lambda d: d['confidence'])
        _seen_objects[label] = {
            'confidence': best['confidence'],
            'bbox': best['bounding_box_xyxy'],
            'last_seen_at': now,
        }


def _init():
    global _detector, _error

    cam = camera.get_camera()
    if cam is None:
        _error = camera.status()[1] or 'camera unavailable'
        print(f"[vision] {_error}")
        return

    try:
        det = VideoObjectDetection(camera=cam, confidence=CONFIDENCE)
        det.on_detect(TARGET_LABEL, _on_ball_detected)
        det.on_detect_all(_on_any_detected)
        det.start()

        # det.camera_loop()/object_detection_loop() are @brick.execute methods,
        # normally scheduled by App.run() — but that only works for bricks that
        # exist by the time App.run() starts. VideoObjectDetection is built
        # here, on a background thread, specifically so a slow/absent camera
        # can't block the wheel/sound APIs — which means it very likely isn't
        # constructed yet when App.run() actually runs (confirmed on real
        # hardware: the model-runner sidecar sat waiting for a connection that
        # never came). Rather than fight that ordering, just run the loops
        # ourselves — they're plain methods underneath the decorator.
        threading.Thread(target=det.object_detection_loop, daemon=True).start()
        threading.Thread(target=det.camera_loop, daemon=True).start()

        _detector = det
        print("[vision] VideoObjectDetection started")
    except Exception as e:
        _error = str(e)
        print(f"[vision] failed to start: {e}")


threading.Thread(target=_init, daemon=True).start()


def set_chase_enabled(on):
    """Turn autonomous ball-chasing on/off. Turning off stops the wheels immediately
    rather than waiting for the STM32 watchdog to notice commands have stopped."""
    global _chase_enabled
    _chase_enabled = bool(on)
    if not _chase_enabled:
        Bridge.call('stop')


def status():
    """Polled by the web page: whether vision is up, whether chase is on, and
    (while it is) whether the ball is currently in view and what the wheels
    are doing about it.

    Also reports detections/last_seen_age_sec — every object seen within the
    last DECAY_SEC, ball or not, each with its own bounding box and age_sec
    (the page fades each one out over that window instead of hard-cutting
    it, since per-frame confidence is naturally noisy) — so "stuck on
    SEARCHING" can be told apart from "the detection pipeline itself never
    came up" (if last_seen_age_sec stays null forever, no detection message
    has ever arrived at all — check the sidecar container, not the
    confidence threshold or lighting), and so the page can draw a box on
    everything currently in frame, not just whatever is or isn't currently
    being chased.
    """
    now = time.monotonic()

    detections = []
    for label, info in _seen_objects.items():
        age = now - info['last_seen_at']
        if age > DECAY_SEC:
            continue
        detections.append({
            'label': label,
            'confidence': info['confidence'],
            'bbox': info['bbox'],
            'age_sec': round(age, 2),
        })
    detections.sort(key=lambda d: d['age_sec'])

    tracking = _chase_enabled and (now - _last_seen_at < STALE_SEC)
    any_age = (now - _last_all_seen_at) if _last_all_seen_at else None
    return {
        'ok': _detector is not None,
        'error': _error,
        'chase_enabled': _chase_enabled,
        'tracking': tracking,
        'label': TARGET_LABEL,
        'confidence': _last_confidence if tracking else None,
        'bbox': _last_bbox if tracking else None,
        'wheel1': _last_wheel1 if tracking else 0,
        'wheel2': _last_wheel2 if tracking else 0,
        'detections': detections,
        'last_seen_age_sec': round(any_age, 1) if any_age is not None else None,
    }
