#include <Arduino.h>
#include <esp32-hal-rmt.h>
#include <driver/gpio.h>
#include "hand_wifi.h"
#include <mbedtls/md.h>
extern "C" {
#include <mbedtls/constant_time.h>
}

#if !defined(CONFIG_IDF_TARGET_ESP32C3) || !ARDUINO_USB_CDC_ON_BOOT
#error "Select ESP32-C3 with USB CDC On Boot enabled"
#endif

// Proposed direct GPIO mapping. This is not a detected shield pinout.
constexpr struct {
  const char *name;
  uint8_t gpio;
} fingers[] = {
  {"thumb", 3}, {"index", 4}, {"middle", 5}, {"ring", 6}, {"little", 7}
};

// Bench build only: select one unloaded servo and its verified initial pulse.
#ifndef HAND_TEST_GPIO
#define HAND_TEST_GPIO 0
#endif
#ifndef HAND_TEST_US
#define HAND_TEST_US 0
#endif
constexpr bool bench = HAND_TEST_GPIO != 0;
static_assert((!bench && HAND_TEST_US == 0) ||
              (HAND_TEST_GPIO >= 3 && HAND_TEST_GPIO <= 7 &&
               HAND_TEST_US >= 1000 && HAND_TEST_US <= 2000),
              "Specify both the test GPIO and a verified pulse in microseconds");
bool used = false;

// Observe the actual pad during the existing finite transmission. This is
// not feedback from the horn or a measurement at the servo connector.
constexpr size_t maxFrames = 15;
struct PulseTrace {
  uint8_t pin;
  unsigned requested;
  size_t frames;
  volatile uint8_t edges;
  volatile uint32_t times[2 * maxFrames];
  volatile bool invalid;
};
PulseTrace trace{};

void ARDUINO_ISR_ATTR recordEdge() {
  const uint32_t t = micros();
  const uint8_t n = trace.edges;
  if (n >= 2 * maxFrames || gpio_get_level(gpio_num_t(trace.pin)) != (n % 2 == 0)) {
    trace.invalid = true;
    return;
  }
  trace.times[n] = t;
  trace.edges = n + 1;
}

void reportTrace() {
  const uint8_t n = trace.edges;
  const bool complete = n && !trace.invalid && n == 2 * trace.frames;
  Serial.printf("{\"gpio\":%u,\"target_us\":%u,\"edges\":%u,\"complete\":%s,\"high_us\":[",
                trace.pin, trace.requested, n, complete ? "true" : "false");
  for (int i = 1; i < n; i += 2)
    Serial.printf("%s%lu", i == 1 ? "" : ",", (unsigned long)(trace.times[i] - trace.times[i-1]));
  Serial.print("],\"period_us\":[");
  for (int i = 2; i < n; i += 2)
    Serial.printf("%s%lu", i == 2 ? "" : ",", (unsigned long)(trace.times[i] - trace.times[i-2]));
  Serial.println("]}");
}

bool sendFrames(uint8_t pin, unsigned us, size_t count) {
  // Finite hardware waveform, never a free-running PWM channel.
  static rmt_data_t frames[maxFrames] = {};
  if (!count || count > RMT_SYMBOLS_OF(frames)) return false;
  for (auto &frame : frames) {
    frame.level0 = 1;
    frame.duration0 = us;
    frame.level1 = 0;
    frame.duration1 = 20000 - us;
  }
  trace = {};
  trace.pin = pin;
  trace.requested = us;
  trace.frames = count;
  bool ok = rmtInit(pin, RMT_TX_MODE, RMT_MEM_NUM_BLOCKS_1, 1000000);
  if (ok) {
    attachInterrupt(pin, recordEdge, CHANGE);
    ok = rmtSetEOT(pin, LOW) && rmtWrite(pin, frames, count, count * 20 + 150);
    detachInterrupt(pin);
    ok = rmtDeinit(pin) && ok;
    pinMode(pin, INPUT);
  }
  return ok;
}

void probe() {
  if (!bench || used) {
    Serial.println("{\"ok\":false,\"error\":\"probe_locked\"}");
    return;
  }
  used = true;
  bool ok = sendFrames(HAND_TEST_GPIO, HAND_TEST_US, 8);
  Serial.println(ok ? "{\"ok\":true,\"signal_sent_ms\":160}" :
                      "{\"ok\":false,\"error\":\"rmt_error\"}");
}

// One short-lived challenge per request. A signed dry run exercises the same
// checks as a pulse but never attaches the peripheral.
String challenge;
uint32_t issued;
bool pulseFault = false;

