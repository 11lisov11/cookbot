"""Loopback only. The test controls camera frames, never a physical device."""

import json
import sys
from pathlib import Path

import uvicorn
from fastapi.responses import JSONResponse

from unoq_backend.app import create_app
from unoq_backend.config import Settings
from unoq_backend.models import CameraSnapshot

root, side, port = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
app = create_app(
    Settings(
        camera="sample" if side == "pc" else "pc",
        api_token=side,
        mega_transport="bridge_sim",
        table_path=root / "table",
        observation_token="relay-key",
        observation_session="test-session",
        log_path=root / (side + ".jsonl"),
    )
)
ctrl = app.state.controller
send = ctrl.transport.send


async def audit(command, *args, **kwargs):
    if command not in ("ping", "get_state"):
        with (root / "unexpected").open("a") as f:
            print(side, command, file=f)
    return await send(command, *args, **kwargs)


ctrl.transport.send = audit
if side == "pc":

    def snapshot():
        scene = json.loads((root / "scene").read_text())
        if scene["lost"]:
            raise ValueError("camera_disconnected")
        return CameraSnapshot(
            mode="sample",
            frame_id=scene["id"],
            session="sensor",
            source="test",
            width=600,
            height=400,
            media_type="image/jpeg",
            data_url="private",
            data_base64="private",
            created_at=scene["stamp"],
        )

    def detect(frame):
        return json.loads((root / "scene").read_text())["items"]

    ctrl.camera.snapshot = snapshot
    ctrl.vision.detector.detect = detect
else:

    @app.middleware("http")
    async def record(request, call_next):
        if request.url.path == "/vision/inbox" and request.method == "POST":
            packet = await request.json()
            with (root / "packets").open("a") as f:
                print(json.dumps(packet), file=f)
            if (root / "offline").exists():
                return JSONResponse(status_code=503, content={})
        return await call_next(request)


uvicorn.run(app, host="127.0.0.1", port=port, log_level="error")
