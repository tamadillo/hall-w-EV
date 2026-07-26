#include "Arduino_RouterBridge.h"

// ── Wiring ────────────────────────────────────────────────────────────────────
#define SERVO1_PIN 9   // D9  — servo 1 signal
#define SERVO2_PIN 10  // D10 — servo 2 signal

// ── Continuous-rotation servo pulse widths (microseconds) ───────────────────────
// Standard 50Hz hobby-servo timing: ~1500us is neutral/stop, ~1000us is full
// speed one way, ~2000us is full speed the other way. Which physical
// direction "CW" ends up being depends on how the servo is wired/mounted —
// swap PULSE_CW/PULSE_CCW below if a servo spins backwards from what its
// label says.
#define PULSE_STOP 1500
#define PULSE_CW   1000
#define PULSE_CCW  2000

#define SERVO_FRAME_US 20000UL  // 50Hz frame
#define STEP_MS        2000     // duration of each step in the sequence

// The arduino:zephyr core's hardware PWM pins are fixed at 500Hz in the board
// devicetree, too fast for standard servo pulses. Bit-banging the signal with
// digitalWrite + delayMicroseconds works on any digital pin and gives us
// microsecond-accurate control of the pulse width instead.
static void servoFrame(int pin1, unsigned int pulse1Us, int pin2, unsigned int pulse2Us) {
    digitalWrite(pin1, HIGH);
    delayMicroseconds(pulse1Us);
    digitalWrite(pin1, LOW);

    digitalWrite(pin2, HIGH);
    delayMicroseconds(pulse2Us);
    digitalWrite(pin2, LOW);

    unsigned long consumed = (unsigned long)pulse1Us + (unsigned long)pulse2Us;
    if (consumed < SERVO_FRAME_US) {
        delayMicroseconds(SERVO_FRAME_US - consumed);
    }
}

static void driveFor(unsigned long ms, unsigned int pulse1Us, unsigned int pulse2Us) {
    unsigned long start = millis();
    while (millis() - start < ms) {
        servoFrame(SERVO1_PIN, pulse1Us, SERVO2_PIN, pulse2Us);
    }
}

static void runSequence() {
    Monitor.println("Servo 1: clockwise");
    driveFor(STEP_MS, PULSE_CW, PULSE_STOP);

    Monitor.println("Servo 1: anti-clockwise");
    driveFor(STEP_MS, PULSE_CCW, PULSE_STOP);

    Monitor.println("Servo 2: clockwise");
    driveFor(STEP_MS, PULSE_STOP, PULSE_CW);

    Monitor.println("Servo 2: anti-clockwise");
    driveFor(STEP_MS, PULSE_STOP, PULSE_CCW);

    Monitor.println("Both: clockwise together");
    driveFor(STEP_MS, PULSE_CW, PULSE_CW);

    Monitor.println("Stop");
    driveFor(200, PULSE_STOP, PULSE_STOP);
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

    Monitor.println("Wheel test — starting sequence");
    runSequence();
    Monitor.println("Wheel test — sequence complete");
}

void loop() {
    static uint32_t lastBlink = 0;
    if (millis() - lastBlink >= 5000) {
        digitalWrite(LED_BUILTIN, LOW);  delay(50);
        digitalWrite(LED_BUILTIN, HIGH);
        Monitor.print("heartbeat uptime=");
        Monitor.print(millis() / 1000);
        Monitor.println("s");
        lastBlink = millis();
    }
}
