"""Install a stand-in for cbpi before the plugin sensor module is imported.

The real CraftBeerPi package is not required to run these tests, and it is not
installed on a development machine that has no Raspberry Pi. If cbpi is
installed, the tests use it.
"""

from __future__ import annotations

import sys
from types import ModuleType


def _install_fake_cbpi() -> None:
    try:
        from cbpi.api import CBPiSensor, Property, parameters  # noqa: F401
    except Exception:
        for name in list(sys.modules):
            if name == "cbpi" or name.startswith("cbpi."):
                del sys.modules[name]
    else:
        return

    cbpi = ModuleType("cbpi")
    api = ModuleType("cbpi.api")

    class CBPiSensor:
        def __init__(self, cbpi, id, props):
            self.cbpi = cbpi
            self.id = id
            self.props = props
            self.running = False

        def push_update(self, value, mqtt=True):
            return None

        def log_data(self, value):
            return None

        def get_state(self):
            return None

        async def on_start(self):
            return None

        async def on_stop(self):
            return None

        async def run(self):
            return None

        async def stop(self):
            self.running = False

    def parameters(items):
        def decorate(cls):
            cls.cbpi_parameters = items
            return cls

        return decorate

    class _Property:
        def __init__(self, label, description="", **kwargs):
            self.label = label
            self.description = description
            self.options = kwargs.get("options")
            self.configurable = kwargs.get("configurable", True)
            self.default_value = kwargs.get("default_value")

    class Property:
        Number = _Property
        Select = _Property
        Actor = _Property
        Text = _Property
        Sensor = _Property
        Kettle = _Property
        Fermenter = _Property

    api.CBPiSensor = CBPiSensor
    api.Property = Property
    api.parameters = parameters
    cbpi.api = api
    sys.modules["cbpi"] = cbpi
    sys.modules["cbpi.api"] = api


_install_fake_cbpi()
