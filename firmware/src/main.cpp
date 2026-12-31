// ============================================================
// REMI v4 firmware - ESP32-S3-Touch-LCD-1.85C-BOX
//   - NEMA17 STEP/DIR (gptimer) + HC-SR04 + izbegavanje prepreke
//   - LVGL lice/emocije/touch/baterija (face.cpp)
//   - mikrofon I2S -> VAD -> server (wake "Hej Remi" na serveru)
//   - zvuk: PCM5101 I2S (audio.cpp)
//   - Wi-Fi: multi-mreža iz NVS + captive portal (Remi-Setup) + QR na ekranu
//   - WS failover: LAN ws:// <-> WSS preko Tailscale Funnela
//   - OTA preko Wi-Fi
// ============================================================

#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include <driver/i2s_std.h>
#include <Preferences.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <ArduinoOTA.h>
#include <math.h>
#include <vector>

#include "pins.h"
#include "I2C_Driver.h"
#include "TCA9554PWR.h"
#include "Display_ST77916.h"
#include "LVGL_Driver.h"
#include "face.h"
#include "motion.h"
#include "audio.h"
#include "BAT_Driver.h"

enum RobotState { R_IDLE, R_LISTENING, R_THINKING, R_SPEAKING };
static RobotState rstate = R_IDLE;
static uint32_t say_until = 0;

static bool     vad_active = false;
static uint32_t vad_start = 0;
static uint32_t vad_last_voice = 0;
static uint32_t vad_cooldown_until = 0;

static WebSocketsClient ws;
static bool ws_ready = false;
static uint32_t ws_last_ping = 0;
static i2s_chan_handle_t mic_chan = nullptr;

// ---------------- Wi-Fi mreze (NVS) --------------------------
#define MAX_NETS 6
static Preferences s_prefs;
struct NetCfg { String ssid; String pass; };
static NetCfg s_nets[MAX_NETS];
static int s_net_count = 0;

static WebServer s_portal(80);
static DNSServer s_dns;
static bool s_portal_active = false;
static uint32_t s_portal_started = 0;
static uint32_t s_reboot_at = 0;
static bool s_wifi_ok = false;
static uint32_t s_wifi_lost_at = 0;
static bool s_ota_started = false;

// ---------------- Server (Remi OS) iz NVS --------------------
// Roditelj u portal upiše IP racunara na kome radi Remi OS + token iz
// setup wizard-a (QR), pa robot pamti adresu u NVS (namespace "remicfg").
// Ako ništa nije upisano, koristi se build-time podrazumevano (REMI_HOST/TOKEN).
static String s_srv_host;
static String s_srv_token;
static uint16_t s_srv_port = REMI_PORT;
struct RemiEp { String host; uint16_t port; String path; bool tls; };
static std::vector<RemiEp> s_eps;
static int s_ep_idx = 0;
static int s_ep_fails = 0;
static bool s_ep_switch = false;
static uint32_t s_ep_switch_at = 0;

static String htmlEscape(const String &in) {
  String out; out.reserve(in.length() + 8);
  for (size_t i = 0; i < in.length(); i++) {
    char c = in[i];
    if (c == '&') out += "&amp;";
    else if (c == '<') out += "&lt;";
    else if (c == '>') out += "&gt;";
    else if (c == '"') out += "&quot;";
    else if (c == '\'') out += "&#39;";
    else out += c;
  }
  return out;
}

static void rebuildEndpoints() {
  s_eps.clear();
  if (s_srv_host.length() && s_srv_token.length()) {
    RemiEp e; e.host = s_srv_host; e.port = s_srv_port; e.path = "/ws"; e.tls = false;
    s_eps.push_back(e);
  }
  if (strlen(REMI_WSS_HOST) > 0 && s_srv_token.length()) {
    RemiEp e; e.host = REMI_WSS_HOST; e.port = REMI_WSS_PORT; e.path = REMI_WSS_PATH; e.tls = true;
    s_eps.push_back(e);
  }
  s_ep_idx = 0; s_ep_fails = 0; s_ep_switch = false;
}

