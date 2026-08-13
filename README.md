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
/api/wheel/<1|2>`), plus a STOP ALL button. The STM32 side runs a 1-second
watchdog — if no command arrives for either wheel in that window (page
closed, wifi dropped, etc.) both wheels are forced to stop; the keyboard
control re-sends on an interval while a key is held specifically to stay
under that window.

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
