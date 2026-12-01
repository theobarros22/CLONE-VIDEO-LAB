"""Timing for printed-paper motion on the same clock as the musical beats."""


def fold_progress(frame, start, end):
    """Progress with zero velocity and acceleration at both ends."""
    t = min(1.0, max(0.0, (frame - start) / (end - start)))
    return t**3 * (10 - 15*t + 6*t*t)