static void serverCfgLoad() {
  s_srv_host = REMI_HOST;
  s_srv_port = REMI_PORT;
  s_srv_token = REMI_TOKEN;
  s_prefs.begin("remicfg", true);
  String h = s_prefs.getString("host", "");
  String t = s_prefs.getString("token", "");
  uint16_t p = s_prefs.getUShort("port", REMI_PORT);
  s_prefs.end();
  if (h.length() && t.length()) {
    s_srv_host = h;
    s_srv_token = t;
    if (p > 0) s_srv_port = p;
  }
  rebuildEndpoints();
  Serial.printf("[CFG] server %s:%u token=%s\n", s_srv_host.c_str(), s_srv_port,
                s_srv_token.length() ? "da" : "NE");
}

static void serverCfgSave(const String &host, uint16_t port, const String &token) {
  if (!host.length() || !token.length()) return;
  s_prefs.begin("remicfg", false);
  s_prefs.putString("host", host);
  s_prefs.putUShort("port", port);
  s_prefs.putString("token", token);
  s_prefs.end();
  s_srv_host = host;
  s_srv_port = port;
  s_srv_token = token;
  rebuildEndpoints();
}

static void netsLoad() {
  s_prefs.begin("remiwifi", true);
  String s = s_prefs.getString("nets", "");
  s_prefs.end();
  if (!s.length()) return;
  JsonDocument doc;
  if (deserializeJson(doc, s)) return;
  for (JsonObject o : doc.as<JsonArray>()) {
    if (s_net_count >= MAX_NETS) break;
    String ss = o["s"] | "";
    if (!ss.length()) continue;
    s_nets[s_net_count].ssid = ss;
    s_nets[s_net_count].pass = o["p"] | "";
    s_net_count++;
  }
}

static void netsSave() {
  JsonDocument doc;
  JsonArray arr = doc.to<JsonArray>();
  for (int i = 0; i < s_net_count; i++) {
    JsonObject o = arr.add<JsonObject>();
    o["s"] = s_nets[i].ssid;
    o["p"] = s_nets[i].pass;
  }
  String out; serializeJson(doc, out);
  s_prefs.begin("remiwifi", false);
  s_prefs.putString("nets", out);
  s_prefs.end();
}

static bool netsAdd(const String &ssid, const String &pass) {
  if (!ssid.length()) return false;
  for (int i = 0; i < s_net_count; i++) {
    if (s_nets[i].ssid == ssid) { s_nets[i].pass = pass; netsSave(); return true; }
  }
  if (s_net_count >= MAX_NETS) {
    for (int i = 1; i < MAX_NETS; i++) s_nets[i - 1] = s_nets[i];
    s_net_count = MAX_NETS - 1;
  }
  s_nets[s_net_count].ssid = ssid;
  s_nets[s_net_count].pass = pass;
  s_net_count++;
  netsSave();
  return true;
}

static bool wifiTryKnown() {
  if (s_net_count == 0) return false;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  for (int i = 0; i < s_net_count; i++) {
    Serial.printf("[WIFI] proba: %s\n", s_nets[i].ssid.c_str());
    WiFi.begin(s_nets[i].ssid.c_str(), s_nets[i].pass.c_str());
    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < 6000) delay(100);
    if (WiFi.status() == WL_CONNECTED) {
      Serial.printf("[WIFI] OK %s, IP %s\n", s_nets[i].ssid.c_str(), WiFi.localIP().toString().c_str());
      return true;
    }
    WiFi.disconnect(true);
    delay(120);
  }
  return false;
}

// ---------------- Captive portal ----------------------------
static const char PORTAL_HEAD[] PROGMEM =
  "<!doctype html><html><head><meta charset='utf-8'>"
  "<meta name='viewport' content='width=device-width,initial-scale=1'>"
  "<title>Remi Wi-Fi</title><style>body{font-family:sans-serif;margin:16px;max-width:480px}"
  "input,button{font-size:16px;padding:8px;margin:4px 0;width:100%;box-sizing:border-box}</style></head><body>"
  "<h2>Remi - Wi-Fi подешавање</h2>";

