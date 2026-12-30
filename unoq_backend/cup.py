"""Observation only: upright cylindrical cup on the calibrated sheet."""

from .camera import cv_modules


def camera_center(matrix, width, height):
    """Recover the camera centre in sheet coordinates assuming centred square pixels."""
    _, np = cv_modules()
    h = np.linalg.inv(matrix)
    h[:2] -= np.array([[width / 2], [height / 2]]) * h[2]
    h /= h[2, 2]
    # The first two columns of K^-1 H must be orthogonal and equally long.
    u, v = h[2, :2]
    gram = h[:2, :2].T @ h[:2, :2]
    a = np.array([u * u - v * v, 2 * u * v])
    b = np.array([gram[1, 1] - gram[0, 0], -2 * gram[0, 1]])
    if a @ a < 1e-16:
        return None
    f2 = (a @ b) / (a @ a)
    if not (0.45 * max(width, height)) ** 2 < f2 < (2.5 * max(width, height)) ** 2:
        return None
    h[:2] /= np.sqrt(f2)
    h /= np.linalg.norm(h[:, :2]) / np.sqrt(2)
    if np.linalg.norm(h[:, :2].T @ h[:, :2] - np.eye(2)) > 0.045:
        return None
    left, _, right = np.linalg.svd(h[:, :2], full_matrices=False)
    axes = left @ right
    foot = -axes.T @ h[:, 2]
    z = abs(np.cross(*axes.T) @ h[:, 2])
    return foot, float(z)


def cup_base(image, matrix, size, box, dimensions):
    cv, np = cv_modules()
    height, diameter, base = dimensions
    matrix = np.asarray(matrix, dtype=float)
    camera = camera_center(matrix, image.shape[1], image.shape[0])
    if camera is None:
        return None
    foot, z = camera
    if z <= height * 1.5:
        return None
    # A horizontal rim projects to a circle on the paper, enlarged about the
    # camera's perpendicular foot. The handle is not part of this measurement.
    factor = 1 - height / z
    radius = diameter / (2 * factor)
    x, y, w, h = box
    x0, y0 = max(x - w // 6, 0), max(y - h // 6, 0)
    roi = image[y0 : y + h + h // 6, x0 : x + w + w // 6]
    gray = cv.cvtColor(roi, cv.COLOR_BGR2GRAY)
    edges = cv.Canny(cv.GaussianBlur(gray, (7, 7), 1.6), 10, 23)
    pad = max(2, round(min(w, h) * 0.024))
    support = cv.dilate(
        edges, cv.getStructuringElement(cv.MORPH_ELLIPSE, (2 * pad + 1, 2 * pad + 1))
    )
    inv = np.linalg.inv(matrix)
    angle = np.arange(72) * (np.pi / 36)
    unit = np.column_stack((np.cos(angle), np.sin(angle)))
    candidates = []
    for contour in cv.findContours(edges, cv.RETR_LIST, cv.CHAIN_APPROX_NONE)[0]:
        if len(contour) < max(40, min(w, h) * 0.6):
            continue
        pts = cv.perspectiveTransform(np.float32(contour + [x0, y0]), matrix)
        center, (small, large), rotation = cv.fitEllipse(pts)
        # A visible inner lip is slightly smaller than the measured outer rim.
        if not (
            1.76 * radius <= small <= large <= 2.10 * radius and small >= 0.95 * large
        ):
            continue
        angle_rad = np.deg2rad(rotation)
        c, s = np.cos(angle_rad), np.sin(angle_rad)
        rim = np.float32(center + (unit * [small / 2, large / 2]) @ [[c, s], [-s, c]])
        pixels = cv.perspectiveTransform(rim[None], inv)[0] - [x0, y0]
        px, py = np.rint(pixels).astype(int).T
        if (
            px.min() < 0
            or py.min() < 0
            or px.max() >= roi.shape[1]
            or py.max() >= roi.shape[0]
        ):
            continue
        cx, cy = pixels.mean(axis=0) + [x0, y0]
        if not (x + 0.18 * w < cx < x + 0.82 * w and y + 0.1 * h < cy < y + 0.72 * h):
            continue
        if np.count_nonzero(support[py, px]) < 0.78 * len(px):
            continue
        candidates.append(center)
    if not candidates or np.ptp(candidates, axis=0).max() > 5:
        return None
    point = foot + (np.median(candidates, axis=0) - foot) * factor
    if np.any(point < base / 2) or np.any(point > np.asarray(size) - base / 2):
        return None
    pixel = cv.perspectiveTransform(np.float32([[point]]), inv)[0, 0]
    return dict(
        base_mm=np.round(point, 1).tolist(),
        base_px=pixel.tolist(),
        camera_height_estimate_mm=round(z, 1),
    )
