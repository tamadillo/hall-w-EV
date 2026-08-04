---
layout: post
title:  "Post 2 - Giving the robot a voice (and a siren, and some lasers)"
date:   2026-08-04 20:00:00 +1000
categories: [post, sound, docker, tts]
---

Hi again, it's [Hambreros][github-hambreros]. Last post the robot learned to
roll. This post it learned to make noise — sound effects, an air raid siren,
an announcement system, and it can even talk now. Getting there was way more
of an adventure than the wheels were, mostly because the bug wasn't actually
a bug, it was a whole container I didn't know existed.

## What we've actually built

The web page now has a "Sound System" panel underneath the wheel controls:

- A grid of sci-fi sound effects (laser blasts, gun reloads, radar pings —
  you know, robot essentials)
- A big hazard-striped **Air Raid Siren** button
- An **AusAlert** button — Australia's actual emergency phone-alert tone,
  853Hz and 960Hz played together, in the real pattern (one long tone, two
  short ones)
- Text-to-speech "announcements," including a parody shelter-in-place
  script for pets ("hide and cower under the bed," "sweep all dogs and
  place them in hiding places" — don't worry, nobody's actually in danger,
  it's just funny)
- A volume slider, and a big **SHUT UP** button, because once you give a
  robot a siren you will absolutely need a way to make it stop

And most recently: cruising music, so it can play a track while it drives
around. More on why that one was trickier than it sounds in a minute.

## The case of the missing espeak-ng

Here's where it got interesting. The siren and the AusAlert tone worked
first try. Sound effects and text-to-speech? Dead silent. No errors, no
sound, nothing.

First theory: volume. Turned out to be half right — the board's speaker
volume genuinely was too low by default, and cranking it with `amixer`
fixed *some* of it. But effects and TTS still didn't work, even after that.

Second theory, once I actually looked: the programs I needed (`mpg123` for
mp3s, `espeak-ng` for the talking) just weren't installed. Fair enough, I
thought — `sudo apt-get install` them and done. Except I *did* that, and
`which mpg123` on the board clearly showed it existed. So why couldn't my
own code find it?

Turns out: the robot's Python code doesn't actually run directly on the
board's Linux. It runs *inside a Docker container* — basically a little
sealed box with its own separate copy of everything. I'd installed the
programs onto the board itself, not into the box my code was actually
running in. Two completely different places, both called "the board" if
you're not paying attention. Once I `docker exec`'d into the actual
container and installed things there instead, everything clicked into
place — almost. Even *that* had one more gotcha: the container's default
user isn't allowed to install anything (`Permission denied` on a folder
called `apt/lists/partial`, if you're curious), so it needed:

```sh
docker exec -u root hall-w-ev-main-1 apt-get install -y espeak-ng
```

`-u root` = "no really, let me actually install this." Small thing, cost me
an hour.

## Finding the good stuff

While I was down in that container digging around, I found something way
better than what I was looking for: Arduino ships their own official audio
tools baked right in — `arduino.app_peripherals.speaker.Speaker`. It's a
proper Python class for playing sound directly, no external programs
needed at all.

I got briefly excited that there might also be a *neural* text-to-speech
option built in (an actual AI voice model instead of the classic robot
monotone) — and there is one, `arduino:tts`. Got all the way to testing it
before finding out it's built specifically for a board called `ventunoq`,
which is not the board I have. Mine's a `unoq`. One extra letter, completely
different chip.

Turns out that's not a typo or an old leftover — it's a brand new board
Arduino just announced, the [VENTUNO Q][e14-ventuno-post], and it explains
the whole mystery. My UNO Q has 2GB of RAM and no AI chip. VENTUNO Q packs a
**Qualcomm Dragonwing IQ‑8275** — a proper 40 TOPS neural processor — plus
16GB of RAM, specifically so it can run real local AI: computer vision,
[offline AI assistants running local speech models][e14-ventuno-review],
that kind of thing. The neural TTS brick I found needs that NPU to run at
all, so on my board it was never going to work — not a bug, just the wrong
hardware for the job. There are a couple of overview videos from embedded
world if you want to see it in action:
[developer walkthrough][yt-ventuno-dev], [demo reel][yt-ventuno-demos].

Kind of cool to accidentally bump into next year's hardware while debugging
a sound effect. Dead end for right now though — sticking with the classic
robot voice, which honestly suits an emergency-siren robot better anyway.

Since the [TTS brick's code is public][gh-tts-brick], I went and actually
read it out of curiosity, and it turns out it does basically the same
chunk-and-check-cancelled trick I was about to build by hand, just with a
lot more going on underneath:

- It doesn't run the AI voice model in the same program at all — it makes a
  network request to a separate always-on service and streams the audio
  *back* as the model generates it, piece by piece, instead of waiting for
  the whole sentence to finish.
- Long text gets split at up to 1024 characters, cut on the last `.`/`!`/`?`
  it can find before the limit, so it doesn't chop a sentence in half —
  smarter than my "just cut it off at 300 characters and hope."
- Cancelling has to happen in *two* places: locally (stop feeding audio to
  the speaker) and remotely (tell the AI service currently mid-sentence
  over the network to actually stop generating).
- There's even a "warmup" — the instant it starts up, it quietly
  synthesizes the word "ok" to itself, just so the neural network is
  already loaded by the time you need it for real, instead of your first
  sentence being the slow one.

Kind of validating, honestly. The "cut it into pieces, check a flag between
each one" idea wasn't a hack I made up — it's the same shape of solution
the actual Arduino engineers reached for. Theirs just has a neural network
and a network request bolted on the front of it.

The `Speaker` class was the real win though. The simple way to use it plays
a whole sound start-to-finish with no way to interrupt it — fine for a short
laser blast, useless for "stop the siren right now." So instead we feed it
small chunks (a tenth of a second each) in a loop, and check "should I stop?"
between every single chunk:

```python
def _stream_pcm(speaker, sample_rate, channels, samples, stop_event):
    chunk_len = max(1, int(sample_rate * 0.1)) * channels
    for i in range(0, len(samples), chunk_len):
        if stop_event.is_set():
            break
        speaker.play(samples[i:i + chunk_len])
```

That's the whole trick behind the SHUT UP button, and behind "press the
siren again while it's already going" restarting it cleanly instead of two
sirens fighting each other.

## Making espeak-ng actually stick around

Remember that `docker exec -u root ... apt-get install espeak-ng` fix from
earlier? It worked great — for one restart. Then I rebooted the board again
and it was just gone. Turns out installing something into a running
container by hand doesn't actually stick — the container gets rebuilt from
scratch every time you redeploy, and "by hand" doesn't survive being
rebuilt. Cool, so my talking robot's voice box was actually a ticking time
bomb this whole time.

I did not want to just re-run that command forever every time I updated
the code. So: real fix time.

I remembered seeing a `brick_compose.yaml` mentioned in Arduino's own code
while I was poking around earlier, and it turns out there's a whole
[custom bricks feature][arduino-app-lab-custom-bricks] for exactly this —
you can package up your own little service, container and all, as part of
your app. Every example of it I could find online only used pre-built
images though, never a Dockerfile you write yourself, so I genuinely didn't
know if that part actually worked or if I'd be wasting an evening.

Quick test first: a throwaway folder with just a `Dockerfile` that installs
espeak-ng and then does nothing (`sleep infinity`), wired up as a brick.
Restarted the app to see what would happen.

It built the Dockerfile. For real. Docker log spam and everything, right
there in the deploy output — my own robot, building its own container
image, from a text file I wrote, installing a package with full root
access and zero permission drama, because this time it's happening at
*build* time, not sneaking in through `docker exec` afterward.

So I built the actual thing: a tiny container that does nothing but run
espeak-ng behind a dead-simple web server —

```python
# POST /synthesize {"text": "...", "voice": "en-us+m3", "speed": 150}
result = subprocess.run(
    ['espeak-ng', '--stdout', '-v', voice, '-s', speed, text],
    capture_output=True, timeout=10,
)
# ...and send result.stdout back as the response body
```

— and now the main robot code just sends it a sentence over the network
and gets a WAV file back, instead of running espeak-ng itself. Since the
whole container gets rebuilt from that same Dockerfile every single time I
deploy, there's nothing left to mysteriously vanish. Tested it properly
too — full restart, both containers rebuilt from nothing, and the robot
could talk again immediately, no manual fixing required. That's the actual
fix, not a "seems fine for now."

## Cruising music (without a 50MB file)

Last thing: I wanted the robot to play a music track while driving around
— cruising music. Obvious approach: convert the song to the same format as
the sound effects. Except the effects are only a few seconds long, and this
song is almost 5 minutes — converted the "simple" way, it would've turned a
7MB mp3 into something like 50MB sitting on the robot for no reason.

So instead of converting the whole song upfront, it gets decoded a tiny
piece at a time, right as it's needed, and each piece goes straight into the
same chunk-player from before. The song is never sitting fully unpacked in
memory or on disk, and I get to reuse all the cancel/restart logic I'd
already built.

## What's next

- **Fixing that clicking noise from last post** — still on the list
- **Camera + remote driving** — the "puppy on a leash from your phone" post
- Maybe voice command someday, using the same speech setup, just backwards

## The codes

- [https://github.com/tamadillo/hall-w-EV](https://github.com/tamadillo/hall-w-EV)

— [Hambreros][github-hambreros] (and [Tamadillo][github-tamadillo])

[github-hambreros]: https://github.com/hambreros
[github-tamadillo]: https://github.com/tamadillo
[e14-ventuno-post]: https://community.element14.com/products/arduino/b/blog/posts/arduino-ventuno
[e14-ventuno-review]: https://community.element14.com/products/roadtest/rt/roadtests/722/roadtest-open-call?CommentId=63a8ef97-9664-436f-a11a-6178ed0f25c8
[yt-ventuno-dev]: https://www.youtube.com/watch?v=gVd1qKlfCyY
[yt-ventuno-demos]: https://www.youtube.com/watch?v=5wYzlrZVPXY
[gh-tts-brick]: https://github.com/arduino/app-bricks-py/tree/main/src/arduino/app_bricks/tts
[arduino-app-lab-custom-bricks]: https://blog.arduino.cc/2026/04/29/arduino-app-lab-0-7-custom-bricks-are-here/
