"""CraftBeerPi 4 sensor: mirror a GPIO digital input on a dashboard actor.

CraftBeerPi discovers this plugin because the import package name starts with
``cbpi``. On startup it imports the package and calls :func:`setup`.
"""

__version__ = "0.1.0"


def setup(cbpi):
    """Register the sensor type. Called by CraftBeerPi during plugin load."""
    from .sensor import DigitalInputLED

    cbpi.plugin.register("Digital Input LED", DigitalInputLED)
