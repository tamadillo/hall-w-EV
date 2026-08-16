# Hall-w-EV

> EV that can navigate a hallway

[https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget](
https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget)

Blog [https://tamadillo.github.io/hall-w-EV/](https://tamadillo.github.io/hall-w-EV/)

## Firmware — wheel control

`app.yaml` / `sketch/` / `python/` is the UNO Q app (deployed via
`arduino-app-cli`) driving the two continuous-rotation drive servos on the
STM32 (M33F) real-time core — Post 1 of the plan below.

The Python side serves a web page (default port 8080). The primary control
is an on-screen joystick — drag it, or drive with `WASD` / vim-style `hjkl`
(forward/back/turn) once the page has focus. The stick posts `{x, y}`
(each -100..100, turn and throttle) to `POST /api/drive`, which does the
arcade-style mixing (`wheel1 = y + x`, `wheel2 = y - x`, both clamped) and
relays the result to the STM32 over the Bridge RPC — see `mix_drive()` in
`python/main.py`. Releasing the stick or every key sends `{0, 0}` and
springs back to stop. There's also a vertical slider per wheel below the
joystick for direct manual trim (drag up for forward, down for backward,
release to spring back to stop, posting straight to `POST
/api/wheel/<1|2>`). The STM32 side runs a 1-second
watchdog — if no command arrives for either wheel in that window (page
closed, wifi dropped, etc.) both wheels are forced to stop; the keyboard
control re-sends on an interval while a key is held specifically to stay
under that window.

Each wheel also has a power toggle (⏻ MOTOR ON/OFF button next to its
slider), posting to `POST /api/wheel/<1|2>/power`. **Both wheels start
powered off** — on the STM32 (`wheel1Enabled`/`wheel2Enabled` default
`false` in `sketch/sketch.ino`) and mirrored in the page's own markup/JS
state, so a boot, reboot, or redeploy never leaves a wheel able to move
before someone's actually at the page and switches it on deliberately. Off
doesn't just command speed 0 — it stops the STM32 from sending that servo
a pulse train at all (checked in `servoFrame()`). A held stop pulse still
gives a continuous-rotation servo's internal position-holding loop
something to chase, which can leave a faint correcting buzz even when the
servo's trim pot is dialed in well; no pulse at all means nothing for that
loop to react to. This only cuts the signal line — the 5V rail is still
shared straight from the supply (see wiring note below), so it's not a
substitute for actually switching power if you need that.

Wiring: wheel 1 servo signal → D9, wheel 2 servo signal → D10. Both servos
share the board's 5V/GND rails; for anything beyond a bench test, power them
from a separate 5V supply with a common ground, not the UNO Q's onboard
regulator.

No hardware PWM is used — the arduino:zephyr core's PWM-capable pins are
fixed at 500 Hz in the board devicetree, too fast for standard 50 Hz servo
pulses. Instead `sketch/sketch.ino` bit-bangs the signal directly with
`digitalWrite` + `delayMicroseconds`, which works on any digital pin.

Both drive servos are the same part but mounted mirrored (opposite sides of
the chassis), so the same pulse width spins them opposite ways. If a wheel
spins the wrong way relative to the other, flip its `WHEEL1_REVERSED` /
`WHEEL2_REVERSED` flag in `sketch/sketch.ino` rather than touching
`PULSE_FWD`/`PULSE_BACK` (those stay shared/global) — "forward" depends on
wiring and mounting orientation and isn't something firmware alone can
guarantee up front.

Deploy with `mise run upload`, then `mise run start` (see `mise.toml` —
update the placeholder `hall-w-ev.local` hostname to the board's real mDNS
name first).

## Camera

The same web page has a live camera feed too (`python/camera.py`), from a
USB webcam on the UNO Q's **Linux side** — an `<img src="/api/camera/stream">`
pointed at a `multipart/x-mixed-replace` MJPEG stream, which browsers
render natively with no client-side video/canvas code needed. `GET
/api/camera/status` reports `{ok, error}` for the page to show a real
reason if the `<img>` fails to load (no camera plugged in, still starting
up, etc.) instead of a bare broken-image icon.

Capture goes through `arduino.app_peripherals.camera.Camera` — the
framework's unified camera abstraction (same family as the `Speaker`
peripheral the sound system uses below), so no extra brick/sidecar
container is needed, just `opencv-python-headless` in `requirements.txt`
for JPEG-encoding each frame. The camera is opened once in a background
thread at import time, since `Camera.start()`'s own connection retries can
take a while and shouldn't block the wheel/sound APIs from coming up; if
it never finds a camera, that's it until the process restarts — no
retry loop after the first failure. Also deliberately not fanning frames
out to multiple simultaneous viewers — each request to the stream route
pulls its own frames straight off the camera, which is fine for one
browser tab looking at it and would need a shared frame buffer for more.

