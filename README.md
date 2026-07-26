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
