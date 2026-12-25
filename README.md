# ESPHome Thread radio (ESP8266 + E72)

Build a **Thread radio** for Home Assistant's OpenThread Border Router from two cheap modules, two
resistors and a button. An old Zigbee coordinator with the same modules can work too.

An Ebyte **E72-2G4M20S1E** module (TI CC2652P) runs Thread firmware. A **WEMOS D1 mini** (ESP8266)
runs ESPHome, and connects the E72 to your network over WiFi. ESPHome also shows you how the radio
is doing, and resets it if it hangs.

```
Thread devices  ~~~  E72 (CC2652P)  ──UART──  D1 mini (ESPHome)  ~~WiFi~~  OpenThread Border Router
                     Thread radio             TCP port 6638                 + Home Assistant
```

> ⚠️ **Read before you start**
>
> - **This is an experiment, not a product.** It's been tested on one device, with one battery-powered
>   Matter lock, and only for a short time. Ours is a converted Zigbee coordinator with this circuit, so
>   nobody has built it from separate parts yet, as far as we know.
> - **A Thread radio is meant to be on a wired link.** Home Assistant warns that if a radio on the
>   network loses its connection, Thread devices can be unreachable for up to 30 minutes.
> - **Port 6638 has no password.** Anyone on the same network can control the radio, so use a network
>   that you trust.
> - Flashing erases the original firmware. **Back up both chips first.**
> - Everything here is provided as is, without warranty, and you use it at your own risk.

This is an independent project. It isn't affiliated with or endorsed by Texas Instruments, Ebyte,
Espressif, WEMOS, Koenkk, ESPHome, Home Assistant or the Thread Group.

## Should you build this?

