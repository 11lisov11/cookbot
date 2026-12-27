"""Fetch pinned external artifacts for local inference. No user images are sent."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

FILES = {
    "yolox_nano.onnx": (
        "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx",
        "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d",
    ),
    "coffee.png": (
        "https://raw.githubusercontent.com/scikit-image/scikit-image/v0.24.0/skimage/data/coffee.png",
        "cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7",
    ),
}


def install(sample=False):
    root = Path(__file__).resolve().parents[1] / "data"
    root.mkdir(exist_ok=True)
    for name, (url, digest) in FILES.items():
        if name == "coffee.png" and not sample:
            continue
        path = root / name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            with urlopen(url, timeout=60) as response:
                data = response.read(10_000_000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"checksum_failed:{name}")
            path.write_bytes(data)
        print(name, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true")
    install(parser.parse_args().sample)
