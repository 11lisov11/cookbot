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
from .a4 import A4Tracker, decode
from .cup import cup_base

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
        self.table_pixels = None
        self.a4_crop = False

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
            if self.a4_crop and self.table_pixels is not None:
                return self._sheet_view(image)
            items = self._infer(image)
            if self.table_pixels is not None:
                self._check_table(image, items)
            return items
        except (cv.error, AttributeError) as exc:
            raise ValueError("detector_failed") from exc

    def _sheet_view(self, image):
        cv, np = cv_modules()
        polygon = np.asarray(self.table_pixels)
        x, y = map(int, np.floor(polygon.min(axis=0)))
        right, bottom = map(int, np.ceil(polygon.max(axis=0)))
        # Preserve the apparent height of upright objects near the sheet edges.
        found = self._infer(image[:, x:right])
        for obj in found:
            u, v, w, h = obj["box"]
            if min(u, right - x - u - w) <= 0:
                return self._infer(image)
            obj.update(box=[x + u, v, w, h], center=[x + u + w / 2, v + h / 2])
        if found and (
            len(found) != 1
            or found[0]["confidence"] >= 0.55
            or found[0]["label"] != "cup"
        ):
            return found
        # At most one extra inference, using a tighter, mirrored view.
        alternate = self._infer(cv.flip(image[y:bottom, x:right], 1))
        for obj in alternate:
            u, v, w, h = obj["box"]
            if min(u, v, right - x - u - w, bottom - y - v - h) <= 0:
                return found
            left = right - u - w
            obj.update(box=[left, y + v, w, h], center=[left + w / 2, y + v + h / 2])
        if not found:
            return alternate
        if len(alternate) == 1 and alternate[0]["label"] == "cup":
            obj = alternate[0]
            if (
                obj["confidence"] >= 0.55
                and same_cup(found[0], obj)
                and has_rim(image, obj["box"])
            ):
                return alternate
        return found

    def _check_table(self, image, items):
        cv, np = cv_modules()
        cups = [obj for obj in items if obj["label"] == "cup"]
        if len(cups) > 1 or (cups and cups[0]["confidence"] >= 0.55):
            return
        # A second scale gives the rim more pixels in the 416 px network input.
        h, w = image.shape[:2]
        polygon = np.asarray(self.table_pixels)
        # Leave extra vertical room for the apparent height of an upright cup.
        margin = [0.04, 0.12] * np.ptp(polygon, axis=0)
        x, y = np.maximum(0, np.floor(polygon.min(axis=0) - margin)).astype(int)
        right, bottom = np.minimum(
            [w, h], np.ceil(polygon.max(axis=0) + margin)
        ).astype(int)
        x, y = int(x), int(y)
        crop = image[y:bottom, x:right]
        views = []
        for mirror in (False, True):
            candidates = self._infer(cv.flip(crop, 1) if mirror else crop)
            recovered = []
            for candidate in candidates:
                if candidate["label"] != "cup":
                    continue
                u, v, a, b = candidate["box"]
                if mirror:
                    u = crop.shape[1] - u - a
                if min(u, v, crop.shape[1] - u - a, crop.shape[0] - v - b) <= 0:
                    continue
                center = [x + u + a / 2, y + v + b / 2]
                if not inside(self.table_pixels, center):
                    continue
                candidate.update(box=[x + u, y + v, a, b], center=center)
                recovered.append(candidate)
            if len(recovered) > 1:
                items[:] = [obj for obj in items if obj["label"] != "cup"] + recovered
                return
            views.extend(recovered)
        if not views:
            return
        candidate = max(views, key=lambda obj: obj["confidence"])
        if candidate["confidence"] < 0.55:
            return
        if any(not same_cup(candidate, other) for other in cups + views):
            items.extend(views)
            return
        # A partial rim in shadow requires strong agreement in both orientations.
        consensus = len(views) == 2 and min(v["confidence"] for v in views) >= 0.6
        if not consensus and not has_rim(image, candidate["box"]):
            return
        if cups:
            u, v, a, b = cups[0]["box"]
            if min(u, v, w - u - a, h - v - b) <= 0:
                return
            items.remove(cups[0])
        if consensus:
            candidate["center"] = [
                sum(pair) / 2 for pair in zip(*(v["center"] for v in views))
            ]
        items.append(candidate)

    def _infer(self, image):
        cv, np = cv_modules()
        h, w = image.shape[:2]
        scale = 416 / max(h, w)
        rw, rh = min(416, round(w * scale)), min(416, round(h * scale))
        padded = np.full((416, 416, 3), 114, np.uint8)
        padded[:rh, :rw] = cv.resize(image, (rw, rh))
        self.net.setInput(cv.dnn.blobFromImage(padded))
        out = self.net.forward()[0]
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


