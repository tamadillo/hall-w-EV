# Work Log

## Thu 27 Aug 2026 (CDPR planning)

Spent the day picking a project for Arduino's [VENTUNO Q RoadTest][e14-ventuno-roadtest]
before the kit even exists on our desk — enrolment's open, kit doesn't ship
until after selection, so this is all paper design for now.

**First idea, killed fast: number-plate scanner on the house.** Camera
watching the street, OCR the plates, build a database of who passes and
when, maybe extend to WiFi/phone MAC sniffing. Dropped for two separate
reasons, not one. First, it's a bad fit for what this RoadTest is actually
testing — the board's whole pitch is the STM32 handling real-time
deterministic actuation next to the Linux/Qualcomm side doing AI, and a
static plate-reading camera never touches the MCU at all, no motors,
nothing real-time. Second, and the one that actually mattered: logging
neighbours' plates into a database that predicts who's coming past, and
fingerprinting passing phones on top of that, is persistent tracking of
people who never opted in, published under our names on a public forum.
The WiFi/phone extension in particular doesn't survive in any form.

**Second option, shelved not killed: an off-the-shelf robotic arm.**
Looked at MeArm-style acrylic 4-DOF kits (~$15-55, SG90 servos,
screw-together, no printing), metal 6-DOF kits off AliExpress/DFRobot with
MG996R servos (~$60-120), Hiwonder's xArm 1S (~$260, bus servos with
position feedback, its own controller board), and Arduino's own Braccio
bundle (~$305, official shield, plugs straight into the UNO header this
board carries). All genuinely workable, all "on brand" for what Arduino's
own example list suggests (vision-guided robotic arm). Parking this as a
fallback rather than the pick — a jointed arm is the obvious submission,
and obvious means it's probably what most other applicants send in too.

**Where the actual idea came from: three old problems from Dad's
mechatronics degree.** He described three things people used to struggle
with: (1) drawing a diagonal line with two independent actuators — naively
moving axis-then-axis draws an L, not a diagonal, both need to move on a
synchronized velocity profile; (2) long, light arm links flexing under
acceleration and ringing after a fast stop; (3) three servos pulling
in/out on all-thread to position a point in 3D space by triangulating off
the three line lengths.

**Chose #3 — a cable-driven parallel robot (CDPR).** Three winches on
threaded/braided line, anchored at three known points, positioning an end
effector by trilateration off the three line lengths. Picked it over the
arm options because it quietly solves #1 for free — tracing any smooth
path in 3D needs the exact same synchronized multi-axis timing as the
diagonal-line problem, just three winches instead of two — and it
sidesteps #2 by construction, since a taut line doesn't flex the way a
cantilevered arm link does. It's also the most buildable of everything
considered without a 3D printer: winches, spool, line, three anchor
points, a light end effector — no jointed linkages, no machined arm
segments. And it's a more novel positioning mechanism than a jointed arm
for a RoadTest submission, while still giving the vision (Linux/MPU side,
reusing the ball-chase object-detection code) → real-time coordinated
motion (STM32 side) split the application explicitly asks us to evaluate.

**The math — 2D case first, generalizes straight to 3D.** For a 2-cable
plotter, anchors at A=(0,0) and B=(d,0), cable lengths a and b (from
step-counting), unknown position (x,y):

```
x² + y²       = a²      (distance from A)
(x-d)² + y²   = b²      (distance from B)
```

Subtract to cancel the y² term:

```
x = (d² + a² - b²) / (2d)
y = ±√(a² - x²)
```

sign picked by "always hangs below the anchor bar." Checked with numbers:
d=1000mm, a=700mm, b=750mm → x≈463.75mm, y≈−524.3mm. For control you
actually run it the other way round — target (x,y) → a=√(x²+y²),
b=√((x-d)²+y²) → step counts — with both motors on a matched velocity
profile so the pen actually travels straight instead of one cable
finishing first. Same subtract-two-distance-equations trick extends
directly to three anchors/three unknowns for the full 3D case —
trilateration instead of bilateration, one more equation, nothing
conceptually new.

**Open mechanical problems, not solved yet:**
- Spool radius isn't constant — length-per-step drifts as line winds on,
  and breaks outright if wraps stack into a second layer. Plan for v1: a
  small single-layer spool (a drilled-out craft bobbin, no printing),
  travel range kept short enough to never stack. Level-wind or capstan
  drive later if that's not enough.
- Line: braided Dyneema/Spectra fishing line, not steel (kinks, fatigues
  and snaps at the spool attachment after repeated wind cycles) or nylon
  mono (stretches too much under tension for position accuracy).
- How much line is out isn't cosmetic — it's literally the controller's
  input state, not a display value. Default plan is step-counting from a
  homed reference (one microswitch per winch), same cheap-deterministic-
  safety-primitive instinct as the wheel bot's 1-second watchdog. Known
  failure mode: steppers skip steps silently under a snag or overload,
  zero feedback. Upgrade path if that shows up in testing: a rotary
  encoder on a fixed-diameter idler pulley in the line path, which
  decouples the length measurement from the spool's changing radius and
  catches skipped steps as a side effect.

**Motors: what we have vs. where we'll go.** Current steppers are geared
~1:64 (almost certainly 28BYJ-48 + ULN2003 boards, same as every starter
kit). Two problems specific to this build: the gearbox backlash eats
several degrees of motor rotation on every direction reversal before the
spool actually moves, which directly corrupts step-counted length
tracking — and this build reverses direction constantly, unlike the slow
one-directional dial motion these were designed for. Also capped around 15
RPM output, so cable feed speed is low regardless of spool size.

