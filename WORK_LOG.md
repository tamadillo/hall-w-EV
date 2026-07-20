# Work Log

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