static void portalHandleRoot() {
  WiFi.mode(WIFI_AP_STA);
  int n = WiFi.scanNetworks();
  String page = FPSTR(PORTAL_HEAD);
  page += "<p>Изабери мрежу (или упиши SSID ручно):</p>";
  page += "<form method='POST' action='/save'>";
  if (n > 0) {
    page += "<select name='ssid' style='font-size:16px;padding:8px;width:100%'>";
    page += "<option value=''>-- изабери мрежу --</option>";
    for (int i = 0; i < n; i++) {
      String nm = WiFi.SSID(i);
      page += "<option value='" + nm + "'>" + nm + " (" + String(WiFi.RSSI(i)) + " dBm)</option>";
    }
    page += "</select><br><small>или SSID:</small>";
  }
  page += "<input name='ssid' placeholder='SSID мреже' required>";
  page += "<input name='pass' type='password' placeholder='Лозинка'>";

  // Server (Remi OS) — može biti prefilovano preko ?host=&port=&token= (QR sa računara)
  String preHost = s_srv_host, preToken = s_srv_token, prePort = String(s_srv_port);
  if (s_portal.hasArg("host")) preHost = s_portal.arg("host");
  if (s_portal.hasArg("port")) prePort = s_portal.arg("port");
  if (s_portal.hasArg("token")) preToken = s_portal.arg("token");
  page += "<h3>Remi OS сервер (на рачунару)</h3>";
  page += "<p><small>Упиши податке из Remi OS setup-а (IP рачунара и токен). "
          "Ако само мењаш Wi-Fi, ово остави како јесте.</small></p>";
  page += "<input name='host' placeholder='IP рачунара (нпр. 192.168.10.161)' value='" + htmlEscape(preHost) + "'>";
  page += "<input name='port' placeholder='8770' value='" + htmlEscape(prePort) + "'>";
  page += "<input name='token' placeholder='Токен из Remi OS setup-а' value='" + htmlEscape(preToken) + "'>";
  page += "<button type='submit'>Сачувај и повежи</button></form>";
  if (s_net_count > 0) {
    page += "<h3>Сачуване мреже</h3><ul>";
    for (int i = 0; i < s_net_count; i++) page += "<li>" + s_nets[i].ssid + "</li>";
    page += "</ul>";
  }
  page += "</body></html>";
  s_portal.send(200, "text/html; charset=utf-8", page);
}

static void portalHandleSave() {
  String ssid = s_portal.arg("ssid");
  String pass = s_portal.arg("pass");
  ssid.trim();
  if (!ssid.length()) {
    s_portal.send(400, "text/plain", "SSID је обавезан");
    return;
  }
  netsAdd(ssid, pass);
  // Server (Remi OS): upiši samo ako su host i token popunjeni.
  String host = s_portal.arg("host");
  String token = s_portal.arg("token");
  String portS = s_portal.arg("port");
  host.trim(); token.trim(); portS.trim();
  if (host.length() && token.length()) {
    int port = portS.length() ? atoi(portS.c_str()) : 8770;
    if (port <= 0 || port > 65535) port = 8770;
    serverCfgSave(host, (uint16_t)port, token);
    Serial.printf("[CFG] server sacuvan: %s:%d\n", host.c_str(), port);
  }
  s_portal.send(200, "text/html; charset=utf-8",
    "<html><head><meta charset='utf-8'></head><body><h3>Сачувано! Remi се рестартује и повезује на мрежу...</h3></body></html>");
  s_reboot_at = millis() + 1500;
}

static void portalNotFound() {
  s_portal.sendHeader("Location", String("http://192.168.4.1/"), true);
  s_portal.send(302, "text/plain", "Иди на http://192.168.4.1/");
}

static void startPortal() {
  if (s_portal_active) return;
  Serial.println("[WIFI] Captive portal start");
  ws_ready = false;
  ws.disconnect();
  WiFi.mode(WIFI_AP_STA);
  WiFi.disconnect(false);
  WiFi.softAP(REMI_WIFI_AP_SSID, REMI_WIFI_AP_PASS);
  s_dns.start(53, "*", WiFi.softAPIP());
  s_portal.on("/", HTTP_GET, portalHandleRoot);
  s_portal.on("/save", HTTP_POST, portalHandleSave);
  s_portal.onNotFound(portalNotFound);
  s_portal.begin();
  s_portal_active = true;
  s_portal_started = millis();
  face_set_status("");
  face_show_setup(true, REMI_WIFI_AP_SSID, REMI_WIFI_AP_PASS, "http://192.168.4.1");
  Serial.printf("[WIFI] AP '%s' pass '%s' -> http://192.168.4.1/\n", REMI_WIFI_AP_SSID, REMI_WIFI_AP_PASS);
}

