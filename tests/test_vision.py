from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from unoq_backend.app import create_app
from unoq_backend.config import Settings
from unoq_backend.models import CameraSnapshot


def frame():
    return CameraSnapshot(
        mode="usb",
        width=600,
        height=400,
        source="usb:0",
        session="abc",
        media_type="image/jpeg",
        data_url="test",
        data_base64="test",
    )


def search(client):
    return client.post("/ai/command", json={"command": "Найди чашку"})


def test_no_actuation_on_observations(tmp_path, monkeypatch):
    cfg = Settings(camera="usb", table_path=tmp_path / "table.json")
    app = create_app(cfg)
    ctrl = app.state.controller
    ctrl.transport.send = AsyncMock(side_effect=AssertionError("transport used"))
    current = frame()
    monkeypatch.setattr(ctrl.camera, "snapshot", lambda: current)
    box = dict(label="cup", confidence=0.91, center=[200, 150], box=[170, 130, 60, 40])
    items = [box]
    monkeypatch.setattr(ctrl.vision.detector, "detect", lambda _: items)
    with TestClient(app) as client:
        assert search(client).json()["vision"]["target"] == box
        items.append(dict(box, center=[400, 150], box=[370, 130, 60, 40]))
        result = search(client).json()["vision"]
        assert result["status"] == "multiple" and result["target"] is None
        items[1]["box"] = [175, 130, 60, 40]
        assert search(client).json()["vision"]["objects"] == []
        items.clear()
        assert search(client).json()["vision"]["status"] == "missing"
        items.append(dict(box, confidence=0.48))
        assert not search(client).json()["vision"]["target"]
        current.created_at -= timedelta(seconds=3)
        assert search(client).json()["detail"] == "camera_stale"
        monkeypatch.setattr(
            ctrl.camera,
            "snapshot",
            lambda: (_ for _ in ()).throw(ValueError("unplugged")),
        )
        assert search(client).status_code == 400
        ctrl.transport.send.assert_not_called()


