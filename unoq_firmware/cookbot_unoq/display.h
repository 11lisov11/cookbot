#pragma once
#include "controller.h"

struct CookDisplay {
  // Only WIFI..PAUSE can be supplied by Linux. The MCU owns all other modes.
  enum Mode { WIFI, CAMERA, READY, SEARCH, CUP, RECIPE, PAUSE,
              BOOT, LOST, STOPPED, ARM, FAULT };
  Mode mode = LOST;
  uint32_t updated = 0;
  uint32_t started = 0;
  bool seen = false;

  bool receive(int code, int percent, uint32_t now) {
    if (code < WIFI || code > PAUSE || percent < 0 || percent > 100) return false;
    updated = now;
    seen = true;
    mode = static_cast<Mode>(code);
    return true;
  }

  Mode select(uint32_t now, Controller::Fault fault, bool moving) {
    if (seen && now - updated >= 2500) seen = false;
    if (fault == Controller::ESTOP) return STOPPED;
    if (fault != Controller::OK) return FAULT;
    if (now - started < 1500) return BOOT;
    if (!seen) return LOST;
    if (mode == WIFI || mode == CAMERA) return mode;
    if (moving) return ARM;
    if (mode == CUP && now - updated >= 1000) return SEARCH;
    return mode;
  }

  enum Light { DARK, GREEN, AMBER, RED };

  static Light light(Mode icon, uint32_t now) {
    if (icon == BOOT) return AMBER;
    if (icon == STOPPED || icon == FAULT || icon == LOST || icon == WIFI || icon == CAMERA)
      return (now / 500) % 2 == 0 ? RED : DARK;
    return GREEN;
  }
};
