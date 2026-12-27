"""Two real backends and the continuous CLI relay, without a board or camera."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from datetime import datetime, timezone

import httpx
import pytest


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


def wait_for(predicate, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if predicate():
                return
        except httpx.ConnectError:
            pass
        time.sleep(0.04)
    pytest.fail("timeout waiting for relay test condition")


def test_two_backends(tmp_path):
    pytest.importorskip("cv2")
    items = [
        dict(label=label, confidence=0.92, box=[x - 10, 140, 20, 20], center=[x, 150])
        for x, label in zip((200, 300, 400), ("cup", "bottle", "apple"))
    ]

    def scene(n, objects, lost=False):
        tmp = tmp_path / "next"
        tmp.write_text(
            json.dumps(
                dict(
                    id=n,
                    items=objects,
                    lost=lost,
                    stamp=datetime.now(timezone.utc).isoformat(),
                )
            )
        )
        tmp.replace(tmp_path / "scene")

    with ExitStack() as stack:

        def spawn(*args):
            p = subprocess.Popen(
                [sys.executable, *args],
                env={
                    **os.environ,
                    "PYTHONPATH": os.getcwd(),
                    "COOKBOT_API_TOKEN": "pc",
                    "RECEIVER_API_TOKEN": "board",
                    "COOKBOT_OBSERVATION_TOKEN": "relay-key",
                    "COOKBOT_OBSERVATION_SESSION": "test-session",
                },
            )
            stack.callback(p.wait, timeout=5)
            stack.callback(p.terminate)
            return p

        def start(side):
            number = port()
            spawn("tests/relay_server.py", str(tmp_path), side, number)
            client = stack.enter_context(
                httpx.Client(
                    base_url="http://127.0.0.1:" + number,
                    headers={"X-CookBot-Token": side},
                    trust_env=False,
                )
            )
            wait_for(lambda: client.get("/health").is_success)
            return client

        pc = start("pc")
        board = start("board")
        board.headers["X-Observation-Token"] = "relay-key"
        scene(1, items)
        table = dict(
            source="test",
            session="sensor",
            width=600,
            height=400,
            pixels=[[50, 50], [550, 50], [550, 350], [50, 350]],
            mm=[[0, 0], [1000, 0], [1000, 600], [0, 600]],
            check_pixels=[[300, 200]],
            check_mm=[[500, 300]],
        )
        assert pc.post("/vision/table", json=table).json()["valid"]
        relay = spawn(
            "scripts/send_observations.py",
            str(board.base_url),
            "--local",
            str(pc.base_url),
        )

        def search(word="чашку"):
            return (
                board.post("/ai/command", json={"command": "Найди " + word})
                .raise_for_status()
                .json()["vision"]
            )

        def received(n):
            wait_for(lambda: search().get("frame_id") == n)

        def packets():
            return [
                json.loads(line)
                for line in (tmp_path / "packets").read_text().splitlines()
            ]

        received(1)
        for word, label in zip(
            ("чашку", "бутылку", "яблоко"), ("cup", "bottle", "apple")
        ):
            v = search(word)
            assert (
                v["frame_id"] == 1
                and v["test"]
                and v["source"] == "pc"
                and v["frame"] is None
            )
            assert v["target"]["label"] == label and v["target"]["estimate_mm"]
        recipe = board.post("/recipes/camera_inspection_demo/run?label=bottle").json()
        assert recipe["vision"]["target"]["label"] == "bottle"
        raw = packets()[0]
        assert not any(
            s in str(raw)
            for s in ("private", "data_url", "image", "relay-key", "command", "box")
        )
        assert board.post("/vision/inbox", json=raw).status_code == 409
        scene(2, items + [dict(items[0], confidence=0.48, box=[450, 100, 20, 20])])
        received(2)
        assert search()["status"] == "multiple" and search()["target"] is None
        scene(3, [])
        received(3)
        assert search()["status"] == "missing" and search()["target"] is None
        scene(4, items)
        received(4)
        (tmp_path / "offline").touch()
        scene(5, items)
        wait_for(lambda: packets()[-1]["frame_id"] == 5)
        time.sleep(1.55)
        assert search()["status"] == "stale" and search()["target"] is None
        (tmp_path / "offline").unlink()
        scene(6, items)
        received(6)
        assert search()["target"]["estimate_mm"]
        assert pc.delete("/vision/table").is_success
        scene(7, items)
        received(7)
        assert not search()["calibrated"] and "estimate_mm" not in search()["target"]
        scene(8, [], lost=True)
        wait_for(lambda: search()["status"] == "stale")
        scene(9, items)
        received(9)
        assert relay.poll() is None
        # The second POST of frame 1 is the deliberate replay above.
        assert [p["frame_id"] for p in packets()] == [1, 1, 2, 3, 4, 5, 6, 7, 9]
        assert not (tmp_path / "unexpected").exists()
