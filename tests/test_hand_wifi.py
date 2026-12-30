import hashlib
import struct
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import hand_wifi as hand


def test_credential_roundtrip_and_retry(monkeypatch):
    class NotFound(Exception):
        winerror = 1168

    entries = {}

    def read(target, kind):
        if target not in entries:
            raise NotFound()
        return entries[target]

    def write(entry, flags):
        assert isinstance(entry["CredentialBlob"], str)
        assert entry["TargetName"] not in entries
        entries[entry["TargetName"]] = dict(
            UserName=entry["UserName"],
            CredentialBlob=entry["CredentialBlob"].encode("utf-16-le"),
        )

    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=NotFound))
    monkeypatch.setitem(sys.modules, "win32cred", SimpleNamespace(
        CredRead=read, CredWrite=write, CRED_TYPE_GENERIC=1, CRED_PERSIST_LOCAL_MACHINE=2))
    key = hand.pairing_key("board")
    assert len(key) == 48
    assert hand.pairing_key("board") == key
    with pytest.raises(RuntimeError):
        hand.pairing_key("other")
    assert hand.credentials() == ("board", key)


def test_usb_config_record():
    name = "Кухня"
    key = "a" * 48
    packet = hand.packet(name, "password123", key)
    assert packet.startswith(b"wifi_setup ") and packet.endswith(b"\n")
    assert len(packet) < 320
    fields = struct.unpack("33s64s49s", bytes.fromhex(packet[11:].decode()))
    assert [f.rstrip(b"\0").decode() for f in fields] == [name, "password123", key]


@pytest.mark.parametrize("index, finger", list(enumerate(hand.FINGERS)))
def test_finger_probe_defaults_to_dry(monkeypatch, index, finger):
    ip = "192.0.2.10"
    expected = dict(finger=finger, gpio=3 + index, signal_ms=0)
    post = Mock(side_effect=["a"*32, hand.json.dumps(expected)])
    monkeypatch.setattr(hand, "post", post)
    assert hand.probe(dict(id="test", ip=ip), "key", finger, 1500) == expected
    body = post.call_args.args[2]
    assert body.startswith(f"D{index}1500") and len(body) == 70
    assert body[6:] != hand.probe_body("test", "key", "a"*32, finger, 1500, pulse=True)[6:]
    assert body[6:] != hand.probe_body("test", "key", "b"*32, finger, 1500)[6:]


@pytest.mark.parametrize("us", [1449, 1551])
def test_finger_range(us):
    with pytest.raises(ValueError):
        hand.probe_body("test", "key", "b"*32, "index", us, pulse=True)


def test_no_retry_after_uncertain_delivery(monkeypatch):
    post = Mock(side_effect=["a"*32, TimeoutError()])
    monkeypatch.setattr(hand, "post", post)
    with pytest.raises(TimeoutError):
        hand.probe(dict(id="test", ip="192.0.2.10"), "key", "index", 1500, pulse=True)
    assert post.call_count == 2


def test_extended_burst_requires_separate_opt_in(monkeypatch):
    with pytest.raises(ValueError):
        hand.probe_body("test", "key", "a"*32, "index", 1500, extended=True)
    post = Mock(side_effect=["a"*32, '{"finger":"index","gpio":4,"signal_ms":300}'])
    monkeypatch.setattr(hand, "post", post)
    result = hand.probe(dict(id="test", ip="192.0.2.10"), "key", "index", 1500,
                        pulse=True, extended=True)
    assert result["signal_ms"] == 300
    assert post.call_args.args[2].startswith("B11500")


@pytest.mark.parametrize("name, password", [
    ("", "password"), ("ы" * 17, "password"), ("test", "short"),
    ("test", "a" * 64), ("test", "password\0"),
])
def test_bad_provisioning_input(name, password):
    with pytest.raises(ValueError):
        hand.packet(name, password, "b" * 48)


def test_pairing_rejects_other_devices():
    status = dict(device="cookbot_hand_c3", id="board", motion_enabled=False)
    assert hand.check(status, "board") == status
    for bad in (dict(id="other"), dict(device="uno"), dict(motion_enabled=True)):
        with pytest.raises(ValueError):
            hand.check({**status, **bad}, "board")


@pytest.mark.parametrize("slot, correct", [("ota_1", True), ("ota_0", True), ("ota_1", False)])
def test_verify_reboot_and_image(tmp_path, monkeypatch, slot, correct):
    tool = tmp_path / "Arduino15/packages/esp32/hardware/esp32/3.3.8/tools/espota.py"
    tool.parent.mkdir(parents=True)
    tool.touch()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(hand, "BUILD", tmp_path)
    digest = hashlib.sha256(b"test").digest()
    (tmp_path / "cookbot_hand.ino.bin").write_bytes(b"test" + digest)
    monkeypatch.setattr(hand.subprocess, "run", Mock())
    monkeypatch.setattr(hand.runpy, "run_path", lambda _: {"main": lambda args: 0})
    monkeypatch.setattr(hand.time, "sleep", Mock())
    state = dict(id="board", ip="127.0.0.1", slot="ota_0")
    after = dict(state, slot=slot, image=digest.hex() if correct else "wrong")
    monkeypatch.setattr(hand, "health", Mock(side_effect=[state] + [after] * 35))
    if correct and slot != "ota_0":
        hand.update(state, "test")
    else:
        with pytest.raises(SystemExit, match="not confirmed"):
            hand.update(state, "test")
