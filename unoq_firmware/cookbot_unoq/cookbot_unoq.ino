#include <Arduino_RouterBridge.h>
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include "signals.h"

static Controller machine;
static LockedIO signals;
static constexpr Routing routing = {false, {}};
static constexpr Envelope locked = {false, {0, 0, 0, 0}, 0};
static struct k_timer tickTimer;

static void onTick(struct k_timer *) {
  serviceSignals(machine, k_cyc_to_us_floor32(k_cycle_get_64()), signals, routing);
}

// provide_safe runs on the sketch thread. Only virtual signals exist in this build.
String exchangePacket(int version, int id, int op, int axis, int delta, int period) {
  unsigned int key = irq_lock();
  int rc = machine.request(k_cyc_to_us_floor32(k_cycle_get_64()), version, id, op, axis, delta, period, locked);
  int seq = machine.sequence, fault = machine.fault, enabled = machine.enabled;
  irq_unlock(key);
  return String("1,") + id + "," + seq + "," + rc + "," +
         fault + "," + enabled + ",0";
}

void setup() {
  machine.stop(Controller::OK);
  k_timer_init(&tickTimer, onTick, nullptr);
  k_timer_start(&tickTimer, K_USEC(Controller::tickUs), K_USEC(Controller::tickUs));
  if (Bridge.begin()) Bridge.provide_safe("cookbot_v1", exchangePacket);
}

void loop() {
  // No pinMode, pull-ups, reads or writes until level and reset tests are witnessed.
  delay(1);
}
