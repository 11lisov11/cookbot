import base64
import pytest

from unoq_backend.a4 import find_sheet
from unoq_backend.cup import camera_center, cup_base
from unoq_backend.config import Settings
from unoq_backend.models import CameraSnapshot
from unoq_backend.vision import Detector, Vision

cv = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


def image(dx=0, mark=True):
    frame = np.full((540, 800, 3), 18, np.uint8)
    cv.rectangle(frame, (100 + dx, 60), (694 + dx, 480), (160,) * 3, -1)
    if mark:
        cv.drawMarker(frame, (397 + dx, 270), (20,) * 3, cv.MARKER_TILTED_CROSS, 26, 2)
    return frame


def shot(i, **kwargs):
    jpg = cv.imencode(".jpg", image(**kwargs))[1]
    return CameraSnapshot(
        mode="usb",
        session="one",
        source="usb:0",
        frame_id=i,
        width=800,
        height=540,
        media_type="image/jpeg",
        data_url="test",
        data_base64=base64.b64encode(jpg).decode(),
    )


def test_auto_calibration_lifecycle(tmp_path, monkeypatch):
    vision = Vision(
        Settings(camera="usb", auto_a4=True, table_path=tmp_path / "table.json"), None
    )
    frames = iter(
        [
            shot(1),
            shot(1),
            shot(2),
            shot(3),
            shot(4, mark=False),
            shot(5, dx=36),
            shot(6, dx=36),
            shot(7, dx=36),
            shot(8, dx=36),
        ]
    )
    monkeypatch.setattr(vision, "frame", lambda: current)
    monkeypatch.setattr(
        vision.detector,
        "detect",
        lambda frame: [
            dict(
                label="cup",
                confidence=0.9,
                center=[300.0, 240.0],
                box=[260, 200, 80, 80],
            ),
            dict(
                label="apple",
                confidence=0.8,
                center=[40.0, 100.0],
                box=[25, 85, 30, 30],
            ),
        ],
    )
    for _ in range(3):
        current = next(frames)
        assert not vision.observe(monitor=True)["calibrated"]
    current = next(frames)
    result = vision.observe(monitor=True)
    assert result["a4"]["state"] == "locked"
    assert result["objects"][0]["estimate_mm"] == pytest.approx([100, 90], abs=1.5)
    assert "estimate_mm" not in result["objects"][1]
    current = next(frames)
    assert vision.detections()["calibration_id"]
    for _ in range(2):
        current = next(frames)
        assert not vision.detections()["calibration_id"]
    current = next(frames)
    assert vision.observe("cup")["target"]["estimate_mm"] == pytest.approx(
        [82, 90], abs=1.5
    )
    current = next(frames)
    current.session = "two"
    assert not vision.observe()["calibrated"]


def test_no_false_scale(tmp_path, monkeypatch):
    assert find_sheet(np.zeros((400, 600, 3), np.uint8)) is None
    _, size = find_sheet(cv.rotate(image(), cv.ROTATE_90_CLOCKWISE))
    assert size == (210, 297)
    vision = Vision(
        Settings(camera="usb", auto_a4=True, table_path=tmp_path / "file"), None
    )
    monkeypatch.setattr(vision, "frame", lambda: current)
    for i in range(4):
        current = shot(i, mark=False)
        result = vision.observe()
        assert not result["calibrated"]
    assert result["a4"]["state"] == "need_center"


def test_mirrored_crop(tmp_path, monkeypatch):
    detector = Detector(tmp_path / "model")
    detector.table_pixels = [[100, 60], [694, 60], [694, 480], [100, 480]]
    monkeypatch.setattr(
        detector,
        "_infer",
        lambda crop: (
            []
            if crop.shape[0] == 540
            else [dict(label="bottle", box=[100, 50, 80, 100], confidence=0.8)]
        ),
    )
    (obj,) = detector._sheet_view(image())
    assert obj["box"] == [514, 110, 80, 100]
    assert obj["center"] == [554, 160]


def test_weak_cup_requires_matching_rim(tmp_path, monkeypatch):
    detector = Detector(tmp_path / "model")
    detector.table_pixels = [[100, 60], [694, 60], [694, 480], [100, 480]]

    def check(frame):
        boxes = iter([(414, 110, 0.49), (100, 50, 0.75)])

        def infer(crop):
            x, y, score = next(boxes)
            return [dict(label="cup", box=[x, y, 80, 100], confidence=score)]

        monkeypatch.setattr(detector, "_infer", infer)
        return detector._sheet_view(frame)[0]["confidence"]

    frame = image()
    assert check(frame) == 0.49
    cv.circle(frame, (554, 150), 32, (0, 0, 0), 2)
    assert check(frame) == 0.75


def test_perspective_cup_base():
    # Project an elevated rim independently using a pinhole camera.
    rotation, _ = cv.Rodrigues(np.array([-0.31, 0.02, 0.0]))
    camera = np.array([165.0, 260.0, -480.0])
    k = np.array([[1350.0, 0, 640], [0, 1350.0, 360], [0, 0, 1]])
    pose = np.column_stack((rotation[:, :2], -rotation @ camera))
    matrix = np.linalg.inv(k @ pose)
    foot, height = camera_center(matrix, 1280, 720)
    assert foot == pytest.approx(camera[:2])
    assert height == pytest.approx(480)
    assert camera_center(np.eye(3), 1280, 720) is None
    theta = np.linspace(0, 2 * np.pi, 180)
    world = np.array(
        [90 + 41 * np.cos(theta), 125 + 41 * np.sin(theta), np.full(180, -95.0)]
    )
    projection = k @ rotation @ (world - camera[:, None])
    rim = np.rint((projection[:2] / projection[2]).T).astype(np.int32)
    frame = np.zeros((720, 1280, 3), np.uint8)
    box = cv.boundingRect(rim)

    def measure(diameter):
        return cup_base(frame, matrix, (297, 210), box, (95, diameter, 82))

    assert measure(82) is None
    cv.polylines(frame, [rim], True, (220,) * 3, 4)
    assert measure(82)["base_mm"] == pytest.approx([90, 125], abs=1)
    assert measure(50) is None


def test_short_occlusion_never_returns_stale_position(tmp_path, monkeypatch):
    vision = Vision(
        Settings(camera="usb", auto_a4=True, table_path=tmp_path / "file"), None
    )
    monkeypatch.setattr(vision, "frame", lambda: current)
    for i in range(3):
        current = shot(i)
        result = vision.observe()
    assert result["calibrated"]
    current = shot(4)
    current.data_base64 = base64.b64encode(
        cv.imencode(".jpg", np.zeros_like(image()))[1]
    ).decode()
    assert not vision.observe()["calibrated"]
    assert not vision.observe()["calibrated"]
    current = shot(5, mark=False)
    assert vision.observe()["calibrated"]
