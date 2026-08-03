"""
Sound playback for the UNO Q's Linux/MPU side, over a USB speaker.

Everything here shells out to small system audio tools rather than pulling in
a Python audio stack — appropriate for an embedded board:

  - `aplay` (alsa-utils) plays the effects in static/sound_effects/ *and* the
    WAV files we synthesize below (siren/AusAlert) — one playback path for
    everything, see below for why.
  - `espeak-ng` does text-to-speech, piped into `aplay` rather than talking to
    the audio device on its own (again, one playback path for everything).

This app runs inside the `python-apps-base` app-brick container (see
`docker ps` on the board — something like `ghcr.io/arduino/app-bricks/
python-apps-base`), which ships `aplay` out of the box but *not* `mpg123` or
`espeak-ng`. Its /run.sh only auto-installs Python packages (pip via
requirements.txt) — there's no equivalent hook for extra system/apt
packages, so anything beyond the base image has to be `docker exec`'d in by
hand, and (as far as we've found) does not survive a fresh redeploy. See
WORK_LOG.md for the full story.

Sound effects were originally .mp3 and played via `mpg123`, but that made
mpg123 a hard system dependency for zero benefit — they're now shipped as
.wav (converted once with ffmpeg) and played with `aplay`, which was already
guaranteed to be present. That leaves espeak-ng as the only extra system
package that still needs manual installing on the board:

  ssh pollyanna 'docker exec hall-w-ev-main-1 apt-get update && \\
                 docker exec hall-w-ev-main-1 apt-get install -y espeak-ng'

espeak-ng was picked over heavier TTS options (festival, pico2wave) because
it's tiny and has no network/model dependency — and its flat robotic voice
happens to suit a PA/"Giant Voice" announcement aesthetic rather than
fighting it. "en-us+m3" is a deeper male variant that reads a bit more like a
PA system than the default voice — try "+m7" or "+f3" for other flavours.
"""

import math
import os
import re
import shutil
import struct
import subprocess
import threading
import wave

SOUND_DIR     = os.path.join(os.path.dirname(__file__), 'static', 'sound_effects')
GENERATED_DIR = os.path.join(os.path.dirname(__file__), '.generated_audio')
SAMPLE_RATE   = 22050
TTS_VOICE     = 'en-us+m3'

# ALSA simple-mixer control that gates every sound here (everything goes out
# through aplay, one way or another) — see WORK_LOG.md for how this was
# found (`amixer scontrols`).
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


# ── Playback ──────────────────────────────────────────────────────────────
#
# Every call here returns (ok: bool, error: str | None) instead of just a
# bool — a silently-swallowed failure is exactly what makes "why isn't this
# playing?" impossible to debug from the web page, so real errors (missing
# binary, bad file, ALSA device problems) get surfaced back through the API
# instead of disappearing into a discarded subprocess.
#
# Long/sustained sounds (siren, AusAlert, TTS) are tracked per "channel": a
# second press replaces whatever's already playing on that channel rather
# than stacking copies. Short effects are intentionally left able to overlap
# — layering rapid-fire gun/laser sounds is more fun than a bug.

_active = {}  # channel name -> Popen, for exclusive channels


def _reap_later(proc):
    """Nothing else guarantees a .wait() on fire-and-forget processes (plain
    sound effects, or the espeak-ng half of a TTS pipe) — without this
    they'd sit around as zombies once they exit."""
    threading.Thread(target=proc.wait, daemon=True).start()


def _replace_channel(channel, proc):
    if channel is None:
        return
    existing = _active.get(channel)
    if existing is not None and existing.poll() is None:
        existing.terminate()
    _active[channel] = proc


def _play(cmd, channel=None):
    binary = shutil.which(cmd[0])
    if not binary:
        return False, f"'{cmd[0]}' not found on PATH — is it installed on the board?"

    try:
        proc = subprocess.Popen([binary] + cmd[1:],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except OSError as e:
        return False, str(e)

    _reap_later(proc)
    _replace_channel(channel, proc)

    # Give fast-failing commands (bad file, no audio device) a brief window
    # to surface their error instead of always reporting success.
    try:
        proc.wait(timeout=0.2)
    except subprocess.TimeoutExpired:
        return True, None  # still running — looks healthy

    if proc.returncode == 0:
        return True, None
    err = proc.stderr.read().decode(errors='replace').strip()
    return False, err or f"{cmd[0]} exited with code {proc.returncode}"


def play_effect(key):
    filename = EFFECTS.get(key)
    if not filename:
        return False, f"unknown effect '{key}'"
    path = os.path.join(SOUND_DIR, filename)
    if not os.path.exists(path):
        return False, f"missing file: {filename}"
    return _play(['aplay', '-q', path])


def play_siren():
    return _play(['aplay', '-q', siren_path()], channel='siren')


def play_ausalert():
    return _play(['aplay', '-q', ausalert_path()], channel='ausalert')


def speak(text, channel='tts'):
    text = text.strip()[:300]
    if not text:
        return False, 'no text given'

    espeak_bin = shutil.which('espeak-ng')
    aplay_bin  = shutil.which('aplay')
    if not espeak_bin:
        return False, "'espeak-ng' not found — is it installed on the board?"
    if not aplay_bin:
        return False, "'aplay' not found — is alsa-utils installed on the board?"

    # Pipe espeak-ng's WAV output into aplay explicitly, rather than letting
    # espeak-ng talk to the audio device on its own — this reuses the exact
    # playback path already confirmed working (siren/AusAlert also go
    # through aplay), instead of trusting espeak-ng's own backend selection.
    try:
        tts = subprocess.Popen([espeak_bin, '--stdout', '-v', TTS_VOICE, '-s', '150', text],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        player = subprocess.Popen([aplay_bin, '-q'], stdin=tts.stdout, stderr=subprocess.PIPE)
        tts.stdout.close()  # let `tts` receive SIGPIPE if `player` exits early
    except OSError as e:
        return False, str(e)

    _reap_later(tts)
    _replace_channel(channel, player)

    try:
        player.wait(timeout=0.3)
    except subprocess.TimeoutExpired:
        return True, None

    if player.returncode == 0:
        return True, None
    tts_err    = tts.stderr.read().decode(errors='replace').strip()
    player_err = player.stderr.read().decode(errors='replace').strip()
    return False, player_err or tts_err or f"aplay exited with code {player.returncode}"


def play_announcement(key):
    text = ANNOUNCEMENTS.get(key)
    if not text:
        return False, f"unknown announcement '{key}'"
    return speak(text)


def silence_all():
    """Stop every sound currently playing — effects, siren, AusAlert, TTS."""
    for name in ('aplay', 'espeak-ng'):
        subprocess.run(['pkill', '-x', name],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _active.clear()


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