// ---------------- WebSocket endpointi (LAN <-> WSS Funnel) --
// Endpointi se pune u rebuildEndpoints(): LAN iz NVS/build-a + opcioni WSS fallback.
static void onWsEvent(WStype_t type, uint8_t *payload, size_t len);

static void wsStart() {
  if (s_portal_active) return;
  if (s_eps.empty()) {
    ws_ready = false;
    face_set_status("Нема сервера");
    Serial.println("[WS] nema servera (podesi u portal-u)");
    return;
  }
  if (s_ep_idx < 0 || s_ep_idx >= (int)s_eps.size()) s_ep_idx = 0;
  const RemiEp &e = s_eps[s_ep_idx];
  Serial.printf("[WS] %s:%u%s (%s)\n", e.host.c_str(), e.port, e.path.c_str(), e.tls ? "wss" : "ws");
  ws.disconnect();
  if (e.tls) ws.beginSSL(e.host.c_str(), e.port, e.path.c_str());
  else       ws.begin(e.host.c_str(), e.port, e.path.c_str());
  ws.onEvent(onWsEvent);
  ws.setReconnectInterval(3000);
  ws.enableHeartbeat(15000, 3000, 2);
}

// ---------------- I2S mikrofon (ICS-43434) -------------------
static void setupMic() {
  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  if (i2s_new_channel(&chan_cfg, NULL, &mic_chan) != ESP_OK) {
    Serial.println("[I2S] mic channel fail");
    return;
  }
  i2s_std_config_t std_cfg = {};
  std_cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000);
  std_cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  std_cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  std_cfg.gpio_cfg.bclk = (gpio_num_t)PIN_MIC_SCK;
  std_cfg.gpio_cfg.ws   = (gpio_num_t)PIN_MIC_WS;
  std_cfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
  std_cfg.gpio_cfg.din  = (gpio_num_t)PIN_MIC_SD;
  i2s_channel_init_std_mode(mic_chan, &std_cfg);
  i2s_channel_enable(mic_chan);
  Serial.println("[I2S] mic OK");
}

static void micPump() {
  if (!mic_chan) return;
  static int32_t raw[512];
  static int16_t out[512];
  size_t got = 0;
  if (i2s_channel_read(mic_chan, raw, sizeof(raw), &got, 0) != ESP_OK || got == 0) return;
  size_t n = got / sizeof(int32_t);
  float sum = 0;
  for (size_t i = 0; i < n; i++) {
    out[i] = (int16_t)(raw[i] >> 16);
    sum += (float)out[i] * (float)out[i];
  }
  float rms = sqrtf(sum / (float)n);
  uint32_t now = millis();

  if (rstate == R_LISTENING) {
    if (ws_ready) ws.sendBIN((const uint8_t *)out, n * sizeof(int16_t));
    return;
  }
  if (rstate != R_IDLE) {
    if (vad_active) { vad_active = false; if (ws_ready) ws.sendTXT("{\"cmd\":\"wake_cancel\"}"); }
    return;
  }
  if (!ws_ready || (int32_t)(now - vad_cooldown_until) < 0) return;

  if (!vad_active) {
    if (rms >= VAD_RMS_ON) {
      vad_active = true; vad_start = now; vad_last_voice = now;
      ws.sendTXT("{\"cmd\":\"wake_start\"}");
      ws.sendBIN((const uint8_t *)out, n * sizeof(int16_t));
      face_set_state("listening");
      Serial.println("[VAD] speech start");
    }
  } else {
    ws.sendBIN((const uint8_t *)out, n * sizeof(int16_t));
    if (rms >= VAD_RMS_OFF) vad_last_voice = now;
    if (now - vad_last_voice >= VAD_SILENCE_MS) {
      vad_active = false;
      if (now - vad_start >= VAD_MIN_SPEECH_MS) {
        ws.sendTXT("{\"cmd\":\"wake_end\"}");
        rstate = R_THINKING;
        face_set_state("thinking");
        Serial.println("[VAD] speech end -> wake_end");
      } else {
        ws.sendTXT("{\"cmd\":\"wake_cancel\"}");
        face_set_state("idle");
      }
    }
  }
}

