#include <Arduino_RouterBridge.h>
#include <Arduino_LED_Matrix.h>
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include "signals.h"
#include "display.h"

static Arduino_LED_Matrix matrix;
static CookDisplay displayState;
static int rendered = -1;

static void setLights(CookDisplay::Light light) {
  // Both onboard MCU RGB LEDs are active low. No shield pins.
  int red = light == CookDisplay::RED || light == CookDisplay::AMBER ? LOW : HIGH;
  int green = light == CookDisplay::GREEN || light == CookDisplay::AMBER ? LOW : HIGH;
  digitalWrite(LED3_G, green);
  digitalWrite(LED4_G, green);
  digitalWrite(LED3_R, red);
  digitalWrite(LED4_R, red);
}

int displayStatus() {
  return rendered;
}

int displayPacket(int mode, int progress) {
  return displayState.receive(mode, progress, millis()) ? 1 : 0;
}

static Controller machine;
static LockedIO signals;
static constexpr Routing routing = {false, {}};
static constexpr Envelope locked = {false, {0, 0, 0, 0}, 0};
static struct k_timer tickTimer;

// Read-only identity probe. Does not consume a sequence number or reset faults.
String controllerInfo() {
  return String("CookBot/1;STM32U585;axes=A,B,C,E0;gpio=locked;inputs=unknown");
}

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
  matrix.begin();
  matrix.clear();
  matrix.end();
  const int onboard[] = {LED3_R, LED3_G, LED3_B, LED4_R, LED4_G, LED4_B};
  for (int pin : onboard) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, HIGH);
  }
  setLights(CookDisplay::AMBER);
  displayState.started = millis();
  k_timer_init(&tickTimer, onTick, nullptr);
  k_timer_start(&tickTimer, K_USEC(Controller::tickUs), K_USEC(Controller::tickUs));
  if (Bridge.begin()) {
    Bridge.provide_safe("cookbot_v1", exchangePacket);
    Bridge.provide_safe("cookbot_info", controllerInfo);
    Bridge.provide_safe("cookbot_display", displayPacket);
    Bridge.provide_safe("cookbot_display_status", displayStatus);
  }
}

void loop() {
  // Keep the display out of the signal timer and away from the shield pins.
  static uint32_t lastFrame = 0;
  uint32_t now = millis();
  if (now - lastFrame >= 50) {
    lastFrame = now;
    unsigned int key = irq_lock();
    Controller::Fault fault = machine.fault;
    bool moving = machine.enabled;
    irq_unlock(key);
    CookDisplay::Mode icon = displayState.select(now, fault, moving);
    static CookDisplay::Light last = CookDisplay::AMBER;
    CookDisplay::Light next = CookDisplay::light(icon, now);
    if (next != last) {
      setLights(next);
      last = next;
    }
    rendered = static_cast<int>(icon);
  }
  delay(1);
}
