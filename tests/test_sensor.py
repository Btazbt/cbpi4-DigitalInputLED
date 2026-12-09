"""Sensor behavior with a mocked CraftBeerPi core and a scripted GPIO line."""

import asyncio
import logging

import pytest

from cbpi4_DigitalInputLED import setup
from cbpi4_DigitalInputLED.sensor import DigitalInputLED


class ScriptedLine:
    def __init__(self, levels):
        self.levels = list(levels)
        self.reads = 0
        self.closed = False

    def read(self):
        index = min(self.reads, len(self.levels) - 1)
        self.reads += 1
        return self.levels[index]

    def close(self):
        self.closed = True


class Actors:
    def __init__(self, present=True, fail=False):
        self.present = present
        self.fail = fail
        self.on_calls = []
        self.off_calls = []

    def find_by_id(self, actor_id):
        if not self.present:
            return None
        return {"id": actor_id}

    async def on(self, actor_id, power=None):
        if self.fail:
            raise RuntimeError("actor on failed")
        self.on_calls.append(actor_id)

    async def off(self, actor_id):
        if self.fail:
            raise RuntimeError("actor off failed")
        self.off_calls.append(actor_id)


def make_sensor(props, actors=None):
    if actors is None:
        actors = Actors()
    sensor = DigitalInputLED(type("Core", (), {"actor": actors})(), "sensor-1", props)
    sensor.pushes = []
    sensor.logs = []
    sensor.push_update = lambda value, mqtt=True: sensor.pushes.append(value)
    sensor.log_data = lambda value: sensor.logs.append(value)
    sensor._line = ScriptedLine([1])
    return sensor, actors


def props(**overrides):
    base = {
        "GPIO": "17",
        "Inverted": "No",
        "Pull": "Off",
        "Debounce": 0,
        "Poll Interval": 50,
        "Actor": "actor-1",
        "Invert Actor": "No",
    }
    base.update(overrides)
    return base


def test_package_can_be_imported_without_gpio():
    import sys

    import cbpi4_DigitalInputLED

    assert cbpi4_DigitalInputLED.__name__.startswith("cbpi")
    assert len(cbpi4_DigitalInputLED.__name__) > 4
    assert "RPi.GPIO" not in sys.modules


def test_setup_registers_the_sensor_type():
    core = type("Core", (), {})()
    core.plugin = type("Plugin", (), {})()
    recorded = {}

    def register(name, cls):
        recorded["name"] = name
        recorded["cls"] = cls

    core.plugin.register = register
    setup(core)
    assert recorded["name"] == "Digital Input LED"
    labels = [item.label for item in recorded["cls"].cbpi_parameters]
    assert labels == [
        "GPIO",
        "Inverted",
        "Pull",
        "Debounce",
        "Poll Interval",
        "Actor",
        "Invert Actor",
    ]
    gpio = recorded["cls"].cbpi_parameters[0]
    assert "17" in gpio.options
    assert "40" not in gpio.options


def test_active_high_publishes_one_and_switches_actor_once():
    async def body():
        sensor, actors = make_sensor(props())
        sensor._line = ScriptedLine([1, 1, 1])
        assert await sensor._sample(now=0.0) == 1
        assert await sensor._sample(now=1.0) == 1
        assert await sensor._sample(now=2.0) == 1
        assert sensor.pushes == [1]
        assert sensor.logs == [1]
        assert sensor.get_state() == {"value": 1}
        assert actors.on_calls == ["actor-1"]
        assert actors.off_calls == []

    asyncio.run(body())


def test_actor_toggles_only_when_the_debounced_value_changes():
    async def body():
        sensor, actors = make_sensor(props(Debounce=100))
        sensor._line = ScriptedLine([1, 1, 0, 1, 0, 0])
        assert await sensor._sample(now=0.0) is None
        assert actors.on_calls == []
        assert await sensor._sample(now=0.10) == 1
        assert actors.on_calls == ["actor-1"]
        # Glitch low, then back high, inside the debounce window.
        assert await sensor._sample(now=0.12) == 1
        assert await sensor._sample(now=0.15) == 1
        assert actors.off_calls == []
        assert actors.on_calls == ["actor-1"]
        # Held low is accepted, and the actor is switched off once.
        assert await sensor._sample(now=0.20) == 1
        assert await sensor._sample(now=0.30) == 0
        assert await sensor._sample(now=0.40) == 0
        assert actors.off_calls == ["actor-1"]
        assert actors.on_calls == ["actor-1"]
        assert sensor.pushes == [1, 0]
        assert sensor.logs == [1, 0]

    asyncio.run(body())