def same_cup(first, second):
    return all(
        abs(u - v) < 0.20 * min(a, b)
        for u, v, a, b in zip(
            first["center"], second["center"], first["box"][2:], second["box"][2:]
        )
    )


def has_rim(image, box):
    """Require an edge-supported ellipse, not just a bright region or a shadow."""
    cv, np = cv_modules()
    x, y, w, h = box
    gray = cv.cvtColor(image[y : y + h, x : x + w], cv.COLOR_BGR2GRAY)
    edges = cv.Canny(cv.GaussianBlur(gray, (5, 5), 1.2), 16, 36)
    contours, _ = cv.findContours(edges, cv.RETR_LIST, cv.CHAIN_APPROX_NONE)
    support = cv.dilate(edges, cv.getStructuringElement(cv.MORPH_ELLIPSE, (13, 13)))
    size = min(w, h)
    for contour in contours:
        if len(contour) < max(12, size):
            continue
        (u, v), (a, b), angle = cv.fitEllipse(contour)
        if not (size * 0.44 < a <= b <= size * 1.1 and a >= b * 0.64):
            continue
        if not (0.25 * w < u < 0.75 * w and 0.18 * h < v < 0.82 * h):
            continue
        rim = cv.ellipse2Poly(
            (round(u), round(v)), (round(a / 2), round(b / 2)), round(angle), 0, 360, 5
        )
        valid = (rim[:, 0] >= 0) & (rim[:, 0] < w) & (rim[:, 1] >= 0) & (rim[:, 1] < h)
        pts = rim[valid]
        if np.count_nonzero(support[pts[:, 1], pts[:, 0]]) >= 0.78 * len(rim):
            return True
    return False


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
        self.last_detection = None
        self.auto = A4Tracker() if cfg.auto_a4 and cfg.camera == "usb" else None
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
                self.auto = (
                    A4Tracker()
                    if self.cfg.auto_a4 and self.cfg.camera == "usb"
                    else None
                )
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
            self.auto = None
            return table

    def detections(self):
        if self.cfg.camera not in ("usb", "sample"):
            raise ValueError("local_camera_required")
        return self.observe(all_classes=True)

    def observe(self, label=None, *, all_classes=False, monitor=False):
        with self.lock:
            frame = self.frame()
            start = time.monotonic()
            if (
                frame.mode == "usb"
                and (label or all_classes or monitor)
                and (not self.last_detection or start - self.last_detection[0] >= 1.5)
            ):
                self.last_detection = (start, False)
            test = frame.mode in ("mock", "sample")
            table = self.table
            if table and table["valid"] and not self.matches(frame, table):
                table["valid"] = False
            if self.auto:
                table = self.auto.update(
                    frame, lambda **kw: fit_table(TablePoints(**kw))
                )
            calibrated = bool(table and table["valid"])
            self.detector.table_pixels = table["pixels"] if calibrated else None
            self.detector.a4_crop = self.auto is not None
            items = (
                self.detector.detect(frame)
                if (label or all_classes or monitor) and frame.mode != "mock"
                else []
            )
            if frame.session and self.frame().session != frame.session:
                self.table = None
                raise ValueError("camera_changed")
            matches = [
                i.copy()
                for i in items
                if (all_classes or monitor or i["label"] == label)
                and visible(i, items, frame.width, frame.height)
            ]
            if calibrated:
                for item in matches:
                    if sum(other["label"] == item["label"] for other in items) != 1:
                        continue
                    if inside(table["pixels"], item["center"]):
                        xy = project(table["matrix"], item["center"])
                        if inside(table["mm"], xy):
                            item["estimate_mm"] = [round(v, 1) for v in xy]
                            if (
                                self.auto
                                and self.cfg.cup_profile == "cylinder_95x82"
                                and item["label"] == "cup"
                                and not all_classes
                            ):
                                base = cup_base(
                                    decode(frame),
                                    table["matrix"],
                                    self.auto.status["size_mm"],
                                    item["box"],
                                    (95, 82, 82),
                                )
                                if base:
                                    item.update(base)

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
            if frame.mode == "usb" and (label or all_classes or monitor):
                self.last_detection = (
                    time.monotonic() - age / 1000,
                    classify("cup") == "found",
                )
            if monitor:
                # Keep rejected boxes local. Do not expose coordinates for non-targets.
                confirmed = {
                    item["label"]: item
                    for item in matches
                    if classify(item["label"]) == "found"
                }
                return dict(
                    a4=self.auto.status if self.auto else None,
                    frame=frame.model_dump(mode="json", exclude={"data_base64"}),
                    calibrated=calibrated,
                    age_ms=age,
                    objects=[
                        dict(
                            confirmed.get(obj["label"], obj),
                            status=classify(obj["label"]),
                        )
                        for obj in items
                    ],
                )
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
                a4=self.auto.status if self.auto else None,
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