// ---------------- WebSocket dogadjaji ------------------------
static void onWsEvent(WStype_t type, uint8_t *payload, size_t len) {
  switch (type) {
    case WStype_CONNECTED: {
      ws_ready = true;
      s_ep_fails = 0;
      Serial.println("[WS] connected");
      JsonDocument hello;
      hello["hello"] = "remi";
      hello["token"] = s_srv_token;
      String s; serializeJson(hello, s);
      ws.sendTXT(s);
      face_set_status("");
      break;
    }
    case WStype_DISCONNECTED:
      ws_ready = false;
      Serial.println("[WS] disconnected");
      if (!s_portal_active && !s_eps.empty()) {
        s_ep_fails++;
        if (s_ep_fails >= 2) {
          s_ep_fails = 0;
          s_ep_idx = (s_ep_idx + 1) % (int)s_eps.size();
          s_ep_switch = true;
          s_ep_switch_at = millis() + 300;
        }
      }
      break;
    case WStype_BIN:
      audio_enqueue(payload, len);
      break;
    case WStype_TEXT: {
      JsonDocument doc;
      if (deserializeJson(doc, payload, len)) break;
      const char *cmd = doc["cmd"] | "";
      if (!strcmp(cmd, "state")) {
        const char *st = doc["state"] | "idle";
        if (!strcmp(st, "listening")) rstate = R_LISTENING;
        else if (!strcmp(st, "thinking")) rstate = R_THINKING;
        else { rstate = R_IDLE; vad_cooldown_until = millis() + VAD_COOLDOWN_MS; }
        face_set_state(st);
      } else if (!strcmp(cmd, "say")) {
        const char *text = doc["text"] | "";
        const char *emote = doc["emote"] | "neutral";
        uint32_t speaking_ms = doc["speaking_ms"] | 0;
        Serial.printf("[SAY:%s] %s\n", emote, text);
        face_say(emote, text, speaking_ms);
        rstate = R_SPEAKING;
        uint32_t ms = speaking_ms;
        if (ms == 0) {
          ms = (uint32_t)strlen(text) * 55;
          if (ms < 1600) ms = 1600;
          if (ms > 12000) ms = 12000;
        }
        say_until = millis() + ms + 300;
      } else if (!strcmp(cmd, "emote")) {
        const char *em = doc["emote"] | "neutral";
        face_set_emotion(em);
        Serial.printf("[EMOTE] %s\n", em);
      } else if (!strcmp(cmd, "audio_start")) {
        audio_reset();
      } else if (!strcmp(cmd, "audio_end")) {
        Serial.println("[AUDIO] end");
      } else if (!strcmp(cmd, "move")) {
        const char *dir = doc["dir"] | "forward";
        int ms = doc["ms"] | 500;
        bool ok = motion_move(dir, ms);
        Serial.printf("[MOVE] %s %dms -> %s\n", dir, ms, ok ? "ok" : "REFUSED(blocked)");
      }
      break;
    }
    default: break;
  }
}

// ---------------- setup ---------------------------------------
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n[REMI] boot v4");
  pinMode(PIN_BTN_WAKE, INPUT_PULLUP);
  BAT_Init();

  motion_init();
  I2C_Init();
  TCA9554PWR_Init(0x00);
  LCD_Init();
  Backlight_Init();
  Set_Backlight(40);
  Lvgl_Init();
  face_init();
  face_set_state("idle");
  Serial.println("[LCD] face init OK");
  audio_init();
  setupMic();

  netsLoad();
  serverCfgLoad();
  Serial.printf("[WIFI] sacuvano mreza: %d\n", s_net_count);

  // Drzi BOOT pri paljenju ~1 s -> otvori portal za novu mrezu
  bool boot_held = false;
  if (digitalRead(PIN_BTN_WAKE) == LOW) {
    uint32_t t0 = millis();
    while (digitalRead(PIN_BTN_WAKE) == LOW && millis() - t0 < 1500) delay(20);
    boot_held = (millis() - t0 >= 700);
  }
  if (boot_held) {
    startPortal();
  } else if (wifiTryKnown()) {
    s_wifi_ok = true;
    wsStart();
  } else {
    startPortal();
  }
  vad_cooldown_until = millis() + 1500;

  if (s_wifi_ok) {
    ArduinoOTA.setHostname("remi");
    ArduinoOTA.setPassword(REMI_OTA_PASS);
    ArduinoOTA.begin();
    s_ota_started = true;
    Serial.println("[OTA] ready (remi.local)");
  }
}

