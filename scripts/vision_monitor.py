"""Local read-only recognition monitor. Run from the project root with -m scripts.vision_monitor."""

import base64
import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from queue import Empty, Full, Queue
from urllib.request import Request, urlopen

import cv2
import numpy as np

from unoq_backend.vision import MAX_AGE

LABELS = {"cup": "Чашка", "bottle": "Бутылка", "apple": "Яблоко"}
GREEN, AMBER = "#68f0b5", "#ffcb62"
PORT = int(os.getenv("COOKBOT_MONITOR_PORT", "8767"))


def overlay_sheet(canvas, sheet, ox, oy, scale):
    states = {
        "searching": "Поиск А4",
        "stabilizing": "Проверяю края А4",
        "need_center": "Не виден крестик в центре А4",
        "center_mismatch": "Проверь центр А4",
    }
    state = sheet["state"]
    if "corners" not in sheet:
        return states[state]
    color = "#62d8ff" if state == "locked" else AMBER
    corners = [(ox + x * scale, oy + y * scale) for x, y in sheet["corners"]]
    canvas.create_polygon(corners, fill="", outline=color, width=2)
    if state != "locked":
        return states[state]
    x, y = corners[0]
    for (u, v), label in ((corners[1], "X"), (corners[3], "Y")):
        end = x + (u - x) * 0.16, y + (v - y) * 0.16
        canvas.create_line(x, y, *end, fill=color, width=4, arrow="last")
        canvas.create_text(
            end[0] + 10,
            end[1] + 11,
            text=label,
            fill="#082033",
            font=("Segoe UI", 11, "bold"),
        )
    cx, cy = sheet["center_px"]
    cx, cy = ox + cx * scale, oy + cy * scale
    canvas.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=color, width=2)
    w, h = sheet["size_mm"]
    return f"А4  {w} × {h} мм    •    Ошибка центра {sheet['center_error_mm']:.1f} мм"


def power_controls(root, address):
    from scripts.unoq_wifi import power

    bar = ttk.Frame(root, padding=6)
    bar.pack(side="bottom", fill="x")
    text = tk.StringVar(value="cookbot.local")
    results = Queue()
    buttons = []

    def wait_result():
        try:
            result = results.get_nowait()
        except Empty:
            root.after(100, wait_result)
            return
        text.set(result)
        for button in buttons:
            button.state(["!disabled"])

    def request(action, label):
        if not messagebox.askyesno(
            "CookBot", f"{label} UNO Q? Камера отключится.", default="no", parent=root
        ):
            return
        for button in buttons:
            button.state(["disabled"])
        text.set("Отправка команды…")

        def send():
            try:
                power(address, action)
            except Exception:
                results.put("Нет подтверждения. Проверь подключение.")
            else:
                results.put(
                    "Остановка Linux. Возможен автозапуск."
                    if action == "halt"
                    else "Перезагрузка UNO Q"
                )

        threading.Thread(target=send, daemon=True).start()
        root.after(100, wait_result)

    for action, label in (("halt", "Выключить"), ("reboot", "Перезагрузить")):
        button = ttk.Button(
            bar, text=label, command=lambda a=action, title=label: request(a, title)
        )
        button.pack(side="right", padx=3)
        buttons.append(button)
    ttk.Label(bar, textvariable=text, wraplength=205).pack(side="left")


def collect(frames, stop):
    request = Request(
        f"http://127.0.0.1:{PORT}/vision/monitor",
        headers={"X-CookBot-Token": os.environ.get("COOKBOT_API_TOKEN", "")},
    )
    last = None
    while not stop.is_set():
        start = time.monotonic()
        try:
            with urlopen(request, timeout=3) as r:
                result = json.load(r)
            frame = result["frame"]
            key = frame["session"], frame["frame_id"]
            if key != last:
                raw = np.frombuffer(
                    base64.b64decode(frame["data_url"].split(",", 1)[1]), np.uint8
                )
                data = cv2.imdecode(raw, cv2.IMREAD_COLOR)
                frames.put_nowait(
                    (time.monotonic() - result["age_ms"] / 1000, result, data)
                )
                last = key
        except Full:
            pass
        except (OSError, ValueError, cv2.error):
            stop.wait(0.35)
        stop.wait(max(0, 0.065 - (time.monotonic() - start)))


