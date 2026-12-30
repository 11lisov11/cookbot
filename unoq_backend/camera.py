import base64
import itertools
import subprocess
import tempfile
import hashlib
import json
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .models import CameraSnapshot
from .config import Settings


def cv_modules():
    try:
        import cv2
        import numpy as np

        return cv2, np
    except ImportError as exc:
        raise ValueError("install requirements-vision.txt") from exc


def c270_device(sysfs=Path("/sys/class/video4linux")):
    """Resolve the C270 capture node on every reopen, ignoring SoC codecs and metadata."""
    devices = []
    for node in sysfs.glob("video*"):
        try:
            if (node / "index").read_text().strip() != "0":
                continue
            for parent in (node / "device").resolve(strict=True).parents:
                if (parent / "idVendor").is_file():
                    if (parent / "idVendor").read_text().strip() == "046d" and (
                        parent / "idProduct"
                    ).read_text().strip() == "0825":
                        devices.append("/dev/" + node.name)
                    break
        except OSError:
            continue
    if len(devices) != 1:
        raise ValueError("c270_ambiguous" if devices else "c270_disconnected")
    return devices[0]


class SharedCamera:
    """Single reader drains UVC buffers. Consumers only see the last complete JPEG."""

    def __init__(self, settings: Settings):
        self.cfg = settings
        self.lock = threading.Condition()
        self.stop = threading.Event()
        self.thread = None
        self.latest = None
        self.error = ""
        # Keep frame IDs increasing across normal PC restarts with a live relay.
        # Age and expiry still use the monotonic capture timestamp.
        self.sequence = time.time_ns() // 1_000_000

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=3)

    def snapshot(self):
        with self.lock:
            if self.thread is None:
                self.thread = threading.Thread(target=self._read, daemon=True)
                self.thread.start()
            self.lock.wait_for(lambda: self.latest or self.error, timeout=4)
            if self.latest is None:
                raise ValueError(self.error or "camera_timeout")
            if time.monotonic() - self.updated > 1.5:
                raise ValueError("camera_stale")
            return self.latest

    def _open(self, cv):
        device = self.cfg.camera_device
        if sys.platform.startswith("linux") and device == "c270":
            device = c270_device()
        if sys.platform == "win32" and device.isdecimal():
            cap = cv.VideoCapture(int(device), cv.CAP_DSHOW)
        elif sys.platform.startswith("linux") and device.startswith(
            ("/dev/video", "/dev/v4l/")
        ):
            cap = cv.VideoCapture(device, cv.CAP_V4L2)
        else:
            raise ValueError("camera_device_required")
        if not cap.isOpened():
            cap.release()
            raise ValueError(
                "camera_unavailable: check device, permissions or busy camera"
            )
        return cap

    def _read(self):
        cfg = self.cfg
        while not self.stop.is_set():
            cap = None
            try:
                cv, np = cv_modules()
                session = uuid.uuid4().hex
                if cfg.camera == "usb":
                    cap = self._open(cv)
                    cap.set(cv.CAP_PROP_FRAME_WIDTH, cfg.camera_width)
                    cap.set(cv.CAP_PROP_FRAME_HEIGHT, cfg.camera_height)
                    cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
                else:
                    sample = cv.imread("data/coffee.png")
                    if sample is None:
                        raise ValueError("sample_missing: install_vision.py --sample")
                lens = cfg.lens_path.read_bytes() if cfg.lens_path else b""
                source = f"{cfg.camera}:{cfg.camera_device}:{cfg.orientation}:{hashlib.sha256(lens).hexdigest()[:10]}"
                previous = None
                previous_size = None
                fps = 0.0
                while not self.stop.is_set():
                    ok, image = cap.read() if cap is not None else (True, sample)
                    now = time.monotonic()
                    stamp = datetime.now(timezone.utc)
                    if not ok or image is None:
                        raise ValueError("camera_disconnected")
                    if lens:
                        params = json.loads(lens)
                        if params["size"] != list(image.shape[1::-1]):
                            raise ValueError("lens_resolution_mismatch")
                        image = cv.undistort(
                            image,
                            np.array(params["K"], float),
                            np.array(params["D"], float),
                        )
                    if cfg.orientation != "0":
                        image = np.rot90(image, -int(cfg.orientation) // 90)
                    if previous_size is not None and image.shape != previous_size:
                        session = uuid.uuid4().hex
                    previous_size = image.shape
                    ok, buf = cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 90])
                    if not ok:
                        raise ValueError("camera_encode_failed")
                    if previous is not None:
                        fps = 0.8 * fps + 0.2 / max(now - previous, 0.0001)
                    previous = now
                    encoded = base64.b64encode(buf).decode()
                    self.sequence += 1
                    frame = CameraSnapshot(
                        mode=cfg.camera,
                        source=source,
                        session=session,
                        width=image.shape[1],
                        height=image.shape[0],
                        frame_id=self.sequence,
                        created_at=stamp,
                        fps=round(fps, 1),
                        media_type="image/jpeg",
                        data_base64=encoded,
                        data_url="data:image/jpeg;base64," + encoded,
                    )
                    frame._received = now
                    with self.lock:
                        self.latest, self.updated, self.error = frame, now, ""
                        self.lock.notify_all()
                    if cap is None:
                        self.stop.wait(0.25)
            except Exception as exc:
                with self.lock:
                    self.latest = None
                    self.error = (
                        str(exc)
                        if isinstance(exc, ValueError)
                        else "camera_read_failed"
                    )
                    self.lock.notify_all()
            finally:
                if cap is not None:
                    cap.release()
            self.stop.wait(2)


