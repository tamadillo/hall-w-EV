# Create your RoadTest entry

## First and Last Name

Tamadillo

## Give your RoadTest a name

SkyCam on a Shoestring

## What is the Newark / Farnell / element14 order code of the product you would like to RoadTest?

`2507563`

## How do you plan to review this product

I was actually hoping to test 2 of the above mentioned Nanotec ST4118L1804-A
against some run of the mill Adafruit 324 stepper motors driven by TMC51560
SilentStepStick drivers. Mostly because Hambreros and I want to build a SkyCam
style 3 degrees of freedom cable robot. We thought it would be good to run a
stepper motor through it's paces and see if there is real value in abetter
quality, lower inductance and higher voltage stepper, in particular for things
like faster turning. So the bill of materials we are hoping for is

- Nanotec ST4118L1804-A
  - https://uk.farnell.com/nanotec/st4118l1804-a/stepper-motor-3-15vdc-1-8a/dp/2507564
  - industrial NEMA17 | 1.8°/200 steps-rev, 1.8A, 3.3mH, 0.50 N·m
  - 2 x £24.29 (~$31*) ~$62
- Adafruit 324
  - https://www.newark.com/adafruit/324/accessory-type-motor/dp/42X1365
  - budget NEMA17 | 1.8°/200 steps-rev, 0.35A
  -  $13.72 x 2 =  $27.44
- TMC5160 SilentStepStick
  - https://www.newark.com/trinamic-analog-devices/tmc5160silentstepstick/driver-board-stepper-motor-controller/dp/99AC9768
  - SPI, StallGuard2, onboard ramp generator, up to 3A/phase
  - 4 x $18.04 = $72.16

TOTAL: ~$161

### Test Procedure

#### Week 1: Unboxing & Single-Axis Bench Characterization

1. Unbox and inspect all components against datasheet spec.
2. Configure a TMC5160 over SPI — current limit, microstep resolution,
   StealthChop threshold — and document the setup process itself.
3. Single-axis bench rig, same driver, same rig, only the motor swapped: measure
   and record for both the Adafruit 324 and the Nanotec ST4118L1804-A — maximum
   no-load speed (RPM), holding torque (weighted-arm test), and current draw
   across a range of speeds.
4. Deliberately stall each motor class (blocked shaft) and record StallGuard2
   detection reliability and latency for both.

#### Week 2: Multi-Axis Synchronized Motion & Mixed-Class Test

1. Wire all 4 motor/driver pairs (2 Adafruit, 2 Nanotec) to the controller.
2. Benchmark synchronized multi-axis step timing, and specifically test whether
   the TMC5160's onboard ramp generator meaningfully reduces the real-time load
   on the host controller compared to host-generated step/dir timing.
3. Test the mixed-motor-class question directly: with two different motor specs
   sharing one synchronized move, does the current/inductance mismatch cause
   visible desync, and can per-driver SPI current-limit tuning compensate for
   it?

#### Week 3: Cable Rig Assembly & Calibration

1. Build the SkyCam-style rig: anchor points, spools direct-driven on the motor
   shafts, braided line.
2. Home each axis, calibrate each spool's effective radius, and cross-check
   tracked cable length against a physical measurement at several points across
   the rig.
3. First coordinated multi-axis move.

#### Week 4: Full Demonstration, Benchmarking & Write-up

1. Full demo: position a camera or pointer at a target across the rig's working
   volume.
2. Publish the final review with video demonstration.

### Deliverables & Timeline

| Week | Deliverable |
|---|---|
| Week 1 | Unboxing + single-axis bench comparison (speed, torque, current, StallGuard) for both motor classes |
| Week 2 | Multi-axis synchronized motion benchmark + mixed-motor-class findings |
| Week 3 | Cable rig build log + calibration results + first coordinated move |
| Week 4 | Final review: full benchmark table, demo video, updated bill of materials |

## What motivated you to select this product and want to review it?

Looking for a low cost and easy build robot solution for the upcoming VENTUNO
Q RoadTest - we looked for the simplest robot out there that could give the
"brain" part of VENTUNO Q a run for it's money. That's when we came across CDPR
- Cable driven parallel robots. All we need is 3 servos, some spools and we can
attempt to do heavy math to perform smooth motion in 3D space. Only problem was,
we don't really have the budget for any more stepper motors and the ones we have
access to are a bit slow and geared down. We started looking at what makes them
faster and it seems it comes down to **Inductance** and **Current Rating**

### Why Inductance, Current, and Speed Are the Real Buying Decision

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

So we thought we could review a stepper motor that should be faster, may be one
that hobbyists don't often use and give some comparative numbers between that
and a more hobby grade one. We would also have 4 stepper motors to be able to
build that SkyCam rig. And in the future we could task the VENTUNO Q to contorl
the speed of all motors to get smooth actuation and motion happening in 3D space

it's a big ask but we thought we would give it a go

## Email & address & phone

...

## Describe your Work Status and Testing Availability

We have University studies and school but are pretty free on weekends

## How Familiar are you with the technology

Basic Understanding

## If you have been selected as an official RoadTester in the past year, have you written and posted ALL of your RoadTest Reviews using the official RoadTest Review form?

I have never been selected before

## From the selection below, which one best describes how you will review this product?

Simple project

## Do you have the material resources (facilities, power, test equipment, electrical/electronic consumables, etc.) to adequately test this product?

Yes

## How many blogs have you authored on the element14 community?

6-10

## Have you used generative AI tools (such as Gemini, ChatGPT, Copilot, etc.) in the process of creating your test plan?

## If yes, how have you used Generative AI tools to create your review plan?


- researching robots
- researching stepper motors
- researching how to drive stepper motors faster
- overview of current and inductance on choice of stepper motor
- fine tune a doable timeline

If selected, I confirm I have the time and ability to complete the review within
sixty (60) days of receiving the product. If I experience unforeseen
difficulties in meeting this commitment, I will be in contact with element14. I
understand that failure to complete the review in this time frame may eliminate
me from consideration for future RoadTests or other programs offered by
element14 and that I will be required to return the product to element14 at my
own expense.


✅ I agree to the terms and conditions

## I confirm that my age is over 18 at the time of application.

- [✅] YES
- [ ] NO
