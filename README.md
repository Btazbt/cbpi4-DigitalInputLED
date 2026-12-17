# cbpi4-DigitalInputLED

[![CI](https://github.com/Btazbt/cbpi4-DigitalInputLED/actions/workflows/ci.yml/badge.svg)](https://github.com/Btazbt/cbpi4-DigitalInputLED/actions/workflows/ci.yml)

CraftBeerPi 4 sensor that reads a digital GPIO on a Raspberry Pi and mirrors it as an on/off indicator. The sensor publishes `1` or `0`. When that debounced value changes, the plugin switches a linked actor, usually a built-in Dummy actor placed on the dashboard.

Typical use is a float switch, a pressure switch, a button, or a 0/3.3 V logic signal from other brewery equipment. The dashboard actor is the lamp. The sensor value is the record.

## Compatibility

This is a CraftBeerPi 4 plugin. It targets the current cbpi4 server (4.x, including 4.6 and 4.7 on Raspberry Pi OS Bookworm and Trixie) and the plugin API that server actually loads:

- a `CBPiSensor` subclass decorated with `@parameters` and `Property`
- an async `run()` loop started by the server
- synchronous `push_update` and `log_data`
- `setup(cbpi)` registration through `cbpi.plugin.register`
- a linked actor chosen with `Property.Actor`, then switched with `cbpi.actor.on(id)` / `cbpi.actor.off(id)`

Python 3.11 or newer is required, matching current cbpi4.

This repository is the CraftBeerPi 4 plugin. It does not contain the CraftBeerPi 3 DigitalInputLED plugin.

CraftBeerPi discovers the plugin because the installed import package is named `cbpi4_DigitalInputLED` (it starts with `cbpi`). `setup(cbpi)` registers the sensor type **Digital Input LED**. The same function is also published as the `cbpi4` entry point `DigitalInputLED`, which is what you see in the package metadata. The running server loads the package by name and calls `setup` once.

## Hardware warnings

**Raspberry Pi GPIO pins are 3.3 V only. They are not 5 V tolerant. A 5 V signal applied directly to a GPIO pin can destroy the Pi.**

The CraftBeerPi 3 plugin this replaces was often described as reading a 0/5 V signal. On a Pi, 5 V must be reduced or isolated before it reaches the header. A Pi 5 has the same rule as a Pi 4: the 40-pin GPIO is 3.3 V.

Also:

- Use the **BCM** number in the sensor settings. That is the GPIO number CraftBeerPi and this plugin program. It is a different numbering scheme from the physical pin on the header. Physical pin 11 is BCM 17. Physical pins 1 and 17 are 3.3 V power. Physical pins 2 and 4 are 5 V power. Connecting either 5 V pin to a GPIO pin is a dead Pi.
- Connect the signal ground to a Pi ground (physical pins 6, 9, 14, 20, 25, 30, 34, or 39) when you use a divider or a level shifter. The Pi and the signal source need a shared reference.
- Power the Pi from its own supply. The signal wire is a logic input, not a power source.
- Check the wiring before you apply power. Swapping the two resistors in a divider puts 5 V on the GPIO pin.

### Voltage divider (5 V down to the GPIO)

A resistor divider is enough when the 5 V source and the Pi already share a ground and you do not need galvanic isolation.

The pair people often copy is 10 kΩ from the signal and 20 kΩ to ground:

```text
  5 V signal source                         Raspberry Pi

        signal ----[ 10k ]----+---- GPIO BCM n
                              |
                            [ 20k ]
                              |
        GND ------------------+---- Pi GND

        Vgpio = 5 V * 20k / (10k + 20k) = 3.33 V
```

3.33 V is the Pi's own 3.3 V rail, with no margin. Prefer a divider that lands near 3.0 V. 10 kΩ from the signal and 15 kΩ to ground does that:

```text
        signal ----[ 10k ]----+---- GPIO BCM n
                              |
                            [ 15k ]
                              |
        GND ------------------+---- Pi GND

        Vgpio = 5 V * 15k / (10k + 15k) = 3.0 V
```

Set **Pull** to **Off** when the divider drives the pin. The divider already defines the voltage. Use wire that can be traced, and keep the ground wire in the same cable as the signal.

### Optocoupler (PC817), when the grounds should stay apart

A PC817 (or any similar transistor-output optocoupler) is the right choice when the 5 V equipment has its own supply, when the cable is long, or when a wiring mistake must not put 5 V on the header. The LED side and the Pi side do not share a ground.

```text
  5 V equipment                              Raspberry Pi

  signal ----[ 1k ]---- pin 1 anode     pin 4 collector ----+---- GPIO BCM n
                                                            |
  signal GND ----------- pin 2 cathode  pin 3 emitter ------+---- Pi GND
                                                            |
                                           Pi 3.3 V ----[ 10k ]
```

PC817 pins: 1 anode, 2 cathode, 3 emitter, 4 collector. The 1 kΩ resistor limits LED current to a few milliamps. The 10 kΩ resistor pulls the GPIO up to 3.3 V. When the 5 V signal lights the LED, the transistor pulls the GPIO low.

That circuit is active-low. Set **Inverted** to **Yes** so a driven input reports sensor value `1` and turns the dashboard actor on. Set **Pull** to **Off**. The 10 kΩ resistor is the pull-up.

### Level shifter

A MOSFET level shifter (the common BSS138 boards) or a 5 V to 3.3 V logic IC such as a 74LVC245 can be used when you want a non-inverting signal and a shared ground:

```text
  5 V signal ---- HV input          LV output ---- GPIO BCM n
  5 V supply ---- HV rail
  Pi 3.3 V   ---- LV rail
  signal GND and Pi GND tied together
```

The GPIO sees only the LV side. The HV side is powered from the 5 V equipment, or from the Pi's 5 V pin if you have already tied the grounds and you understand that this connection is power, not a GPIO.

### Debounce and noise

- A mechanical contact bounces for a few milliseconds. The default **Debounce** of 100 ms waits until the new level has held that long. Raise it if the indicator flickers. Lower it if you need a faster response.
- **Pull** = **Up** or **Down** is for a dry contact (a switch to ground, or a switch to 3.3 V). **Pull** = **Off** is for a divider, optocoupler, or level shifter that already drives the pin. A pin with the pull turned off and nothing connected floats, and the actor will chatter.
- The internal pull is weak (about 50 kΩ). It will not protect a GPIO from 5 V, and it will not win against a stiff external driver.
- Long wires pick up noise. Keep them short, run the signal next to a ground wire, and raise the debounce if the indicator flickers when a pump or heater switches.
- **Poll Interval** is how often the pin is read (default 50 ms, minimum 10 ms). A pulse shorter than the poll interval can be missed. Debounce then requires the new level to still be there on later reads.

## GPIO library

The plugin speaks the `RPi.GPIO` API (`setmode(BCM)`, `setup`, `input`, `cleanup(pin)`) and imports it only when a sensor starts. That is the API current CraftBeerPi plugins use, and it is the API current cbpi4 installs for you:

| Board | Package cbpi4 installs | What `import RPi.GPIO` loads |
| --- | --- | --- |
| Raspberry Pi 5 | `rpi-lgpio` | the `RPi.GPIO`-compatible module provided by `rpi-lgpio` (lgpio underneath) |
| Raspberry Pi 4 and earlier | `RPi.GPIO` | the original `RPi.GPIO` extension |

`RPi.GPIO` itself does not work on Pi 5. `rpi-lgpio` does, including on current Raspberry Pi OS, and it is a drop-in for the calls this plugin makes. cbpi 4.6 and later picks one of the two packages from the board it is running on. Installing the other one next to it breaks GPIO for cbpi and for every plugin.

This plugin therefore does not depend on `RPi.GPIO`, `rpi-lgpio`, `lgpio`, or `gpiozero`. Use the provider CraftBeerPi already installed. `gpiozero` would add a second pin library beside the one cbpi actors already hold open, so it is intentionally unused.

On a laptop the import is skipped. Unit tests inject a fake GPIO object. Importing the package does not open `/dev/gpiochip0`.

## Installation

Install into the same environment that runs CraftBeerPi. On a current Bookworm or Trixie install that is the pipx environment.

PyPI is updated when a GitHub release is published. Until that first release, use the GitHub commands below.

From PyPI:

```bash
pip install cbpi4-DigitalInputLED
```

CraftBeerPi installed with pipx:

```bash
pipx inject cbpi4 cbpi4-DigitalInputLED
sudo systemctl restart craftbeerpi
```

From this GitHub repository:

```bash
pipx runpip cbpi4 install "git+https://github.com/Btazbt/cbpi4-DigitalInputLED.git"
sudo systemctl restart craftbeerpi
```

If cbpi runs in a virtualenv you activated yourself, install there instead:

```bash
python -m pip install cbpi4-DigitalInputLED
```

Or from GitHub, until the first PyPI release:

```bash
python -m pip install "git+https://github.com/Btazbt/cbpi4-DigitalInputLED.git"
```

Then restart cbpi (`cbpi start`, or the service above).

Confirm the package is visible:

```bash
cbpi plugins
```

The list should include `cbpi4-DigitalInputLED`.

`cbpi add` appears in older CraftBeerPi 4 documentation. The current cbpi4 CLI (4.6 / 4.7) has no `cbpi add` command: an installed package whose import name starts with `cbpi` is loaded on the next server start. If your older install still provides `cbpi add`, run `cbpi add cbpi4-DigitalInputLED` after the pip install and then restart.

Upgrade later with the same command. A pipx injection updates with `pipx inject cbpi4 cbpi4-DigitalInputLED --force`. Remove with `pipx uninject cbpi4 cbpi4-DigitalInputLED`, `pipx runpip cbpi4 uninstall cbpi4-DigitalInputLED`, or `python -m pip uninstall cbpi4-DigitalInputLED` in a virtualenv, and restart.

## Configuration

1. **Create the indicator actor.** In CraftBeerPi, add an actor of type **Dummy** (one of the built-in actor types). Name it something you will recognize, such as `Input LED`. Power can stay at 100. The dummy actor does not drive a pin. Its on/off state is the dashboard lamp.
2. **Put it on the dashboard.** Edit the dashboard and add that actor. The actor widget shows on when the plugin has switched it on, and off when the plugin has switched it off. That widget is the indicator.
3. **Add the sensor.** Add a sensor of type **Digital Input LED** and set:

| Property | What to set |
| --- | --- |
| GPIO | BCM number the wire is on. Example: `17` for physical pin 11. |
| Inverted | `No` for active-high (a high pin reports `1`). `Yes` for active-low, including the PC817 circuit above. |
| Pull | `Up` or `Down` for a dry contact. `Off` for a divider, optocoupler, or level shifter. |
| Debounce | Milliseconds the new level must hold. Default `100`. |
| Poll Interval | Milliseconds between reads. Default `50`. |
| Actor | The Dummy actor from step 1. Leave it empty to publish the sensor value and switch nothing. |
| Invert Actor | `No` turns the actor on when the sensor is `1`. `Yes` turns the actor off when the sensor is `1`. |

4. **Restart is not required** after saving the sensor. CraftBeerPi restarts that sensor instance. A restart is required after the pip install.

The sensor value shown by CraftBeerPi is `1` when the debounced input is active and `0` when it is not. `push_update` refreshes the UI. `log_data` writes the same value to the sensor log. Both happen when the value changes, including the first stable reading, and not on every poll.

## Usage

After the first stable reading the plugin applies the actor once. Later polls that see the same level do not call `on` or `off` again. A real change switches the actor once, in the direction selected by **Invert Actor**.

A manual toggle of the Dummy actor on the dashboard stays as you left it until the input changes again. The plugin drives the actor from the input; it does not continuously override the dashboard.

If the linked actor is deleted or its id no longer matches (the usual result of deleting it and creating a new one), the sensor logs one warning and keeps publishing `1` / `0`. It does not stop and it does not take the server down. Creating the actor again, or pointing the sensor at the new one, is picked up on a later poll without a GPIO edge. Saving the sensor also restarts it and clears the warning.

Stopping the sensor, deleting it, or shutting cbpi down releases **that** BCM pin. Other plugins' pins are left alone. `GPIO.cleanup()` with no pin is never called, because that would reset every pin in the process.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| Sensor type is missing | `cbpi plugins` does not list the package. Reinstall into the cbpi environment and restart the service. |
| Log says the RPi.GPIO API is not available | cbpi's GPIO provider is missing. On Pi 5 that is `rpi-lgpio`. On earlier boards it is `RPi.GPIO`. Install only the one cbpi selected. |
| GPIO works, then every actor and this sensor misbehaves | `RPi.GPIO` and `rpi-lgpio` are both installed. Remove the one that does not match the board. cbpi's install notes describe which one. |
| Indicator chatters | The pin is floating, or the wire is long. Set a pull for a switch, or raise **Debounce**. Confirm the ground wire exists. |
| Indicator never moves | BCM number versus physical pin. **Inverted** and **Invert Actor**. **Debounce** longer than the real pulse. **Poll Interval** longer than the pulse. The actor id no longer matches: the log names the missing id. |
| Indicator is stuck on or off while the pin is clearly the other way | Divider resistors swapped, or a 5 V source still connected. Power off and measure the GPIO pin to ground before reconnecting. It must be between 0 V and 3.3 V. |
| Sensor value updates, actor does not | **Actor** is empty, or the actor type's own `on`/`off` is failing. The sensor log line is `Digital Input LED BCM <n> = 0` or `= 1`. An actor failure is a warning that includes the actor id. |
| `RuntimeError` about GPIO mode | Another program in this process set BOARD numbering. Restart cbpi so the process can use BCM, which is what CraftBeerPi uses. |

The sensor is not a temperature sensor. Kettle logic that expects a temperature will ignore a missing or non-numeric value, and should be pointed at a temperature sensor.

## Development

```bash
python -m pip install -e ".[dev]"
ruff check .
ruff format --check .
python -m pytest
python -m pip install build twine
python -m build
python -m twine check dist/*
```

The tests mock GPIO and mock the cbpi core. They cover debounce, active-low input, actor switching on change only, a missing actor, and releasing a single pin. No Pi is required.

## License

MIT. Copyright (c) 2026 Brian C Thompson. See [LICENSE](LICENSE).