def test_geometry_and_camera_change(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    cfg = Settings(camera="usb", table_path=tmp_path / "table.json")
    app = create_app(cfg)
    ctrl = app.state.controller
    ctrl.transport.send = AsyncMock(side_effect=AssertionError("transport used"))
    current = frame()
    monkeypatch.setattr(ctrl.camera, "snapshot", lambda: current)
    cup = dict(label="cup", confidence=0.9, center=[200, 150], box=[170, 130, 60, 40])
    monkeypatch.setattr(ctrl.vision.detector, "detect", lambda _: [cup])
    table = dict(
        source="usb:0",
        session="abc",
        width=600,
        height=400,
        pixels=[[50, 50], [550, 50], [550, 350], [50, 350]],
        mm=[[0, 0], [1000, 0], [1000, 600], [0, 600]],
        check_pixels=[[300, 200]],
        check_mm=[[500, 300]],
    )
    with TestClient(app) as client:

        def save(**change):
            return client.post("/vision/table", json={**table, **change})

        def xy():
            return search(client).json()["vision"]["target"].get("estimate_mm")

        assert save(pixels=[[1, 1]] * 4).status_code == 400
        assert save(check_mm=[[500, 315]]).json()["errors_mm"] == [15]
        assert xy() is None
        assert save().json()["valid"]
        assert xy() == [300, 200]
        cup["center"] = [25, 100]
        assert xy() is None
        cup["center"] = [200, 150]
        current.width = 700
        assert xy() is None
        current.width = 600
        assert xy() is None
        current.session = "reconnected"
        assert xy() is None and save().status_code == 400
        assert cfg.table_path.exists()
        assert client.delete("/vision/table").is_success
        assert not cfg.table_path.exists()
        ctrl.transport.send.assert_not_called()


def test_opt_in_and_replay(client, monkeypatch):
    assert client.get("/vision/inbox/challenge").status_code == 404
    app = create_app(
        Settings(
            observation_token="inbox", observation_session="my-session", api_token="api"
        )
    )
    app.state.controller.transport.send = AsyncMock(side_effect=AssertionError)
    with TestClient(app) as c:
        path = "/vision/inbox"
        assert c.get(path).status_code == 401
        c.headers["X-CookBot-Token"] = "api"
        assert c.get(path).status_code == 401
        c.headers["X-Observation-Token"] = "inbox"
        nonce = c.get(path + "/challenge").json()["nonce"]
        packet = dict(
            version=1,
            session="my-session",
            frame_id=99,
            captured_ms=1000,
            sent_ms=1010,
            nonce=nonce,
            calibration_id=None,
            objects=[],
            test=True,
        )

        def post(**changes):
            return c.post(path, json={**packet, **changes})

        assert post(session="foreign").status_code == 403
        assert post(command="home").status_code == 422
        assert post(objects=[{"command": "move_axis"}]).status_code == 422
        assert post().is_success and c.get(path).json()["frame_id"] == 99
        from types import SimpleNamespace
        import time

        clock = SimpleNamespace(monotonic=lambda: time.monotonic() + 3)
        monkeypatch.setattr("unoq_backend.observations.time", clock)
        assert c.get(path).json() is None
        assert post().status_code == 409
        nonce = c.get(path + "/challenge").json()["nonce"]
        assert post(nonce=nonce).status_code == 409
        assert post(nonce=nonce, frame_id=100, sent_ms=3000).status_code == 409
        app.state.controller.transport.send.assert_not_called()


def test_one_reader_reopens(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    import numpy as np
    import threading

    app = create_app(Settings(camera="usb"))
    camera = app.state.controller.camera
    lost = threading.Event()
    opened, released = [], []

    class Capture:
        def set(self, *args):
            pass

        def read(self):
            if lost.wait(0.02) and len(opened) == 1:
                return False, None
            return True, np.zeros((120, 160, 3), np.uint8)

        def release(self):
            released.append(self)

    def fake_open(cv):
        opened.append(Capture())
        return opened[-1]

    monkeypatch.setattr(camera, "_open", fake_open)
    with TestClient(app) as c:
        first = c.get("/camera/snapshot").json()
        assert first["mode"] == "usb"
        assert c.get("/camera/stream?frames=1").content.startswith(b"--frame")
        assert len(opened) == 1
        lost.set()
        with camera.lock:
            assert camera.lock.wait_for(lambda: camera.error, timeout=1)
        assert c.get("/vision/frame").status_code == 400
        lost.clear()
        with camera.lock:
            assert camera.lock.wait_for(lambda: camera.latest, timeout=4)
        assert c.get("/camera/snapshot").json()["session"] != first["session"]
    assert released == opened and len(released) == 2


def test_weights_missing(tmp_path):
    pytest.importorskip("cv2")
    from unoq_backend.vision import Detector

    with pytest.raises(ValueError, match="weights_missing"):
        Detector(tmp_path / "absent").detect(frame())


@pytest.mark.skipif(
    not Path("data/coffee.png").exists(), reason="install_vision.py --sample"
)
def test_real_model_on_coffee(tmp_path):
    pytest.importorskip("cv2")
    app = create_app(Settings(camera="sample", table_path=tmp_path / "test"))
    with TestClient(app) as client:
        result = search(client).json()["vision"]
        assert result["test"] and result["status"] == "found"
        assert result["target"]["confidence"] > 0.8
        assert result["target"]["center"] == pytest.approx([292, 157], abs=12)
        response = client.post("/recipes/camera_inspection_demo/run").json()
        assert response["vision"]["status"] == "found"
        assert not client.get("/state").json()["motion_enabled"]


def test_inspection_is_observation_only(client):
    ctrl = client.app.state.controller
    send = ctrl.transport.send
    ctrl.transport.send = AsyncMock(wraps=send)
    assert client.post("/recipes/camera_inspection_demo/run").json()["vision"]["test"]
    assert {call.args[0] for call in ctrl.transport.send.await_args_list} <= {
        "get_state"
    }


def test_base_mode_without_vision(client):
    assert search(client).json()["vision"]["status"] == "mock"
    assert client.get("/vision/frame").headers["cache-control"] == "no-store"
    with TestClient(create_app(Settings(camera="disabled"))) as disabled:
        assert search(disabled).json()["detail"] == "camera_disabled"
        assert disabled.get("/camera/stream").status_code == 400
