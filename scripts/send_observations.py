"""Opt-in PC relay. Calls the local detector and strips the image before sending."""

import argparse
import json
import os
import time
from datetime import datetime
from urllib.request import Request, urlopen


def exchange(url, headers, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    with urlopen(
        Request(url, data, {"Content-Type": "application/json", **headers}), timeout=3
    ) as r:
        return json.load(r)


def send(receiver, local, once=False):
    remote = receiver.rstrip("/") + "/vision/inbox"
    headers = {
        "X-Observation-Token": os.environ["COOKBOT_OBSERVATION_TOKEN"],
        "X-CookBot-Token": os.environ["RECEIVER_API_TOKEN"],
    }
    local_auth = {"X-CookBot-Token": os.getenv("COOKBOT_API_TOKEN", "")}
    session = os.environ["COOKBOT_OBSERVATION_SESSION"]
    previous = 0
    while True:
        challenge = exchange(remote + "/challenge", headers)
        result = exchange(
            local + "/ai/command", local_auth, {"command": "Найди чашку"}
        )["vision"]
        frame = result["frame"]
        if not frame["session"]:
            raise ValueError("USB or sample camera required")
        if frame["frame_id"] > previous:
            previous = frame["frame_id"]
            objects = [
                {
                    k: item[k]
                    for k in ("label", "center", "confidence", "estimate_mm")
                    if k in item
                }
                for item in result["objects"]
            ]
            print(
                exchange(
                    remote,
                    headers,
                    dict(
                        version=1,
                        session=session,
                        nonce=challenge["nonce"],
                        frame_id=previous,
                        captured_ms=int(
                            datetime.fromisoformat(frame["created_at"]).timestamp()
                            * 1000
                        ),
                        sent_ms=int(time.time() * 1000),
                        calibration_id=result["calibration_id"],
                        test=result["test"],
                        objects=objects,
                    ),
                ),
                flush=True,
            )
            if once:
                return
        time.sleep(0.4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receiver")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--local", default="http://127.0.0.1:8767")
    args = parser.parse_args()
    send(args.receiver, args.local, args.once)
