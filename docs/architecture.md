# CookBot Architecture

CookBot separates high-level orchestration from motion control.

Target: PC or UNO Q Linux -> one UVC reader -> local YOLOX -> table projection
and PWA. Observations have no path to actuation. Planning stays on Linux.
The separate control path uses the UNO Q Arduino Router socket and the
onboard STM32U585. Its timer drives only virtual signals. See
[vision](vision_ru.md) and [commissioning](unoq_cnc_ru.md).

## Legacy Mega profile

- UNO Q Linux side: FastAPI backend, PWA serving, WebSocket state stream,
  mock/real camera boundary, AI client boundary, recipe engine, safety
  validation, structured logs, and USB Serial or Bluetooth RFCOMM Mega
  transport.
- Arduino Mega: low-level motion controller, limit switch handling, homing, ESTOP, watchdog, and final motion limits.
- Phone: local PWA client for camera, manual controls, homing, calibration, ESTOP, AI command review, and recipe execution.

AI never drives motors directly. It may only return a strict JSON plan, and CookBot validates the plan before any action.

The no-hardware MVP uses `CookBotSimulator` plus fake Mega to exercise backend, UI, recipe, and safety behavior without hardware.

For the home-hub deployment, Home Assistant and CookBot run on the UNO Q Debian
side. BlueZ owns the Bluetooth adapter, CookBot opens the Mega SPP/RFCOMM link,
and Home Assistant consumes only the CookBot REST status/ESTOP boundary.
The UNO Q STM32/Zephyr MCU is not part of this data path and is intentionally
left unchanged by the deployment scripts.

Runtime observability:

- `/diagnostics` checks backend, Mega hello/ping/state/capabilities, camera, recipes, workspace, and calibration.
- `/logs` exposes sanitized structured JSONL events.
- `/schemas` exposes JSON schemas for the core CookBot API contracts.
- `/simulator/faults` lets tests exercise limit-switch and transport-like failure paths without real motors.
