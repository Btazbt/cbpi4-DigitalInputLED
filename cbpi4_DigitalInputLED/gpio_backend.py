"""Lazy access to the RPi.GPIO API that CraftBeerPi already installs.

CraftBeerPi 4.6 and later installs exactly one provider of this API:

* Raspberry Pi 5 (BCM2712): ``rpi-lgpio``, which exposes ``RPi.GPIO``
* Raspberry Pi 4 and earlier: ``RPi.GPIO``

The two packages break each other when they are installed together, so this
plugin does not depend on either one. Import happens when a sensor starts.
Importing the package on a laptop, and the unit tests, never load it.
"""

from __future__ import annotations

import logging

from .logic import normalize_pull

logger = logging.getLogger(__name__)


class GPIOUnavailable(RuntimeError):
    """The RPi.GPIO API is not installed in this environment."""


class GPIOConfigError(RuntimeError):
    """The pin could not be configured."""


def load_gpio():
    """Import ``RPi.GPIO`` (or the rpi-lgpio module that provides it)."""
    try:
        import RPi.GPIO as gpio
    except Exception as exc:
        raise GPIOUnavailable(
            "The RPi.GPIO API is not available. On a Raspberry Pi, CraftBeerPi 4 "
            "installs it: rpi-lgpio on Pi 5, RPi.GPIO on Pi 4 and earlier. "
            "Install only the package CraftBeerPi selected for this board."
        ) from exc
    return gpio


class GPIOLine:
    """One input pin. :meth:`close` releases that pin and no others."""

    def __init__(self, gpio, pin: int):
        self._gpio = gpio
        self.pin = int(pin)
        self._closed = False

    def read(self) -> bool:
        """Return True when the pin is electrically high."""
        if self._closed:
            raise GPIOConfigError(f"BCM {self.pin} is already released")
        return bool(self._gpio.input(self.pin))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            # Channel form only. GPIO.cleanup() with no argument releases every
            # pin in the process, including actors owned by other plugins.
            self._gpio.cleanup(self.pin)
        except Exception:
            logger.warning("Could not release BCM %s", self.pin, exc_info=True)


def open_input(pin: int, pull: str, gpio=None) -> GPIOLine:
    """Configure ``pin`` (BCM) as an input and return a line that can release it."""
    if gpio is None:
        gpio = load_gpio()
    pin_n = int(pin)
    if pin_n < 0 or pin_n > 27:
        raise GPIOConfigError(f"BCM pin {pin_n} is outside 0-27")

    mode = gpio.getmode()
    if mode is None:
        gpio.setmode(gpio.BCM)
    elif mode != gpio.BCM:
        raise GPIOConfigError(
            "GPIO numbering is already set to something other than BCM. "
            "CraftBeerPi addresses pins by BCM number. Restart cbpi so this "
            "process can claim BCM mode."
        )

    pull_key = normalize_pull(pull)
    pud = {"up": gpio.PUD_UP, "down": gpio.PUD_DOWN, "off": gpio.PUD_OFF}[pull_key]
    gpio.setup(pin_n, gpio.IN, pull_up_down=pud)
    logger.info("Digital Input LED opened BCM %s pull %s", pin_n, pull_key)
    return GPIOLine(gpio, pin_n)