void issueChallenge() {
  using namespace handwifi;
  if (pulseFault || millis() - issued < 3000) {
    http.send(429, "text/plain", "locked");
    return;
  }
  char token[33];
  for (int i = 0; i < 4; ++i) snprintf(token + i*8, 9, "%08x", unsigned(esp_random()));
  challenge = token;
  issued = millis();
  http.send(200, "text/plain", challenge);
}

void singleFinger() {
  using namespace handwifi;
  const String body = http.arg("plain");
  if (pulseFault || challenge.isEmpty() || millis() - issued > 2500 ||
      body.length() != 70 || (body[0] != 'D' && body[0] != 'P' && body[0] != 'B') ||
      body[1] < '0' || body[1] > '4' ||
      strspn(body.c_str()+2, "0123456789") < 4) {
    http.send(400, "text/plain", "invalid or expired");
    return;
  }
  const String cmd = body.substring(0, 6);
  const int us = cmd.substring(2).toInt();
  const String message = "cookbot-hand:v1:" + id + ":" + challenge + ":" + cmd;
  challenge = "";
  uint8_t mac[32];
  const auto *sha = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (!sha || mbedtls_md_hmac(sha, (const uint8_t*)config.ota, strlen(config.ota),
                             (const uint8_t*)message.c_str(), message.length(), mac)) {
    http.send(500, "text/plain", "auth error");
    return;
  }
  char expected[65];
  for (int i = 0; i < 32; ++i) snprintf(expected + 2*i, 3, "%02x", mac[i]);
  if (mbedtls_ct_memcmp(expected, body.c_str()+6, 64) || us < 1450 || us > 1550) {
    http.send(403, "text/plain", "denied");
    return;
  }
  const auto &finger = fingers[body[1]-'0'];
  const unsigned frames = body[0] == 'D' ? 0 : (body[0] == 'B' ? 15 : 3);
  if (frames && !sendFrames(finger.gpio, us, frames)) {
    pulseFault = true;
    http.send(500, "text/plain", "pulse fault");
    return;
  }
  http.send(200, "application/json", String("{\"finger\":\"") + finger.name +
            "\",\"gpio\":" + finger.gpio + ",\"signal_ms\":" + (frames * 20) + "}");
}

void setup() {
  for (const auto &finger : fingers) {
    pinMode(finger.gpio, INPUT);
  }
  Serial.setRxBufferSize(1024);
  Serial.begin(115200);
  if (!bench) {
    handwifi::begin();
    handwifi::http.on("/probe/challenge", HTTP_POST, issueChallenge);
    handwifi::http.on("/probe", HTTP_POST, singleFinger);
  }
}

void report(bool levels) {
  Serial.print("{\"ok\":true,\"device\":\"cookbot_hand_c3\",\"motion_enabled\":false,");
  Serial.printf("\"probe_available\":%s,\"probe_gpio\":%d,\"probe_us\":%d,",
                bench && !used ? "true" : "false", HAND_TEST_GPIO, HAND_TEST_US);
  Serial.print(levels ? "\"inputs\":{" : "\"proposed_gpio\":{");
  bool first = true;
  for (const auto &finger : fingers) {
    if (!first) Serial.print(',');
    Serial.printf("\"%s\":%d", finger.name, levels ? digitalRead(finger.gpio) : finger.gpio);
    first = false;
  }
  Serial.println("}}");
}

// USB serial: one ASCII command per line, one JSON reply.
void loop() {
  if (!bench) handwifi::poll();
  static char line[320];
  static size_t length = 0;
  static bool invalid = false;
  if (!Serial.available()) {
    delay(1);
    return;
  }
  int c = Serial.read();
  if (c < 0) return;
  if (c != '\n') {
    if (length < sizeof(line) - 1 && ((c >= 32 && c <= 126) || c == '\r')) line[length++] = c;
    else invalid = true;
    return;
  }
  if (length && line[length - 1] == '\r') --length;
  line[length] = '\0';
  if (!invalid && (!strcmp(line, "hello") || !strcmp(line, "get_state"))) {
    report(false);
  } else if (!invalid && !strcmp(line, "read_inputs")) {
    report(true);
  } else if (!invalid && !strcmp(line, "last_trace")) {
    reportTrace();
  } else if (!invalid && !bench && !strcmp(line, "wifi_status")) {
    Serial.println(handwifi::status());
  } else if (!invalid && !bench && !strncmp(line, "wifi_setup ", 11)) {
    handwifi::configure(line + 11);
  } else if (!invalid && !bench && !strncmp(line, "wifi_case ", 10)) {
    handwifi::correctCase(line + 10);
  } else if (!invalid && !strcmp(line, "probe_once")) {
    probe();
  } else {
    Serial.println("{\"ok\":false,\"error\":\"diagnostics_only\"}");
  }
  memset(line, 0, sizeof line);
  length = 0;
  invalid = false;
}
