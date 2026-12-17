# Changelog

## 0.2.1 - 2026-12-17

- Publish to PyPI with GitHub Actions Trusted Publishing.
- Document `pip install` and `pipx inject cbpi4` next to the GitHub install commands.
- Plugin behavior is unchanged.

## 0.2.0 - 2026-12-16

First published release. The plugin behavior is unchanged from 0.1.0. That build was checked on a Raspberry Pi and the GPIO read, debounce, and linked-actor switching matched the 0.1.0 notes below.

- Dependency review still fails a pull request when GitHub returns a dependency diff that breaks the high-severity policy. If the dependency graph API returns 403, the job warns and continues, because the graph is turned off and cannot be enabled from CI.

## 0.1.0 - 2026-12-09

Initial CraftBeerPi 4 release.

- Sensor reads one BCM GPIO and publishes the debounced state as 1 or 0.
- Properties: GPIO, active-low input, pull up/down/off, debounce, poll interval, linked actor, invert actor.
- The linked actor is switched only when the debounced state changes.
- A missing or renamed actor is logged. The sensor keeps reporting.
- The GPIO pin is released when the sensor stops.
- The CraftBeerPi 3 DigitalInputLED plugin is not part of this repository.
