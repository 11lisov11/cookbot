# Speed Tuning for the Installed RAMPS/A4988 Controller

This document maps generic vendor advice to the hardware actually observed on
CookBot. It does not authorize real motion or a supply-voltage change.

## What applies

| Generic recommendation | CookBot result |
| --- | --- |
| Increase a global host speed percentage | No global percentage control was recovered from AXIS4UI or RA Pendant. They send per-command `F` values in the range `5..150`, and the missing vendor controller performs the coordinate conversion. |
| Reduce `delayMicroseconds()` | Applicable to raw commissioning motion, but only up to the first repeatable no-skip threshold under load. |
| Increase maximum speed and acceleration | Applicable after microsteps, current limit, limits, and position repeatability are measured. |
| Add S-curve acceleration | Implemented as the explicit `s_curve` commissioning profile. The verified legacy default remains `trapezoid`. |
| Set speed per MOV/JOG command | Applicable. `move_axis` and `seek_limit` accept bounded timing and ramp fields. |
| Change TB6600/DM542 DIP switches | Not applicable. The observed controller is RAMPS with red A4988 stepstick modules, not external black DIP-switch drivers. |
| Reduce microstep subdivision | Potentially applicable, but RAMPS uses physical MS1/MS2/MS3 jumpers under each A4988. Power must be removed and all steps-per-unit calibration repeated afterward. |
| Increase driver current | Only by measuring Rsense and Vref for the exact A4988 module and staying within motor/driver thermal limits. The bench-supply current setting is not phase current; see the manufacturer references in `docs/reference_links.md`. |
| Replace 12 V with 24/36 V | Not approved from the available evidence. Every RAMPS component, A4988 clone, capacitor, fan, vacuum output, and shared load must be rated and rewired appropriately first. |
| Fit closed-loop motors | A possible hardware redesign, not a guaranteed percentage speed increase and not a software-only fix. |

## A4988 Microstep Jumpers

Each installed A4988 driver has three jumper positions directly underneath it.
They are the only RAMPS jumpers that select motor microstepping. The nearby
`AUX`, endstop, LCD, and MOSFET headers do not select motor speed.

On a RAMPS-style shield, a fitted jumper cap drives its corresponding `MS` pin
high; a missing cap leaves it low. Read the printed `MS1`, `MS2`, and `MS3`
labels on the physical board, rather than relying on left/right or top/bottom
orientation from a photograph.

| MS1 cap | MS2 cap | MS3 cap | A4988 electrical mode | Pulses per full motor revolution for a 1.8-degree motor |
| --- | --- | --- | --- | ---: |
| absent | absent | absent | full step | 200 |
| fitted | absent | absent | half step | 400 |
| absent | fitted | absent | quarter step | 800 |
| fitted | fitted | absent | eighth step | 1600 |
| fitted | fitted | fitted | sixteenth step | 3200 |

The CookBot axis labels use four separate driver sockets: `B=X`, `A=Y`,
`C=Z`, and `SLIDER=E0`. Record the three cap states separately for every one;
do not assume that four drivers have the same factory setting.

At an unchanged STEP pulse frequency, changing `1/16` to `1/8` doubles shaft
speed and doubles physical travel per commanded pulse. It also makes every
existing steps-per-mm/steps-per-degree value wrong by a factor of two. Changing
from `1/16` to full step makes the same raw motion sixteen times larger, so it
is not an appropriate first adjustment on the arm.

Before inspecting or changing a cap: disconnect the 12 V motor supply and USB,
wait for the board LEDs to go dark, and never insert or remove an A4988 module
while powered. Do not adjust the small Vref potentiometer as part of the
jumper check. After any cap change, leave coordinate motion locked and repeat
the calibration procedure in `docs/coordinate_motion_calibration.md`.

The A4988 truth table comes from the [Allegro A4988 datasheet](https://www.pololu.com/file/0J450/A4988.pdf). The RAMPS jumper-cap behaviour is also documented by the [Keyestudio RAMPS 1.4A guide](https://arduino-shield.readthedocs.io/en/latest/KS0154.html).

## Motion profiles

The default `move_axis` profile is the high-rate profile: `A`, `B`, and `C`
start at `1850 us` and ramp to `250 us` between pulses; `E0` starts at `3000
us` and ramps to `250 us`. This is approximately `4 kHz` STEP rate at cruise,
not the earlier `83..285 Hz` commissioning defaults. Limit-seeking remains a
separate low-rate operation because it stops on a physical input rather than a
known position.

`trapezoid` preserves the commissioned linear period interpolation. `s_curve`
uses cubic smoothstep interpolation in fixed-point arithmetic, giving zero
slope at the start and end of each ramp. It smooths the raw STEP period; it is
not yet a calibrated Cartesian jerk planner or synchronized multi-axis inverse
kinematics implementation.

Preview a profile without opening a serial port:

```powershell
python scripts/hardware_tooling.py mega-ramp-preview --steps 1200 --pulse-us 3 --start-delay-us 5000 --min-delay-us 3500 --accel-steps 300 --decel-steps 300 --motion-profile s_curve --json
```

Generate, but do not transmit, an explicit commissioning command:

```powershell
python scripts/hardware_tooling.py mega-ramps14-move --port DRY_RUN_PORT --axis A --direction 1 --steps 1200 --start-delay-us 5000 --min-delay-us 3500 --accel-steps 300 --decel-steps 300 --motion-profile s_curve --dry-run
```

The default is intentionally still `trapezoid`. Selecting `s_curve` does not
raise the maximum STEP frequency by itself; it only changes how the requested
rate is approached and left.

## Safe tuning order

1. Record the motor model, winding pairs, A4988 Rsense, Vref, and RAMPS
   microstep jumpers for the selected axis.
2. Support or remove the load and verify ESTOP plus the relevant limit switch.
3. Preview a bounded profile offline.
4. Start from a previously repeatable delay and increase rate in small steps.
5. Repeat both directions at least three times and compare measured position.
6. Stop at the first click, stall, lost position, voltage sag, or thermal fault.
7. Set the operational limit below that threshold and repeat with the real
   load.

Do not find an edge by driving until the motor stalls. Without an encoder,
current sensor, or a second limit input, firmware cannot distinguish a hard
stop from missed steps.
