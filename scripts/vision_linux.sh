#!/usr/bin/env bash
set -euo pipefail
lsusb
v4l2-ctl --list-devices
ls -l /dev/v4l/by-id/ || true
dev=${1:?select a capture path from the list}
id
ls -lL "$dev"
[[ -r "$dev" && -w "$dev" ]] || { echo "Check video group and device permissions"; exit 1; }
v4l2-ctl -d "$dev" --all --list-formats-ext
export COOKBOT_CAMERA=usb COOKBOT_CAMERA_DEVICE="$dev"
python - <<'PY'
from unoq_backend.camera import SharedCamera, Settings
import time
cam = SharedCamera(Settings())
try:
    first = cam.snapshot()
    time.sleep(3)
    last = cam.snapshot()
    assert last.frame_id > first.frame_id
    print(last.width, last.height, last.fps, "FPS", len(last.data_base64), "base64 bytes")
finally:
    cam.close()
PY
