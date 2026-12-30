"""Pair a CookBot hand over USB and install subsequent firmware over the LAN."""

import argparse
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
from pathlib import Path
import secrets
import runpy
import socket
import struct
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CookBot" / "hand-build"
FQBN = "esp32:esp32:esp32c3:CDCOnBoot=cdc,FlashSize=4M"
HOST = "cookbot-hand.local"
TARGET = "CookBot/Hand/OTA"
FINGERS = ("thumb", "index", "middle", "ring", "little")


def packet(ssid, password, key):
    name, psk = ssid.encode(), password.encode()
    if not (1 <= len(name) <= 32 and 8 <= len(psk) <= 63 and len(key) == 48):
        raise ValueError("SSID: 1–32 байта, пароль Wi-Fi: 8–63 байта.")
    if b"\0" in name + psk:
        raise ValueError("Недопустимый символ.")
    raw = struct.pack("33s64s49s", name, psk, key.encode("ascii"))
    return b"wifi_setup " + raw.hex().encode() + b"\n"


def check(state, identity):
    if (state.get("device") != "cookbot_hand_c3" or state.get("id") != identity
            or state.get("motion_enabled") is not False):
        raise ValueError("Не та плата или движение не заблокировано.")
    return state


def usb(port, command=b"wifi_status\n"):
    import serial
    # Asserting both control lines on open can reboot the C3 USB Serial/JTAG.
    link = serial.Serial(None, 115200, timeout=1.5, write_timeout=2)
    link.dtr = link.rts = False
    link.port = port
    with link:
        time.sleep(0.15)
        link.reset_input_buffer()
        link.write(command)
        for _ in range(12):
            line = link.readline()
            if line.startswith(b"{"):
                return json.loads(line)
            if not line:
                break
    raise OSError("ESP32 did not respond over USB")


def health(host, identity):
    ip = ipaddress.IPv4Address(socket.gethostbyname(host))
    if not ip.is_private or ip.is_loopback or ip.is_unspecified:
        raise ValueError("Нужен адрес в домашней сети.")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://{ip}/health", timeout=3) as response:
        state = check(json.loads(response.read(1024)), identity)
    if state.get("ota") is not True or state.get("ip") != str(ip):
        raise ValueError("OTA недоступно.")
    return state


def credentials():
    import win32cred as cred
    entry = cred.CredRead(TARGET, cred.CRED_TYPE_GENERIC)
    key = entry["CredentialBlob"]
    return entry["UserName"], key.decode("utf-16-le") if isinstance(key, bytes) else key


def pairing_key(identity):
    import win32cred as cred
    import pywintypes
    try:
        owner, key = credentials()
    except pywintypes.error as error:
        if error.winerror != 1168:  # ERROR_NOT_FOUND
            raise
    else:
        if owner != identity or len(key) != 48:
            raise RuntimeError("В Windows уже сохранён ключ другой платы или неверной длины.")
        return key
    key = secrets.token_hex(24)
    # CredWrite takes Unicode on Windows; CredRead returns UTF-16LE bytes.
    cred.CredWrite(dict(Type=cred.CRED_TYPE_GENERIC, TargetName=TARGET,
                        UserName=identity, CredentialBlob=key,
                        Persist=cred.CRED_PERSIST_LOCAL_MACHINE), 0)
    if credentials() != (identity, key):
        raise RuntimeError("Windows не подтвердила запись ключа OTA.")
    return key


def setup(port, identity, ssid, password):
    import pywintypes
    import serial
    check(usb(port), identity)
    try:
        key = pairing_key(identity)
    except (pywintypes.error, TypeError) as error:
        raise RuntimeError("Windows не сохранила ключ OTA. Настройки на плате не изменены.") from error
    request = packet(ssid, password, key)
    if not usb(port, request).get("restart"):
        raise RuntimeError("Плата не приняла настройки.")
    address = None
    status = {}
    for _ in range(25):
        time.sleep(1)
        try:
            status = check(usb(port), identity)
            if status["ota"]:
                address = status["ip"]
                return health(address, identity)["ip"]
        except (serial.SerialException, OSError, json.JSONDecodeError):
            continue
    if address:
        raise RuntimeError(f"ESP в сети: {address}. ПК не видит /health.")
    if not status:
        raise RuntimeError("После записи ESP32 не отвечает по USB.")
    if status.get("wifi_status") == 4:
        raise RuntimeError("ESP32 не смогла подключиться к сети. Проверь пароль и режим защиты роутера.")
    if status.get("wifi_status") == 1:
        raise RuntimeError("Сеть не найдена. Проверь регистр букв в SSID и частоту 2,4 ГГц.")
    raise RuntimeError("Нет адреса Wi-Fi. Проверь имя сети, пароль и поддержку 2,4 ГГц.")