When that becomes the bottleneck: bipolar NEMA17 steppers, no internal
gearbox, direct drive onto the spool, on a TMC2209 driver rather than
basic A4988/DRV8825 — quieter microstepping, and StallGuard gives a cheap
way to detect an actual stall (snag, hard stop) without adding a separate
encoder, a partial answer to the length-tracking failure mode above. If
torque's short, add a GT2 timing belt reduction, not another gearbox —
belt has effectively zero backlash properly tensioned, a gearbox
reintroduces exactly the problem being escaped.

Stretch goal for a genuinely high-speed version later: brushless motors
with closed-loop FOC (SimpleFOC-class driver + magnetic shaft encoder per
motor, gimbal-style outrunner BLDC), each winch's tight commutation loop
handled locally by its own small driver board, VENTUNO Q's MCU just
dispatching setpoints over CAN-FD — a board feature nothing else we've
planned actually uses. New problems that only show up at that speed,
flagged now rather than discovered later: cables can only pull, so an
aggressive stop can produce momentary slack then a snap back to tension;
post-stop oscillation in the end effector, same shape as Dad's arm-flex
problem and the same fix (S-curve acceleration profiles, not sudden
trapezoidal stops); and the watchdog pattern from the wheel bot matters
more here, not less — a comms hiccup while a BLDC is spinning fast near a
taut line is a real hazard, not a non-event. A closed-loop stepper (NEMA17
+ integrated encoder, same step/dir interface) is a sane middle step
before committing to full BLDC/FOC.

Nothing built yet — kit hasn't shipped, this is all planning ahead of
RoadTest selection.

[e14-ventuno-roadtest]: https://community.element14.com/products/roadtest/rt/roadtests/728/test-ai-contolled-robotics-actuation-on-the-arduino-ventuno-q