## Autonomous: Chase Ball

The page also has a 🎾 CHASE toggle (`python/vision.py`) that drives the
robot towards a detected object with no human steering at all, using
Arduino's official `video_objectdetection` app-brick (`arduino:video_object_detection`
in `app.yaml`) — a pretrained YOLOX-Nano/COCO model running in its own
sidecar container, streaming detections back over WebSocket. This board
(`unoq`) has its own supported model variant, unlike the neural TTS brick
which was VENTUNO-only. The pretrained model's label list includes `"sports
ball"` verbatim (see Arduino's `models-list.yaml`), so a tennis ball needs
no custom training at all — just chase that stock COCO class.

`VideoObjectDetection(camera=...)` accepts an existing `Camera` instance
rather than opening its own — since `Camera` claims its physical USB device
on construction, a second independent `Camera("usb:0", ...)` for the same
webcam would fail outright. `camera.get_camera()` hands out the exact same
instance the live feed above already uses, so both features share one
connection to the one webcam instead of fighting over it.

Steering itself is plain proportional control — turn from how far the
ball's bounding-box center sits from the frame's horizontal center,
throttle from how small the box still is relative to the frame (small/far
→ drive forward, box height approaching half the frame height → ease off,
"close enough"), both going through the exact same `drive_mix.mix_drive()`
the joystick uses. But driving itself is a **pulse, not a continuous
stream**: each detection triggers one short `MOVE_DURATION_SEC` burst, an
explicit stop, then an `ASSESS_PAUSE_SEC` pause before another detection is
allowed to trigger the next move. Reacting to every single detection
message continuously (the first version of this) overshot badly —
proportional control with no braking distance just chases the ball right
past itself. The pause is enforced with a plain `time.sleep()` inside the
detection callback: `VideoObjectDetection` already debounces re-entrant
calls per label with its own internal lock (a "sports ball" detection
arriving while the handler is still running is silently skipped, not
queued), so blocking there for the move+pause duration is what turns "act
on every frame" into "act, then ignore everything until ready to decide
again" — no extra state machine needed.

No explicit "lost the ball" handling was needed: when the ball leaves the
frame, `vision.py` simply stops being called and stops sending wheel
commands — the STM32's existing 1-second no-command watchdog (the same one
that already covers a dropped wifi connection) stops the wheels on its own
moments later. While CHASE is on, the joystick/keyboard/manual sliders are
disabled client-side so nothing else fights it for control; the ⏻ MOTOR
buttons still work as an independent override regardless of what's driving.

The page also draws a box for *every* object seen recently (not just the
ball) — bright for the chase target, dull grey for everything else, both
fading out over a few seconds rather than hard-cutting the instant one
frame doesn't reconfirm them (per-frame confidence is naturally noisy —
sensor/JPEG noise shifts things enough to tip a class across the threshold
frame to frame even on a static scene). A "recently seen" chip list below
the status line shows the same thing as text. Note the pretrained model
can't be restricted to only detect balls — it's a fixed 80-class COCO head
with no class-filter option, so it always runs full inference; we just only
*act* on the "sports ball" class.

