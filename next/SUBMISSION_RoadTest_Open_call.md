# RoadTest Open Call Test Plan & Procedure

## Hobby vs. Industrial-Grade NEMA17 Stepper Motors — Finding Where the Money Actually Goes

**Project:** A bench-tested, numbers-backed comparison of a budget hobby stepper
motor against an industrial-grade one, run on the same smart driver — then
proved out in a real build: a small cable-positioned camera rig.

| | |
|---|---|
| **Product Under Test** | 2× Adafruit 324 (budget NEMA17) + 2× Nanotec ST4118L1804-A (industrial-grade NEMA17) + 4× Trinamic/Analog Devices TMC5160 SilentStepStick drivers |
| **Test Duration** | Reviewing period 11th September – 11th October 2026, per Open Call dates |
| **Primary Skills** | Embedded systems, real-time microcontroller programming, motor/driver bench characterization |
| **Personal Motivation** | Every stepper motor spec sheet lists step angle, current, and sometimes inductance — but rarely explains what those numbers actually buy you, or which one matters for a given project. We want a real, bench-tested answer instead of received wisdom. |

## 1. Project Overview

This RoadTest requests two classes of NEMA17 bipolar stepper motor — a budget
hobby unit and an industrial-grade unit — plus four identical smart stepper
drivers, so both motor classes can be tested under exactly the same driver and
current-control conditions. Same driver, same test rig, only the motor changes —
a genuine apples-to-apples comparison rather than two unrelated reviews.

After bench characterization, the motors go into a real build: a small
cable-positioned camera rig — a SkyCam in miniature — where a camera or pointer
is suspended and positioned by winding and paying out cable from several
motorized winches, rather than moved by a jointed arm. The final controller is
most likely an STM32-class board such as the Arduino UNO Q, though the exact
controller is secondary to the motor/driver comparison itself.

## 2. Why Inductance, Current, and Speed Are the Real Buying Decision

A stepper motor's usable top speed isn't really set by its step angle, or even
its "rated" torque figure — it's set by how fast the driver can force winding
current up to the commanded level on every single step. Two things govern that:
**inductance** (how strongly the winding resists a change in current — lower
inductance means current rises faster) and the **driver's available voltage
headroom** (a higher supply voltage forces current up faster regardless of
inductance, which is exactly why the driver matters as much as the motor spec).
As commanded speed increases, there's less and less time per step for current to
reach its target before the next step arrives — so torque falls off with speed,
and *how fast* it falls off is governed almost entirely by inductance.

**Current rating** is the other half of the picture: it sets the raw torque
ceiling (more current through more winding turns means more magnetic force), but
a motor built for higher current tends to carry more turns, and more turns
usually means higher inductance too. That's the classic hobbyist tradeoff hiding
inside two innocent-looking spec sheet numbers: more torque, or more speed,
rarely both, unless you're willing to raise the driver's supply voltage to
compensate.

This is why the two motors in this RoadTest are worth testing side by side
rather than assumed:

- **Adafruit 324** — 0.35A, no published inductance figure: a basic,
  standard-spec hobby winding. Cheap, and probably fine for light, slow,
  low-precision work — but we don't yet know exactly where it hits a wall.
- **Nanotec ST4118L1804-A** — 1.8A, 3.3mH, 0.50 N·m: a genuinely higher-power
  industrial winding, for roughly double the price.
