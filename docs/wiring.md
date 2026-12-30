# CookBot Wiring

Verified project facts:

- UNO Q communicates with Arduino Mega over USB Serial or Bluetooth Classic
  SPP/RFCOMM through a UART Bluetooth module.
- Motors/servos must use a separate power supply.
- Arduino 5V must not power motors or servos.
- Motor supply ground, Arduino Mega ground, and UNO Q ground must be common.
- ESTOP must disable motor/servo power or assert a motion-disable input to Mega.
- A vendor wiring image is stored at `docs/hardware_evidence/vendor_controller_wiring.png`.
- The vendor image labels motor connectors `A`, `B`, `C`, and a slider motor.
- The vendor image labels limit switches `A`, `B`, and `C`.
- The vendor image labels 12V input and 12V suction output terminals.
- User reported red A4988 stepstick-style stepper driver modules on the RAMPS controller.
- The installed shield uses the RAMPS 1.4/1.6-compatible Mega pinout.
  Supervised movement confirmed the vendor labels use RAMPS channels `B=X`,
  `A=Y`, `C=Z`, and `slider=E0`. The exact PCB revision is not yet evidenced;
  the supplied reference drawing is labelled RAMPS 1.6.
- The vendor Android pendant confirms Bluetooth Classic SPP. For CookBot dual
  USB/Bluetooth operation, use a separate Mega hardware UART rather than
  sharing USB UART0.

Preferred CookBot Bluetooth UART:

- Mega `Serial2`, RX2 pin `17`, TX2 pin `16`;
- module TXD -> Mega RX2 (`17`);
- Mega TX2 (`16`) -> module RXD through the level shifting required by the
  exact module;
- common ground;
- module VCC only at the voltage supported by its carrier board.

`Serial1` is not used because Mega TX1 pin `18` is already the RAMPS `C_MIN`
limit input in the verified commissioning map. `Serial3` is not used because
Mega TX3 pin `14` is the RAMPS `A_MIN` input. The original vendor header in the
photo must be traced before reuse; do not assume it is `Serial2` from wire
colour alone.

## Commissioning Pin Map

This table is the only RAMPS mapping used by CookBot firmware. It is the
standard Mega/RAMPS 1.4/1.6-compatible electrical map and matches the
controller photograph and earlier supervised movement; it is not a generic
mapping for a different Mega shield.

| Robot label | RAMPS channel | STEP | DIR | ENABLE (active low) | Minimum limit input |
| --- | --- | ---: | ---: | ---: | ---: |
| `B` | `X` | 54 | 55 | 38 | `B_MIN`: 3 |
| `A` | `Y` | 60 | 61 | 56 | `A_MIN`: 14 |
| `C` | `Z` | 46 | 48 | 62 | `C_MIN`: 18 |
| `SLIDER` | `E0` | 26 | 28 | 24 | none connected |
| spare | `E1` | 36 | 34 | 30 | not used |

`D9` is Mega pin `9` and is the verified cooling-fan MOSFET output. `D8` and
`D10` are separate MOSFET outputs and must not be used as a replacement for a
motor channel.

The firmware reads the three configured minimum switches using `INPUT_PULLUP`:
the expected active state is electrical `LOW`. This means an unpressed
normally-open switch normally reads inactive and a pressed switch reads active.
That electrical polarity and the physical connector placement still need a
manual press-and-read check on the flashed CookBot firmware. There are no
configured maximum switches and no slider limit or encoder.

This map selects a driver; it does not calculate distance, angle, torque, or
speed. Those calculations remain invalid until each A4988 microstep jumper
state, motor step angle, gearbox ratio, and slider lead are measured. See
`docs/coordinate_motion_calibration.md` and `docs/speed_tuning.md`.

Unknown until hardware inspection:

- Verified real axis count.
- A4988 module Rsense marking, Vref/current limit, cooling margin, and enable polarity. The active X/Y/Z/E0 drivers are confirmed at 1/16 microstepping from three fitted MS1/MS2/MS3 caps.
- Limit switch wiring polarity and triggered electrical state.
- Power current requirements.
- ESTOP or fused motion power path.

Do not wire real motion until `docs/vendor_robot_notes.md` is completed for the physical arm.
