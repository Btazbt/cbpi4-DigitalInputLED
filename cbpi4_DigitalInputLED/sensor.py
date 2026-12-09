"""Digital Input LED sensor.

Reads one BCM GPIO, debounces it, publishes 1 or 0, and switches a linked
actor when that value changes. A missing actor is logged and skipped.
"""

from __future__ import annotations

import asyncio
import logging
import time

from cbpi.api import CBPiSensor, Property, parameters

from .gpio_backend import open_input
from .logic import (
    Debouncer,
    as_float,
    as_yes,
    clean_id,
    desired_actor_on,
    logical_value,
    normalize_pull,
    parse_pin,
)

logger = logging.getLogger(__name__)

# BCM numbers on the 40-pin header. The same map is used on Pi 5.
_GPIO_OPTIONS = [str(number) for number in range(28)]


@parameters(
    [
        Property.Select(
            label="GPIO",
            options=_GPIO_OPTIONS,
            description="BCM number of the input. This is not the physical header pin.",
        ),
        Property.Select(
            label="Inverted",
            options=["No", "Yes"],
            description="Yes: active-low. A low pin reports sensor value 1. No: active-high.",
        ),
        Property.Select(
            label="Pull",
            options=["Off", "Up", "Down"],
            description=(
                "Internal pull resistor. Up or Down for a dry contact. "
                "Off when a divider, optocoupler, or level shifter drives the pin."
            ),
        ),
        Property.Number(
            label="Debounce",
            configurable=True,
            default_value=100,
            description=(
                "Milliseconds the new level must hold before the sensor and actor follow it."
            ),
        ),
        Property.Number(
            label="Poll Interval",
            configurable=True,
            default_value=50,
            description="Milliseconds between GPIO reads. Values below 10 are raised to 10.",
        ),
        Property.Actor(
            label="Actor",
            description=(
                "Optional actor, usually a Dummy actor, used as the dashboard indicator. "
                "The plugin switches it only when the debounced input changes."
            ),
        ),
        Property.Select(
            label="Invert Actor",
            options=["No", "Yes"],
            description="Yes: actor off when the sensor is 1, and on when the sensor is 0.",
        ),
    ]
)
class DigitalInputLED(CBPiSensor):
    """GPIO digital input mirrored to a CraftBeerPi actor."""

    def __init__(self, cbpi, id, props):
        super().__init__(cbpi, id, props)
        self.value = None
        self._published = None
        self._actor_applied = None
        self._actor_warned = None
        self._gpio_warned = False
        self._next_setup = 0.0
        self._line = None
        self.pin = None
        self.inverted = False
        self.pull = "off"
        self.debounce_s = 0.1
        self.poll_s = 0.05
        self.actor_id = None
        self.invert_actor = False
        self._debouncer = Debouncer(0.1)
        self._configure()

    def _configure(self) -> None:
        props = self.props if self.props is not None else {}
        try:
            self.pin = parse_pin(props.get("GPIO"))
        except (TypeError, ValueError) as exc:
            logger.error("Digital Input LED GPIO property is invalid: %s", exc)
            self.pin = None
        self.inverted = as_yes(props.get("Inverted", "No"))
        self.pull = normalize_pull(props.get("Pull", "Off"))
        debounce_ms = as_float(props.get("Debounce", 100), 100.0)
        self.debounce_s = max(0.0, debounce_ms / 1000.0)
        poll_ms = as_float(props.get("Poll Interval", 50), 50.0)
        self.poll_s = max(0.01, poll_ms / 1000.0)
        self.actor_id = clean_id(props.get("Actor"))
        self.invert_actor = as_yes(props.get("Invert Actor", "No"))
        self._debouncer = Debouncer(self.debounce_s)

    def get_state(self):
        return dict(value=self.value)

    def get_value(self):
        return self.value

    def get_unit(self):
        return ""

    async def on_start(self):
        await super().on_start()
        await self._ensure_line()

    async def on_stop(self):
        # Release before the base hook so a failure there cannot leave the pin claimed.
        self._release()
        await super().on_stop()

    async def stop(self):
        # The controller calls stop(), then sets running False. Release the pin
        # here as well as in on_stop so a slow poll sleep cannot leave it claimed.
        self.running = False
        self._release()
        await super().stop()

    def _release(self) -> None:
        line = self._line
        self._line = None
        if line is not None:
            line.close()

    async def _ensure_line(self) -> bool:
        if self._line is not None:
            return True
        if self.pin is None:
            if not self._gpio_warned:
                self._gpio_warned = True
                logger.error("Digital Input LED has no GPIO pin configured")
            return False
        now = time.monotonic()
        if now < self._next_setup:
            return False
        # Retry a failed open, but not on every poll, and log it once.
        self._next_setup = now + max(self.poll_s, 5.0)
        try:
            self._line = open_input(self.pin, self.pull)
        except Exception as exc:
            if not self._gpio_warned:
                self._gpio_warned = True
                logger.error("Digital Input LED could not open BCM %s: %s", self.pin, exc)
            return False
        self._gpio_warned = False
        return True

    async def _sample(self, now: float | None = None):
        """Read once, publish on change, and switch the actor if needed."""
        if self._line is None:
            return None
        try:
            raw_high = bool(self._line.read())
        except Exception:
            logger.warning("Digital Input LED failed to read BCM %s", self.pin, exc_info=True)
            return None
        if now is None:
            now = time.monotonic()
        stable = self._debouncer.push(logical_value(raw_high, self.inverted), now)
        if stable is None:
            return None
        if stable != self._published:
            self.value = stable
            self._publish(stable)
            self._published = stable
            logger.info("Digital Input LED BCM %s = %s", self.pin, stable)
        if self.actor_id and self._actor_applied != desired_actor_on(stable, self.invert_actor):
            await self._apply_actor(stable)
        return stable

    def _publish(self, value: int) -> None:
        # CBPiSensor.push_update and log_data are synchronous. Awaiting either
        # one raises TypeError, and current cbpi then marks the sensor failed.
        try:
            self.push_update(value)
        except Exception:
            logger.warning("Digital Input LED could not push sensor %s", self.id, exc_info=True)
        try:
            self.log_data(value)
        except Exception:
            logger.warning("Digital Input LED could not log sensor %s", self.id, exc_info=True)

    async def _apply_actor(self, sensor_value: int) -> None:
        actor_id = self.actor_id
        if not actor_id:
            return
        desired = desired_actor_on(sensor_value, self.invert_actor)
        if self._actor_applied == desired:
            return
        try:
            actor = self.cbpi.actor.find_by_id(actor_id)
        except Exception as exc:
            self._warn_actor(actor_id, exc)
            return
        if actor is None:
            self._warn_actor(actor_id, "actor not found")
            return
        try:
            if desired:
                await self.cbpi.actor.on(actor_id)
            else:
                await self.cbpi.actor.off(actor_id)
        except Exception as exc:
            self._warn_actor(actor_id, exc)
            return
        self._actor_applied = desired
        self._actor_warned = None

    def _warn_actor(self, actor_id: str, detail) -> None:
        if self._actor_warned == actor_id:
            return
        self._actor_warned = actor_id
        logger.warning(
            "Linked actor %r is missing or could not be switched; "
            "the sensor will keep reporting. %s",
            actor_id,
            detail,
        )

    async def run(self):
        while self.running is True:
            try:
                await self._ensure_line()
                if self.running is not True:
                    break
                await self._sample()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Digital Input LED poll failed")
            if self.running is True:
                await asyncio.sleep(self.poll_s)
