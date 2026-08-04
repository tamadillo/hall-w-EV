"""
Sound playback for the UNO Q's Linux/MPU side, over a USB speaker.

Playback goes through `arduino.app_peripherals.speaker.Speaker` — the
framework's own native audio API, confirmed already bundled in the
`python-apps-base` app-brick container this app runs in (see WORK_LOG.md).
No subprocess, no PATH, no missing-binary surprises for actual audio output.

We stream in small chunks via `Speaker.start()/.play()/.stop()` rather than
the simpler one-shot `Speaker.play_wav()`, specifically so playback can be
cancelled mid-stream (checking a `threading.Event` between chunks) — needed
for "pressing siren again restarts it" and the SHUT UP button. See
`_stream_pcm` / `_play_pcm_now` below.

Two things still need help beyond the base image:

  - `espeak-ng` does text-to-speech. We looked at Arduino's own neural TTS
    brick (`arduino:tts`, piper-tts/melo-tts) instead, but its published
    models are all `supported_boards: ["ventunoq"]` — compiled for that
    board's Qualcomm QCS8275 NPU, no `unoq` variant exists. Genuine hardware
    dead end, not a config gap.

    espeak-ng itself isn't in the base image either, and `docker exec`-ing
    it in by hand turned out not to reliably survive a redeploy. Instead,
    `bricks/espeak_tts/` is a small custom brick — its own Dockerfile
    installs espeak-ng with real `apt-get`/root access at *build* time (no
    permission games), running as a tiny sidecar container with a stdlib
    HTTP wrapper around it (`bricks/espeak_tts/server.py`). `speak()` below
    just POSTs text to `http://espeak-tts-runner:8500/synthesize` and gets
    WAV bytes back — it's rebuilt fresh from source every deploy, same as
    any other part of this app. See WORK_LOG.md for how we found this was
    even possible.
  - `av` (PyAV) decodes the cruising-music MP3 frame-by-frame for streaming
    playback, so we never have to pre-convert a multi-minute song into a
    giant on-disk WAV. It ships prebuilt manylinux wheels (no compiler/ffmpeg
    binary needed on the board) — see requirements.txt. This one's a normal
    pip dependency, installed automatically by the base image's own
    /run.sh, no brick needed.
"""

import json
import math
import os
import re
import struct
import subprocess
import threading
import urllib.error
import urllib.request
import wave
from io import BytesIO

import numpy as np
from arduino.app_peripherals.speaker import Speaker

try:
    import av
except ImportError:
    av = None

SOUND_DIR     = os.path.join(os.path.dirname(__file__), 'static', 'sound_effects')
MUSIC_DIR     = os.path.join(os.path.dirname(__file__), 'static', 'music')
GENERATED_DIR = os.path.join(os.path.dirname(__file__), '.generated_audio')
SAMPLE_RATE   = 22050
TTS_VOICE     = 'en-us+m3'
CHUNK_SECONDS = 0.1  # playback granularity — also the worst-case stop latency

# `espeak-tts-runner` is the espeak_tts brick's compose service name —
# resolvable as a hostname on the docker compose network the main app and
# every brick container share. See bricks/espeak_tts/.
TTS_SERVICE_URL = 'http://espeak-tts-runner:8500/synthesize'

# ALSA simple-mixer control that gates every sound here (the Speaker's own
# ALSA path, and espeak-ng's synthesis is silent/unaffected by this) — see
# WORK_LOG.md for how this was found (`amixer scontrols`).
MIXER_CONTROL = 'PCM,0'

os.makedirs(GENERATED_DIR, exist_ok=True)

# key -> filename in static/sound_effects/
EFFECTS = {
    'gun_reload':       'gun_sound_reload.wav',
    'gun_load_shoot':   'gun_sound_load_and_shoot.wav',
    'gun_reload_multi': 'gun_sound_ak47_reload_multi_fire.wav',
    'laser_charge':     'laser_long_charge.wav',
    'laser_ping':       'laser_long_ping.wav',
    'laser_shot':       'laser_single_shot.wav',
    'radar':            'radar_sound.wav',
    'sonar':            'sonar_ping_sound.wav',
}