- **The "dream" option, Lin Engineering 4118M-01RO** ($90.30 — more than half
  this RoadTest's entire budget on its own) — 1.7A, 3.0mH, 0.44 N·m:
  electrically very similar to the Nanotec unit, actually slightly *lower* rated
  torque, at more than three times the price. It's included here specifically
  because it's a good candidate for a finding we expect to confirm on the bench
  rather than just assert: past a certain point, more money doesn't
  automatically buy a better spec.

The output we want for the community: rather than "just buy the expensive one to
be safe," a reader should be able to look at our bench numbers and match a motor
to their actual need. Raw speed with a light load points toward lower
inductance, even at some torque cost. Genuine load-bearing work — winches, real
weight, anything under sustained tension — points toward higher current and
torque even if that costs some top speed. And a lot of light hobby projects may
not need to spend past the Adafruit-class part at all. That's the buying-guide
answer a bare spec sheet doesn't give you directly, and it's the reason all four
motors run on the *same* driver in this test — so any difference we measure is
genuinely about the motor, not a confound from mismatched driver quality.

## 3. Hardware Requested

### 3.1 This RoadTest's request

| Component | Spec | Qty | Unit cost | Total |
|---|---|---|---|---|
| [Adafruit 324](https://www.newark.com/adafruit/324/accessory-type-motor/dp/42X1365) — budget NEMA17 | 1.8°/200 steps-rev, 0.35A | 2 | $13.72 | $27.44 |
| [Nanotec ST4118L1804-A](https://uk.farnell.com/nanotec/st4118l1804-a/stepper-motor-3-15vdc-1-8a/dp/2507564) — industrial NEMA17 | 1.8°/200 steps-rev, 1.8A, 3.3mH, 0.50 N·m | 2 | £24.29 (~$31*) | ~$62 |
| [TMC5160 SilentStepStick](https://www.newark.com/trinamic-analog-devices/tmc5160silentstepstick/driver-board-stepper-motor-controller/dp/99AC9768) | SPI, StallGuard2, onboard ramp generator, up to 3A/phase | 4 | $18.04 | $72.16 |
| **Total** | | | | **~$161**, under the $175 cap — *GBP→USD is an estimate, confirm the real converted total at checkout before submitting |

### 3.2 The dream (reference only — not part of this request)

| Component | Spec | Price | Why it's not in the ask |
|---|---|---|---|
| [Lin Engineering 4118M-01RO](https://www.newark.com/lin-engineering/4118m-01ro/stepper-motor-bipolar-1-7a-24vdc/dp/16M4197) | Stepper Motor, Power Step, High Torque, Single Shaft, 42 mm, Bipolar, 1.8°, 0.44 N-m, 1.7 A | $90.30 | More than half the entire $175 cap for one motor — a genuinely excellent part, but it doesn't fit a budget built around 8 total components |

## 4. Test Procedure

### Week 1 (11–17 Sept): Unboxing & Single-Axis Bench Characterization

1. Unbox and inspect all components against datasheet spec.
2. Configure a TMC5160 over SPI — current limit, microstep resolution,
   StealthChop threshold — and document the setup process itself.
3. Single-axis bench rig, same driver, same rig, only the motor swapped: measure
   and record for both the Adafruit 324 and the Nanotec ST4118L1804-A — maximum
   no-load speed (RPM), holding torque (weighted-arm test), and current draw
   across a range of speeds.
4. Deliberately stall each motor class (blocked shaft) and record StallGuard2
   detection reliability and latency for both.

### Week 2 (18–24 Sept): Multi-Axis Synchronized Motion & Mixed-Class Test

1. Wire all 4 motor/driver pairs (2 Adafruit, 2 Nanotec) to the controller.
2. Benchmark synchronized multi-axis step timing, and specifically test whether
   the TMC5160's onboard ramp generator meaningfully reduces the real-time load
   on the host controller compared to host-generated step/dir timing.
3. Test the mixed-motor-class question directly: with two different motor specs
   sharing one synchronized move, does the current/inductance mismatch cause
   visible desync, and can per-driver SPI current-limit tuning compensate for
   it?

### Week 3 (25 Sept – 1 Oct): Cable Rig Assembly & Calibration

1. Build the SkyCam-style rig: anchor points, spools direct-driven on the motor
   shafts, braided line.
2. Home each axis, calibrate each spool's effective radius, and cross-check
   tracked cable length against a physical measurement at several points across
   the rig.
3. First coordinated multi-axis move.

### Week 4 (2–11 Oct): Full Demonstration, Benchmarking & Write-up

1. Full demo: position a camera or pointer at a target across the rig's working
   volume.
2. Compile the full benchmark table below.
3. Publish the final review with video demonstration and bill of materials.

### Benchmarks

| Benchmark | Method | What it tells a hobbyist reader |
|---|---|---|
| Max no-load speed, Adafruit vs. Nanotec | Bench RPM measurement | Direct speed-per-dollar comparison |
| Holding torque, Adafruit vs. Nanotec | Weighted-arm test | Direct torque-per-dollar comparison |
| Current draw across speed range | Bench measurement at several RPM | Where each motor's torque curve actually falls off |
| StallGuard2 detection latency, both classes | Deliberate stall, time to flag | Whether the cheaper motor still gets usable stall protection from a good driver |
| Mixed-class multi-axis sync | Bench move with both motor types running together | Whether hobbyists can mix salvaged/mismatched motors on one project without trouble |
| Cable-position tracking accuracy | Tape-measure ground truth vs. tracked position | Real-world accuracy of the final build |

## 5. Risk Register

| Risk | Likelihood | Mitigation |
|---|---|---|
| TMC5160 SPI configuration unfamiliar | Medium | Dedicated, documented setup phase in Week 1, not an afterthought |
| Total cost creeps over $175 once GBP→USD is finalized at checkout | Medium | Nanotec pricing left headroom below the cap; confirm the real converted total before submitting |
| Mixed motor classes on one synchronized rig cause desync | Medium | Directly tested in Week 2 rather than assumed either way; per-driver current-limit tuning as the fallback fix |
| Spool radius drift breaks tracked cable length over a session | Medium | Small single-layer spool, limited travel range for v1 |
| Real-time timing budget on the host controller at 4 simultaneous axes | Low | TMC5160's onboard ramp generator offloads step generation from the host; tested directly in Week 2 |

## 6. Qualifications & Relevant Experience

- Prior experience building and documenting an Arduino-based robotics project
  end to end — web control, real-time actuation, and on-device computer vision —
  for a previous Element14 challenge. [Project write-up][e14-project], including
  regular forum updates: [Post 1][e14-post-1], [Post 2][e14-post-2],
  [Post 3][e14-post-3], [Post 4][e14-post-4], [Post 5][e14-post-5]
- Comfortable with embedded C++/Python, real-time microcontroller programming,
  and bench measurement/benchmarking discipline.
- This RoadTest is a deliberately narrower, self-contained project:
  characterizing the actuator layer itself, on the bench, before it goes into
  any larger build.

## 7. Deliverables & Timeline

| Week | Deliverable |
|---|---|
| Week 1 (11–17 Sept) | Unboxing + single-axis bench comparison (speed, torque, current, StallGuard) for both motor classes |
| Week 2 (18–24 Sept) | Multi-axis synchronized motion benchmark + mixed-motor-class findings |
| Week 3 (25 Sept – 1 Oct) | Cable rig build log + calibration results + first coordinated move |
| Week 4 (2–11 Oct) | Final review: full benchmark table, demo video, updated bill of materials |

Applicant (18+, per Contest eligibility): Tamadillo, with Hambreros as project collaborator.

— Hambreros and Tamadillo

[e14-project]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/b/projects/posts/hallwev-autonomous-vehicle
[e14-post-1]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57131/hall-w-ev-post-1---the-wheels-are-turning-mostly
[e14-post-2]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57173/hall-w-ev---post-2---giving-the-robot-a-voice
[e14-post-3]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57174/hall-w-ev---post-3---joystick-control
[e14-post-4]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57184/hall-w-ev---post-4---giving-it-eyes
[e14-post-5]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57185/hall-w-ev---post-5---chase-ball
