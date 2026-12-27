"""Opt-in PC relay. The local detections endpoint returns no images."""

import argparse
import json
import math
import os
import time
from http.client import HTTPException
from urllib.error import HTTPError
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
        try:
            start = time.monotonic()
            result = exchange(local.rstrip("/") + "/vision/detections", local_auth)
            received = time.monotonic()
            if result["frame_id"] > previous:
                previous = result["frame_id"]
                # Count the local HTTP overhead, not a second copy of inference.
                overhead = max(
                    0, math.ceil((received - start) * 1000) - result["processing_ms"]
                )
                packet = {
                    key: result[key]
                    for key in (
                        "frame_id",
                        "camera_session",
                        "captured_ms",
                        "test",
                        "statuses",
                        "calibration_id",
                        "objects",
                    )
                }
                # Bound the outbound trip to the challenge with its full RTT.
                # A conservative extra return leg is preferable to a stale target.
                nonce = exchange(remote + "/challenge", headers)["nonce"]
                age = (
                    result["age_ms"]
                    + overhead
                    + math.ceil((time.monotonic() - received) * 1000)
                )
                packet.update(
                    version=2,
                    session=session,
                    age_ms=age,
                    nonce=nonce,
                )
                print(exchange(remote, headers, packet), flush=True)
                if once:
                    return
        except (OSError, ValueError, HTTPException) as exc:
            if once or isinstance(exc, HTTPError) and exc.code in (401, 403, 404, 422):
                raise
            print(f"Observation unavailable: {exc}; waiting for next frame", flush=True)
        time.sleep(0.4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receiver")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--local", default="http://127.0.0.1:8767")
    args = parser.parse_args()
    send(args.receiver, args.local, args.once)
