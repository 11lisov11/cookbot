#pragma once

#include <ArduinoOTA.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_ota_ops.h>

namespace handwifi {
constexpr char host[] = "cookbot-hand";
struct Config {
  char ssid[33];
  char password[64];
  char ota[49];
};
Config config{};
WebServer http(80);
bool online = false;
String image;
String id;

bool valid(const Config &c) {
  return strnlen(c.ssid, sizeof c.ssid) >= 1 && c.ssid[32] == 0 &&
         strnlen(c.password, sizeof c.password) >= 8 && c.password[63] == 0 &&
         strnlen(c.ota, sizeof c.ota) == 48;
}

String status() {
  return String("{\"device\":\"cookbot_hand_c3\",\"id\":\"") + id +
         "\",\"configured\":" + (valid(config) ? "true" : "false") +
         ",\"wifi_status\":" + int(WiFi.status()) +
         ",\"slot\":\"" + esp_ota_get_running_partition()->label +
         "\",\"image\":\"" + image + "\",\"ip\":\"" + WiFi.localIP().toString() +
         "\",\"ota\":" + (online ? "true" : "false") + ",\"motion_enabled\":false}";
}

void begin() {
  uint8_t digest[32];
  if (esp_partition_get_sha256(esp_ota_get_running_partition(), digest) == ESP_OK) {
    char hex[3];
    for (uint8_t b : digest) {
      snprintf(hex, sizeof hex, "%02x", b);
      image += hex;
    }
  }
  Preferences prefs;
  if (prefs.begin("cb-hand", true)) {
    if (prefs.getBytesLength("config") == sizeof config)
      prefs.getBytes("config", &config, sizeof config);
    prefs.end();
  }
  WiFi.persistent(false);
  WiFi.setHostname(host);
  WiFi.mode(WIFI_STA);
  id = WiFi.macAddress();
  if (!valid(config)) return;
  WiFi.setAutoReconnect(true);
  WiFi.begin(config.ssid, config.password);
  ArduinoOTA.setHostname(host);
  ArduinoOTA.setPassword(config.ota);
  ArduinoOTA.setPort(3232);
  http.on("/health", HTTP_GET, [] { http.send(200, "application/json", status()); });
}

void saveAndRestart(const Config &next) {
  Preferences prefs;
  bool saved = valid(next) && prefs.begin("cb-hand", false) &&
               prefs.putBytes("config", &next, sizeof next) == sizeof next;
  prefs.end();
  if (!saved) {
    Serial.println("{\"ok\":false}");
    return;
  }
  Serial.println("{\"ok\":true,\"restart\":true}");
  Serial.flush();
  delay(300);
  ESP.restart();
}

// USB only. Fixed-length, hex-encoded record; never echo credentials.
void configure(const char *hex) {
  Config next{};
  if (strlen(hex) != sizeof next * 2 || strspn(hex, "0123456789abcdef") != strlen(hex)) {
    Serial.println("{\"ok\":false}");
    return;
  }
  for (size_t i = 0; i < sizeof next; ++i) {
    char pair[] = {hex[2*i], hex[2*i+1], 0};
    reinterpret_cast<uint8_t *>(&next)[i] = strtoul(pair, nullptr, 16);
  }
  saveAndRestart(next);
}

void correctCase(const char *ssid) {
  if (!valid(config) || WiFi.isConnected() || strlen(ssid) > 32 ||
      strcasecmp(config.ssid, ssid) != 0 || !strcmp(config.ssid, ssid)) {
    Serial.println("{\"ok\":false}");
    return;
  }
  Config next = config;
  strlcpy(next.ssid, ssid, sizeof next.ssid);
  saveAndRestart(next);
}

void poll() {
  if (!valid(config)) return;
  static uint32_t lastTry = millis();
  if (!WiFi.isConnected()) {
    if (online) {
      http.stop();
      ArduinoOTA.end();
      online = false;
    }
    if (millis() - lastTry >= 20000) {
      lastTry = millis();
      WiFi.reconnect();
    }
    return;
  }
  if (!online) {
    ArduinoOTA.begin();
    http.begin();
    online = true;
  }
  ArduinoOTA.handle();
  http.handleClient();
}
}
