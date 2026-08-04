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

Two things still need a real system/pip dependency:

- **`av`** (PyAV) decodes the cruising-music MP3 frame-by-frame for
  streaming playback. It ships prebuilt manylinux wheels (`python/
  requirements.txt`), so the base image's own `/run.sh` installs it
  automatically on every deploy — no manual step needed.
- **`espeak-ng`** does text-to-speech (still the only piece using a
  subprocess — for the quick text→WAV synthesis step only; the result plays
  back through `Speaker` like everything else). This one *isn't*
  pip-installable and has to go into the running container by hand:

  ```sh
  ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get update'
  ssh pollyanna 'docker exec -u root hall-w-ev-main-1 apt-get install -y espeak-ng'
  ```

  `-u root` is required — `docker exec` otherwise runs as the container's
  default (non-root) user, which can't write `/var/lib/apt/lists/partial`.
  The base image also ships with an already-broken mesa/graphics dependency
  chain (unrelated to audio) that surfaces the first time `apt-get install`
  does a real dependency resolution — if you see `Unmet dependencies`
  mentioning `libegl1`/`libgbm1`, run `apt-get -y --fix-broken install`
  first, then retry the espeak-ng install.

  This survived a full `mise run upload` + `arduino-app-cli app restart` in
  testing (even though that recreated the container), so it may be more
  durable than we first assumed — but don't rely on it. If TTS ever silently
  stops working after a redeploy, this is the first thing to re-run.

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
