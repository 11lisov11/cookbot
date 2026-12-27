"""Local observation only. This module has no robot transport."""

import base64
import json
import math
import re
import threading
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field

from .camera import cv_modules

LABELS = {39: "bottle", 41: "cup", 47: "apple"}
NAMES = {"чашку": "cup", "бутылку": "bottle", "яблоко": "apple"}
MAX_AGE = 1500


def search_label(text):
    match = re.fullmatch(r"найди\s+(чашку|бутылку|яблоко)[.!?]?", text.strip().lower())
    return NAMES[match[1]] if match else None


class Detector:
    def __init__(self, path):
        self.path = path
        self.net = None

    def detect(self, frame):
        cv, np = cv_modules()
        if not self.path.is_file():
            raise ValueError("weights_missing: python scripts/install_vision.py")
        try:
            if self.net is None:
                self.net = cv.dnn.readNetFromONNX(str(self.path))
                self.net.setPreferableTarget(cv.dnn.DNN_TARGET_CPU)
            raw = np.frombuffer(base64.b64decode(frame.data_base64), np.uint8)
            image = cv.imdecode(raw, cv.IMREAD_COLOR)
            h, w = image.shape[:2]
            scale = 416 / max(h, w)
            rw, rh = min(416, round(w * scale)), min(416, round(h * scale))
            padded = np.full((416, 416, 3), 114, np.uint8)
            padded[:rh, :rw] = cv.resize(image, (rw, rh))
            self.net.setInput(cv.dnn.blobFromImage(padded))
            out = self.net.forward()[0]
        except (cv.error, AttributeError) as exc:
            raise ValueError("detector_failed") from exc
        # YOLOX exports offsets on three stride grids, BGR input in [0,255].
        boxes = []
        offset = 0
        for stride in (8, 16, 32):
            side = 416 // stride
            rows = out[offset : offset + side * side]
            offset += side * side
            for i in np.flatnonzero(rows[:, 4] >= 0.4):
                row = rows[i]
                cls = int(row[5:].argmax())
                score = float(row[4] * row[5 + cls])
                if cls not in LABELS or score < 0.4:
                    continue
                x, y = (row[:2] + [i % side, i // side]) * stride / scale
                bw, bh = np.exp(row[2:4]) * stride / scale
                x1, y1 = max(0, round(x - bw / 2)), max(0, round(y - bh / 2))
                x2, y2 = min(w, round(x + bw / 2)), min(h, round(y + bh / 2))
                if x2 > x1 and y2 > y1:
                    boxes.append((cls, score, [x1, y1, x2 - x1, y2 - y1]))
        result = []
        for cls, label in LABELS.items():
            items = [(s, b) for c, s, b in boxes if c == cls]
            if not items:
                continue
            keep = cv.dnn.NMSBoxes(
                [b for s, b in items], [s for s, b in items], 0.4, 0.45
            )
            for i in np.asarray(keep).flatten():
                score, box = items[i]
                x, y, bw, bh = box
                result.append(
                    dict(
                        label=label,
                        confidence=round(score, 4),
                        box=box,
                        center=[x + bw / 2, y + bh / 2],
                    )
                )
        return result


class TablePoints(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    session: str
    source: str
    width: int
    height: int
    pixels: list[tuple[float, float]] = Field(min_length=4, max_length=32)
    mm: list[tuple[float, float]] = Field(min_length=4, max_length=32)
    check_pixels: list[tuple[float, float]] = Field(min_length=1, max_length=16)
    check_mm: list[tuple[float, float]] = Field(min_length=1, max_length=16)


def project(matrix, point):
    _, np = cv_modules()
    x, y, z = np.asarray(matrix) @ [*point, 1.0]
    if abs(z) < 1e-8:
        raise ValueError("invalid_geometry")
    return [float(x / z), float(y / z)]


def inside(polygon, point):
    cv, np = cv_modules()
    return (
        cv.pointPolygonTest(np.asarray(polygon, np.float32), tuple(point), False) >= 0
    )


def fit_table(points):
    cv, np = cv_modules()
    px, mm = np.float32(points.pixels), np.float32(points.mm)
    if (
        len(px) != len(mm)
        or len(points.check_pixels) != len(points.check_mm)
        or not np.isfinite(mm).all()
        or np.max(np.abs(mm)) > 1e6
        or not cv.isContourConvex(px)
        or not cv.isContourConvex(mm)
        or cv.contourArea(px) < 0.01 * points.width * points.height
        or cv.contourArea(mm) < 1
        or any(
            not (0 <= x < points.width and 0 <= y < points.height)
            for x, y in points.pixels + points.check_pixels
        )
    ):
        raise ValueError("invalid_geometry")
    matrix, _ = cv.findHomography(px, mm)
    if matrix is None or not np.isfinite(matrix).all():
        raise ValueError("invalid_geometry")
    scale = px @ matrix[2, :2] + matrix[2, 2]
    if scale.min() * scale.max() <= 0:
        raise ValueError("invalid_geometry")
    errors = []
    for p, q in zip(points.check_pixels, points.check_mm):
        if (
            not inside(px, p)
            or not inside(mm, q)
            or min(np.linalg.norm(px - p, axis=1)) < 2
            or min(np.linalg.norm(mm - q, axis=1)) < 1
        ):
            raise ValueError("independent_check_required")
        errors.append(round(float(np.linalg.norm(np.array(project(matrix, p)) - q)), 2))
    fit = max(
        np.linalg.norm(np.array(project(matrix, p)) - q)
        for p, q in zip(points.pixels, points.mm)
    )
    return dict(
        **points.model_dump(),
        matrix=matrix.tolist(),
        units="mm",
        id=uuid.uuid4().hex,
        errors_mm=errors,
        valid=bool(max(*errors, fit) <= 5),
    )


def age_ms(frame):
    if frame._received is not None:
        return math.ceil((time.monotonic() - frame._received) * 1000)
    return int((datetime.now(timezone.utc) - frame.created_at).total_seconds() * 1000)


def visible(item, all_items, w, h):
    x, y, a, b = item["box"]
    if item["confidence"] < 0.55 or min(x, y, w - x - a, h - y - b) <= 0:
        return False
    for other in all_items:
        if other is item:
            continue
        u, v, c, d = other["box"]
        overlap = max(0, min(x + a, u + c) - max(x, u)) * max(
            0, min(y + b, v + d) - max(y, v)
        )
        if overlap > 0.15 * a * b:
            return False
    return True


class Vision:
    def __init__(self, cfg, camera):
        self.camera = camera
        self.cfg = cfg
        self.detector = Detector(Path("data/yolox_nano.onnx"))
        self.lock = threading.Lock()
        self.table = None
        if cfg.table_path.is_file():
            try:
                self.table = json.loads(cfg.table_path.read_text(encoding="utf-8"))
                self.table["valid"] = False  # Reconfirm landmarks after each restart.
            except (OSError, ValueError, TypeError):
                self.table = None

    def frame(self):
        if self.cfg.camera == "disabled":
            raise ValueError("camera_disabled")
        frame = self.camera.snapshot()
        if not 0 <= age_ms(frame) < MAX_AGE:
            raise ValueError("camera_stale")
        return frame

    def matches(self, frame, profile):
        return profile and all(
            profile[k] == getattr(frame, k)
            for k in ("source", "session", "width", "height")
        )

    def calibrate(self, points):
        with self.lock:
            self.table = None
            if points is None:
                self.cfg.table_path.unlink(missing_ok=True)
                return {"valid": False}
            if self.cfg.camera not in ("usb", "sample") or not self.matches(
                self.frame(), points.model_dump()
            ):
                raise ValueError("camera_changed")
            table = fit_table(points)
            path = self.cfg.table_path
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(table), encoding="utf-8")
            tmp.replace(path)
            self.table = table
            return table

    def detections(self):
        if self.cfg.camera not in ("usb", "sample"):
            raise ValueError("local_camera_required")
        return self.observe(all_classes=True)

    def observe(self, label=None, *, all_classes=False):
        with self.lock:
            frame = self.frame()
            start = time.monotonic()
            test = frame.mode in ("mock", "sample")
            items = (
                self.detector.detect(frame)
                if (label or all_classes) and frame.mode != "mock"
                else []
            )
            if frame.session and self.frame().session != frame.session:
                self.table = None
                raise ValueError("camera_changed")
            table = self.table
            if table and table["valid"] and not self.matches(frame, table):
                table["valid"] = False
            calibrated = bool(table and table["valid"])
            matches = [
                i.copy()
                for i in items
                if (all_classes or i["label"] == label)
                and visible(i, items, frame.width, frame.height)
            ]
            if calibrated:
                for item in matches:
                    if inside(table["pixels"], item["center"]):
                        xy = project(table["matrix"], item["center"])
                        if inside(table["mm"], xy):
                            item["estimate_mm"] = [round(v, 1) for v in xy]

            def classify(name):
                count = sum(i["label"] == name for i in items)
                if count > 1:
                    return "multiple"
                if not count:
                    return "missing"
                return (
                    "found" if any(i["label"] == name for i in matches) else "uncertain"
                )

            elapsed = int((time.monotonic() - start) * 1000)
            age = age_ms(frame)
            if not 0 <= age < MAX_AGE:
                raise ValueError("camera_stale")
            calibration_id = table["id"] if calibrated else None
            if all_classes:
                statuses = {name: classify(name) for name in LABELS.values()}
                return dict(
                    frame_id=frame.frame_id,
                    camera_session=frame.session,
                    captured_ms=int(frame.created_at.timestamp() * 1000),
                    age_ms=age,
                    processing_ms=elapsed,
                    test=test,
                    calibration_id=calibration_id,
                    statuses=statuses,
                    objects=[
                        {
                            k: obj[k]
                            for k in ("label", "confidence", "center", "estimate_mm")
                            if k in obj
                        }
                        for obj in matches
                        if statuses[obj["label"]] == "found"
                    ],
                )
            status = (
                "preview"
                if not label
                else "mock"
                if frame.mode == "mock"
                else classify(label)
            )
            return dict(
                frame=frame.model_dump(mode="json", exclude={"data_base64"}),
                status=status,
                label=label,
                test=test,
                age_ms=age,
                max_age_ms=MAX_AGE,
                processing_ms=elapsed,
                calibrated=calibrated,
                calibration_id=calibration_id,
                errors_mm=table["errors_mm"] if calibrated else [],
                objects=matches,
                target=matches[0] if status == "found" else None,
            )
