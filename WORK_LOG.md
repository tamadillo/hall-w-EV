# Work Log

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
