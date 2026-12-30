"""Near-overhead A4 sheet with a measured pencil X at its centre."""

import base64
import time
from collections import deque
from itertools import combinations

from .camera import cv_modules


def _intersect(first, second):
    a, b, c = first
    d, e, f = second
    divisor = a * e - b * d
    return [(b * f - e * c) / divisor, (c * d - f * a) / divisor]


def _line(x, y, u, v):
    return (y - v, u - x, x * v - y * u)


def _pairs(edges):
    cv, np = cv_modules()
    h, w = edges.shape
    size = min(h, w)
    segments = cv.HoughLinesP(
        edges,
        1,
        np.pi / 360,
        int(size * 0.10),
        minLineLength=size * 0.20,
        maxLineGap=size * 0.065,
    )
    groups = [[], []]
    if segments is None:
        return [], []
    for x, y, u, v in segments[:, 0].tolist():
        dx, dy = u - x, v - y
        line = _line(x, y, u, v)
        vertical = abs(dy) > abs(dx)
        if vertical:
            x, y, dx, dy = y, x, dy, dx
        slope = dy / dx
        if abs(slope) > 0.42:
            continue
        mid = y + slope * ((h if vertical else w) / 2 - x)
        groups[vertical].append((abs(dx), mid, slope, line))

    def pairs(group):
        lines = []
        for _, mid, slope, line in sorted(group, reverse=True):
            if all(abs(mid - m) > 6 or abs(slope - s) > 0.045 for m, s, _ in lines):
                lines.append((mid, slope, line))
            if len(lines) == 9:
                break
        return [
            (a, b)
            for (m, s, a), (n, t, b) in combinations(sorted(lines), 2)
            if n - m > size * 0.29 and abs(s - t) < 0.36
        ]

    return pairs(groups[0]), pairs(groups[1])


def _refine(gray, points):
    # Sample normals along all sides. Ignore interruptions by cables and shadows.
    cv, np = cv_modules()
    starts = points[:, None, :]
    delta = np.roll(starts, -1, axis=0) - starts
    normal = delta[:, :, ::-1] * [-1, 1] / np.linalg.norm(delta, axis=2, keepdims=True)
    samples = starts + np.linspace(0.035, 0.965, 60)[None, :, None] * delta
    offsets = np.arange(-8, 9)
    xy = samples[:, :, None, :] + offsets[None, None, :, None] * normal[:, :, None, :]
    x, y = np.rint(xy).astype(int).reshape(-1, 2).T
    profile = gray[y.clip(0, gray.shape[0] - 1), x.clip(0, gray.shape[1] - 1)]
    profile = profile.astype(float).reshape(4, -1, len(offsets))
    diff = profile[:, :, 4:] - profile[:, :, :-4]
    good = (diff.max(axis=2) > 12) & (profile[:, :, -2] - profile[:, :, 1] > 12)
    if good.mean(axis=1).min() < 0.52 or good.mean() < 0.69:
        return None
    positions = samples + (diff.argmax(axis=2) - 6)[:, :, None] * normal
    lines = []
    for side, mask in zip(positions, good):
        dx, dy, x, y = (
            cv.fitLine(np.float32(side[mask]), cv.DIST_HUBER, 0, 0.01, 0.01)
            .ravel()
            .tolist()
        )
        lines.append(_line(x, y, x + dx, y + dy))
    return np.float32([_intersect(lines[i - 1], lines[i]) for i in range(4)])


def _size(p, w, h):
    cv, np = cv_modules()
    if (
        p.min() < 3
        or (p >= [w - 3, h - 3]).any()
        or not cv.isContourConvex(p)
        or cv.contourArea(p) < w * h * 0.12
    ):
        return None
    a, b, c, d = np.linalg.norm(np.roll(p, -1, axis=0) - p, axis=1)
    ratio = (a + c) / (b + d)
    if not (
        0.73 < a / c < 1.37
        and 0.73 < b / d < 1.37
        and 1.24 < max(ratio, 1 / ratio) < 1.64
    ):
        return None
    return (297, 210) if ratio > 1 else (210, 297)


