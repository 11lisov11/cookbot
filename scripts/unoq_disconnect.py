"""Local, single-board USB handoff for a UNO Q that restarts after halt."""

import subprocess
import tkinter as tk

from scripts.unoq_wifi import CHECK, HOSTS, check_power_pin, power_input, power_serial


def adb(*args, data=b""):
    return subprocess.run(
        ["adb", "-s", power_serial(), *args],
        input=data, capture_output=True, timeout=6,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def halt():
    check_power_pin()
    guard = CHECK + ' && test "$(hostname)" = cookbot && ! pgrep -x openocd >/dev/null'
    identity = adb("shell", "-T", guard + " && cat /etc/ssh/ssh_host_ed25519_key.pub")
    if identity.returncode or identity.stdout.decode().split()[:2] != HOSTS.read_text().split()[1:]:
        raise ValueError("Check USB identity or flashing status")
    command = guard + " && sync && sudo -k -S -p '' /usr/bin/systemctl --no-block halt"
    adb("shell", "-T", command, data=power_input()).check_returncode()


def main():
    root = tk.Tk()
    root.title("CookBot · UNO Q · USB")
    root.attributes("-topmost", True)
    label = tk.Label(root, font=("Segoe UI", 13), padx=24, pady=20, wraplength=470,
                     text="Подготовь кабель. После нажатия отключай USB только по сигналу.")
    label.pack()

    def retry():
        label.config(text="Сигнал пропущен или плата перезапустилась. Проверь подключение.",
                     bg="#fff1cd")
        button.config(state="normal")

    def unplug():
        label.config(text="Отключи USB сейчас", bg="#91edba")
        root.bell()
        root.after(1400, finish)

    def finish():
        label.config(text="Если USB уже отключён, подключи хаб с питанием и камеру. "
                          "Если нет, дождись загрузки и повтори остановку.", bg="#fff1cd")
        button.config(state="normal")

    def poll(left):
        try:
            result = adb("get-state")
        except (OSError, subprocess.SubprocessError):
            retry()
            return
        if result.returncode and b"not found" in result.stderr:
            root.after(800, unplug)
        elif left:
            root.after(100, poll, left - 1)
        else:
            retry()

    def submit():
        button.config(state="disabled")
        label.config(text="Останавливаю Linux. Подожди…", bg="#fff1cd")
        root.update_idletasks()
        try:
            halt()
        except Exception:
            label.config(text="Нет подтверждения остановки. Не отключай USB.")
            button.config(state="normal")
            return
        poll(60)

    button = tk.Button(root, text="Остановить для отключения USB", command=submit,
                       font=("Segoe UI", 12), padx=10, pady=5)
    button.pack(padx=16, pady=16)
    root.mainloop()


if __name__ == "__main__":
    main()
