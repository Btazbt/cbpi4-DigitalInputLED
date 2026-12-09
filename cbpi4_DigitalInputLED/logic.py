"""Pure helpers for the digital input: debounce, polarity, and actor decisions.

Nothing in this module touches GPIO or CraftBeerPi, so the behavior can be
tested on any machine.
"""

from __future__ import annotations


def logical_value(raw_high: bool, inverted: bool) -> int:
    """Map a pin level to the sensor value 1 or 0.

    ``inverted`` is active-low: a low pin reports 1.
    """
    active = (not raw_high) if inverted else bool(raw_high)
    return 1 if active else 0


def desired_actor_on(sensor_value: int, invert_actor: bool) -> bool:
    """Return whether the linked actor should be on for this sensor value."""
    on = int(sensor_value) == 1
    if invert_actor:
        on = not on
    return on


def as_yes(value, default: bool = False) -> bool:
    """Interpret a CraftBeerPi Yes/No property."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"yes", "true", "1", "on"}:
        return True
    if text in {"no", "false", "0", "off"}:
        return False
    return default


def as_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def clean_id(value) -> str | None:
    """Return an actor id, or None when the property is blank."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() == "none":
        return None
    return text


def normalize_pull(value) -> str:
    """Return ``up``, ``down``, or ``off``."""
    text = str(value or "off").strip().lower().replace("_", "").replace("-", "")
    if text in {"up", "pullup", "pudup"}:
        return "up"
    if text in {"down", "pulldown", "puddown"}:
        return "down"
    return "off"


def parse_pin(value) -> int | None:
    """Parse a BCM pin. Blank is None. Out of range or junk raises ValueError."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() == "none":
        return None
    pin = int(text)
    if pin < 0 or pin > 27:
        raise ValueError(f"BCM pin {pin} is outside 0-27")
    return pin


class Debouncer:
    """Accept a sample only after it has held for ``debounce_s`` seconds.

    A sample that flips back inside the window leaves the previous accepted
    value in place. ``debounce_s`` of 0 accepts every sample immediately.
    :meth:`push` returns None until the first sample has been accepted.
    """

    def __init__(self, debounce_s: float):
        if debounce_s < 0:
            raise ValueError("debounce must be >= 0")
        self.debounce_s = float(debounce_s)
        self.accepted: int | None = None
        self._candidate: int | None = None
        self._candidate_since: float | None = None

    def push(self, sample: int, now: float) -> int | None:
        sample = 1 if int(sample) else 0
        if self.debounce_s == 0:
            self.accepted = sample
            self._candidate = sample
            self._candidate_since = now
            return self.accepted
        if sample != self._candidate:
            self._candidate = sample
            self._candidate_since = now
            return self.accepted
        # 1 µs of slack covers binary float error on millisecond boundaries
        # such as 0.30 - 0.20 compared with a 0.10 window.
        if (
            self._candidate_since is not None
            and (now - self._candidate_since) + 1e-6 >= self.debounce_s
        ):
            self.accepted = sample
        return self.accepted