MOCK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
<rect width="640" height="360" fill="#111315"/>
<rect x="36" y="38" width="568" height="284" rx="10" fill="#1d2328" stroke="#44515a"/>
<circle cx="320" cy="180" r="74" fill="#2f7d63"/>
<path d="M250 202c42-56 98-56 140 0" fill="none" stroke="#e9c46a" stroke-width="18" stroke-linecap="round"/>
<text x="320" y="318" fill="#e8ecef" font-family="Arial" font-size="24" text-anchor="middle">CookBot mock camera</text>
</svg>"""


class MockCamera:
    def snapshot(self) -> CameraSnapshot:
        raw = MOCK_SVG.encode("utf-8")
        encoded = base64.b64encode(raw).decode("ascii")
        return CameraSnapshot(
            mode="mock",
            media_type="image/svg+xml",
            data_base64=encoded,
            data_url=f"data:image/svg+xml;base64,{encoded}",
        )

    def multipart_frame(self) -> bytes:
        raw = MOCK_SVG.encode("utf-8")
        return (
            b"--frame\r\n"
            b"Content-Type: image/svg+xml\r\n"
            + f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
            + raw
            + b"\r\n"
        )

    def stream_frames(self, frame_count: int | None = None):
        iterator = range(frame_count) if frame_count is not None else itertools.count()
        for _ in iterator:
            yield self.multipart_frame()


class LibcameraStillCamera:
    def snapshot(self) -> CameraSnapshot:
        with tempfile.TemporaryDirectory(prefix="cookbot-camera-") as tmp:
            output = Path(tmp) / "snapshot.jpg"
            command = [
                "libcamera-still",
                "-n",
                "--timeout",
                "1000",
                "--width",
                "640",
                "--height",
                "360",
                "-o",
                str(output),
            ]
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=5)
            except (FileNotFoundError, subprocess.SubprocessError) as exc:
                raise ValueError(f"camera_capture_failed:{exc}") from exc
            raw = output.read_bytes()
        encoded = base64.b64encode(raw).decode("ascii")
        return CameraSnapshot(
            mode="libcamera",
            media_type="image/jpeg",
            data_base64=encoded,
            data_url=f"data:image/jpeg;base64,{encoded}",
        )