def find_sheet(image, previous=None):
    cv, np = cv_modules()
    h, w = image.shape[:2]
    scale = min(1.0, 640 / max(w, h))
    small = cv.resize(image, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    gray = cv.GaussianBlur(cv.cvtColor(small, cv.COLOR_BGR2GRAY), (5, 5), 1)
    if previous is not None:
        # Re-measure every side, with the last polygon as a search window only.
        refined = _refine(gray, previous * scale)
        if refined is not None:
            size = _size(refined, *gray.shape[::-1])
            if size:
                return refined / scale, size
    rows, cols = _pairs(cv.Canny(gray, 15, 37))
    found = None
    for top, bottom in rows:
        for left, right in cols:
            points = np.float32(
                [
                    _intersect(top, left),
                    _intersect(top, right),
                    _intersect(bottom, right),
                    _intersect(bottom, left),
                ]
            )
            if not _size(points, *gray.shape[::-1]):
                continue
            refined = _refine(gray, points)
            if refined is None:
                continue
            size = _size(refined, *gray.shape[::-1])
            if not size:
                continue
            if found is not None and np.max(np.abs(found[0] - refined)) > 8:
                return None
            found = refined, size
    return (found[0] / scale, found[1]) if found else None


def find_cross(image, points):
    cv, np = cv_modules()
    center = _intersect(_line(*points[0], *points[2]), _line(*points[1], *points[3]))
    radius = max(20, round(cv.contourArea(points) ** 0.5 * 0.05))
    x, y = np.rint(center).astype(int) - radius
    patch = image[y : y + 2 * radius, x : x + 2 * radius]
    gray = cv.cvtColor(cv.resize(patch, (72, 72)), cv.COLOR_BGR2GRAY)
    dark = cv.subtract(cv.GaussianBlur(gray, (15, 15), 4), gray)
    lines = cv.HoughLinesP(
        np.uint8(dark >= 4), 1, np.pi / 180, 11, minLineLength=16, maxLineGap=7
    )
    if lines is None:
        return None
    diagonals = [[], []]
    for a, b, c, d in lines[:, 0].tolist():
        dx, dy = c - a, d - b
        if 0.36 * abs(dx) < abs(dy) < 2.8 * abs(dx):
            diagonals[dy > 0].append(
                (dx * dx + dy * dy, _line(a, b, c, d), min(a, c), max(a, c))
            )
    for _, first, left, right in sorted(diagonals[0], reverse=True):
        for _, second, u, v in sorted(diagonals[1], reverse=True):
            i, j = _intersect(first, second)
            if max(left, u) + 3 < i < min(right, v) - 3 and 12 < i < 60 and 12 < j < 60:
                return [float(x + i * radius / 36), float(y + j * radius / 36)]
    return None


def decode(frame):
    cv, np = cv_modules()
    image = cv.imdecode(
        np.frombuffer(base64.b64decode(frame.data_base64), np.uint8), cv.IMREAD_COLOR
    )
    if image is None or image.shape[:2] != (frame.height, frame.width):
        raise ValueError("invalid_camera_frame")
    return image


class A4Tracker:
    """Keep calibration in RAM only; require visible edges even after locking."""

    def __init__(self):
        self.samples = deque(maxlen=6)
        self.key = self.reference = self.table = self.frame_id = None
        self.status = {"state": "searching"}
        self.last_verified = 0.0

    def update(self, frame, fit):
        cv, np = cv_modules()
        key = frame.source, frame.session, frame.width, frame.height
        if self.key != key:
            self.__init__()
            self.key = key
        if frame.frame_id == self.frame_id:
            return self.table if self.status["state"] == "locked" else None
        self.frame_id = frame.frame_id
        image = decode(frame)
        sheet = find_sheet(image, self.reference)
        if not sheet:
            # Keep only a short-lived reference, never report stale coordinates.
            if self.table is None or time.monotonic() - self.last_verified > 5:
                self.__init__()
            else:
                self.status = {**self.status, "state": "searching"}
            return None
        points, size = sheet
        tolerance = max(3, cv.contourArea(points) ** 0.5 * 0.009)
        if (
            self.reference is None
            or np.linalg.norm(self.reference - points, axis=1).max() > tolerance
        ):
            self.table = None
            self.samples.clear()
            self.reference = points
        if self.table:
            if (
                self.status["state"] == "searching"
                and time.monotonic() - self.last_verified > 5
            ):
                self.table = None
                self.samples.clear()
            else:
                self.last_verified = time.monotonic()
                self.status = {**self.status, "state": "locked"}
                return self.table
        self.status = {
            "state": "stabilizing",
            "corners": points.tolist(),
            "size_mm": size,
        }
        cross = find_cross(image, points)
        self.samples.append((points, cross))
        if len(self.samples) < 3:
            return None
        marks = [m for _, m in self.samples if m is not None]
        if len(marks) < 2:
            self.status["state"] = "need_center"
            return None
        median = np.median([p for p, _ in self.samples], axis=0)
        w, h = size
        table = fit(
            session=frame.session,
            source=frame.source,
            width=frame.width,
            height=frame.height,
            pixels=median.tolist(),
            mm=[[0, 0], [w, 0], [w, h], [0, h]],
            check_pixels=marks,
            check_mm=[[w / 2, h / 2]] * len(marks),
        )
        self.status.update(
            corners=table["pixels"],
            center_px=np.median(marks, axis=0).tolist(),
            center_error_mm=max(table["errors_mm"]),
        )
        if not table["valid"]:
            self.status["state"] = "center_mismatch"
            return None
        self.reference = median
        self.table = table
        self.last_verified = time.monotonic()
        self.status["state"] = "locked"
        return table
