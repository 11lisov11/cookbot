"""Verify the locked application on the UNO Q Linux side, without issuing motion."""

import sys
import time

from arduino.router_bridge import Bridge


def main():
    expected = "CookBot/1;STM32U585;axes=A,B,C,E0;gpio=locked;inputs=unknown"
    error = "router unavailable"
    for _ in range(12):
        client = Bridge()
        try:
            if client.connect(timeout=1):
                reply = client.call("cookbot_info", timeout=1)
                if reply != expected:
                    sys.exit("Unexpected MCU identity or unlocked firmware")
                if client.call("cookbot_display", -1, 0, timeout=1) != 0:
                    sys.exit("Display protocol mismatch")
                print(reply)
                return
        except Exception as exc:
            error = str(exc)
        finally:
            client.disconnect()
        time.sleep(1)
    sys.exit("CookBot MCU not verified: " + error)


if __name__ == "__main__":
    main()
