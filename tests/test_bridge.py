import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from unoq_backend.app import create_app
from unoq_backend.config import Settings
from unoq_backend.matrix import Icon, select_icon
from unoq_backend.recipe_runtime import RecipeRuntime
from unoq_backend.transports import BridgeTransport, SimulatedRouter


def test_display_priorities():
    recipe = RecipeRuntime()
    def icon(online=True, camera=True, detection=(9, True)):
        return select_icon(online, camera, detection, recipe.status, 10)

    assert icon(False, False) == (Icon.WIFI, 0)
    assert icon(camera=False) == (Icon.CAMERA, 0)
    assert icon(detection=(8, True)) == (Icon.READY, 0)
    assert icon(detection=(9, False)) == (Icon.SEARCH, 0)
    assert icon() == (Icon.CUP, 0)
    recipe.start("dry_run_pick_place_demo", 4)
    recipe.step_started(3)
    assert icon() == (Icon.RECIPE, 50)
    recipe.pause()
    assert icon() == (Icon.PAUSE, 0)
    recipe.abort()
    assert icon() == (Icon.CUP, 0)
    assert select_icon(True, False, (9, True), recipe.status, 10) == (Icon.CAMERA, 0)


def test_bridge_sim_locked():
    with TestClient(create_app(Settings(mega_transport="bridge_sim"))) as c:
        state = c.get("/state").json()
        assert state["limit_switches"] == dict(A_MIN=None, B_MIN=None, C_MIN=None)
        assert state["estop_input"] is None
        assert c.get("/state").json()["services"]["mega"] == "bridge_sim"
        assert (
            c.get("/product/readiness").json()["status"] == "no_hardware_product_ready"
        )
        assert c.post("/home").status_code == 400
        assert c.post("/estop").json()["estop"]
        assert not c.post("/estop/clear").json()["motion_enabled"]
        assert not c.get("/hardware/gate/report").json()["ready_for_real_motion"]
        assert not any(
            i["verified"] for i in c.get("/hardware/readiness").json()["items"]
        )


def test_locked_router_replay():
    sim = SimulatedRouter()

    def request(seq, op):
        return sim.call("cookbot_v1", 1, seq, op, 0, 0, 0, 1)

    assert request(1, 0) == "1,1,1,0,0,0,0"
    assert request(1, 1) == "1,1,1,2,0,0,0"
    assert request(2, 4) == "1,2,2,4,4,0,0"


def test_invalid_profile(tmp_path):
    profile = yaml.safe_load(Path("config/unoq_cnc.yaml").read_text())
    profile["slots"]["X"]["dir"] = 8
    (tmp_path / "unoq_cnc.yaml").write_text(yaml.safe_dump(profile))
    with pytest.raises(ValueError):
        BridgeTransport(Settings(mega_transport="bridge_sim", config_dir=tmp_path))


@pytest.mark.skipif(not shutil.which("g++"), reason="host C++ test needs g++")
def test_stm32_controller(tmp_path):
    binary = tmp_path / "controller.exe"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-Wall",
            "-Werror",
            "tests/unoq_controller.cpp",
            "-o",
            str(binary),
        ],
        check=True,
    )
    slots = yaml.safe_load(Path("config/unoq_cnc.yaml").read_text())["slots"]
    indexes = [
        "XYZA".index(next(k for k, v in slots.items() if v["logical"] == axis))
        for axis in ("A", "B", "C", "E0")
    ]
    assert indexes == [1, 0, 2, 3]
    subprocess.run([str(binary), *map(str, indexes)], check=True, timeout=5)


def test_official_bridge_client_over_loopback(monkeypatch):
    sdk = pytest.importorskip("arduino.router_bridge")
    import msgpack
    import socket
    from concurrent.futures import ThreadPoolExecutor

    with socket.socket() as server, ThreadPoolExecutor(1) as pool:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(4)

        def router():
            peer, _ = server.accept()
            with peer:
                peer.settimeout(3)
                stream = msgpack.Unpacker()
                for packet in iter(lambda: peer.recv(4096), b""):
                    stream.feed(packet)
                    for kind, mid, method, args in stream:
                        assert kind == 0 and method == "cookbot_v1"
                        assert args == [1, 1, 0, 0, 0, 0]
                        peer.sendall(msgpack.packb([1, mid, None, "1,1,1,0,0,0,0"]))
                        return True

        future = pool.submit(router)
        bridge = sdk.Bridge(address=f"tcp://127.0.0.1:{server.getsockname()[1]}")
        monkeypatch.setattr(sdk, "Bridge", lambda: bridge)
        with TestClient(create_app(Settings(mega_transport="bridge"))) as client:
            assert client.get("/state").json()["services"]["mega"] == "bridge"
        assert future.result()
