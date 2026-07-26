# Hall-w-EV

> EV that can navigate a hallway

[https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget](
https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge?ICID=DCHmain-feature-widget)

Blog [https://tamadillo.github.io/hall-w-EV/](https://tamadillo.github.io/hall-w-EV/)

## Firmware — wheel-test

`app.yaml` / `sketch/` / `python/` is the UNO Q app (deployed via
`arduino-app-cli`) driving the two continuous-rotation drive servos on the
STM32 (M33F) real-time core — Post 1 of the plan below.

On boot, the sketch blocks through a fixed sequence, 2 seconds per step:

1. Servo 1 clockwise
2. Servo 1 anti-clockwise
3. Servo 2 clockwise
4. Servo 2 anti-clockwise
5. Both servos clockwise together
6. Stop (neutral)

Wiring: servo 1 signal → D9, servo 2 signal → D10. Both servos share the
board's 5V/GND rails; for anything beyond a bench test, power them from a
separate 5V supply with a common ground, not the UNO Q's onboard regulator.

No hardware PWM is used — the arduino:zephyr core's PWM-capable pins are
fixed at 500 Hz in the board devicetree, too fast for standard 50 Hz servo
pulses. Instead `sketch/sketch.ino` bit-bangs the signal directly with
`digitalWrite` + `delayMicroseconds`, which works on any digital pin.

If a servo spins the wrong way, swap `PULSE_CW`/`PULSE_CCW` for that servo —
"clockwise" depends on wiring orientation and isn't something firmware alone
can guarantee.

Deploy with `mise run upload`, then `mise run start` (see `mise.toml` —
update the placeholder `hall-w-ev.local` hostname to the board's real mDNS
name first).