def main():
    root = tk.Tk()
    root.title(
        "CookBot | "
        + ("UNO Q · Wi-Fi" if PORT == 8769 else "Распознавание в реальном времени")
    )
    root.geometry(
        f"{min(1120, root.winfo_screenwidth() - 80)}x{min(720, root.winfo_screenheight() - 110)}"
    )
    root.minsize(480, 340)
    root.configure(bg="#101417")
    if PORT == 8769 and os.name == "nt" and os.getenv("COOKBOT_BOARD_HOST"):
        power_controls(root, os.environ["COOKBOT_BOARD_HOST"])
    status = tk.Label(
        root,
        text="Подключение к CookBot…",
        bg="#101417",
        fg=GREEN,
        font=("Segoe UI", 12, "bold"),
        anchor="w",
        padx=14,
        pady=10,
    )
    status.pack(fill="x")
    footer = tk.Label(
        root,
        bg="#101417",
        fg="#e1e9ee",
        anchor="w",
        font=("Segoe UI", 11),
        padx=14,
        pady=9,
    )
    footer.pack(side="bottom", fill="x")
    canvas = tk.Canvas(root, bg="#07090a", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    frames, stop = Queue(maxsize=1), threading.Event()
    threading.Thread(target=collect, args=(frames, stop), daemon=True).start()
    last = time.monotonic()

    def update():
        nonlocal last
        root.after(32, update)
        try:
            last, result, data = frames.get_nowait()
            frame = result["frame"]
            items = result["objects"]
        except Empty:
            if (time.monotonic() - last) * 1000 >= MAX_AGE:
                canvas.delete("all")
                status.config(text="Нет свежих кадров с камеры", fg=AMBER)
                footer.config(text=f"Ожидание CookBot на 127.0.0.1:{PORT}")
            return
        w, h = canvas.winfo_width(), canvas.winfo_height()
        width, height = frame["width"], frame["height"]
        scale = min(w / width, h / height)
        size = max(1, round(width * scale)), max(1, round(height * scale))
        ox, oy = (w - size[0]) / 2, (h - size[1]) / 2
        ppm = cv2.imencode(".ppm", cv2.resize(data, size))[1].tobytes()
        canvas.delete("all")
        canvas.photo = tk.PhotoImage(data=ppm, format="PPM")
        canvas.create_image(ox, oy, image=canvas.photo, anchor="nw")
        source = "USB" if frame["mode"] == "usb" else "ТЕСТ"
        units = "Стол · мм" if result["calibrated"] else "Без калибровки"
        if result.get("a4"):
            units = overlay_sheet(canvas, result["a4"], ox, oy, scale)
        status.config(
            text=f"CookBot    •    {source}    {width} × {height}    •    {units}",
            fg=GREEN if result["calibrated"] else AMBER,
            wraplength=max(250, w - 30),
        )
        notes = []
        for item in items:
            x, y, a, b = item["box"]
            label = LABELS[item["label"]]
            if min(x, y, width - x - a, height - y - b) <= 0:
                reason = "объект обрезан краем кадра"
            elif item["status"] == "multiple":
                reason = "несколько объектов"
            elif item["status"] != "found":
                reason = "цель не подтверждена"
            else:
                reason = ""
            color = AMBER if reason else GREEN
            left, top = ox + scale * x, oy + scale * y
            canvas.create_rectangle(
                left, top, left + a * scale, top + b * scale, outline=color, width=3
            )
            cx, cy = item["center"]
            px, py = ox + scale * cx, oy + scale * cy
            canvas.create_oval(
                px - 5, py - 5, px + 5, py + 5, fill=color, outline="#111"
            )
            tag = canvas.create_text(
                min(left + 6, w - 150),
                top - 18 if top > 34 else top + 18,
                text=f"{label}  {item['confidence']:.1%}",
                font=("Segoe UI", 13, "bold"),
                fill="#101417",
                anchor="w",
            )
            x1, y1, x2, y2 = canvas.bbox(tag)
            bg = canvas.create_rectangle(
                x1 - 5, y1 - 3, x2 + 5, y2 + 3, fill=color, outline=""
            )
            canvas.tag_lower(bg, tag)
            xy = item.get("estimate_mm")
            base = item.get("base_mm")
            if base:
                bx, by = item["base_px"]
                bx, by = ox + bx * scale, oy + by * scale
                canvas.create_line(px, py, bx, by, fill=AMBER, width=2, dash=(4, 4))
                canvas.create_oval(
                    bx - 10, by - 10, bx + 10, by + 10, outline=AMBER, width=3
                )
                canvas.create_oval(
                    bx - 2, by - 2, bx + 2, by + 2, fill=AMBER, outline=""
                )
            location = (
                f"Проекция центра: X ≈ {xy[0]:.1f} мм    Y ≈ {xy[1]:.1f} мм"
                if xy
                else reason
                or (
                    "центр вне листа"
                    if result.get("a4") and result["calibrated"]
                    else "нет координат стола"
                )
            )
            if base:
                notes.append(
                    f"{label} 95 × 82    •    Основание ≈ {base[0]:.1f}, {base[1]:.1f} мм    •    {location}"
                )
            else:
                notes.append(
                    f"{label}    •    {location}    •    центр {cx:.0f}, {cy:.0f} px"
                )
        footer.config(
            text="     ".join(notes) or "Чашка, бутылка и яблоко не обнаружены",
            wraplength=max(w - 30, 200),
        )

    root.bind("<Escape>", lambda _: root.destroy())
    root.after(40, update)
    root.after(250, root.lift)
    root.mainloop()
    stop.set()


if __name__ == "__main__":
    main()
