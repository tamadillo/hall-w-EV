# Hall-w-EV

> EV that can navigate a hallway

[https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget](
https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget)

Blog [https://tamadillo.github.io/hall-w-EV/](https://tamadillo.github.io/hall-w-EV/)

## Firmware — wheel control

`app.yaml` / `sketch/` / `python/` is the UNO Q app (deployed via
`arduino-app-cli`) driving the two continuous-rotation drive servos on the
STM32 (M33F) real-time core — Post 1 of the plan below.

The Python side serves a web page (default port 8080) with a joystick-style
vertical slider per wheel: drag up for forward, down for backward, release
to spring back to stop, plus a STOP ALL button. Each slider posts a speed
(-100..100) to the Flask app, which relays it to the STM32 over the Bridge
RPC. The STM32 side runs a 1-second watchdog — if no command arrives for
either wheel in that window (page closed, wifi dropped, etc.) both wheels
are forced to stop.

Wiring: wheel 1 servo signal → D9, wheel 2 servo signal → D10. Both servos
share the board's 5V/GND rails; for anything beyond a bench test, power them
from a separate 5V supply with a common ground, not the UNO Q's onboard
regulator.

No hardware PWM is used — the arduino:zephyr core's PWM-capable pins are
fixed at 500 Hz in the board devicetree, too fast for standard 50 Hz servo
pulses. Instead `sketch/sketch.ino` bit-bangs the signal directly with
`digitalWrite` + `delayMicroseconds`, which works on any digital pin.

If a wheel spins the wrong way, swap `PULSE_FWD`/`PULSE_BACK` in
`sketch/sketch.ino` for that wheel — "forward" depends on wiring orientation
and isn't something firmware alone can guarantee.

Deploy with `mise run upload`, then `mise run start` (see `mise.toml` —
update the placeholder `hall-w-ev.local` hostname to the board's real mDNS
name first).

## Sound system

The same web page also has a soundboard, played through a USB speaker on the
UNO Q's **Linux side** (`python/sounds.py`), not the STM32 — sound and motor
control are independent. It covers:

- The pre-recorded effects in `python/static/sound_effects/` (laser/gun/radar
  sounds), played via `aplay`.
- A synthesized air-raid siren (a phase-continuous frequency sweep) and an
  AusAlert-style dual-tone cue (853Hz + 960Hz, matching the real cell-broadcast
  spec — see `WORK_LOG.md`), both generated once as WAV with nothing but the
  Python stdlib (`wave` + `math`) and cached in `python/.generated_audio/`,
  then played via `aplay`.
- A few canned "announcements" (parody shelter-in-place scripts for a house
  full of pets, not a real emergency system) plus a free-text box, both
  spoken with `espeak-ng`, piped into `aplay`.
- A volume slider (`GET/POST /api/volume`) that adjusts the board's ALSA
  `PCM` mixer level directly — see WORK_LOG.md for why this exists.

The Python app runs inside a Docker container (`ghcr.io/arduino/app-bricks/
python-apps-base`, named `<app-folder>-main-1` — `docker ps` on the board to
confirm), which ships `aplay` by default but not `espeak-ng`. Effects were
converted from the original .mp3s to .wav specifically so `aplay` (already
present) can play them too, without needing `mpg123` as an extra system
dependency. `espeak-ng` has no such workaround — TTS genuinely needs a real
engine — so it has to be installed inside the running container by hand:

```sh
ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get update'
ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get install -y espeak-ng'
```

`-u root` is required — `docker exec` otherwise runs as the container's
default (non-root) user, which can't write `/var/lib/apt/lists/partial`. The
base image also ships with an already-broken mesa/graphics dependency chain
(unrelated to audio) that surfaces the first time `apt-get install` does a
real dependency resolution — if you see `Unmet dependencies` mentioning
`libegl1`/`libgbm1`, run `apt-get -y --fix-broken install` first, then retry
the espeak-ng install.

This survives a plain container stop/start (e.g. rebooting the board, or
`arduino-app-cli app stop` + `start`), but **not** a fresh `mise run upload`
— that appears to recreate the container from the base image, wiping
anything installed by hand. `python/main.py`'s `/run.sh` (from the base
image) only auto-installs Python packages via `requirements.txt` — there's
no equivalent hook for extra system/apt packages in this version of the
image, so re-running the `docker exec` above after every fresh upload is the
current workaround until/unless a proper mechanism turns up.

We did look into the officially-supported alternative — Arduino's own
`arduino:tts` app-brick (neural TTS via `piper-tts`/`melo-tts`, source at
[arduino/app-bricks-py](https://github.com/arduino/app-bricks-py)) — but
its published models are all `supported_boards: ["ventunoq"]`, compiled
specifically for that board's Qualcomm QCS8275 NPU. There's no `unoq`
variant published, so it's a hardware-compatibility dead end on this board,
not just a config gap. `espeak-ng` is the right call here, not a fallback.

`espeak-ng` was chosen over heavier TTS options (festival, pico2wave) for its
tiny footprint and zero model/network dependency — its flat robotic voice also
just suits a PA-system bit rather than fighting it. `sounds.py` uses the
`en-us+m3` voice variant; try `+m7` or `+f3` for other flavours.
