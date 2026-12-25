# Hardware and wiring

![Schematic](images/schematic.svg)

## Parts

| Ref | Part | Notes |
|---|---|---|
| U1 | WEMOS D1 mini | ESP8266 with a USB socket. It also powers the E72. |
| U2 | Ebyte **E72-2G4M20S1E** | TI **CC2652P**. Check the exact name, see below |
| R1 | 10 kΩ resistor | From D4 to the E72's reset |
| R2 | 1 kΩ resistor | From D5 to the E72's boot pin |
| S1 | Push button | FLASH, from D5 to GND |
| C1, C2 | 10 µF and 100 nF capacitors | Between VCC and GND, close to the E72. Recommended |

Any resistor type works, surface-mount or with wire legs. You also need a USB cable that carries data, thin
wire, a fine soldering iron and a multimeter.

**What we've tested:** this circuit without C1 and C2, on a converted Zigbee coordinator. We haven't built it
from separate parts.

### Which E72?

The modules have the same size and look alike, but have different chips and pads:

| Module | Chip | Thread |
|---|---|---|
| **E72-2G4M20S1E** | CC2652P | **Yes**, this is the one |
| E72-2G4M05S1B | CC2640 | No, Bluetooth only |
| E72-2G4M05S1G | CC2642R | No, Bluetooth only |

## Wiring

| D1 mini | Through | E72 pin | Purpose |
|---|---|---|---|
| 3V3 | | 20, VCC | Power, 3.3 V |
| G | | 1, 11, 12, 19, 23, 34, GND | Ground |
| D7 / GPIO13 | | 8, DIO13 | Data from the E72 |
| D8 / GPIO15 | | 7, DIO12 | Data to the E72 |
| D5 / GPIO14 | R2, 1 kΩ | 10, DIO15 | Low during reset starts the bootloader |
| D4 / GPIO2 | R1, 10 kΩ | 24, RESET_N | Low resets the E72 |

![The E72 from above, with its antenna on the right](images/e72-pinout.svg)

- **Only 3.3 V.** 5 V on any pin can destroy the E72.
- **Never drive D5 high.** The button connects it straight to GND. The firmware only pulls it low, or
  leaves it to its weak pull-up.
- USB powers the board, and is used once to install ESPHome. It isn't connected to the E72.

## Building it

1. Find pin 1 on the E72 with the pin map. Count twice: a wrong pin can destroy the module.
2. Solder thin wires to the E72 pins in the table, or put the module on an adapter board. Leave the other
   pins empty.
3. Keep both antennas over the edge of whatever you build on, away from metal, wires and each other.
4. Connect ground first, then 3V3, with C1 and C2 next to the E72.
5. Connect D7 and D8 straight to the E72, D4 through **R1 (10 kΩ)**, and D5 through **R2 (1 kΩ)**. Don't swap
   the two resistors: 10 kΩ may be too much to pull the boot pin low.
6. Connect the button between D5 and G, on the D1 mini's side of R2.
7. Fix the wires so that they can't tear off the E72's pads. UV glue works well.
8. Do the checks below **before** you plug in USB.

### Check with a multimeter, unplugged

| Between | Should be |
|---|---|
| 3V3 and GND | Not a short |
| 3V3 and E72 pin 20 | Connected |
| D7 and E72 pin 8 | Connected |
| D8 and E72 pin 7 | Connected |
| D5 and E72 pin 10 | About 1 kΩ |
| D4 and E72 pin 24 | About 10 kΩ |
| FLASH pressed: D5 and GND | Connected |

## Starting from an old Zigbee coordinator

Some WiFi coordinators already have a D1 mini and an E72-2G4M20S1E, connected like this. That's how ours
started. Check yours against the wiring table with a multimeter, because boards differ. Ours had R1, but R2
and the button were empty places on the board, so we only had to add those.

If you use the original parts, back up both chips before you change anything.

## Lessons learned

- **Size isn't compatibility.** We nearly soldered in an E72 with an antenna socket that turned out to be the
  Bluetooth-only 05S1B, with different pads.
- **Check the software before the soldering.** The E72 seemed dead after we refitted it. In fact, ESPHome
  2026.10's `load_settings()` had moved the ESP8266's serial port to other pins when the speed was changed.
  The package uses `Serial.updateBaudRate()` instead.
- **Restart at the right speed.** Our first version came back at 115200 after a power cut, so the border
  router lost its radio. The bridge now always starts at 460800.
