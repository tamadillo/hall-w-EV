---
layout: post
title:  "Project HALL-w-EV - Autonomous vehicle"
date:   2026-08-16 23:00:00 +1000
categories: [post, project]
---

Hi, it's [Hambreros][github-hambreros] and [Tamadillo][github-tamadillo]. We set
out to have a bit of fun creating an autonomous vehicle with not much more than
an UNO Q and a few bits of wire. There wasn't much hard core electronics in
wiring up 2 servos, but there was a bunch of code we had to figure out to make
it work.

![](/hall-w-EV/assets/hall-w-EV-header-image.jpg)

## What we set out to do

The pitch was simple: enter the [Element14 EZ-EV challenge][e14-ez-ev], build
a little robot that can drive itself down a hallway, and see how far "one
15-year-old, one 18-year-old sister filling in the official entry-age box,
and an Arduino UNO Q" could get in a few weeks. We even wrote ourselves a
five-post plan before touching a soldering iron:

1. Basic motion primitives
2. Remote control over the web (camera + WASD, "puppy on a leash")
3. Simple autonomy (line-following down the hallway with tape)
4. Expand driving (manual override on top of the autonomous line-follower)
5. Pick one: better telemetry, voice command, or corner-mapping

Reasonable plan. Didn't survive contact with the actual robot.

## What we actually built

- **[Post 1][e14-post-1-wheels] — wheels turning.** Two continuous-rotation
  servos, bit-banged PWM because the board's hardware PWM pins are locked
  to the wrong frequency, a web page with a slider per wheel, and a
  1-second no-command watchdog on the STM32 side that turned out to be the
  single most-reused idea in the whole project.

  <img src="/hall-w-EV/assets/20260726_basic_wheel_motion_via_web_clip.gif" width="640" alt="wheels are moving">

- **[Post 2][e14-post-2-voice] — a voice, a siren, and lasers.** Not
  autonomy. Sound. A whole soundboard — effects, an air-raid siren, an
  AusAlert tone, text-to-speech, cruising music — because we went looking
  for a way to stabilize the chassis with pantograph legs, gave up on that,
  and got distracted by making the thing loud instead.

  <img src="/hall-w-EV/assets/20260813_soundboard_overview.png" width="640" alt="soundboard">

- **[Post 3][e14-post-3-joystick] — one joystick instead of two sliders.**
  Drag it, or drive with WASD/vim keys, plus every bug that comes with
  actually connecting two wheels at once for the first time.

  <img src="/hall-w-EV/assets/20260813_02_joystick_controls.gif" width="640" alt="wheels are moving">

- **[Post 4][e14-post-4-camera] — eyes.** A live MJPEG camera feed, the
  "puppy on a leash" idea from the original plan, just three posts later
  than scheduled and built entirely differently than imagined.

  <img src="/hall-w-EV/assets/20260816_hall-w-EV-w-camera_clip.gif" width="640" alt="Live camera feed on the control page">

- **[Post 5][e14-post-5-chase-ball] — chasing a tennis ball.** Not the line
  down the hallway the plan called for — real on-device object detection,
  a pretrained neural network finding a "sports ball" and the robot
  driving itself towards it.

  <img src="/hall-w-EV/assets/20260816_hall-w-EV-chase-ball_clip.gif" width="640" alt="Robot autonomously driving towards a tennis ball">

Zero hallway tape was harmed in the making of this project.

## Thanks for reading

Five posts, one robot, a lot more debugging than either of us expected
going in. Whatever comes next for Hall-w-EV, it'll probably also replace
whatever we plan to do with something we didn't expect — and that's kind
of the whole point.

## The codes

- [https://github.com/tamadillo/hall-w-EV](https://github.com/tamadillo/hall-w-EV)

— [Hambreros][github-hambreros] (and [Tamadillo][github-tamadillo])

[github-hambreros]: https://github.com/hambreros
[github-tamadillo]: https://github.com/tamadillo
[e14-ez-ev]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge
[e14-post-1-wheels]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57131/hall-w-ev-post-1---the-wheels-are-turning-mostly
[e14-post-2-voice]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57173/hall-w-ev---post-2---giving-the-robot-a-voice
[e14-post-3-joystick]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57174/hall-w-ev---post-3---joystick-control
[e14-post-4-camera]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57184/hall-w-ev---post-4---giving-it-eyes
[e14-post-5-chase-ball]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57185/hall-w-ev---post-5---chase-ball