// ---------------- loop ----------------------------------------
void loop() {
  if (s_portal_active) {
    s_dns.processNextRequest();
    s_portal.handleClient();
    face_loop();
    motion_update();
    audio_pump();
    if (s_reboot_at && (int32_t)(millis() - s_reboot_at) >= 0) { delay(200); ESP.restart(); }
    if (millis() - s_portal_started > 600000UL) ESP.restart();   // 10 min bez podešavanja -> restart
    delay(2);
    return;
  }

  ws.loop();
  face_loop();
  audio_pump();
  motion_update();

  // Wi-Fi nadzor
  static uint32_t last_wifi = 0;
  if (millis() - last_wifi >= 2000) {
    last_wifi = millis();
    bool up = (WiFi.status() == WL_CONNECTED);
    if (up && !s_wifi_ok) {
      s_wifi_ok = true;
      s_wifi_lost_at = 0;
      face_set_status("");
      s_ep_idx = 0;
      s_ep_fails = 0;
      if (!s_ota_started) {
        ArduinoOTA.setHostname("remi");
        ArduinoOTA.setPassword(REMI_OTA_PASS);
        ArduinoOTA.begin();
        s_ota_started = true;
      }
      wsStart();
      Serial.printf("[WIFI] reconnect IP %s\n", WiFi.localIP().toString().c_str());
    } else if (!up && s_wifi_ok) {
      s_wifi_ok = false;
      s_wifi_lost_at = millis();
      ws_ready = false;
      face_set_status("Нема Wi-Fi");
      Serial.println("[WIFI] lost");
    }
    if (!up && !s_wifi_ok && s_wifi_lost_at && millis() - s_wifi_lost_at > 15000) {
      startPortal();
      return;
    }
  }

  // WS prelazak LAN <-> WSS
  if (s_ep_switch && (int32_t)(millis() - s_ep_switch_at) >= 0) {
    s_ep_switch = false;
    if (!s_eps.empty()) wsStart();
  }

  // BOOT dugme = rucni push-to-talk
  static bool btn_prev = HIGH;
  bool btn = digitalRead(PIN_BTN_WAKE);
  if (btn != btn_prev) {
    btn_prev = btn;
    if (btn == LOW) {
      if (rstate == R_IDLE && ws_ready) {
        if (vad_active) { vad_active = false; ws.sendTXT("{\"cmd\":\"wake_cancel\"}"); }
        rstate = R_LISTENING;
        face_set_state("listening");
        Serial.println("[STATE] listening (PTT)");
      }
    } else if (rstate == R_LISTENING) {
      rstate = R_THINKING;
      face_set_state("thinking");
      ws.sendTXT("{\"end\":true}");
      Serial.println("[STATE] thinking (PTT)");
    }
  }

  if (rstate == R_SPEAKING && !audio_playing() && (int32_t)(millis() - say_until) >= 0) {
    rstate = R_IDLE;
    face_set_state("idle");
    vad_cooldown_until = millis() + VAD_COOLDOWN_MS;
  }
  if (rstate == R_THINKING && !ws_ready) rstate = R_IDLE;

  micPump();
  ArduinoOTA.handle();

  static uint32_t last_batt = 0;
  if (millis() - last_batt >= 5000) {
    last_batt = millis();
    float v = BAT_Get_Volts();
    int pct = -1;
    if (v >= 1.5f) {
      pct = (int)((v - 3.3f) / (4.2f - 3.3f) * 100.0f);
      if (pct < 0) pct = 0;
      if (pct > 100) pct = 100;
    }
    face_set_battery(pct);
    Serial.printf("[BAT] %.2f V -> %d%%\n", v, pct);
  }

  if (ws_ready && millis() - ws_last_ping > 10000) {
    ws_last_ping = millis();
    ws.sendTXT("{\"ping\":true}");
  }

  delay(2);
}