def window(port, identity, ssid=""):
    import tkinter as tk
    from tkinter import ttk
    from concurrent.futures import ThreadPoolExecutor
    root = tk.Tk()
    root.title("CookBot · Кисть · ESP32-C3")
    root.attributes("-topmost", True)
    box = ttk.Frame(root, padding=18)
    box.pack()
    ttk.Label(box, text=f"Домашняя сеть 2,4 ГГц  ·  {port}", font=("Segoe UI", 13)).pack()
    ttk.Label(box, text="Имя сети (SSID)").pack(anchor="w", pady=(12, 2))
    name = ttk.Entry(box, width=48)
    name.pack()
    name.insert(0, ssid)
    ttk.Label(box, text="Пароль Wi-Fi").pack(anchor="w", pady=(10, 2))
    password = ttk.Entry(box, show="*", width=48)
    password.pack()
    visible = tk.BooleanVar()
    ttk.Checkbutton(box, text="Показать пароль", variable=visible,
                    command=lambda: password.configure(show="" if visible.get() else "*")).pack(anchor="w")
    (password if ssid else name).focus_set()
    info = tk.StringVar(value="Пароль передаётся по USB на ESP32.")
    ttk.Label(box, textvariable=info, wraplength=335).pack(pady=12)
    pool = ThreadPoolExecutor(1)

    def finish(task):
        if not task.done():
            return root.after(200, finish, task)
        try:
            address = task.result()
        except (ValueError, RuntimeError) as error:
            info.set(str(error))
        except OSError:
            info.set(f"Нет ответа от {port}. Проверь USB и закрой монитор порта.")
        except Exception as error:
            info.set(f"Ошибка настройки: {type(error).__name__}.")
        else:
            info.set("Подключено: " + address)
            button.configure(text="Закрыть", command=root.destroy)
        button.configure(state="normal")

    def submit():
        button.configure(state="disabled")
        info.set("Проверяю подключение…")
        task = pool.submit(setup, port, identity, name.get(), password.get())
        password.delete(0, "end")
        finish(task)

    button = ttk.Button(box, text="Настроить Wi-Fi", command=submit)
    button.pack(fill="x")
    root.mainloop()
    pool.shutdown()


def update(state, key):
    ota_tool = (Path(os.environ["LOCALAPPDATA"]) / "Arduino15" / "packages" /
                "esp32/hardware/esp32/3.3.8/tools/espota.py")
    if not ota_tool.is_file():
        raise SystemExit("Install Arduino ESP32 core 3.3.8.")
    subprocess.run(["arduino-cli", "compile", "--fqbn", FQBN, "--output-dir",
                    str(BUILD), str(ROOT / "esp32_firmware/cookbot_hand")], check=True)
    binary = BUILD / "cookbot_hand.ino.bin"
    data = binary.read_bytes()
    expected = hashlib.sha256(data[:-32]).digest()
    if data[-32:] != expected or len(data) > 0x140000:
        raise SystemExit("Unexpected application image.")
    ip = state["ip"]
    before = health(ip, state["id"])
    # Pass the OTA key in memory, never via process arguments or a build flag.
    espota = runpy.run_path(str(ota_tool))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((ip, 3232))
        local_ip = sock.getsockname()[0]
    if espota["main"](["-i", ip, "-I", local_ip, "-a", key, "-f", str(binary)]):
        raise SystemExit("OTA transfer failed.")
    for _ in range(35):
        time.sleep(1)
        try:
            now = health(ip, state["id"])
        except (OSError, json.JSONDecodeError):
            continue
        if (now["image"] == expected.hex() and now.get("slot")
                and now["slot"] != before.get("slot")):
            print("OTA verified:", now)
            return
    raise SystemExit("New boot slot and firmware not confirmed; check USB status.")


def probe_body(identity, key, challenge, finger, us, *, pulse=False, extended=False):
    if len(challenge) != 32 or any(ch not in "0123456789abcdef" for ch in challenge):
        raise ValueError("Invalid challenge")
    if not 1450 <= us <= 1550:
        raise ValueError("Outside bench range")
    if extended and not pulse:
        raise ValueError("Extended bench test requires --pulse-unloaded")
    mode = "B" if extended else ("P" if pulse else "D")
    command = f"{mode}{FINGERS.index(finger)}{us:04d}"
    message = f"cookbot-hand:v1:{identity}:{challenge}:{command}".encode()
    return command + hmac.new(key.encode(), message, "sha256").hexdigest()


def post(ip, path, body):
    # Never follow redirects or retry a motion request.
    conn = http.client.HTTPConnection(ip, timeout=3)
    try:
        conn.request("POST", path, body, {"Content-Type": "text/plain"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{path}: HTTP {response.status}")
        return response.read(256).decode()
    finally:
        conn.close()


def probe(state, key, finger, us, *, pulse=False, extended=False):
    ip = state["ip"]
    token = post(ip, "/probe/challenge", "")
    body = probe_body(state["id"], key, token, finger, us, pulse=pulse, extended=extended)
    result = json.loads(post(ip, "/probe", body))
    expected = dict(finger=finger, gpio=FINGERS.index(finger)+3,
                    signal_ms=300 if extended else (60 if pulse else 0))
    if result != expected:
        raise RuntimeError("Unexpected response; do not retry automatically")
    return result


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    pair = commands.add_parser("setup")
    pair.add_argument("--port", required=True)
    pair.add_argument("--id", required=True)
    pair.add_argument("--ssid", default="")
    commands.add_parser("trace").add_argument("--port", required=True)
    for action in ("status", "update"):
        commands.add_parser(action).add_argument("--host", default=HOST)
    test = commands.add_parser("probe")
    test.add_argument("--host", default=HOST)
    test.add_argument("--finger", choices=FINGERS, required=True)
    test.add_argument("--us", type=int, required=True)
    test.add_argument("--pulse-unloaded", action="store_true")
    test.add_argument("--extended", action="store_true", help="15 frames, unloaded bench only")
    args = parser.parse_args()
    if args.action == "setup":
        window(args.port, args.id.upper(), args.ssid)
        return
    identity, key = credentials()
    if args.action == "trace":
        check(usb(args.port), identity)
        print(usb(args.port, b"last_trace\n"))
        return
    state = health(args.host, identity)
    print(state)
    if args.action == "update":
        update(state, key)
    elif args.action == "probe":
        print(probe(state, key, args.finger, args.us, pulse=args.pulse_unloaded, extended=args.extended))


if __name__ == "__main__":
    main()