def test_inverted_input_and_inverted_actor():
    async def body():
        sensor, actors = make_sensor(props(Inverted="Yes", **{"Invert Actor": "Yes"}))
        sensor._line = ScriptedLine([0, 1])
        # Pin low, active-low, sensor 1. Invert Actor turns the actor off.
        assert await sensor._sample(now=0.0) == 1
        assert actors.on_calls == []
        assert actors.off_calls == ["actor-1"]
        # Pin high, active-low, sensor 0. Invert Actor turns the actor on.
        assert await sensor._sample(now=1.0) == 0
        assert actors.on_calls == ["actor-1"]
        assert actors.off_calls == ["actor-1"]

    asyncio.run(body())


def test_missing_actor_is_logged_and_does_not_stop_the_sensor(caplog):
    async def body():
        actors = Actors(present=False)
        sensor, _actors = make_sensor(props(), actors=actors)
        sensor._line = ScriptedLine([1, 0, 1])
        with caplog.at_level(logging.WARNING):
            assert await sensor._sample(now=0.0) == 1
            assert await sensor._sample(now=1.0) == 0
            assert await sensor._sample(now=2.0) == 1
        assert actors.on_calls == []
        assert actors.off_calls == []
        assert sensor.pushes == [1, 0, 1]
        warnings = [record for record in caplog.records if "actor-1" in record.message]
        assert len(warnings) == 1
        assert "missing" in warnings[0].message

        # The actor shows up later. The next sample applies the current level once.
        actors.present = True
        sensor._line = ScriptedLine([1])
        assert await sensor._sample(now=3.0) == 1
        assert actors.on_calls == ["actor-1"]

    asyncio.run(body())


def test_actor_exception_is_contained(caplog):
    async def body():
        actors = Actors(fail=True)
        sensor, _actors = make_sensor(props(), actors=actors)
        with caplog.at_level(logging.WARNING):
            assert await sensor._sample(now=0.0) == 1
            assert await sensor._sample(now=1.0) == 1
        assert sensor.pushes == [1]
        assert any("actor-1" in record.message for record in caplog.records)

    asyncio.run(body())


def test_blank_actor_does_not_call_the_actor_api():
    async def body():
        actors = Actors()
        sensor, _actors = make_sensor(props(Actor=""), actors=actors)
        await sensor._sample(now=0.0)
        assert actors.on_calls == []
        assert actors.off_calls == []
        assert sensor.value == 1

    asyncio.run(body())


def test_stop_releases_only_the_open_line():
    async def body():
        sensor, _actors = make_sensor(props())
        line = ScriptedLine([1, 1, 1, 1])
        sensor._line = line
        sensor.running = True
        sensor.poll_s = 0.01

        async def scenario():
            task = asyncio.create_task(sensor.run())
            await asyncio.sleep(0.05)
            await sensor.stop()
            await asyncio.wait_for(task, timeout=1)

        await scenario()
        assert line.closed is True
        assert sensor.running is False

    asyncio.run(body())


def test_gpio_open_failure_does_not_raise(caplog, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("no gpio chip")

    monkeypatch.setattr("cbpi4_DigitalInputLED.sensor.open_input", explode)

    async def body():
        sensor, _actors = make_sensor(props())
        sensor._line = None
        with caplog.at_level(logging.ERROR):
            await sensor.on_start()
            await sensor.on_start()
        assert sensor._line is None
        errors = [record for record in caplog.records if "could not open" in record.message]
        assert len(errors) == 1

    asyncio.run(body())


def test_poll_interval_has_a_floor():
    sensor, _actors = make_sensor(props(**{"Poll Interval": 0, "Debounce": -5}))
    assert sensor.poll_s == pytest.approx(0.01)
    assert sensor.debounce_s == 0
