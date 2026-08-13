#include "Arduino_RouterBridge.h"

// ── Wiring ────────────────────────────────────────────────────────────────────
#define SERVO1_PIN 9   // D9  — wheel 1 servo signal
#define SERVO2_PIN 10  // D10 — wheel 2 servo signal

// ── Continuous-rotation servo pulse widths (microseconds) ───────────────────────
// Standard 50Hz hobby-servo timing: ~1500us is neutral/stop, ~1000us is full
// speed one way, ~2000us is full speed the other way.
#define PULSE_STOP 1500
#define PULSE_FWD  1000
#define PULSE_BACK 2000

// Wheel 1 and wheel 2 use identical servos mounted mirrored (same board,
// opposite side), so the same pulse width spins them opposite ways —
// commanding both to +100 would otherwise drive one forward and one back.
// Flip the sign going into speedToPulseUs() for whichever wheel needs it,
// so wheel1Speed/wheel2Speed themselves stay "positive = forward" from the
// caller's point of view.
#define WHEEL1_REVERSED false
#define WHEEL2_REVERSED true

#define SERVO_FRAME_US 20000UL  // 50Hz frame

// If no command for either wheel arrives within this window (web page
// closed, wifi dropped, etc.), both wheels are forced to stop.
#define WATCHDOG_TIMEOUT_MS 1000UL

// Commanded speed, -100 (full reverse) .. 0 (stop) .. 100 (full forward).
// Written only from the Bridge-safe handlers below, read only from loop() —
// both run on the same cooperative thread (see __loopHook in
// Arduino_RouterBridge), so no locking is needed.
static int wheel1Speed = 0;
static int wheel2Speed = 0;
static unsigned long lastCommandMillis = 0;

// Motor power: false means "don't send this servo a pulse train at all" —
// stronger than commanding speed 0. Even a well-trimmed stop pulse still
// gives the servo's internal position-holding loop something to chase, which
// can leave a faint correcting buzz. No pulse at all means nothing for that
// loop to react to.
//
// Starts false on both wheels: boot/reboot/redeploy shouldn't leave a robot
// with wheels able to move before someone's actually looking at it and
// deliberately switches it on from the web page.
static bool wheel1Enabled = false;
static bool wheel2Enabled = false;

static unsigned int speedToPulseUs(int speed) {
    speed = constrain(speed, -100, 100);
    // 1500 - speed*5: speed=100 -> 1000 (PULSE_FWD), speed=-100 -> 2000 (PULSE_BACK)
    return (unsigned int)(PULSE_STOP - speed * ((PULSE_STOP - PULSE_FWD) / 100));
}

// The arduino:zephyr core's hardware PWM pins are fixed at 500Hz in the board
// devicetree, too fast for standard servo pulses. Bit-banging the signal with
// digitalWrite + delayMicroseconds works on any digital pin and gives us
// microsecond-accurate control of the pulse width instead.
static void servoFrame(int pin1, unsigned int pulse1Us, bool enable1,
                       int pin2, unsigned int pulse2Us, bool enable2) {
    unsigned long consumed = 0;

    if (enable1) {
        digitalWrite(pin1, HIGH);
        delayMicroseconds(pulse1Us);
        digitalWrite(pin1, LOW);
        consumed += pulse1Us;
    }

    if (enable2) {
        digitalWrite(pin2, HIGH);
        delayMicroseconds(pulse2Us);
        digitalWrite(pin2, LOW);
        consumed += pulse2Us;
    }

    if (consumed < SERVO_FRAME_US) {
        delayMicroseconds(SERVO_FRAME_US - consumed);
    }
}

// ── Bridge handlers ───────────────────────────────────────────────────────────
static void handle_set_wheel1(int speed) {
    wheel1Speed = constrain(speed, -100, 100);
    lastCommandMillis = millis();
}

static void handle_set_wheel2(int speed) {
    wheel2Speed = constrain(speed, -100, 100);
    lastCommandMillis = millis();
}

static void handle_stop() {
    wheel1Speed = 0;
    wheel2Speed = 0;
    lastCommandMillis = millis();
}

static void handle_set_wheel1_power(int on) {
    wheel1Enabled = (on != 0);
    wheel1Speed = 0;
}

static void handle_set_wheel2_power(int on) {
    wheel2Enabled = (on != 0);
    wheel2Speed = 0;
}

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);
    pinMode(SERVO1_PIN, OUTPUT);
    pinMode(SERVO2_PIN, OUTPUT);
    digitalWrite(SERVO1_PIN, LOW);
    digitalWrite(SERVO2_PIN, LOW);

    for (int i = 0; i < 3; i++) {
        digitalWrite(LED_BUILTIN, LOW);  delay(100);
        digitalWrite(LED_BUILTIN, HIGH); delay(100);
    }

    Bridge.begin();
    Monitor.begin();
    // Monitor output requires the arduino-app-cli monitor to be connected.
    // If you see nothing, check: arduino-app-cli app list  and  arduino-app-cli monitor

    Bridge.provide_safe("set_wheel1", handle_set_wheel1);
    Bridge.provide_safe("set_wheel2", handle_set_wheel2);
    Bridge.provide_safe("stop",       handle_stop);
    Bridge.provide_safe("set_wheel1_power", handle_set_wheel1_power);
    Bridge.provide_safe("set_wheel2_power", handle_set_wheel2_power);

    Monitor.println("Wheel control ready — waiting for commands");
}

void loop() {
    if (lastCommandMillis != 0 && millis() - lastCommandMillis > WATCHDOG_TIMEOUT_MS) {
        wheel1Speed = 0;
        wheel2Speed = 0;
    }

    servoFrame(SERVO1_PIN, speedToPulseUs(WHEEL1_REVERSED ? -wheel1Speed : wheel1Speed), wheel1Enabled,
               SERVO2_PIN, speedToPulseUs(WHEEL2_REVERSED ? -wheel2Speed : wheel2Speed), wheel2Enabled);

    static uint32_t lastBlink = 0;
    static bool blinkOn = false;
    if (millis() - lastBlink >= 5000) {
        blinkOn = !blinkOn;
        digitalWrite(LED_BUILTIN, blinkOn ? LOW : HIGH);
        Monitor.print("heartbeat wheel1="); Monitor.print(wheel1Speed);
        Monitor.print(" wheel2=");          Monitor.println(wheel2Speed);
        lastBlink = millis();
    }
}
