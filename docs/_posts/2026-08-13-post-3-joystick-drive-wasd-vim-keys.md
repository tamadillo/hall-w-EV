---
layout: post
title:  "Post 3 - Joystick control (drag it, or WASD / vim keys)"
date:   2026-08-13 18:00:00 +1000
categories: [post, web-control, ui]
---

Hi again, it's [Hambreros][github-hambreros] and [Tamadillo][github-tamadillo].
Last post the robot [learned to make noise][post-2-voice]. This one is smaller
but makes the whole thing way more fun to actually drive: a real joystick —
drag it with a mouse or thumb, or just use `WASD` / vim-style `hjkl` on a
keyboard — instead of wrestling two separate wheel sliders at once.

## What we've actually built

Since [Post 1][post-1-wheels], driving meant dragging **two** independent
vertical sliders, one per wheel — workable, but it's really a tank-mixing
problem you're doing by hand in your head every time you want to go
forward-and-slightly-left. So the control page now has:

- An on-screen joystick pad — drag the stick in any direction, let go and it
  springs back to center and stops, same "throttle stick, not a light
  switch" feel as the wheel sliders had.
- `WASD` and vim's `hjkl` both drive the same stick — whichever one you
  reach for first works, and they combine, so forward + turn gives you a
  proper diagonal instead of a hard pivot.
- The old per-wheel sliders are still there underneath, now relabeled
  "Manual Wheel Control" — occasionally useful for trimming one wheel on
  its own, but the joystick is the one you actually want to drive with.

## Keeping the mixing in one place

The tempting shortcut was to do the "turn this drag angle into two wheel
speeds" math in JavaScript and post straight to the existing
`/api/wheel/<n>` endpoint per wheel. We didn't do that — the frontend has
no business knowing how many wheels this thing has or how they're mixed.
Instead the page posts one thing, `{x, y}` (turn, throttle, both
-100..100), to a new `POST /api/drive`, and the actual arcade-mixing math
lives entirely on the Python side:

```python
def mix_drive(x, y):
    x = max(-100, min(100, int(x)))
    y = max(-100, min(100, int(y)))
    return max(-100, min(100, y + x)), max(-100, min(100, y - x))
```

One function, one place that knows `wheel1 = throttle + turn` and
`wheel2 = throttle - turn`. If we ever add a third wheel, a different
chassis, or want to curve the turn response, that's a one-function change,
not a hunt through frontend code.

## "Holding a key" isn't a real browser event

First pass: listen for `keydown`, send the drive command once. Worked for
about half a second — press `w` and the robot lurches forward, then stops
on its own even though the key's still very much held down.

Turns out `keydown` fires once per press, and after that the browser's own
key-repeat kicks in — which is inconsistent across OSes, has a noticeable
initial delay, and isn't something we should be relying on for "keep the
motor running." Worse: [Post 1][post-1-wheels] built a 1-second watchdog
into the STM32 side specifically so a dropped connection stops the wheels
instead of leaving them spinning — and a `keydown` that fires once and then
goes quiet for a while looks exactly like a dropped connection to that
watchdog.

Fix was the same pattern the wheel sliders already used for drag events,
just driven by a timer instead of input events — track which keys are
currently down in a `Set`, and re-send the current vector on a plain
interval for as long as any of them are held:

```js
setInterval(() => {
  if (keyboardDriving) drive(...keyboardVector(), false);
}, SEND_INTERVAL_MS);
```

`keydown`/`keyup` just add/remove from the set; the interval is what
actually keeps commands flowing often enough to stay ahead of the
watchdog.

## The keyup that never comes

Second gotcha, found by alt-tabbing away mid-drive without letting go of
`w` first: the robot kept driving. `keyup` only fires if the browser is
still the one listening — alt-tab, clicking outside the page, anything
that steals focus, and the browser just stops delivering key events
altogether. No `keyup`, so our held-keys set never clears.

```js
window.addEventListener('blur', () => {
  if (pressedKeys.size === 0) return;
  pressedKeys.clear();
  keyboardDriving = false;
  drive(0, 0, true);
});
```

Losing focus now stops the robot immediately instead of waiting out the
watchdog's full second — which, at "robot with wheels in a hallway," felt
like the actually-important version of this bug, not just a nice-to-have.

## What's next

The joystick makes driving nicer, but you're still driving blind — next up
is the camera, so this actually becomes the "puppy on a leash from your
phone" post the original plan promised.

## The codes

- [https://github.com/tamadillo/hall-w-EV](https://github.com/tamadillo/hall-w-EV)

— [Hambreros][github-hambreros] (and [Tamadillo][github-tamadillo])

[github-hambreros]: https://github.com/hambreros
[github-tamadillo]: https://github.com/tamadillo
[post-1-wheels]: https://community.element14.com/challenges-projects/design-challenges/ez-ev-challenge/f/forum/57131/hall-w-ev-post-1---the-wheels-are-turning-mostly
[post-2-voice]: /hall-w-EV/post/sound/docker/tts/2026/08/13/post-2-giving-the-robot-a-voice.html