- [https://hangprinter.org/](
  https://hangprinter.org/)
- [https://github.com/siddharthumakarthikeyan/Cable-Driven-Parallel-Robots-CDPR-Modelling](
  https://github.com/siddharthumakarthikeyan/Cable-Driven-Parallel-Robots-CDPR-Modelling)

- **A Three-Actuator Cable-Driven Parallel Robot** with a Rectangular Workspace
  - Laboratoire de robotique de l'université Laval / Laval University Robotics
  Laboratory

  [![
    A Three-Actuator Cable-Driven Parallel Robot with a Rectangular Workspace -
    Laboratoire de robotique de l'université Laval / Laval University Robotics
    Laboratory
  ](http://img.youtube.com/vi/qmGK_-rO6Ds/0.jpg)](https://youtu.be/qmGK_-rO6Ds)

- **Cable Driven Parallel Robot with Arduino UNO - Nathan Haskins**

  [![
    Cable Driven Parallel Robot with Arduino UNO - Nathan Haskins
  ](http://img.youtube.com/vi/iXp_B68nBKM/0.jpg)](https://youtu.be/iXp_B68nBKM)

- **A Cable-Driven Parallel Robot with Full-Circle End-Effector Rotations** -
  Stéphane Caro

  [![
    A Cable-Driven Parallel Robot with Full-Circle End-Effector Rotations -
    Stéphane Caro
  ](http://img.youtube.com/vi/973bx4llC_0/0.jpg)](https://youtu.be/973bx4llC_0)

- **Cable Driven Parallel Robot - Max Palay**

  [![
    Cable Driven Parallel Robot - Max Palay
  ](http://img.youtube.com/vi/D8p1OpyHBt0/0.jpg)](https://youtu.be/D8p1OpyHBt0)

- **Cable-Driven Parallel Robots**, theoretical challenges and industrial
  applications - I-RIM Istituto di Robotica e Macchine Intelligenti

  [![
    NXT cable-driven parallel robot - Jacques Gangloff
  ](http://img.youtube.com/vi/YAYxv8pr6Zo/0.jpg)](https://youtu.be/YAYxv8pr6Zo)

- **NXT cable-driven parallel robot - Jacques Gangloff**

  [![
    NXT cable-driven parallel robot - Jacques Gangloff
  ](http://img.youtube.com/vi/AyS-iQT4CTI/0.jpg)](https://youtu.be/AyS-iQT4CTI)

## Sun 16 Aug 2026 (mini-moves)

Chase-ball worked end to end (detection, decay, boxes, the lot) but drove
way too aggressively — continuous proportional control reacting to every
single detection message meant it just kept correcting speed/heading in
real time all the way in, no braking distance, so it regularly overshot
the ball outright.

Switched from "react continuously" to "nudge, stop, look again": each
detection now triggers one `MOVE_DURATION_SEC` (0.3s) burst at a much
lower capped speed (`MAX_THROTTLE` 50→35, `TURN_GAIN` 70→50), then an
explicit `Bridge.call('stop')`, then an `ASSESS_PAUSE_SEC` (0.5s) pause
before another detection is allowed to trigger the next move. Small step,
stop, let the camera get a fresh un-blurred read, decide the next move
from that — not a running correction loop.

Didn't need to build a cooldown/state-machine to get the "ignore
detections that arrive mid-move" part — `VideoObjectDetection` already
debounces re-entrant calls per label with its own internal lock (confirmed
by rereading `_execute_handler` in the SDK source: a new "sports ball"
detection arriving while the previous handler for that label is still
running just gets silently skipped, not queued). So the handler just
`time.sleep()`s through the move+pause window itself, and the SDK's own
lock does the rest — no new plumbing.

One knock-on fix: `STALE_SEC` (governs the "tracking" status flickering to
"searching") was 1.0s, but the move+pause cycle is 0.8s — too close for
comfort, would've shown "searching" between every mini-move even while
genuinely still chasing. Bumped to 1.5s for headroom. Actual safety is
unaffected either way — the explicit `Bridge.call('stop')` after each
burst already stops the wheels for real, `STALE_SEC` only ever governed
what the status page displays.

## Fri 14 Aug 2026 (chase ball)

Asked for object recognition + autonomous drive-towards-it — specifically
a tennis ball. Went looking in [arduino/app-bricks-py][gh-app-bricks] for
whatever face/object-detection bricks already exist (there's a whole
family: `gesture_recognition`, `mood_detector`, `image_classification`,
`object_detection`, `video_objectdetection`, `visual_anomaly_detection`,
...). `video_objectdetection` is the one that fits: continuous detection
off a live camera stream, callbacks per label with confidence + bounding
box, and its `brick_config.yaml` lists `model_by_boards: unoq:
yolox-object-detection` — a pretrained YOLOX-Nano model that runs on this
exact board, not a VENTUNO-only NPU thing like neural TTS was. Checked the
model's actual label list before assuming anything (`models/models-list.yaml`
in the same repo) — it includes `"sports ball"` verbatim, a real COCO
class. So: no custom Edge Impulse training needed, just register a
callback for a class that's already in the stock model.

**Camera contention.** `video_objectdetection` needs its own `Camera` to
forward frames to the detection sidecar. Our own live-stream feature
(previous entry) already has one open on `usb:0`. `Camera` claims its
physical device on construction — confirmed in `app_peripherals/camera`'s
source, a registry (`_camera_registry`) exists specifically so
auto-selection doesn't double-claim a device — so a second independent
`Camera("usb:0", ...)` would fail outright, not just contend for
bandwidth. Good thing `VideoObjectDetection(camera=...)` accepts an
existing instance instead of always making its own. Added
`camera.get_camera()` — blocks on a `threading.Event` until `camera.py`'s
own startup attempt settles, then hands back the shared instance (or
`None` if it never came up) — so `vision.py` reuses the exact same webcam
connection instead of opening a second one.

**Extracted `mix_drive()`** out of `main.py` into its own `drive_mix.py`.
Autonomous driving needs the same turn/throttle → wheel1/wheel2 arcade mix
the joystick uses, and `vision.py` importing it straight from `main.py`
would've made `main.py` → `vision.py` → `main.py` a genuine circular
import. One small pure-function module, no logic duplicated between manual
and autonomous driving.

**Steering** is plain proportional control in `vision.py`, recomputed on
every detection message (not just once per debounce window — needed
continuous position updates for anything resembling smooth tracking, not
"announce once when seen"): turn from how far the bounding box's center is
from the frame's horizontal center, throttle from how small the box still
is relative to the frame (closing in on `TARGET_SIZE_RATIO` of the frame
height means "close enough, stop"). Both numbers go through the exact same
`mix_drive()` the joystick posts through — one function, one place that
knows how turn+throttle become two wheel speeds, same principle as the
joystick post from two days ago.

**Didn't build a "ball lost" timeout.** Tempting to add one, but the
STM32's existing 1-second no-command watchdog already does exactly this
for free: when the ball leaves frame, our detection callback just stops
firing, so `vision.py` stops sending wheel commands, and the watchdog
already built for "wifi dropped" stops the wheels moments later. Same
safety net, no new code.

**Real, unverified risk worth flagging clearly (not burying in a comment):**
`VideoObjectDetection` gets constructed on a background thread in
`vision.py` (mirroring `camera.py`'s own "don't block the other APIs on
flaky USB hardware" approach) — meaning it might not exist yet at the
exact moment `main.py`'s `App.run()` call at the bottom actually runs.
Unclear, without seeing the `@brick`/`App.run()` scheduler's actual
source, whether brick instances created *after* `App.run()` starts still
get their `@brick.execute` loops picked up. If chasing never triggers
despite a ball obviously in frame, this ordering is suspect #1 — the fix
would be constructing `VideoObjectDetection` synchronously before
`App.run()`, accepting whatever startup delay that costs.

**Also not yet tested at all against the real board** — same as every
"written from the docs" entry before it. `mise run upload`, plug in
something round, then go find out.

[gh-app-bricks]: https://github.com/arduino/app-bricks-py

## Thu 13 Aug 2026 (camera)

Added a first cut of live camera streaming — a USB webcam is now plugged
in. Checked [arduino/app-bricks-py](https://github.com/arduino/app-bricks-py)
for how the framework itself handles cameras before writing anything, same
approach as the TTS/Speaker investigations earlier: `app_peripherals/camera`
gives a unified `Camera` class (`Camera("usb:0", resolution=.., fps=..)`,
`.start()`/`.stop()`/`.capture()`/`.stream()`) covering CSI, USB (V4L),
IP, and WebSocket sources — same family as `Speaker`, already confirmed
bundled in `python-apps-base`, so no new brick/sidecar container needed
(unlike espeak-ng). `video_objectdetection`'s own `brick_config.yaml` lists
`model_by_boards: unoq: yolox-object-detection` — worth knowing object
detection is a real option on this board specifically (not a VENTUNO-only
thing like neural TTS was), but out of scope for right now; the ask was
just get a picture on the page.

New `python/camera.py`, mirroring `sounds.py`'s shape: starts the camera in
a background thread at import time (its own connection retries/backoff can
take a while, shouldn't block the wheel/sound APIs from coming up),
exposes `status()` → `(ok, error)`, and `mjpeg_frames()` — a generator
yielding `multipart/x-mixed-replace` chunks by JPEG-encoding
(`cv2.imencode`) each frame from `Camera.stream()`. `main.py` just wires
that to `GET /api/camera/stream` (the actual video) and `GET
/api/camera/status` (for the page to ask why, if the `<img>` fails to
load). Added `opencv-python-headless` to `requirements.txt` for the JPEG
encoding — everything else needed was already in the base image.

Frontend is deliberately dumb: an `<img src="/api/camera/stream">` — no JS
video/canvas plumbing needed at all, since browsers natively render
`multipart/x-mixed-replace` straight into an `<img>` tag. JS only kicks in
on the `error` event (camera not connected, still starting up, whatever),
swapping the broken-image icon for a real message via `/api/camera/status`.

Deliberately simple/not done: no fan-out for multiple simultaneous
viewers (each request pulls its own frames straight from the camera —
fine for one tab, would need a shared frame buffer for more), and no
retry after the first failed `Camera.start()` — if it doesn't find a
camera at boot, that's it until the process restarts. Both fine for "get
a picture on the page" as asked; flagged as follow-ups if they turn out to
matter in practice. **Not yet tested against the real board/camera** —
written straight from the documented `Camera` API, same as everything
else in this entry; needs a real `mise run upload` + a look at the actual
page before trusting it, the same as the TTS brick did back on 4 Aug.

## Thu 13 Aug 2026 (yet even later)

Pulled the STOP ALL button out entirely rather than continuing to patch
it — still wasn't doing anything useful after the previous fix attempt.
Reverted the `eStopped` latch, the shared `wheelPending` object, and
`stopDriving()` along with it, since all three existed solely to make that
one button behave — with it gone they were just dead machinery pretending
to matter. Wheel sliders are back to a plain per-closure `pending`, and
keyboard drive is back to the simpler pre-latch version.

The safety net this was trying to add isn't actually missing: every wheel
now boots powered off, both wheels already spring back to stop the instant
you release the joystick/keys/slider, and the per-wheel ⏻ MOTOR OFF
buttons are a real, working "make this wheel stop moving no matter what"
— which is the thing STOP ALL was trying and failing to be, just scoped
per-wheel instead of both at once. `POST /api/stop` and the firmware's
`stop` Bridge handler are still there for anyone who wants to hit them
directly (curl, a future script); only the on-page button that fronted
them is gone.

## Thu 13 Aug 2026 (yet later)

Flipped both wheels' default power state to off. Up to now
`wheel1Enabled`/`wheel2Enabled` defaulted `true` in `sketch.ino`, matching
Python's `wheel_power` dict and the page's initial markup — meaning a
fresh boot, a reboot, or a redeploy left both wheels immediately able to
move the instant a command arrived, before anyone necessarily had eyes on
the robot. Changed the defaults to `false` in all three places (firmware
statics, `wheel_power` in `main.py`, and the power buttons/sliders'
initial HTML/JS state) so it now always starts inert — you have to
actively hit ⏻ MOTOR ON per wheel before it'll move at all. Nothing else
about the power-toggle mechanism changed, just which state it starts in.

## Thu 13 Aug 2026 (even later)

**STOP ALL wasn't actually stopping.** The per-wheel motor power buttons
worked fine, but the big STOP ALL button didn't reliably stop a wheel that
was already driving. Root cause: it only ever sent one `/api/stop` and
never told any of the *continuously* re-sending inputs to stop re-sending —
so whichever one was active immediately undid the stop:

- A wheel slider's throttled-away `pending` value (drag fast enough and a
  value gets queued instead of sent immediately) would still get flushed a
  few ms later by its own `setInterval`, regardless of the stop.
- Same shape of bug for the joystick's `drivePending`.
- Worst one: a held drive key. Its re-send loop (added earlier so holding
  a key stays ahead of the STM32's watchdog) just kept firing on its own
  timer — STOP ALL never touched `keyboardDriving` or `pressedKeys` at
  all, so it looked like the button had no effect for as long as the key
  stayed down.

Fixed by having `stopAll`'s handler actually reach into all of that
instead of just firing the one request: pulled the wheel sliders'
per-wheel `pending` out of their closures into a shared `wheelPending`
object so it's reachable from outside, and added a `stopDriving()` that
clears it plus `drivePending`, `dragging`, and `keyboardDriving` in one
place.

Held keys needed one more thing beyond just clearing state, since the
physical key hasn't actually gone anywhere: clearing `pressedKeys` and
then letting the OS's key-repeat fire another `keydown` for that same
still-held key would look, from `keydown`'s perspective, exactly like a
brand new press — right back to driving again a repeat-interval later.
Added an `eStopped` latch instead: `pressedKeys` still tracks reality, but
while latched, `keydown`/`keyup` update the set without driving anything.
Only clears on a genuinely fresh input — every key released and a new one
pressed, or a new joystick `pointerdown` — not on the OS repeating a key
you never let go of. Matches how a real e-stop should behave: stop means
stop, not "stop until the next repeat event."

**Volume slider only applied on release.** Minor one by comparison —
dragging the volume slider only updated the on-screen label live; the
actual `amixer`/`/api/volume` call waited for the `change` event
(pointer-up). Made it match the wheel sliders' throttle/flush pattern
instead: push the real volume at `SEND_INTERVAL_MS` while dragging, so you
can hear it settle in as you go rather than only finding out where it
landed after letting go.

## Thu 13 Aug 2026 (later)

First time both drive servos were actually connected and driven together
at once (rather than one at a time) — pushed the new joystick forward and
the robot spun in place instead. Wheel 1 was fine; wheel 2 was going
backward relative to it. Both servos are the identical part, wired the
same, running the same firmware, but mounted mirror-image on opposite
sides of the chassis — the same pulse width that means "forward" on one
side means "backward" on the other, same as a pair of shoes built from the
same last. Nothing wrong with `mix_drive()`'s math from earlier — it was
handing out correct forward speeds for both wheels, the servo on one side
was just interpreting "forward" backwards.

Fixed with a per-wheel reversal flag right at the point the commanded
speed becomes a pulse width (`WHEEL1_REVERSED`/`WHEEL2_REVERSED` in
`sketch/sketch.ino`, negating the sign going into `speedToPulseUs()`), not
by touching `mix_drive()` or anything upstream — `wheel1Speed`/
`wheel2Speed` themselves still mean "positive = forward" from the
API/Python/joystick's point of view; the mirroring correction is isolated
entirely to firmware.

Separately: with the servos trimmed as well as the trim pot allows, one
was still making a faint noise even sitting at commanded speed 0. Traced
it to the same self-correcting behavior noted back on 26 Jul — a held
1500us stop pulse still gives the servo's internal position-holding loop
something to compare against, and if it's not landing *exactly* on the
mechanically-trimmed center, it keeps nudging. Trimming the pot gets you
close, not perfect. Added a real "motor power" toggle rather than trying
to trim closer: `wheel1Enabled`/`wheel2Enabled` in `sketch.ino`, checked in
`servoFrame()` — when off, that wheel's pin never gets a pulse train at
all for the whole 20ms frame, vs. commanding speed 0 which still sends a
(nearly-but-not-exactly) neutral pulse every frame. No pulse means nothing
for the internal loop to react to.

Explicitly *not* real power-off — the board only drives the signal line,
the 5V rail is shared straight off the supply with no relay/MOSFET in the
circuit (see README wiring note), so this can't cut actual voltage to the
servo. Asked before building anything here since it's a real fork: true
power-off would need new hardware (a MOSFET/relay switched from a spare
GPIO), not just firmware. Went with the signal-cutoff version — no new
parts, and it's very likely what's actually making the noise anyway.

New route: `POST /api/wheel/<1|2>/power` `{on: bool}` → `Bridge.call
set_wheel<n>_power`. Turning either direction always zeroes that wheel's
commanded speed too (both in firmware and in the Python `wheel_speeds`
dict), so re-enabling a wheel starts it stopped rather than resuming
whatever it was doing before — you have to actively drive it again. Also
added the on/off state to `GET /api/status` for completeness, even though
nothing currently polls it.

## Thu 13 Aug 2026

Added proper joystick-style drive control to the web page — up to now
"driving" meant dragging two independent vertical wheel sliders, which
works but isn't very puppy-on-a-leash. Wanted a single stick (drag, or
`WASD`/vim `hjkl` from the keyboard) instead.

Kept the mixing server-side rather than in JS: the page now posts
`{x, y}` (turn, throttle; both -100..100) to a new `POST /api/drive`,
and `mix_drive()` in `python/main.py` does the arcade-style tank mix
(`wheel1 = y + x`, `wheel2 = y - x`, clamped) before relaying to the
STM32 over Bridge, same as the existing per-wheel endpoint. One source of
truth for the mixing math instead of duplicating it client-side; the old
per-wheel sliders and `/api/wheel/<n>` stay as-is for direct manual trim.

On-screen stick is a plain draggable div using Pointer Events
(`setPointerCapture` on `pointerdown` so drags tracked outside the pad
still deliver `pointermove`/`pointerup`) — works for mouse and touch with
no extra library. Keyboard side listens for `keydown`/`keyup` on `window`,
maps both `wasd` and `hjkl` to the same up/down/left/right set, and
recomputes the drive vector from whichever keys are currently held (so
e.g. forward+turn combine into one diagonal command, same as the physical
stick would produce).

Two gotchas from re-using the existing 1-second STM32 watchdog (see the
31 Jul entry, `README.md`) for the joystick/keyboard path too:

- **Holding a key isn't "holding" anything from the browser's
  perspective.** `keydown` fires once (then maybe repeats at an
  OS-controlled rate we don't control or trust), so without something
  re-sending, a long forward-hold would go silent long before you let go
  and trip the watchdog mid-drive. Fixed with a plain
  `setInterval(..., SEND_INTERVAL_MS)` that just keeps re-sending the
  currently-held vector — same throttle/flush pattern the wheel sliders
  already used for drag events, just driven by a timer instead of input
  events.
- **`keyup` isn't guaranteed to fire.** Alt-tabbing away or clicking
  outside the page while a drive key is held never delivers the
  matching `keyup` — the browser just stops sending you key events at
  all. Added a `window.addEventListener('blur', ...)` that clears every
  held key and sends `{0, 0}` immediately, so tabbing away stops the
  robot instead of leaving it driving until the watchdog eventually
  catches it.

Also made the manual sliders reflect the joystick/keyboard — `/api/drive`'s
response includes the resulting `wheel1`/`wheel2`, and the page repaints
the sliders and readouts from that, so dragging the stick (or driving with
the keyboard) shows the right slider position instead of the two controls
drifting out of sync.

## TODO

### plan

* **Post 1 — Basic motion primitives**

  UNO Q (M33F real-time core) driving the two continuous-rotation servos:
  forward, back, spin left/right, stop. Test via a couple of buttons or a
  script — no camera yet. Goal: reliable, jitter-free movement.

* **Post 2 — Remote control over the web**

  Camera streaming to a simple local webpage, WASD or on-screen buttons sending
  drive commands back. This is the "make it a puppy on a leash from your phone"
  post — good video content for the blog.

* **Post 3 — Simple autonomy**

  Line-following over object-chasing — much more reliable with basic
  thresholding and a strip of tape down the hallway. If it's going smoothly and
  there's a spare night, add color-blob chase as a bonus, but don't block on
  it.

* **Post 4 — Expand driving**

  Combine manual + auto: a mode switch so it can drive itself along the line
  but you can override with the web controls, plus smoother cornering (slow
  down on sharp turns, handle the hallway bend).

* **Post 5 — pick one, in order of safety:**

1. **Better feedback/display** (safest, do this if time is tight): on-page
   telemetry — battery voltage, current mode, live camera thumbnail with the
   detected line highlighted, or a small OLED face on the buggy itself.
   Guarantees a satisfying finale post even if you're down to the wire.

2. **Voice command** (moderate risk, fun payoff): reuses the web control page
   from Post 2 — browser speech recognition sends the same drive commands you
   already built. Novel, but adds a full new input path.

3. **Corner-mapping / hallway navigation** (highest risk): basic obstacle/wall
   awareness using the camera or a cheap IR/ultrasonic sensor to detect and
   navigate the hallway bend autonomously. Coolest outcome, most likely to eat
   your whole week's budget.

## Tue 4 Aug 2026

Follow-up to the "not 100% sure yet" note at the end of the entry below:
now sure. `espeak-ng` (installed by hand into the container) disappeared
again after a later restart — confirmed it really was luck surviving the
first one, not a wrong assumption about redeploys wiping the container.
Not acceptable for something the app actually depends on, so went looking
for a real fix instead of re-running the `docker exec` dance forever.

Remembered `module.py` referencing a `brick_compose.yaml` (custom bricks —
see the [App Lab 0.7 announcement](
https://blog.arduino.cc/2026/04/29/arduino-app-lab-0-7-custom-bricks-are-here/)).
Checked every first-party brick in
[arduino/app-bricks-py](https://github.com/arduino/app-bricks-py) for a
`brick_compose.yaml` example — they all reference a pre-built `image:`
from Arduino's own registry, never a local `build:`. So it was genuinely
unverified whether `arduino-app-cli` would build a *local* Dockerfile for
a brick at all. Ran a bounded feasibility test before committing to
anything: a throwaway `bricks/espeak_tts_probe/` with just a `Dockerfile`
(`apt-get install espeak-ng`, `CMD sleep infinity`), a `brick_compose.yaml`
with `build: .`, declared it in `app.yaml`, restarted the app.

**It built the Dockerfile.** Logs showed a real multi-stage build
(`#5 ... Unpacking espeak-ng ...`), a fresh image
(`hall-w-ev-espeak-tts-probe-runner`), and a genuine sidecar container
running alongside the main one — confirmed reachable from it too
(`docker exec hall-w-ev-main-1 getent hosts espeak-tts-probe-runner`
resolved fine; compose service names are DNS names on the shared network).

Turned that into the real thing: `bricks/espeak_tts/` — a Dockerfile that
installs `espeak-ng` at *build* time (real root, no apt-permission
wrestling), plus a ~70-line stdlib-only HTTP server
(`bricks/espeak_tts/server.py`, `ThreadingHTTPServer`) wrapping it: `POST
/synthesize {text, voice, speed}` → runs `espeak-ng --stdout` → returns WAV
bytes. `sounds.py`'s `speak()` now just POSTs to
`http://espeak-tts-runner:8500/synthesize` over the compose network
instead of shelling out locally. Added a healthcheck to
`brick_compose.yaml` too (`Waiting` → `Healthy` in the start logs).

Hit a few dumb snags getting the rename from `_probe` to the real name to
deploy cleanly — `arduino-app-cli` had cached the old compose merge at
`.cache/app-compose.yaml` and choked on the now-missing probe folder
(`no such file or directory`), and after that, `app stop` reported success
but left the main container running, so `app start` refused with `"Is
Running"`. Cleared the stale cache file, `docker stop`/`rm`'d the orphaned
probe container by hand, then it deployed clean. One-time hiccups from the
rename, not an ongoing thing.

Proof it's actually durable this time: full `arduino-app-cli app restart`
— both containers show `Created` (not reused) — immediately followed by a
working `/api/speak` call, zero manual steps. That's the whole point:
since it's rebuilt from our own committed source every deploy, there's
nothing to "not survive" anymore. `mise run upload` now syncs `bricks/`
too.

## Tue 4 Aug 2026

Refactored `sounds.py` off subprocess+`aplay`/`mpg123` entirely, onto
`arduino.app_peripherals.speaker.Speaker` — the framework's own native
audio API (discovered while poking around the `arduino:tts` brick — see
yesterday's entry). No more PATH/missing-binary class of bugs for actual
playback.

The one wrinkle: `Speaker.play_wav()` blocks for the whole clip and has no
cancel — no good for "press siren again to restart" or SHUT UP. Fixed by
using the lower-level lifecycle instead (`Speaker.start()/.play()/.stop()`,
confirmed via `help(BaseSpeaker)`): decode the WAV into a flat int16 numpy
array once, then feed it to `.play()` in ~100ms chunks from a background
thread, checking a `threading.Event` between chunks. A second press on the
same "channel" (siren/ausalert/tts/music) just sets the old chunk-loop's
stop flag before starting a new one — tested directly against the real
hardware over SSH (spin up a fake multi-chunk playback, cancel it after 5
chunks, confirm it actually stopped early) before writing it into
`sounds.py` for real.

Also added **cruising music** — Data_Surge.mp3 (~4:46). Converting a
multi-minute song to WAV the way the sound effects were (see yesterday's
entry) would mean tens of MB sitting on disk for zero benefit, and the
whole point of switching effects to WAV was avoiding a *system* dependency,
not avoiding decoding altogether. Needed a real MP3 decoder. Tried
`miniaudio` first — no prebuilt wheel for this arm64/Python 3.13
combination, and no C++ compiler in the container to build one from source.
`av` (PyAV) had one (`av-18.0.0-cp311-abi3-manylinux_2_28_aarch64.whl`,
~33MB, bundles its own decoding libs — no ffmpeg binary needed on the
board). Streams frame-by-frame straight into the same chunked-`Speaker`
playback path as everything else — the song is never fully decoded into
memory at once, let alone written to disk. `av` goes in `python/
requirements.txt` since it's a real pip wheel; the base image's `/run.sh`
installs it automatically on deploy, no manual step needed (unlike
espeak-ng).

Redeployed and restarted the whole app for real (`arduino-app-cli app
restart`) to test this properly rather than just patching the live
container — worth noting, `espeak-ng` (installed by hand into the
container yesterday) survived that restart despite the logs showing
`Container hall-w-ev-main-1 Created`. Not 100% sure yet whether that means
our "wiped on redeploy" assumption from yesterday was wrong, or we just got
lucky this once — treating it as still-fragile until proven otherwise.

## Mon 3 Aug 2026

- gave up on the pantogram, realised that it would actually be problematic as
  the camera would move around too much
- inspired by Australia's AusAlert, it would be cool if the Hall-w-EV could make
  some sounds

> Australia’s national AusAlert (Oz Alert) emergency warning system emits an
> audio attention signal consisting of two frequencies transmitted
> simultaneously: 853 Hz and 960 Hz. This specific discordant tone pattern is
> standard for cell-broadcast emergency systems internationally.When an
> emergency alert is triggered, the alert has the following properties:Tone
> Pattern: One long tone for 2 seconds, followed by two short tones of 1 second
> each, with half-second intervals.Duration: The siren plays for approximately
> 10 seconds.

- Air Raid sirenes are also cool

**Here's how I designed my own 3D Printed Air Raid Siren - Honest Brothers**

[![
  Here's how I designed my own 3D Printed Air Raid Siren - Honest Brothers
](http://img.youtube.com/vi/XbA_2SBETDA/0.jpg)](https://youtu.be/XbA_2SBETDA)

- https://www.thingiverse.com/thing:6148365/files

and Giant Voice systems prompts would also be cool.

Some insipiration from [Naval Station Great Lakes Giant Voice Update 2023](
https://www.dvidshub.net/video/878823/naval-station-great-lakes-giant-voice-update-2023)

script ideas:

> **Lockdown is in place**
>
> Remain calm. Follow instructions of officialls. Seek refuge. Lock the doors
> and windows. Barricade the door. Turn off all lilghts. Silence phones and
> remain quiet.
>
> **Shelter in place**
>
> Chemical, biological or radiological contamination may have been released into
> the environment
>
> Get inside. Bring your loved ones, your emergency supplies, and when possible,
> your pets. Find a safe spot in this location. THe exact spot will depend on
> the type of emergency.
>
> **All Clear**
>
> All clear will be sounded when it has been determined that the area is safe
> for people to leave shelter-in-place and lockdown conditions.
>
> Stay put in your secured location until all clear has been sounded. Do not
> permit entry or exit to anyone until the "all clear" has been given by
> official personnel.

Built out the sound system (`python/sounds.py`) — mp3 effects via `mpg123`,
the siren/AusAlert tones synthesized as WAV with nothing but stdlib
`wave`/`math`, announcements via `espeak-ng`. Ran into two real on-device
issues while wiring it up, and one wrong theory along the way:

**First issue: volume.** Nothing played at all — effects and TTS looked
completely dead, while the synthesized siren/AusAlert (via `aplay`) worked
fine. Turned out the board's PCM level was just too low/muted by default:

```sh
ssh pollyanna
amixer scontrols          # list available mixer controls, e.g.:
                           #   Simple mixer control 'PCM',0
amixer sset 'PCM',0 100%   # actually got sound out of the speaker
```

100% turned out to be uncomfortably loud for some sounds, so rather than
hardcode a level, the web page now has a volume slider hitting a new
`GET/POST /api/volume` route, which shells out to `amixer sget/sset 'PCM',0`.

**Second issue: `mpg123`/`espeak-ng` genuinely weren't there.** After the
volume fix, `aplay`-based sounds worked but effects (`mpg123`) and
announcements (`espeak-ng`) still didn't — and `which mpg123 espeak-ng`
found nothing, even though `sudo apt-get install` on the board claimed to
install them. Root cause: the Python app runs inside a Docker container
(`docker ps` → `hall-w-ev-main-1`, image `ghcr.io/arduino/app-bricks/
python-apps-base`), so `apt-get` over a plain `ssh` lands on the host, not in
the container `main.py` actually runs in — same pattern as green-brain's
`docker exec green-brain-in_app_new-main-1 ...` calls. Confirmed with:

```sh
ssh pollyanna 'docker exec hall-w-ev-main-1 which mpg123 espeak-ng aplay'
# only aplay resolves — the base image ships that, not the other two
ssh pollyanna 'docker exec hall-w-ev-main-1 cat /run.sh'
# only auto-installs Python deps (requirements.txt / bricks) — no apt hook
```

Since `mpg123` was only there to decode .mp3, and `aplay` already worked,
the effects in `python/static/sound_effects/` got converted to `.wav`
(via `ffmpeg`, once) and are now played with `aplay` too — that drops
`mpg123` as a dependency entirely rather than working around it.
`espeak-ng` can't be avoided the same way (TTS genuinely needs a real
engine), so for now it has to be installed into the running container by
hand:

```sh
ssh pollyanna 'docker exec hall-w-ev-main-1 apt-get update'
ssh pollyanna 'docker exec hall-w-ev-main-1 apt-get install -y espeak-ng'
```

Confirmed this survives a plain container stop/start, but **not** a fresh
`mise run upload` (which appears to recreate the container from the base
image) — so this needs re-running after every fresh deploy until a proper
apt-packages mechanism turns up (nothing in `/run.sh` currently supports
one). Tested directly on the board, bypassing the web app entirely — useful
for isolating "is this the app's fault or the board's":

```sh
espeak-ng "hello"                                       # simplest smoke test
espeak-ng --stdout -v en-us+m3 -s 150 "hello" | aplay -q # exactly what sounds.py does
```

**Multiple presses could stack sounds.** Mashing the siren/AusAlert/announce
buttons queued up overlapping copies instead of restarting cleanly. Fixed by
tracking the currently-running process per "channel" (siren/ausalert/tts)
and killing the previous one before starting a new one — see `_active` /
`_replace_channel` in `sounds.py`. Also added a SHUT UP button
(`/api/silence`) that `pkill`s `aplay`/`espeak-ng` outright, for "stop
literally everything right now."

**Detour: looked at Arduino's own neural TTS brick instead of espeak-ng.**
Found `arduino.app_bricks.tts.TextToSpeech` (piper-tts/melo-tts, way better
voice quality) already importable inside our container — but instantiating
it failed trying to reach a companion service (`audio-analytics-runner`,
from `requires_services: ["arduino:genie_audio"]` in its `brick_config.yaml`)
that isn't running, since `arduino:tts` isn't declared in our `app.yaml`'s
`bricks: []`. Chased it further by checking Arduino's own model manifest
(`models/models-list.yaml` in [arduino/app-bricks-py](
https://github.com/arduino/app-bricks-py)) — every published TTS model
(`melo-tts-en/es/zh`, `pipertts_en/de/it`) is `supported_boards:
["ventunoq"]` only, compiled for that board's Qualcomm QCS8275 NPU. No
`unoq` variant exists at all — genuine hardware dead end, not a config gap.
`espeak-ng` stays the real answer here.

Also confirmed, while poking around the same brick system, that
`arduino.app_peripherals.speaker.Speaker.play_wav()` plays a WAV file
directly from Python with zero subprocess/PATH involved — worth switching
`sounds.py`'s effects/siren/AusAlert playback to that instead of shelling
out to `aplay`, as a follow-up (not done yet).

**Finally got espeak-ng installed.** `apt-get install -y espeak-ng` inside
the container failed with unmet dependencies (`libegl1`/`libgbm1` — an
unrelated pre-existing broken mesa/graphics dependency chain in the base
image that any real dependency resolution surfaces). Fix was:

```sh
ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get update'
ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get -y --fix-broken install'
ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get install -y espeak-ng'
```

(`-u root` because `docker exec` otherwise runs as the container's non-root
default user, which can't write `/var/lib/apt/lists/partial`.) Confirmed
working end-to-end afterwards via the real deployed API — effects, siren,
AusAlert, announcements, custom TTS, and volume all returned `{"ok": true}`
hitting `http://localhost:8080/...` directly on the board.

## Fri 31 Jul 2026

looking at ways to balance the platform. A bit inspired by a train pantogram

- train like pantograms
  - [https://mostwiedzy.pl/en/open-research-data/measurements-of-raising-of-160ec-pantograph-type,521110746546931-0](
    https://mostwiedzy.pl/en/open-research-data/measurements-of-raising-of-160ec-pantograph-type,521110746546931-0)
  - [https://www.sciencedirect.com/topics/engineering/pantograph](
    https://www.sciencedirect.com/topics/engineering/pantograph)

- paper on autonomous dog legs and pantograms
  - [https://www.researchgate.net/publication/381669721_A_Review_of_Quadruped_Robots_Structure_Control_and_Autonomous_Motion](
    https://www.researchgate.net/publication/381669721_A_Review_of_Quadruped_Robots_Structure_Control_and_Autonomous_Motion)

- and there is a similarity to the Wavego, 12 DOF Bionic Dog-like Robot which is
  one of the prizes
  - [https://www.waveshare.com/wavego.htm](
    https://www.waveshare.com/wavego.htm)
  - [https://github.com/waveshareteam/WAVEGO_Pro](
    https://github.com/waveshareteam/WAVEGO_Pro)

## Sun 26 Jul 2026

Got basic motion and web control working - forum post 1

## Mon 20 Jul 2026

### Blog setup

Blatently steel the Jekyll setup from @saramic

- [https://github.com/saramic/vape-cell-EV/commit/60733c2ceb1aca705c3f8076d91916f447fb7965](
   https://github.com/saramic/vape-cell-EV/commit/60733c2ceb1aca705c3f8076d91916f447fb7965)


```sh
mise use ruby@3.2.2
gem install jekyll bundler
jekyll new docs

cd docs

# downgrade jekyll to 3.9.5
# gem "jekyll", "~> 3.9.5" # to work with github-pages
bundle add github-pages webrick

# configure the _config.yml

# run
bundle exec jekyll serve --port 8888

# open
http://127.0.0.1:8888/vape-cell-EV/
```
