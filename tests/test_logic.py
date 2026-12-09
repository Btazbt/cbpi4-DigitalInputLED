"""Debounce, polarity, and actor-decision tests. No GPIO and no cbpi."""

import pytest

from cbpi4_DigitalInputLED.logic import (
    Debouncer,
    as_yes,
    clean_id,
    desired_actor_on,
    logical_value,
    normalize_pull,
    parse_pin,
)


@pytest.mark.parametrize(
    ("raw_high", "inverted", "expected"),
    [
        (True, False, 1),
        (False, False, 0),
        (True, True, 0),
        (False, True, 1),
    ],
)
def test_logical_value(raw_high, inverted, expected):
    assert logical_value(raw_high, inverted) == expected


@pytest.mark.parametrize(
    ("sensor_value", "invert_actor", "expected"),
    [
        (1, False, True),
        (0, False, False),
        (1, True, False),
        (0, True, True),
    ],
)
def test_desired_actor_on(sensor_value, invert_actor, expected):
    assert desired_actor_on(sensor_value, invert_actor) is expected


def test_zero_debounce_accepts_every_sample():
    debouncer = Debouncer(0)
    assert debouncer.push(1, 0.0) == 1
    assert debouncer.push(0, 1.0) == 0
    assert debouncer.push(0, 2.0) == 0


def test_debounce_ignores_a_glitch_and_accepts_a_held_level():
    debouncer = Debouncer(0.1)
    assert debouncer.push(1, 0.0) is None
    assert debouncer.push(1, 0.05) is None
    assert debouncer.push(1, 0.10) == 1

    # A low spike shorter than the window keeps the accepted high.
    assert debouncer.push(0, 0.12) == 1
    assert debouncer.push(1, 0.15) == 1

    # A low that holds for the full window becomes the new value.
    assert debouncer.push(0, 0.20) == 1
    assert debouncer.push(0, 0.30) == 0
    assert debouncer.push(0, 0.40) == 0


def test_debounce_rejects_negative_window():
    with pytest.raises(ValueError):
        Debouncer(-0.01)


def test_property_parsers():
    assert as_yes("Yes") is True
    assert as_yes("no") is False
    assert as_yes(None, default=True) is True
    assert clean_id("  actor-1  ") == "actor-1"
    assert clean_id("") is None
    assert clean_id("None") is None
    assert normalize_pull("Up") == "up"
    assert normalize_pull("DOWN") == "down"
    assert normalize_pull("Off") == "off"
    assert normalize_pull("none") == "off"
    assert parse_pin("17") == 17
    assert parse_pin("") is None
    with pytest.raises(ValueError):
        parse_pin("40")
    with pytest.raises(ValueError):
        parse_pin("gpio")
