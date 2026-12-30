import io
import sys
import tarfile
from unittest.mock import Mock

import pytest

from scripts import unoq_wifi as wifi
from scripts import unoq_wifi_setup as setup


def test_power_only_paired_board(monkeypatch, tmp_path):
    hosts = tmp_path / "hosts"
    pin = tmp_path / "pin"
    hosts.write_bytes(b"fixture")
    pin.write_text(wifi.hashlib.sha256(hosts.read_bytes()).hexdigest())
    monkeypatch.setattr(wifi, "HOSTS", hosts)
    monkeypatch.setattr(wifi, "POWER_PIN", pin)
    run = Mock()
    monkeypatch.setattr(wifi, "run", run)
    vault = Mock()
    vault.CredRead.return_value = dict(UserName="arduino", CredentialBlob="test-only".encode("utf-16-le"))
    monkeypatch.setitem(sys.modules, "win32cred", vault)
    for action in ("halt", "reboot"):
        wifi.power("cookbot.local", action)
        assert run.call_args.args[-1].endswith("/usr/sbin/" + action)
        assert "test-only" not in str(run.call_args.args)
        assert run.call_args.kwargs["data"] == b"test-only\n"
    run.reset_mock()
    vault.reset_mock()
    with pytest.raises(ValueError):
        wifi.power("cookbot.local", "halt;id")
    hosts.write_bytes(b"different")
    with pytest.raises(ValueError):
        wifi.power("cookbot.local", "halt")
    vault.CredRead.assert_not_called()
    run.assert_not_called()


def test_usb_shutdown_checks_identity(monkeypatch, tmp_path):
    from scripts import unoq_disconnect as usb

    hosts = tmp_path / "hosts"
    hosts.write_text("cookbot-unoq ssh-ed25519 test")
    monkeypatch.setattr(usb, "HOSTS", hosts)
    monkeypatch.setattr(usb, "check_power_pin", Mock())
    secret = Mock(return_value=b"fixture\n")
    monkeypatch.setattr(usb, "power_input", secret)
    result = Mock(returncode=0, stdout=b"ssh-ed25519 other")
    adb = Mock(return_value=result)
    monkeypatch.setattr(usb, "adb", adb)
    with pytest.raises(ValueError):
        usb.halt()
    secret.assert_not_called()
    result.stdout = b"ssh-ed25519 test"
    usb.halt()
    assert adb.call_args.args[-1].endswith("systemctl --no-block halt")
    assert adb.call_args.kwargs["data"] == b"fixture\n"


def test_generated_linux_password():
    value = setup.new_password()
    assert len(value) == 24 and value.isascii()
    assert not setup.password_error(value, value, "wifi-fixture")
    assert setup.password_error(value, value, value)
    assert setup.password_error(value, "", "wifi-fixture")
    assert setup.password_error("short", "short", "wifi-fixture")


@pytest.mark.parametrize("state", ["P", "L", "NP"])
def test_first_password_checks_live_state_and_uses_stdin(state):
    import shutil
    import subprocess

    shell = shutil.which("sh")
    if not shell:
        pytest.skip("requires a POSIX shell")

    def board(command, data):
        assert command.startswith(wifi.CHECK)
        assert "test-secret" not in command
        # Replace all board operations with shell functions, including sudo.
        stub = """
        passwd() { echo "arduino $state"; }
        sudo() { read -r line; [ "$line" = test-secret ] || return 1; echo called; state=P; }
        """
        result = subprocess.run(
            [shell, "-c", stub + "state=" + state + "\n" + command.replace(wifi.CHECK, "true")],
            input=data.encode(), capture_output=True, check=False,
        )
        assert result.stdout.strip() == (b"called" if state == "NP" else b""), result.stderr
        return result

    assert setup.install_first_password(board, "test-secret") == (state == "NP")


def test_pair_requires_explicit_board_and_pins_identity(monkeypatch, tmp_path):
    key = tmp_path / "key"
    key.touch()
    key.with_suffix(".pub").write_text("ssh-ed25519 demo")
    monkeypatch.setattr(wifi, "KEY", key)
    monkeypatch.setattr(wifi, "SSH_DIR", tmp_path)
    monkeypatch.setattr(wifi, "HOSTS", tmp_path / "hosts")
    fake = Mock(
        side_effect=[
            None,
            None,
            "yes",
            "ssh-ed25519 first",
            None,
            "2: wlan0 inet 192.168.1.23/24",
        ]
    )
    monkeypatch.setattr(wifi, "run", fake)
    assert wifi.pair("test") == "192.168.1.23"
    assert wifi.HOSTS.read_text().strip() == wifi.ALIAS + " ssh-ed25519 first"
    fake.side_effect = [None, None, "yes", "ssh-ed25519 changed"]
    with pytest.raises(ValueError, match="identity changed"):
        wifi.pair("test")
    assert "StrictHostKeyChecking=yes" in wifi.connection("192.168.1.23")
    assert wifi.connection("cookbot.local")[-1] == "arduino@cookbot.local"
    for value in ("8.8.8.8", "127.0.0.1", "--help", "host;exit"):
        with pytest.raises(ValueError):
            wifi.connection(value)


def test_stage_verifies_transfer_without_flash(tmp_path):
    source = tmp_path / "image"
    source.write_bytes(b"fixture")
    remote = Mock(side_effect=["/home/arduino/cookbot/fw.01234567", None])
    wifi.stage(remote, {"sketch.bin": source})
    transfer = remote.call_args
    assert "sha256sum -c" in transfer.args[0]
    assert "openocd" not in str(remote.call_args_list)
    with tarfile.open(fileobj=io.BytesIO(transfer.kwargs["data"])) as archive:
        assert archive.extractfile("sketch.bin").read() == b"fixture"


def test_flash_without_confirmation_never_opens_connection(monkeypatch):
    run = Mock()
    monkeypatch.setattr(wifi, "run", run)
    monkeypatch.setattr(sys, "argv", ["unoq_wifi.py", "flash"])
    with pytest.raises(SystemExit) as exc:
        wifi.main()
    assert exc.value.code != 0
    run.assert_not_called()


def test_no_flash_after_failed_verification(monkeypatch):
    run = Mock(
        side_effect=[None, "/home/arduino/cookbot/fw.abcdefgh", RuntimeError("hash")]
    )
    monkeypatch.setattr(wifi, "run", run)
    monkeypatch.setattr(
        wifi, "firmware", lambda: {"fixture": wifi.ROOT / "requirements.txt"}
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["unoq_wifi.py", "flash", "--host", "192.168.1.23", "--confirm-bare-board"],
    )
    with pytest.raises(RuntimeError, match="hash"):
        wifi.main()
    assert "openocd" not in str(run.call_args_list)