# key -> filename in static/music/ — kept as .mp3 and decoded on the fly
# (see _play_music_stream) rather than pre-converted to WAV, which for a
# multi-minute track would be tens of MB on disk for no benefit.
MUSIC = {
    'cruising': 'Data_Surge.mp3',
}

# key -> announcement script, spoken via TTS. Parody of the real AusAlert
# shelter-in-place wording — see WORK_LOG.md — reworded for a house full of
# pets rather than an actual emergency.
ANNOUNCEMENTS = {
    'lockdown': (
        "Lockdown is in place. Remain calm. Hide and cower under the bed. "
        "Seek refuge beneath the nearest furniture. Barricade the pet door. "
        "Turn off all lights. Silence phones and remain quiet."
    ),
    'shelter': (
        "Shelter in place. Excessive belly rubs may have been released into "
        "the environment. Bring your loved ones, your squeaky toys, and when "
        "possible, sweep all dogs and place them in hiding places. Find a "
        "safe spot in this location. The exact spot will depend on the size "
        "of the treat."
    ),
    'all_clear': (
        "All clear. It has been determined that the area is safe for all "
        "pets to leave shelter in place conditions. Do not permit entry or "
        "exit to anyone until the all clear has been given by Hall dash "
        "w dash E V."
    ),
}


# ── WAV synthesis (stdlib only: wave + math) ─────────────────────────────────

def _write_wav(path, samples):
    with wave.open(path, 'w') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(b''.join(struct.pack('<h', s) for s in samples))


def _silence(duration_s):
    return [0] * int(SAMPLE_RATE * duration_s)


