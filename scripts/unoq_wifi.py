"""CookBot UNO Q: pin the SSH host key over USB, then work over Wi-Fi."""

import argparse
import hashlib
import io
import ipaddress
import os
import shlex
import subprocess
import sys
import time
import urllib.request
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SSH_DIR = Path.home() / ".ssh"
KEY = SSH_DIR / "cookbot_unoq_ed25519"
HOSTS = SSH_DIR / "cookbot_unoq_hosts"
ADDRESS = SSH_DIR / "cookbot_unoq_address"
ALIAS = "cookbot-unoq"
BOARD_HOST = "cookbot.local"
CHECK = (
    "grep -aq 'Arduino SA,Imola' /proc/device-tree/model && test $(id -un) = arduino"
)
ENV = "export XDG_RUNTIME_DIR=/run/user/$(id -u); "
SERVICE = "cookbot-vision.service"
POWER_PIN = SSH_DIR / "cookbot_unoq_power_pin"


def power_serial():
    serial = (ROOT / "data" / "unoq_power_serial.txt").read_text(encoding="ascii").strip()
    if not serial.isalnum():
        raise ValueError("Invalid UNO Q power serial")
    return serial


def check_power_pin():
    if hashlib.sha256(HOSTS.read_bytes()).hexdigest() != POWER_PIN.read_text().strip():
        raise ValueError("Different paired board")


def power_input():
    import win32cred

    credential = win32cred.CredRead("CookBot/UNOQ/" + power_serial(), win32cred.CRED_TYPE_GENERIC)
    if credential["UserName"] != "arduino":
        raise ValueError("Different Linux account")
    password = credential["CredentialBlob"].decode("utf-16-le")
    return (password + "\n").encode()


def power(address, action):
    if action not in ("halt", "reboot"):
        raise ValueError("Invalid power action")
    cmd = connection(address)
    check_power_pin()
    guard = CHECK + ' && test "$(hostname)" = cookbot && ! pgrep -x openocd >/dev/null'
    run(*cmd, guard, timeout=15)
    run(*cmd, guard + " && sync && sudo -k -S -p '' /usr/sbin/" + action,
        data=power_input(), timeout=20)


def run(*args, data=None, capture=False, timeout=100):
    proc = subprocess.run(
        args,
        cwd=ROOT,
        input=data,
        check=True,
        timeout=timeout,
        stdout=subprocess.PIPE if capture else None,
    )
    if capture:
        return proc.stdout.decode().strip()


def host(value):
    if value in (BOARD_HOST, "uno-q.local"):
        return value
    address = ipaddress.IPv4Address(value)
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise ValueError("Use the UNO Q LAN address")
    return str(address)


def pair(serial):
    def adb(command, **kw):
        return run("adb", "-s", serial, "shell", "-T", command, **kw)

    adb(CHECK)
    SSH_DIR.mkdir(mode=0o700, exist_ok=True)
    if not KEY.exists():
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", ALIAS, "-f", str(KEY))
    pub = KEY.with_suffix(".pub").read_text().strip()
    if not pub.startswith("ssh-ed25519 ") or "\n" in pub:
        raise ValueError("Invalid public key")
    adb(
        """umask 077 && mkdir -p ~/.ssh && cd ~/.ssh && read -r pub &&
        (grep -qsFx "$pub" authorized_keys || printf '%s\\n' "$pub" >> authorized_keys)""",
        data=(pub + "\n").encode(),
    )
    if (
        adb(
            "test -s /etc/ssh/ssh_host_ed25519_key.pub && echo yes || echo no",
            capture=True,
        )
        == "no"
    ):
        adb("sudo -n /usr/sbin/dpkg-reconfigure openssh-server </dev/null")
    hostkey = adb("cat /etc/ssh/ssh_host_ed25519_key.pub", capture=True).split()
    if not hostkey or hostkey[0] != "ssh-ed25519":
        raise ValueError("Missing UNO Q SSH host key")
    line = ALIAS + " " + " ".join(hostkey[:2])
    if HOSTS.exists() and HOSTS.read_text().strip() != line:
        raise ValueError(
            "Board identity changed. Verify the USB device and host key manually."
        )
    HOSTS.write_text(line + "\n", encoding="ascii")
    adb("sudo -n /usr/bin/systemctl enable ssh && sudo -n /usr/bin/systemctl start ssh")
    ip = adb("ip -4 -o addr show dev wlan0 scope global", capture=True).split()
    if not ip:
        raise SystemExit("SSH key paired. Complete Wi-Fi setup, then run pair again.")
    return host(ip[3].split("/")[0])


def connection(address):
    return [
        "ssh",
        "-i",
        str(KEY),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "HostKeyAlias=" + ALIAS,
        "-o",
        'UserKnownHostsFile="' + HOSTS.as_posix() + '"',
        "-o",
        "ConnectTimeout=6",
        "-o",
        "ServerAliveInterval=15",
        "-o",
        "ServerAliveCountMax=3",
        "arduino@" + host(address),
    ]


def firmware():
    sketch = "unoq_firmware/cookbot_unoq"
    output = ROOT / "dist/unoq-locked"
    command = ["arduino-cli", "compile", "--fqbn", "arduino:zephyr:unoq"]
    props = dict(
        line.split("=", 1)
        for line in run(
            *command, "--show-properties=expanded", sketch, capture=True
        ).splitlines()
        if "=" in line
    )
    if (
        props["version"] != "0.90.0"
        or props["build.variant"] != "arduino_uno_q_stm32u585xx"
    ):
        raise ValueError("Install arduino:zephyr@0.90.0 for UNO Q")
    run(*command, "--output-dir", str(output), sketch, timeout=300)
    return {
        "loader.elf": Path(props["upload.artifacts.loader"]),
        "sketch.bin": output / Path(props["upload.artifacts.sketch"]).name,
        "flash.cfg": Path(props["build.variant.path"]) / props["openocd_cfg"],
        "probe.py": ROOT / "scripts/unoq_probe.py",
    }


