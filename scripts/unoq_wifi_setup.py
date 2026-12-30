"""One-time UNO Q setup via a trusted USB cable. Secrets only travel on stdin."""

import argparse
import json
import secrets
import shlex
import string
import subprocess

from scripts.unoq_wifi import CHECK


def new_password():
    alphabet = string.ascii_letters + string.digits + "-_!"
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(24))
        if all(any(c in group for c in value) for group in (
            string.ascii_uppercase, string.ascii_lowercase, string.digits, "-_!"
        )):
            return value


def password_error(value, confirmation, wifi):
    if len(value) < 12:
        return "Пароль Linux слишком короткий: нужно не меньше 12 символов."
    if value != confirmation:
        return "Пароли Linux не совпадают."
    if value == wifi:
        return "Для Linux нужен другой пароль, не пароль Wi-Fi."
    if value != value.strip() or any(c in value for c in "\\:\r\n"):
        return "Убери пробелы по краям, двоеточие и обратную косую черту."
    return ""


def install_first_password(board, value):
    # Check the factory state again on the board, not only when opening the form.
    command = (
        CHECK + ' && test "$(passwd -S | cut -d " " -f2)" = NP'
        ' && sudo -n /usr/local/bin/arduino-passwd'
        ' && test "$(passwd -S | cut -d " " -f2)" = P'
    )
    return board(command, value + "\n").returncode == 0

# NetworkManager stores the profile on the board, not in the project or PC logs.
NETWORK = """
import gi, json, sys, time, uuid
gi.require_version("NM", "1.0")
from gi.repository import GLib, NM
name, psk = json.load(sys.stdin)
client = NM.Client.new(None)
dev = client.get_device_by_iface("wlan0")
if not dev:
    sys.exit(1)
profile = NM.SimpleConnection.new()
connection = NM.SettingConnection.new()
connection.props.id = "CookBot-" + name
connection.props.uuid = str(uuid.uuid4())
connection.props.type = "802-11-wireless"
connection.props.autoconnect = True
radio = NM.SettingWireless.new()
radio.props.ssid = GLib.Bytes.new(name.encode())
radio.props.mode = "infrastructure"
auth = NM.SettingWirelessSecurity.new()
auth.props.key_mgmt = "wpa-psk"
auth.props.psk = psk
for setting in (connection, radio, auth):
    profile.add_setting(setting)
profile.verify()
loop = GLib.MainLoop()
result = []
def connected(client, task, _):
    try:
        result.append(client.add_and_activate_connection_finish(task))
    finally:
        loop.quit()
client.add_and_activate_connection_async(profile,dev,None,None,connected,None)
GLib.timeout_add_seconds(15, loop.quit)
loop.run()
if not result:
    sys.exit(2)
for _ in range(35):
    GLib.MainContext.default().iteration(False)
    if dev.get_state() == NM.DeviceState.ACTIVATED and dev.get_active_connection().get_uuid() == connection.props.uuid:
        sys.exit(0)
    if dev.get_state() == NM.DeviceState.FAILED:
        break
    time.sleep(.5)
saved = client.get_connection_by_uuid(connection.props.uuid)
if saved:
    saved.delete(None)
sys.exit(3)
"""


def main():
    import tkinter as tk
    from tkinter import ttk

    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--ssid", default="")
    args = parser.parse_args()

    def board(command, data=""):
        return subprocess.run(
            ["adb", "-s", args.serial, "shell", "-T", command],
            input=data.encode(),
            capture_output=True,
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def account_status():
        status = board(CHECK + " && passwd -S")
        fields = status.stdout.split()
        if not status.returncode and fields[:1] == [b"arduino"] and len(fields) >= 2:
            return fields[1]

    account = account_status()
    if account not in (b"NP", b"P"):
        raise SystemExit("UNO Q unavailable")
    first = account == b"NP"
    window = tk.Tk()
    window.title("CookBot · UNO Q · USB")
    window.resizable(False, False)
    box = ttk.Frame(window, padding=20)
    box.pack()
    ttk.Label(
        box, text="Подключение UNO Q к Wi-Fi", font=("Segoe UI", 14, "bold")
    ).pack(anchor="w")

    def field(name, secret=True):
        ttk.Label(box, text=name).pack(anchor="w", pady=(12, 3))
        entry = ttk.Entry(box, width=46, show="*" if secret else "")
        entry.pack(fill="x")
        return entry

    ssid = field("Сеть Wi-Fi", False)
    ssid.insert(0, args.ssid)
    wifi = field("Пароль Wi-Fi")
    if first:
        password = field("Новый пароль Linux для arduino (от 12 символов)")
        repeat = field("Повтори пароль Linux")
        actions = ttk.Frame(box)
        actions.pack(fill="x", pady=(8, 0))
        visible = tk.BooleanVar()

        def generate():
            value = new_password()
            for entry in (password, repeat):
                entry.delete(0, "end")
                entry.insert(0, value)
            info.set("Пароль Linux создан. Нажми «Показать» и сохрани его в менеджере паролей до настройки платы.")

        ttk.Button(actions, text="Сгенерировать пароль Linux", command=generate).pack(side="left")
        ttk.Checkbutton(
            actions, text="Показать", variable=visible,
            command=lambda: password.configure(show="" if visible.get() else "*"),
        ).pack(side="right")
    info = tk.StringVar(value="Пароли передаются по USB только на плату.")
    ttk.Label(box, textvariable=info, wraplength=345, foreground="#174a80").pack(anchor="w", pady=12)
    if first:
        generate()

    def apply():
        nonlocal first
        if not ssid.get() or not 8 <= len(wifi.get()) <= 63:
            info.set("Проверь имя сети и пароль Wi-Fi.")
            return
        if first:
            error = password_error(password.get(), repeat.get(), wifi.get())
            if error:
                info.set(error)
                return
        button.state(["disabled"])
        info.set("Настраиваю плату. Не отключай USB.")
        window.update_idletasks()
        try:
            if account_status() != (b"NP" if first else b"P"):
                info.set("Проверь USB и открой настройку заново: статус учётной записи изменился.")
                return
            if first:
                if not install_first_password(board, password.get()):
                    info.set("Не удалось задать пароль Linux.")
                    return
                first = False
                actions.destroy()
                for entry in (password, repeat):
                    entry.delete(0, "end")
                    entry.state(["disabled"])
            response = board(
                "python3 -c " + shlex.quote(NETWORK),
                json.dumps([ssid.get(), wifi.get()]),
            )
            if response.returncode:
                info.set(
                    "Пароль Linux сохранён. Wi-Fi не подключён. Проверь сеть и пароль Wi-Fi."
                )
                return
            wifi.delete(0, "end")
            info.set("Wi-Fi подключён. Можно закрыть окно.")
            button.configure(text="Закрыть", command=window.destroy)
        except (OSError, subprocess.TimeoutExpired):
            info.set("Проверь соединение USB и состояние платы.")
        finally:
            button.state(["!disabled"])

    button = ttk.Button(box, text="Настроить плату", command=apply)
    button.pack(fill="x")
    window.bind("<Return>", lambda event: button.invoke())
    window.after(240, window.lift)
    wifi.focus_set()
    window.mainloop()


if __name__ == "__main__":
    main()
