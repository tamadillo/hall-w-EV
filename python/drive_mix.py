def mix_drive(x, y):
    """Arcade-style mixing: x = turn (-100 left .. 100 right), y = throttle
    (-100 back .. 100 fwd). Returns (wheel1, wheel2), each clamped -100..100.

    Shared between main.py (joystick/keyboard drive) and vision.py
    (autonomous ball-chasing) so both go through the exact same mixing —
    living in its own module rather than main.py avoids a circular import
    between the two.
    """
    x = max(-100, min(100, int(x)))
    y = max(-100, min(100, int(y)))
    return max(-100, min(100, y + x)), max(-100, min(100, y - x))