def pack(paths):
    buf = io.BytesIO()
    checks = []
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, path in paths.items():
            raw = path.read_bytes()
            if not raw:
                raise ValueError("Empty file: " + name)
            checks.append(hashlib.sha256(raw).hexdigest() + "  " + name)
            header = tarfile.TarInfo(name)
            header.size = len(raw)
            archive.addfile(header, io.BytesIO(raw))
    return buf.getvalue(), "\n".join(checks)


def stage(remote, paths):
    data, checks = pack(paths)
    folder = remote(
        "umask 077 && mktemp -d /home/arduino/cookbot/fw.XXXXXXXX", capture=True
    )
    if (
        not folder.startswith("/home/arduino/cookbot/fw.")
        or not folder.split(".")[-1].isalnum()
    ):
        raise ValueError("Unexpected staging directory")
    cd = "cd " + shlex.quote(folder) + " && "
    remote(
        cd + "tar -xf - && printf '%s\\n' " + shlex.quote(checks) + " | sha256sum -c -",
        data=data,
    )
    return cd


def tunnel(cmd, monitor):
    forward = [
        *cmd[:-1],
        "-o",
        "ExitOnForwardFailure=yes",
        "-N",
        "-L",
        "127.0.0.1:8769:127.0.0.1:8769",
        cmd[-1],
    ]
    if not monitor:
        print("Open http://127.0.0.1:8769 after connection. Ctrl+C closes the tunnel.")
        return run(*forward, timeout=None)
    token = run(
        *cmd,
        """cd ~/cookbot && .venv/bin/python -c 'from unoq_backend.config import Settings;print(Settings().api_token or "")'""",
        capture=True,
    )
    if not token:
        raise SystemExit("Missing board API token")
    with subprocess.Popen(forward) as ssh:
        try:
            for _ in range(25):
                time.sleep(0.25)
                if ssh.poll() is not None:
                    raise SystemExit(
                        "SSH tunnel failed. Check whether port 8769 is busy."
                    )
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8769/settings", timeout=2
                    ) as res:
                        if res.status == 200:
                            break
                except OSError:
                    continue
            else:
                raise SystemExit("CookBot offline. Run the start action.")
            env = dict(os.environ, COOKBOT_API_TOKEN=token, COOKBOT_MONITOR_PORT="8769",
                       COOKBOT_BOARD_HOST=cmd[-1].split("@", 1)[1])
            subprocess.run(
                [sys.executable, "-m", "scripts.vision_monitor"],
                cwd=ROOT,
                env=env,
                check=True,
            )
        finally:
            ssh.terminate()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=(
            "pair",
            "status",
            "build",
            "stage",
            "flash",
            "probe",
            "start",
            "open",
            "monitor",
            "halt",
            "reboot",
        ),
    )
    parser.add_argument("--serial")
    parser.add_argument("--host")
    parser.add_argument("--confirm-bare-board", action="store_true")
    args = parser.parse_args()
    if args.action == "build":
        print(pack(firmware())[1])
        return
    if args.action == "flash" and not args.confirm_bare_board:
        parser.error(
            "Remove the shield, isolate motor power, then confirm --confirm-bare-board"
        )
    if args.action == "pair":
        if not args.serial:
            parser.error("pair requires --serial from adb devices")
        address = pair(args.serial)
    else:
        address = args.host or (
            ADDRESS.read_text().strip() if ADDRESS.exists() else BOARD_HOST
        )
    if args.action in ("halt", "reboot"):
        power(address, args.action)
        print("UNO Q accepted:", args.action)
        return
    cmd = connection(address)

    def remote(command, **options):
        return run(*cmd, command, **options)

    remote(CHECK)
    print("UNO Q verified via SSH:", address, flush=True)
    if args.action == "pair":
        ADDRESS.write_text(address + "\n", encoding="ascii")
    if args.action in ("pair", "status"):
        remote(
            "ip -br addr show wlan0; cat /sys/class/video4linux/video*/name; "
            + ENV
            + "systemctl --user is-active "
            + SERVICE
            + " || true"
        )
    if args.action == "start":
        remote(
            ENV
            + "systemctl --user daemon-reload && systemctl --user enable --now "
            + SERVICE
        )
    if args.action in ("open", "monitor"):
        tunnel(cmd, args.action == "monitor")
    if args.action == "probe":
        remote("cd ~/cookbot && .venv/bin/python unoq_probe.py")
    if args.action in ("stage", "flash"):
        cd = stage(remote, firmware())
        if args.action == "stage":
            print("Transfer verified. No flash or reset.")
            return
        # The installed legacy arduino-flash script targets a different sketch offset.
        # Use the flash script shipped with the exact core that built this sketch.
        remote(
            cd + "/opt/openocd/bin/openocd -s /opt/openocd -f openocd_gpiod.cfg "
            "-c 'tcl port disabled; telnet port disabled; gdb port disabled; "
            "set filename0 loader.elf; set filename1 sketch.bin' -f flash.cfg",
            timeout=300,
        )
        remote(cd + "../.venv/bin/python probe.py")
        remote(
            ENV + "mkdir -p ~/.config/systemd/user/cookbot-vision.service.d && "
            "printf '%s\\n' '[Service]' 'Environment=COOKBOT_MEGA_TRANSPORT=bridge' > "
            "~/.config/systemd/user/cookbot-vision.service.d/bridge.conf && "
            "systemctl --user daemon-reload && systemctl --user restart " + SERVICE
        )


if __name__ == "__main__":
    main()
