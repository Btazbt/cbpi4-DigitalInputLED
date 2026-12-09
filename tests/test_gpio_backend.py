"""GPIO backend tests. The RPi.GPIO module is never imported."""

import sys
from unittest.mock import MagicMock

import pytest

from cbpi4_DigitalInputLED.gpio_backend import (
    GPIOConfigError,
    GPIOUnavailable,
    load_gpio,
    open_input,
)


def _gpio(*, mode=None):
    gpio = MagicMock()
    gpio.BCM = 11
    gpio.BOARD = 10
    gpio.IN = 1
    gpio.PUD_UP = 22
    gpio.PUD_DOWN = 21
    gpio.PUD_OFF = 20
    gpio.getmode.return_value = gpio.BCM if mode is None else mode
    if mode is None:
        gpio.getmode.return_value = None
    gpio.input.return_value = 1
    return gpio


def test_importing_the_backend_does_not_import_rpi():
    sys.modules.pop("RPi", None)
    sys.modules.pop("RPi.GPIO", None)
    import cbpi4_DigitalInputLED.gpio_backend  # noqa: F401

    assert "RPi" not in sys.modules
    assert "RPi.GPIO" not in sys.modules


def test_load_gpio_reports_a_missing_library(monkeypatch):
    real_import = __import__

    def guarded(name, *args, **kwargs):
        if name == "RPi.GPIO" or name.startswith("RPi"):
            raise ImportError("not a Raspberry Pi")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", guarded)
    with pytest.raises(GPIOUnavailable):
        load_gpio()


@pytest.mark.parametrize(
    ("pull", "constant"),
    [("Up", "PUD_UP"), ("Down", "PUD_DOWN"), ("Off", "PUD_OFF")],
)
def test_open_input_selects_the_pull(pull, constant):
    gpio = _gpio()
    line = open_input(17, pull, gpio=gpio)
    gpio.setmode.assert_called_once_with(gpio.BCM)
    gpio.setup.assert_called_once_with(17, gpio.IN, pull_up_down=getattr(gpio, constant))
    assert line.read() is True
    line.close()
    gpio.cleanup.assert_called_once_with(17)
    line.close()
    gpio.cleanup.assert_called_once_with(17)


def test_open_input_leaves_an_existing_bcm_mode_alone():
    gpio = _gpio(mode=11)
    gpio.getmode.return_value = gpio.BCM
    open_input(4, "up", gpio=gpio)
    gpio.setmode.assert_not_called()


def test_open_input_refuses_board_numbering():
    gpio = _gpio(mode=10)
    gpio.getmode.return_value = gpio.BOARD
    with pytest.raises(GPIOConfigError):
        open_input(17, "off", gpio=gpio)
    gpio.setup.assert_not_called()
    gpio.cleanup.assert_not_called()


def test_cleanup_is_never_called_without_a_pin():
    gpio = _gpio()
    line = open_input(5, "down", gpio=gpio)
    line.close()
    assert gpio.cleanup.call_args.args == (5,)
    assert gpio.cleanup.call_args.args != ()