**If you're buying new parts, an ESP32-C6 is the simpler way to go.** Since version 2026.11, ESPHome can
turn a single ESP32-C6 into a
[Thread border router over WiFi](https://esphome.io/components/openthread/#openthread-border-router),
with nothing to solder. ESPHome still marks that as experimental, and we haven't tried it.

This project makes sense if:

- you already have an E72-2G4M20S1E, or an old CC2652P Zigbee coordinator with one inside, or
- you want to run the full OpenThread Border Router on your server, and only need a radio for it.

## What you get

- **Radio over TCP** on port 6638, for any border router that accepts a network radio.
- **A fix for a crash** in the 2025.3.1 Thread firmware: it hangs when a battery-powered device joins
  through the radio. See [The crash fix](#the-crash-fix).
- **A watchdog** that resets the E72 when it stops answering.
- **Everything in Home Assistant**: border router connection, traffic, WiFi signal, watchdog resets,
  and buttons to reset the E72 or start its bootloader.

## Hardware

- WEMOS D1 mini (ESP8266)
- Ebyte E72-2G4M20S1E. The exact name matters.
- 1 kΩ and 10 kΩ resistors
- Push button
- 10 µF and 100 nF capacitors

![Schematic](docs/images/schematic.svg)

**Read [docs/hardware.md](docs/hardware.md) before you solder.** It has the parts, the pin map, the
checks to do first, and which E72 modules can't run Thread although they look the same.

## Install

You need a computer with Python 3.12. Replace `cu.XXXX` with the board's serial port (`ls /dev/cu.*`
on a Mac, `ls /dev/ttyUSB*` on Linux), and `HOST` with the dongle's IP address.

    git clone https://github.com/daweizhangau/esphome-thread-radio.git
    cd esphome-thread-radio
    pip install esphome esptool pyserial intelhex

### 1. Back up the ESP8266

    mkdir -p backups
    esptool --port /dev/cu.XXXX read-flash 0 0x400000 backups/esp_original.bin

The backup may contain your WiFi password, so don't share it.

### 2. Install ESPHome over USB

    cp secrets.yaml.example secrets.yaml      # then fill it in
    esphome run thread-dongle.yaml --device /dev/cu.XXXX

Later updates go over WiFi with the same command and `--device HOST`. Give the dongle a fixed IP
address in your router.

<details>
<summary>Other ways to install ESPHome</summary>

**Ready-made firmware.** Download `esp8266-thread-dongle.bin` from
[Releases](https://github.com/daweizhangau/esphome-thread-radio/releases) and write it with
`esptool --port /dev/cu.XXXX write-flash 0 esp8266-thread-dongle.bin`. The dongle opens its own WiFi
network, called `thread-dongle-` and part of its MAC address. Join it and choose your WiFi. That
network and later updates have no password, so use your own YAML for anything permanent.

**From your own ESPHome YAML.** Add the package to a config with your own `wifi`, `api` and `ota`:

```yaml
substitutions:
  name: thread-dongle
  friendly_name: Thread Dongle

packages:
  bridge: github://daweizhangau/esphome-thread-radio/packages/e72_thread_bridge.yaml@main
```

</details>

### 3. Check the E72

The bridge always starts at 460800 baud, the Thread speed. Zigbee firmware and flashing use 115200, so
set **E72 baud rate** to 115200 in Home Assistant for steps 3 and 4. It goes back to 460800 whenever the
ESP8266 restarts.

**If the E72 comes from a Zigbee coordinator:**

    python tools/e72.py zigbee HOST

This should end with `OK: the Zigbee firmware answered`. If it doesn't, check the wiring before you go on.

**If the E72 is new**, it may not have Zigbee firmware, so skip this check. The backup in step 4 is then the
first test of your wiring. We haven't tried a new module.

### 4. Back up the E72 and flash Thread

Press **E72 enter bootloader** in Home Assistant and wait 13 seconds. **Do this before each of the two
`HOST` commands below.** By hand instead: hold FLASH, touch RES to GND, release RES, release FLASH.

    python tools/e72.py backup HOST backups/e72_original.bin

Continue only when the backup has been saved, because the next step erases the E72. The exception is a new
module: `The flash reads as blank` means that there's nothing to save, and that your wiring works.

Get the fixed firmware, and flash it:

    python tools/patch_rcp.py thread.hex
    python tools/cc2538_bsl.py -b 115200 -e -w -v -p socket://HOST:6638 thread.hex

`patch_rcp.py` downloads Koenkk's 2025.3.1 release and fixes it on your computer. This is the version
we've run on a real board. [radio/](radio/) builds the same fix from source.

### 5. Check Thread

Set **E72 baud rate** back to 460800 and press **E72 reset**. Then:

    python tools/e72.py thread HOST
    python tools/e72.py children HOST

The second command adds and removes 12 pretend battery devices, which crashes the original firmware.
Don't run `e72.py` while a border router is connected.

### 6. Connect the border router

**Home Assistant OS**: in the OpenThread Border Router app's configuration, set:

- `device`: any serial port that exists, for example `/dev/ttyS3` (required, but not used)
- `baudrate`: 460800
- `flow_control`: off
- `network_device`: `HOST:6638`

**Docker**: we use [bnutzer/otbr-tcp](https://github.com/bnutzer/docker-otbr-tcp), a community image for
network radios, with `RCP_HOST`, `RCP_PORT=6638`, `RCP_BAUDRATE=460800` and
`OTBR_RCP_ADDITIONAL_ARGS=""` (no flow control). See its README for the rest.

**Border router connected** then turns on. It only means that something is connected to the port, so check
the border router's own log or state too.

## The crash fix

A border router tells its radio which sleeping devices have messages waiting. In the 2025.3.1 firmware
for this chip, removing a device from that list goes wrong in three ways:

1. It reads the device's address in a way that the processor doesn't allow when the address isn't
   aligned in memory. The chip faults, and stays silent until it's reset.
2. It looks for the address without reversing its bytes, although they're stored reversed.
3. A misplaced parenthesis makes it use entry 1 instead of the entry it found.

[dady8889](https://github.com/Koenkk/OpenThread-TexasInstruments-firmware/issues/7) found the
parenthesis bug, and
[others](https://github.com/Koenkk/ot-ti/pulls) have proposed more complete fixes. When a newer official
release includes them, use that instead.

On our board the original firmware crashed at the first removal, and the fixed one passed the same test
three times out of three. Our lock then joined through the dongle and kept working.

## The watchdog

The ESP8266 resets the E72 when a border router keeps sending for 30 seconds and nothing comes back. It
waits a minute between resets, or 10 minutes once three in a row haven't helped. It only works at 460800,
and the bootloader button pauses it for 10 minutes. On our board it noticed a real crash after 31 seconds,
and the E72 answered again within a second.

**E72 watchdog resets** counts the resets since the ESP8266 started. **E72 watchdog** turns it off until the
ESP8266 restarts.

## Troubleshooting

| Symptom | Check |
|---|---|
| Nothing from the E72 | **E72 baud rate**: 460800 for Thread, 115200 for Zigbee and the bootloader. |
| The bootloader doesn't answer | Baud rate 115200, and press the button again before each command. Check R1 and R2. If the wiring is right, the firmware on the E72 may have its serial bootloader turned off or on another pin. You'd then need a JTAG programmer. |
| The dongle restarts every 15 minutes | ESPHome does this when Home Assistant isn't connected to it. Set `reboot_timeout: 0s` under `api` if you don't use Home Assistant. |
| **E72 watchdog resets** goes up | The E72 hung. Run `python tools/e72.py children HOST` with the border router stopped, and check that you flashed the fixed firmware. |
| The original firmware is needed again | Flash your `backups/e72_original.bin` with `cc2538_bsl.py`, as in step 4. |

## Building and testing

GitHub Actions runs the tests, and builds both firmwares from source on every push. The files are under
each run's artifacts. Pushing a tag such as `v1.0.0` prepares a draft release with them.

| Firmware | Built from | Tested on a real board |
|---|---|---|
| ESP8266, your own `thread-dongle.yaml` | this repository | Yes, see [Status](#status) |
| ESP8266, ready-made | this repository | Not yet |
| E72, `patch_rcp.py` | Koenkk's release, patched on your computer | Yes |
| E72, `..._fixed.hex` | [Koenkk's source and our patches](radio/) | Not yet |

Run the tests yourself:

    pip install -r tests/requirements.txt
    pytest tests
    bash tests/run_cpp.sh

They cover `e72.py` against a simulated E72, the patched function on a simulated processor, the watchdog's
rules, and the TCP bridge.

## Status

Works end to end since December 2026, on one converted coordinator. Not known yet: long-term stability,
builds from separate parts, more than one Thread
device joined through the radio, and other boards. Reports are welcome in the issues.

Ideas for a proper version: a wired connection (USB or PoE Ethernet) and an external antenna.

## Support the project

If this helped you, you can [buy me a coffee](https://buymeacoffee.com/dawei).

## Licence

[GPL-3.0-or-later](LICENSE), because the bridge is based on
[esphome-stream-server](https://github.com/oxan/esphome-stream-server). Other people's work in this project,
with its licences, is listed in [THIRD_PARTY.md](THIRD_PARTY.md).
