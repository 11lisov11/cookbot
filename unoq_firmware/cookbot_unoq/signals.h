#pragma once
#include "controller.h"

enum class Reading : uint8_t { Unknown, Clear, Tripped };

struct Inputs {
  Reading limits[3] = {};  // A_MIN, B_MIN, C_MIN. No E0 switch.
  Reading emergency = Reading::Unknown;
};

struct Outputs {
  bool enabled = false;  // common logical EN, not a voltage
  bool step[4] = {};     // socket order X, Y, Z, A
  bool dir[4] = {};
};

// Deliberately has no physical pin API, even when supplied different settings.
struct LockedIO {
  Inputs read() const { return {}; }
  void write(const Outputs &) const {}
};

struct Routing {
  bool verified;
  uint8_t slot[4];  // logical A, B, C, E0 -> socket index

  bool valid() const {
    unsigned used = 0;
    for (auto index : slot) {
      if (index >= 4) return false;
      used |= 1u << index;
    }
    return verified && used == 15;
  }
};

template <typename IO>
void serviceSignals(Controller &c, uint32_t now, IO &io, const Routing &routing) {
  Inputs inputs = io.read();
  uint8_t mask = 0;
  bool known = inputs.emergency != Reading::Unknown;
  for (int i = 0; i < 3; ++i) {
    known &= inputs.limits[i] != Reading::Unknown;
    if (inputs.limits[i] == Reading::Tripped) mask |= 1u << i;
  }

  if (inputs.emergency == Reading::Tripped) {
    c.tick(now, mask, true);
  } else if (!known || !routing.valid()) {
    if (c.enabled) c.stop(Controller::CONFIG);
  } else {
    c.tick(now, mask, false);
  }
  Outputs out;
  if (c.enabled) {
    unsigned slot = routing.slot[c.axis];
    out.enabled = true;
    out.dir[slot] = c.direction;
    out.step[slot] = c.step;
  }
  io.write(out);
}
