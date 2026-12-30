"""UNO Q status only. No motion RPCs, no extra camera captures."""

import logging
import threading
import time
from enum import IntEnum
from pathlib import Path

from .camera import c270_device


class Icon(IntEnum):
    WIFI = 0
    CAMERA = 1
    READY = 2
    SEARCH = 3
    CUP = 4
    RECIPE = 5
    PAUSE = 6


def select_icon(online, camera_ok, observation, recipe, now):
    if not online:
        return Icon.WIFI, 0
    if not camera_ok:
        return Icon.CAMERA, 0
    if recipe.paused:
        return Icon.PAUSE, 0
    if recipe.running and recipe.active_recipe_id != "camera_inspection_demo":
        complete = max(0, recipe.current_step - 1)
        return Icon.RECIPE, min(100, 100 * complete // max(1, recipe.total_steps))
    if observation:
        detected_at, cup = observation
        if 0 <= now - detected_at < 1.5:
            return (Icon.CUP if cup else Icon.SEARCH), 0
    return Icon.READY, 0


def current_icon(controller):
    try:
        online = Path("/sys/class/net/wlan0/operstate").read_text().strip() == "up"
    except OSError:
        online = False
    camera = controller.camera
    camera_ok = False
    if controller.settings.camera == "usb":
        try:
            if controller.settings.camera_device == "c270":
                c270_device()
            with camera.lock:
                camera_ok = camera.thread is None or (
                    not camera.error and camera.latest is not None
                    and time.monotonic() - camera.updated < 1.5
                )
        except (OSError, ValueError):
            pass
    return select_icon(
        online, camera_ok, getattr(controller.vision, "last_detection", None),
        controller.recipe_status(), time.monotonic(),
    )


class MatrixPublisher(threading.Thread):
    """Own a separate Bridge connection so a display timeout cannot delay ESTOP."""

    def __init__(self, controller):
        super().__init__(daemon=True, name="cookbot-display")
        self.controller = controller
        self.done = threading.Event()

    def run(self):
        from arduino.router_bridge import Bridge

        while not self.done.is_set():
            client = Bridge()
            try:
                if not client.connect(timeout=1):
                    raise TimeoutError("router")
                while not self.done.is_set():
                    mode, percent = current_icon(self.controller)
                    if client.call("cookbot_display", int(mode), percent, timeout=1) != 1:
                        raise ValueError("display_rejected")
                    self.done.wait(0.35)
            except Exception as exc:
                logging.getLogger(__name__).warning("Display offline: %s", type(exc).__name__)
            finally:
                client.disconnect()
            self.done.wait(3)