**Confirmed working against real hardware.** First real test surfaced
exactly the risk flagged below when this was still untested:
`VideoObjectDetection` is constructed on a background thread (so a
slow/absent camera can't block the wheel and sound APIs from coming up),
and the model-runner sidecar sat waiting for a connection that never came —
its `@brick.execute` loops (`camera_loop()`/`object_detection_loop()`)
were never scheduled by `App.run()`, since the brick didn't exist yet when
`App.run()` started. Fixed by just running those two loops ourselves in
plain daemon threads right after `det.start()`, bypassing that scheduling
question entirely.

## Sound system

The same web page also has a soundboard, played through a USB speaker on the
UNO Q's **Linux side** (`python/sounds.py`), not the STM32 — sound and motor
control are independent. It covers:

- The pre-recorded effects in `python/static/sound_effects/` (laser/gun/radar
  sounds).
- A synthesized air-raid siren (a phase-continuous frequency sweep) and an
  AusAlert-style dual-tone cue (853Hz + 960Hz, matching the real cell-broadcast
  spec — see `WORK_LOG.md`), both generated once as WAV with nothing but the
  Python stdlib (`wave` + `math`) and cached in `python/.generated_audio/`.
- "Cruising music" (`python/static/music/`) — decoded and streamed straight
  from the original .mp3, not pre-converted to WAV (a multi-minute song as
  WAV would be tens of MB on disk for no benefit).
- A few canned "announcements" (parody shelter-in-place scripts for a house
  full of pets, not a real emergency system) plus a free-text box, both via
  text-to-speech.
- A volume slider (`GET/POST /api/volume`) that adjusts the board's ALSA
  `PCM` mixer level directly — see WORK_LOG.md for why this exists.
- A SHUT UP button (`/api/silence`) that stops everything above at once, and
  per-sound "channels" (siren/AusAlert/TTS/music each get their own) so
  pressing one again cleanly restarts it instead of stacking copies.

All of the above (except TTS synthesis) plays through
`arduino.app_peripherals.speaker.Speaker` — the framework's own native audio
API, confirmed bundled in this app's base container
(`ghcr.io/arduino/app-bricks/python-apps-base`, container named
`<app-folder>-main-1` — `docker ps` on the board to confirm). No subprocess,
no PATH, no missing-binary surprises. We stream in small chunks via
`Speaker.start()/.play()/.stop()` rather than its simpler one-shot
`play_wav()`, specifically so playback is cancellable mid-stream (checked
against a `threading.Event` between chunks) — that's what makes the
per-channel restart-instead-of-stack behaviour and SHUT UP actually work.

Two things still need help beyond the base image:

- **`av`** (PyAV) decodes the cruising-music MP3 frame-by-frame for
  streaming playback. It ships prebuilt manylinux wheels (`python/
  requirements.txt`), so the base image's own `/run.sh` installs it
  automatically on every deploy — no manual step needed.
- **`espeak-ng`** does text-to-speech. It's genuinely not in the base image,
  and `docker exec`-ing it into the running container by hand turned out
  **not** to reliably survive a redeploy — it worked once, then silently
  disappeared again on a later restart. Manually patching a running
  container just isn't durable state.

  The actual fix: `bricks/espeak_tts/` is a small custom "brick" — its own
  `Dockerfile` installs `espeak-ng` with real root access at **build time**
  (no `docker exec -u root`/apt permission games at all), running as a tiny
  sidecar container (`hall-w-ev-espeak-tts-runner-1`) with a ~70-line
  stdlib-only HTTP server in front of it
  (`bricks/espeak_tts/server.py`). `sounds.py`'s `speak()` just POSTs text
  to `http://espeak-tts-runner:8500/synthesize` (a hostname resolvable
  because both containers share the same docker compose network — declared
  via `app.yaml`'s `bricks: [local:espeak_tts]`) and gets WAV bytes back.
  Since it's built fresh from source every deploy, exactly like the main
  app, there's nothing to "not survive" — confirmed by a full
  `arduino-app-cli app restart` (both containers recreated from scratch)
  followed immediately by a working `/api/speak` call, no manual steps.

  `mise run upload` now syncs the `bricks/` folder too — if you add another
  brick later, it'll need adding there as well.

We did look into the officially-supported alternative to espeak-ng —
Arduino's own `arduino:tts` app-brick (neural TTS via `piper-tts`/
`melo-tts`, source at
[arduino/app-bricks-py](https://github.com/arduino/app-bricks-py)) — but
its published models are all `supported_boards: ["ventunoq"]`, compiled
specifically for that board's Qualcomm QCS8275 NPU. There's no `unoq`
variant published, so it's a hardware-compatibility dead end on this board,
not just a config gap. `espeak-ng` is the right call here, not a fallback.
It was chosen over other options (festival, pico2wave) for its tiny
footprint and zero model/network dependency — its flat robotic voice also
just suits a PA-system bit rather than fighting it. `sounds.py` uses the
`en-us+m3` voice variant; try `+m7` or `+f3` for other flavours.
