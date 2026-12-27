#pragma once
#include <stdint.h>

// Pure state machine shared with the host test. One tick emits at most one edge.
// The shipping sketch has no GPIO writer and supplies an unverified envelope.
struct Envelope {
  bool verified;
  uint32_t maxTravel[4];  // relative pulse budget from a verified reference
  uint32_t minPeriodUs;
};

struct Controller {
  static constexpr uint32_t tickUs = 100;
  enum Fault { OK, ESTOP, LINK, LIMIT, CONFIG };
  Fault fault = OK;
  bool enabled = false, step = false, direction = false;
  int axis = -1;
  int32_t sequence = 0;
  uint32_t lastRx = 0, due = 0, rise = 0, period = 0, count = 0, total = 0;
  int32_t position[4] = {};
  uint8_t inputs = 0, stable = 0;
  uint32_t changed = 0;

  void stop(Fault reason) {
    step = enabled = false;  // common EN, never per slot
    axis = -1;
    fault = reason;
  }

  void tick(uint32_t now, uint8_t unsafeMask, bool emergency) {
    if (unsafeMask != inputs) {
      inputs = unsafeMask;
      changed = now;
    }
    if (now - changed >= 5000) stable = inputs;
    if (emergency) return stop(ESTOP);
    if (!enabled) return;
    if (unsafeMask) return stop(LIMIT);  // never delay a stop for debounce
    if (now - lastRx >= 250000) return stop(LINK);
    if (int32_t(now - due) < 0) return;
    if (step) {
      step = false;
      if (count == total) return stop(OK);
      uint32_t ramp = count < total-count ? count : total-count;
      // Anchor to the actual rising edge, never the (quantized) falling edge.
      // A late tick stretches the cycle; it must not trigger catch-up pulses.
      uint32_t gap = period + (ramp < 100 ? (100-ramp)*40 : 0);
      gap = (gap + tickUs - 1) / tickUs * tickUs;
      due = now - rise + tickUs > gap ? now + tickUs : rise + gap;
    } else {
      step = true;
      rise = now;
      position[axis] += direction ? 1 : -1;
      ++count;
      due = now + 5;
    }
  }

  // 0 status, 1 heartbeat, 2 emergency stop, 3 explicit reset, 4 bounded segment.
  int request(uint32_t now, int version, int32_t id, int op, int channel,
              int32_t delta, int32_t interval, const Envelope &cfg) {
    if (op == 2) stop(ESTOP);
    if (version != 1) return 1;
    if (id <= sequence) return 2;
    sequence = id;
    if (op == 0 || op == 2) return 0;
    if (op == 1) {
      if (enabled && now - lastRx >= 250000) stop(LINK);
      lastRx = now;
      return 0;
    }
    if (op == 3 && !enabled && !inputs && !stable && now - changed >= 5000) {
      stop(OK);
      return 0;
    }
    if (op != 4 || enabled || fault != OK || inputs || stable || now - changed < 5000)
      return 3;
    if (!cfg.verified || channel < 0 || channel >= 4 || !delta ||
        cfg.minPeriodUs < 1000 || cfg.minPeriodUs > 100000 ||
        interval < int32_t(cfg.minPeriodUs) || interval % tickUs != 0 ||
        interval > 100000 || delta < -10000 || delta > 10000 ||
        int64_t(position[channel])+delta < 0 ||
        int64_t(position[channel])+delta > cfg.maxTravel[channel]) {
      stop(CONFIG);
      return 4;
    }
    axis = channel;
    direction = delta > 0;
    total = direction ? delta : -delta;
    period = interval;
    count = 0;
    lastRx = now;
    due = now + 3000;  // virtual DIR setup and wake-up margin
    enabled = true;
    return 0;
  }
};
