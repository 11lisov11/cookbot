from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient

from unoq_backend.app import create_app
from unoq_backend.config import Settings
from unoq_backend.models import CameraSnapshot
from scripts import send_observations


def test_sender_does_not_count_inference_twice(monkeypatch):
    for key in (
        "COOKBOT_OBSERVATION_TOKEN",
        "RECEIVER_API_TOKEN",
        "COOKBOT_OBSERVATION_SESSION",
    ):
        monkeypatch.setenv(key, key)
    clock = iter([1.0, 1.875, 2.0])
    monkeypatch.setattr(
        send_observations, "time", SimpleNamespace(monotonic=lambda: next(clock))
    )
    packet = {}

    def exchange(url, headers, payload=None):
        if url.endswith("/detections"):
            return dict(
                frame_id=7,
                camera_session="cam",
                captured_ms=1000,
                age_ms=900,
                processing_ms=800,
                test=True,
                statuses={},
                calibration_id=None,
                objects=[],
            )
        if url.endswith("/challenge"):
            return {"nonce": "one"}
        packet.update(payload)
        return {"accepted": True}

    monkeypatch.setattr(send_observations, "exchange", exchange)
    send_observations.send("receiver", "local", once=True)
    assert packet["age_ms"] == 900 + 75 + 125
    assert "TOKEN" not in str(packet)


def test_single_pass_and_hidden_second_cup(tmp_path):
    app = create_app(Settings(camera="sample", table_path=tmp_path / "table"))
    ctrl = app.state.controller
    ctrl.camera.snapshot = Mock(
        return_value=CameraSnapshot(
            mode="sample",
            session="sensor",
            frame_id=4,
            source="usb:0",
            media_type="image/jpeg",
            data_url="private",
            data_base64="private",
        )
    )
    cup = dict(label="cup", confidence=0.9, center=[40, 40], box=[30, 30, 20, 20])
    ctrl.vision.detector.detect = Mock(
        return_value=[
            cup,
            dict(cup, confidence=0.45, box=[90, 30, 20, 20]),
            dict(cup, label="apple", center=[160, 40], box=[150, 30, 20, 20]),
        ]
    )
    with TestClient(app) as c:
        response = c.get("/vision/detections")
        assert response.status_code == 200 and "private" not in response.text
        ctrl.vision.detector.detect.assert_called_once()
        data = response.json()
        assert data["statuses"] == {
            "cup": "multiple",
            "apple": "found",
            "bottle": "missing",
        }
        assert [o["label"] for o in data["objects"]] == ["apple"]


def test_receiver_expiry_and_replay(monkeypatch):
    cfg = Settings(
        camera="pc",
        observation_session="test",
        api_token="api",
        observation_token="relay",
        mega_transport="bridge_sim",
    )
    now = [1.0]
    monkeypatch.setattr(
        "unoq_backend.observations.time", SimpleNamespace(monotonic=lambda: now[0])
    )
    with TestClient(create_app(cfg)) as c:
        path = "/vision/inbox"
        assert c.get("/vision/frame").status_code == 401
        c.headers.update({"X-CookBot-Token": "api", "X-Observation-Token": "relay"})
        assert c.get("/camera/snapshot").status_code == 400
        assert c.get("/camera/stream").status_code == 400
        assert c.get("/vision/monitor").status_code == 400
        assert c.get("/vision/frame").json()["status"] == "waiting"

        def challenge():
            return c.get(path + "/challenge").json()["nonce"]

        packet = dict(
            version=2,
            session="test",
            frame_id=1,
            camera_session="cam1",
            captured_ms=521,
            age_ms=800,
            nonce=challenge(),
            calibration_id=None,
            test=True,
            statuses={"cup": "missing", "bottle": "missing", "apple": "found"},
            objects=[dict(label="apple", center=[12, 15], confidence=0.8)],
        )

        def post(**changes):
            return c.post(path, json={**packet, **changes})

        assert post(session="foreign").status_code == 403
        assert post(command="home").status_code == 422
        assert (
            post(objects=[dict(packet["objects"][0], estimate_mm=[10, 20])]).status_code
            == 422
        )
        assert post(statuses={"apple": "found"}).status_code == 422
        assert post(objects=[]).status_code == 422
        now[0] += 0.1
        assert post().is_success
        assert post().status_code == 409
        assert post(nonce=challenge()).status_code == 409

        def search():
            return c.post("/ai/command", json={"command": "Найди яблоко"}).json()[
                "vision"
            ]

        result = search()
        assert result["status"] == "found" and result["target"]["label"] == "apple"
        assert 900 <= result["age_ms"] <= 901 and result["processing_ms"] == 0
        now[0] += 0.5
        assert 1400 <= search()["age_ms"] <= 1401
        now[0] += 0.1
        expired = search()
        assert expired["status"] == "stale" and expired["target"] is None
        assert post(nonce=challenge(), frame_id=2, age_ms=1500).status_code == 409