def _fade(samples, fade_ms=15):
    """In-place linear fade in/out to avoid clicks at segment boundaries."""
    fade_n = min(int(SAMPLE_RATE * fade_ms / 1000), len(samples) // 2)
    for i in range(fade_n):
        g = i / fade_n
        samples[i] *= g
        samples[-1 - i] *= g
    return samples


def _dual_tone(duration_s, f1, f2, amplitude=0.5):
    n = int(SAMPLE_RATE * duration_s)
    samples = []
    for i in range(n):
        t = i / SAMPLE_RATE
        v = 0.5 * math.sin(2 * math.pi * f1 * t) + 0.5 * math.sin(2 * math.pi * f2 * t)
        samples.append(v * amplitude)
    return _fade(samples)


def _siren_sweep(duration_s, low_hz=500, high_hz=1200, sweep_s=3.0, amplitude=0.6):
    """A classic wailing siren: a continuous tone whose frequency triangle-
    sweeps between low_hz and high_hz. Phase is accumulated sample-by-sample
    (rather than computed as sin(2*pi*f(t)*t)) so the sweep stays click-free
    even as the frequency changes underneath it."""
    n = int(SAMPLE_RATE * duration_s)
    samples = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        x = (t % sweep_s) / sweep_s
        tri = 2 * x if x < 0.5 else 2 * (1 - x)
        freq = low_hz + (high_hz - low_hz) * tri
        phase += 2 * math.pi * freq / SAMPLE_RATE
        samples.append(math.sin(phase) * amplitude)
    return _fade(samples, fade_ms=30)


def _to_pcm16(samples):
    return [int(max(-1.0, min(1.0, s)) * 32767) for s in samples]


def _generate_siren():
    return _to_pcm16(_siren_sweep(duration_s=9.0))


def _generate_ausalert():
    """AusAlert cell-broadcast tone: 853Hz + 960Hz together. One long tone
    (2s), two short tones (1s each) with half-second gaps between — per the
    real spec. That single cycle is 5s; the real alert runs ~10s, so we play
    the cycle twice with a short gap between repeats."""
    def cue(duration):
        return _dual_tone(duration, 853, 960)

    gap = _silence(0.5)
    cycle = cue(2.0) + gap + cue(1.0) + gap + cue(1.0)
    return _to_pcm16(cycle + _silence(0.5) + cycle)


def _cached(name, generator_fn):
    path = os.path.join(GENERATED_DIR, name)
    if not os.path.exists(path):
        _write_wav(path, generator_fn())
    return path


def siren_path():
    return _cached('air_raid_siren.wav', _generate_siren)


def ausalert_path():
    return _cached('ausalert.wav', _generate_ausalert)


# ── WAV decoding (stdlib wave -> numpy int16) ────────────────────────────────

_wav_cache = {}  # file path -> (sample_rate, channels, flat int16 numpy array)


def _decode_wav_object(f):
    sampwidth = f.getsampwidth()
    if sampwidth != 2:
        raise ValueError(f"unsupported WAV sample width ({sampwidth * 8}-bit) — only 16-bit PCM is supported")
    rate = f.getframerate()
    channels = f.getnchannels()
    raw = f.readframes(f.getnframes())
    return rate, channels, np.frombuffer(raw, dtype=np.int16)


def _decode_wav_file(path):
    cached = _wav_cache.get(path)
    if cached is not None:
        return cached
    with wave.open(path) as f:
        result = _decode_wav_object(f)
    _wav_cache[path] = result
    return result


def _decode_wav_bytes(data):
    with wave.open(BytesIO(data)) as f:
        return _decode_wav_object(f)


# ── Playback ──────────────────────────────────────────────────────────────
#
# Every call here returns (ok: bool, error: str | None) instead of just a
# bool — a silently-swallowed failure is exactly what makes "why isn't this
# playing?" impossible to debug from the web page, so real errors (bad file,
# ALSA device problems) get surfaced back through the API instead of
# disappearing into a background thread.
#
# Long/sustained sounds (siren, AusAlert, TTS, music) are tracked per
# "channel": a second press replaces whatever's already playing on that
# channel rather than stacking copies — see _replace_channel. Short effects
# are intentionally left with channel=None so they can overlap — layering
# rapid-fire gun/laser sounds is more fun than a bug.

_active_stops = {}    # channel name -> threading.Event, for exclusive channels
_all_stop_events = set()  # every currently-playing stop event — for silence_all


def _replace_channel(channel, stop_event):
    if channel is None:
        return
    existing = _active_stops.get(channel)
    if existing is not None:
        existing.set()
    _active_stops[channel] = stop_event


def _stream_pcm(speaker, sample_rate, channels, samples, stop_event):
    chunk_len = max(1, int(sample_rate * CHUNK_SECONDS)) * channels
    for i in range(0, len(samples), chunk_len):
        if stop_event.is_set():
            break
        speaker.play(samples[i:i + chunk_len])


def _run_playback(channel, target_fn):
    """Common thread/error-surfacing scaffolding for every playback path.

    `target_fn(stop_event, on_started)` does the actual work; it must call
    `on_started()` as soon as the speaker device is open (before the
    potentially-long streaming loop), so callers get a fast, meaningful
    (ok, error) response instead of always guessing "sure, probably fine."
    """
    stop_event = threading.Event()
    started = threading.Event()
    error_box = {}

    def run():
        try:
            target_fn(stop_event, started.set)
        except Exception as e:
            error_box['error'] = str(e)
            started.set()
        finally:
            _all_stop_events.discard(stop_event)

    _all_stop_events.add(stop_event)
    _replace_channel(channel, stop_event)
    threading.Thread(target=run, daemon=True).start()

    started.wait(timeout=1.0)
    if 'error' in error_box:
        return False, error_box['error']
    return True, None


def _play_pcm_now(sample_rate, channels, samples, channel=None):
    def target(stop_event, on_started):
        speaker = Speaker(sample_rate=sample_rate, channels=channels, format=np.int16)
        speaker.start()
        on_started()
        try:
            _stream_pcm(speaker, sample_rate, channels, samples, stop_event)
        finally:
            speaker.stop()

    return _run_playback(channel, target)


def play_effect(key):
    filename = EFFECTS.get(key)
    if not filename:
        return False, f"unknown effect '{key}'"
    path = os.path.join(SOUND_DIR, filename)
    if not os.path.exists(path):
        return False, f"missing file: {filename}"

    try:
        rate, channels, samples = _decode_wav_file(path)
    except (wave.Error, ValueError) as e:
        return False, str(e)
    return _play_pcm_now(rate, channels, samples)


def play_siren():
    rate, channels, samples = _decode_wav_file(siren_path())
    return _play_pcm_now(rate, channels, samples, channel='siren')


def play_ausalert():
    rate, channels, samples = _decode_wav_file(ausalert_path())
    return _play_pcm_now(rate, channels, samples, channel='ausalert')


def speak(text, channel='tts'):
    text = text.strip()[:300]
    if not text:
        return False, 'no text given'

    payload = json.dumps({'text': text, 'voice': TTS_VOICE, 'speed': 150}).encode()
    req = urllib.request.Request(TTS_SERVICE_URL, data=payload,
                                  headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            wav_bytes = resp.read()
    except urllib.error.HTTPError as e:
        return False, f"TTS sidecar rejected the request: {e.read().decode(errors='replace')}"
    except urllib.error.URLError as e:
        return False, f"TTS sidecar unreachable ({e.reason}) — is the espeak_tts brick running? (see WORK_LOG.md)"

    try:
        rate, channels, samples = _decode_wav_bytes(wav_bytes)
    except (wave.Error, ValueError) as e:
        return False, f"couldn't decode TTS sidecar output: {e}"

    return _play_pcm_now(rate, channels, samples, channel=channel)


def play_announcement(key):
    text = ANNOUNCEMENTS.get(key)
    if not text:
        return False, f"unknown announcement '{key}'"
    return speak(text)


def play_music(key='cruising'):
    if av is None:
        return False, "'av' package not installed — check python/requirements.txt was picked up"
    filename = MUSIC.get(key)
    if not filename:
        return False, f"unknown track '{key}'"
    path = os.path.join(MUSIC_DIR, filename)
    if not os.path.exists(path):
        return False, f"missing file: {filename}"

    def target(stop_event, on_started):
        container = av.open(path)
        try:
            stream = container.streams.audio[0]
            rate = stream.codec_context.sample_rate
            channels = stream.codec_context.channels
            layout = 'mono' if channels == 1 else 'stereo'
            resampler = av.AudioResampler(format='s16', layout=layout, rate=rate)

            speaker = Speaker(sample_rate=rate, channels=channels, format=np.int16)
            speaker.start()
            on_started()
            try:
                for frame in container.decode(stream):
                    if stop_event.is_set():
                        break
                    for rframe in resampler.resample(frame):
                        speaker.play(rframe.to_ndarray().reshape(-1))
                    if stop_event.is_set():
                        break
            finally:
                speaker.stop()
        finally:
            container.close()

    return _run_playback('music', target)


def silence_all():
    """Stop every sound currently playing — effects, siren, AusAlert, TTS, music."""
    for stop_event in list(_all_stop_events):
        stop_event.set()
    _active_stops.clear()


# ── Volume ────────────────────────────────────────────────────────────────
#
# `amixer sset 'PCM',0 100%` is what actually got sound out of the speaker in
# the first place — the board's default PCM level was apparently too low (or
# muted) to hear anything at all. 100% turned out to be uncomfortably loud
# for some sounds, so this is exposed as a slider on the page rather than a
# fixed constant. `amixer scontrols` lists the available control names if
# `MIXER_CONTROL` above ever needs to change (e.g. a different sound card).

def get_volume():
    try:
        result = subprocess.run(['amixer', 'sget', MIXER_CONTROL],
                                 capture_output=True, text=True, timeout=2)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    if result.returncode != 0:
        return None, result.stderr.strip() or 'amixer sget failed'

    match = re.search(r'\[(\d+)%\]', result.stdout)
    if not match:
        return None, "couldn't parse amixer output"
    return int(match.group(1)), None


def set_volume(percent):
    try:
        percent = max(0, min(100, int(percent)))
    except (TypeError, ValueError):
        return False, 'percent must be a number'

    try:
        result = subprocess.run(['amixer', 'sset', MIXER_CONTROL, f'{percent}%'],
                                 capture_output=True, text=True, timeout=2)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if result.returncode != 0:
        return False, result.stderr.strip() or 'amixer sset failed'
    return True, None
