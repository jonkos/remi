#include "face.h"
#include <stdio.h>

#include <lvgl.h>

extern "C" {
  extern const lv_font_t font_cyr_16;
}
#include <string.h>
#include <stdlib.h>

enum Emotion { E_NEUTRAL, E_HAPPY, E_SAD, E_SURPRISED, E_THINKING, E_SLEEPY, E_CURIOUS, E_LOVE };
enum FState  { S_IDLE, S_LISTENING, S_THINKING, S_SPEAKING };

static lv_obj_t *s_scr;
static lv_obj_t *s_eye_l, *s_eye_r;
static lv_obj_t *s_pup_l, *s_pup_r;
static lv_obj_t *s_arc_l, *s_arc_r;      // srećne oči (lukovi)
static lv_obj_t *s_mouth_arc, *s_mouth_bar, *s_mouth_o;
static lv_obj_t *s_dots, *s_zzz;
static lv_obj_t *s_batt_bar = nullptr, *s_batt_fill = nullptr, *s_batt_lbl = nullptr;
static lv_obj_t *s_setup = nullptr, *s_setup_lbl = nullptr, *s_setup_qr = nullptr;
static lv_obj_t *s_status = nullptr;
static lv_timer_t *s_timer;

static Emotion s_emotion = E_NEUTRAL;
static FState  s_state = S_IDLE;
static uint32_t s_speak_end = 0;
static uint32_t s_emotion_hold_until = 0;
static uint32_t s_last_blink = 0;
static uint32_t s_next_blink = 3000;
static bool     s_blinking = false;
static uint32_t s_blink_start = 0;
static uint32_t s_mouth_phase = 0;
static int      s_mouth_shape = 0;

static uint32_t emotion_color(Emotion e) {
  switch (e) {
    case E_HAPPY:     return 0xFFD54A;
    case E_SAD:       return 0x7FB3FF;
    case E_SURPRISED: return 0xFFA726;
    case E_THINKING:  return 0xB39DFF;
    case E_SLEEPY:    return 0xB39DDB;
    case E_CURIOUS:   return 0xAED581;
    case E_LOVE:      return 0xFF7EA8;
    default:          return 0xF2F2F2;
  }
}

static void style_base(lv_obj_t *o) {
  lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_border_width(o, 0, 0);
  lv_obj_set_style_outline_width(o, 0, 0);
  lv_obj_set_style_pad_all(o, 0, 0);
  lv_obj_set_style_shadow_width(o, 0, 0);
}

static lv_obj_t *make_round(lv_obj_t *parent, int w, int h, int radius) {
  lv_obj_t *o = lv_obj_create(parent);
  style_base(o);
  lv_obj_set_size(o, w, h);
  lv_obj_set_style_radius(o, radius, 0);
  lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
  lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
  return o;
}

static lv_obj_t *make_arc(lv_obj_t *parent, int w, int h) {
  lv_obj_t *o = lv_arc_create(parent);
  lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_size(o, w, h);
  lv_obj_remove_style(o, NULL, LV_PART_KNOB);
  lv_obj_set_style_pad_all(o, 0, LV_PART_MAIN);
  lv_obj_set_style_pad_all(o, 0, LV_PART_INDICATOR);
  lv_obj_set_style_arc_opa(o, LV_OPA_TRANSP, LV_PART_MAIN);
  lv_obj_set_style_arc_width(o, 10, LV_PART_INDICATOR);
  lv_obj_set_style_arc_rounded(o, true, LV_PART_INDICATOR);
  lv_arc_set_bg_angles(o, 0, 360);
  lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
  return o;
}

static void show(lv_obj_t *o, bool v) {
  if (v) lv_obj_clear_flag(o, LV_OBJ_FLAG_HIDDEN);
  else   lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN);
}

// mouth: 0 = smešak, 1 = tužan, 2 = ravna, 3 = O, 4 = veliki smešak
static void apply_mouth(int mouth, lv_color_t col) {
  show(s_mouth_arc, false);
  show(s_mouth_bar, false);
  show(s_mouth_o, false);
  switch (mouth) {
    case 0:
      lv_arc_set_angles(s_mouth_arc, 30, 150);
      lv_obj_set_style_arc_color(s_mouth_arc, col, LV_PART_INDICATOR);
      lv_obj_align(s_mouth_arc, LV_ALIGN_CENTER, 0, 34);
      show(s_mouth_arc, true);
      break;
    case 4:
      lv_arc_set_angles(s_mouth_arc, 15, 165);
      lv_obj_set_style_arc_color(s_mouth_arc, col, LV_PART_INDICATOR);
      lv_obj_align(s_mouth_arc, LV_ALIGN_CENTER, 0, 28);
      show(s_mouth_arc, true);
      break;
    case 1:
      lv_arc_set_angles(s_mouth_arc, 210, 330);
      lv_obj_set_style_arc_color(s_mouth_arc, col, LV_PART_INDICATOR);
      lv_obj_align(s_mouth_arc, LV_ALIGN_CENTER, 0, 46);
      show(s_mouth_arc, true);
      break;
    case 2:
      lv_obj_set_style_bg_color(s_mouth_bar, col, 0);
      lv_obj_align(s_mouth_bar, LV_ALIGN_CENTER, 0, 48);
      show(s_mouth_bar, true);
      break;
    default:
      lv_obj_set_style_bg_color(s_mouth_o, col, 0);
      lv_obj_align(s_mouth_o, LV_ALIGN_CENTER, 0, 48);
      show(s_mouth_o, true);
      break;
  }
}

static void apply() {
  lv_color_t col = lv_color_hex(emotion_color(s_emotion));
  bool arcs = false, closed = false, dots = false, zzz = false;
  int eye_h = 78, eye_dy = -30, pupil_dy = 0, mouth = 0;

  switch (s_emotion) {
    case E_HAPPY:     arcs = true; mouth = 4; break;
    case E_SAD:       eye_h = 70; eye_dy = -28; pupil_dy = 4; mouth = 1; break;
    case E_SURPRISED: eye_h = 88; mouth = 3; break;
    case E_THINKING:  eye_dy = -36; pupil_dy = -10; mouth = 2; break;
    case E_SLEEPY:    closed = true; mouth = 2; zzz = true; break;
    case E_CURIOUS:   eye_h = 82; eye_dy = -32; pupil_dy = -4; mouth = 3; break;
    case E_LOVE:      arcs = true; mouth = 4; break;
    default:          mouth = 0; break;
  }

  // stanja nadjačavaju emociju gde ima smisla
  if (s_state == S_LISTENING) {
    col = lv_color_hex(0x4DD0E1);
    eye_h = 84; eye_dy = -30; pupil_dy = 0; arcs = false; closed = false;
    mouth = 3;
  } else if (s_state == S_THINKING) {
    col = lv_color_hex(0xB39DFF);
    eye_h = 78; eye_dy = -36; pupil_dy = -10; arcs = false; closed = false;
    mouth = 2; dots = true;
  } else if (s_state == S_SPEAKING) {
    // oči iz emocije, usta animira timer
    mouth = -1;
  }

  // oči
  bool eyes_normal = !arcs && !closed;
  if (eyes_normal && s_blinking) { eye_h = 12; }

  show(s_eye_l, eyes_normal);
  show(s_eye_r, eyes_normal);
  if (eyes_normal) {
    lv_obj_set_size(s_eye_l, 58, eye_h);
    lv_obj_set_size(s_eye_r, 58, eye_h);
    lv_obj_set_style_radius(s_eye_l, eye_h / 2 > 29 ? 29 : eye_h / 2, 0);
    lv_obj_set_style_radius(s_eye_r, eye_h / 2 > 29 ? 29 : eye_h / 2, 0);
    lv_obj_set_style_bg_color(s_eye_l, col, 0);
    lv_obj_set_style_bg_color(s_eye_r, col, 0);
    lv_obj_align(s_eye_l, LV_ALIGN_CENTER, -52, eye_dy);
    lv_obj_align(s_eye_r, LV_ALIGN_CENTER,  52, eye_dy);
  }
  bool pupils = eyes_normal && !s_blinking && eye_h > 40;
  show(s_pup_l, pupils);
  show(s_pup_r, pupils);
  if (pupils) {
    lv_obj_align(s_pup_l, LV_ALIGN_CENTER, -52, eye_dy + pupil_dy);
    lv_obj_align(s_pup_r, LV_ALIGN_CENTER,  52, eye_dy + pupil_dy);
  }
  show(s_arc_l, arcs);
  show(s_arc_r, arcs);
  if (arcs) {
    lv_obj_set_style_arc_color(s_arc_l, col, LV_PART_INDICATOR);
    lv_obj_set_style_arc_color(s_arc_r, col, LV_PART_INDICATOR);
    lv_obj_align(s_arc_l, LV_ALIGN_CENTER, -52, -34);
    lv_obj_align(s_arc_r, LV_ALIGN_CENTER,  52, -34);
  }

  if (mouth >= 0) {
    apply_mouth(mouth, col);
  } else {
    // speaking: treptanje usta
    int shape = s_mouth_shape;
    apply_mouth(shape == 0 ? 0 : (shape == 1 ? 3 : (shape == 2 ? 4 : 2)), col);
  }

  show(s_dots, dots);
  show(s_zzz, zzz);
  if (dots) lv_obj_set_style_text_color(s_dots, col, 0);
  if (zzz)  lv_obj_set_style_text_color(s_zzz, col, 0);
}

static void tick_cb(lv_timer_t *t) {
  uint32_t now = lv_tick_get();

  if (s_state == S_SPEAKING && (int32_t)(now - s_speak_end) >= 0) {
    s_state = S_IDLE;
    s_emotion_hold_until = now + 2500;
  }
  if (s_state == S_IDLE && s_emotion != E_NEUTRAL && s_emotion_hold_until &&
      (int32_t)(now - s_emotion_hold_until) >= 0) {
    s_emotion = E_NEUTRAL;
    s_emotion_hold_until = 0;
  }

  // treptanje (samo kad su oči normalne)
  if (s_state == S_IDLE || s_state == S_LISTENING) {
    if (!s_blinking && (int32_t)(now - s_next_blink) >= 0) {
      s_blinking = true;
      s_blink_start = now;
    }
    if (s_blinking && now - s_blink_start > 140) {
      s_blinking = false;
      s_last_blink = now;
      s_next_blink = now + 2200 + (uint32_t)(rand() % 3800);
    }
  } else {
    s_blinking = false;
  }

  // animacija usta dok govori
  if (s_state == S_SPEAKING) {
    if (now - s_mouth_phase >= 120) {
      s_mouth_phase = now;
      s_mouth_shape = (s_mouth_shape + 1) % 4;
    }
  }

  apply();
}


// --- touch interakcije (CST816 preko LVGL indev-a) ---------------
static const Emotion s_cycle[] = {E_NEUTRAL, E_HAPPY, E_LOVE, E_CURIOUS, E_SURPRISED, E_SAD};
static uint8_t s_cycle_idx = 0;

static void on_touch(lv_event_t *e) {
  lv_event_code_t code = lv_event_get_code(e);
  uint32_t now = lv_tick_get();

  if (code == LV_EVENT_CLICKED) {
    if (s_emotion == E_SLEEPY) {
      s_emotion = E_NEUTRAL;                 // probudi se tapom
      s_emotion_hold_until = 0;
      s_state = S_IDLE;
    } else {
      s_emotion = E_HAPPY;                   // tap = osmeh
      s_emotion_hold_until = now + 4000;
    }
    apply();
  } else if (code == LV_EVENT_LONG_PRESSED) {
    s_emotion = E_SLEEPY;                    // duži tap = spava
    s_emotion_hold_until = now + 600000;
    s_state = S_IDLE;
    apply();
  } else if (code == LV_EVENT_GESTURE) {
    lv_dir_t dir = lv_indev_get_gesture_dir(lv_indev_get_act());
    if (dir == LV_DIR_LEFT || dir == LV_DIR_RIGHT) {
      s_cycle_idx = (s_cycle_idx + (dir == LV_DIR_RIGHT ? 1 : 5)) % 6;
      s_emotion = s_cycle[s_cycle_idx];
    } else if (dir == LV_DIR_TOP) {
      s_emotion = E_LOVE;
    } else if (dir == LV_DIR_BOTTOM) {
      s_emotion = E_SAD;
    }
    s_emotion_hold_until = now + 5000;
    s_state = S_IDLE;
    apply();
  }
}

void face_init() {
  s_scr = lv_scr_act();
  lv_obj_set_style_bg_color(s_scr, lv_color_black(), 0);
  lv_obj_set_style_bg_opa(s_scr, LV_OPA_COVER, 0);
  lv_obj_clear_flag(s_scr, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_add_flag(s_scr, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_event_cb(s_scr, on_touch, LV_EVENT_ALL, NULL);

  s_eye_l = make_round(s_scr, 58, 78, 29);
  s_eye_r = make_round(s_scr, 58, 78, 29);
  s_pup_l = make_round(s_scr, 24, 24, LV_RADIUS_CIRCLE);
  s_pup_r = make_round(s_scr, 24, 24, LV_RADIUS_CIRCLE);
  lv_obj_set_style_bg_color(s_pup_l, lv_color_black(), 0);
  lv_obj_set_style_bg_color(s_pup_r, lv_color_black(), 0);

  s_arc_l = make_arc(s_scr, 64, 52);
  s_arc_r = make_arc(s_scr, 64, 52);
  lv_arc_set_angles(s_arc_l, 200, 340);
  lv_arc_set_angles(s_arc_r, 200, 340);

  s_mouth_arc = make_arc(s_scr, 124, 100);
  s_mouth_bar = make_round(s_scr, 64, 10, 5);
  s_mouth_o   = make_round(s_scr, 32, 36, 16);

  s_dots = lv_label_create(s_scr);
  lv_label_set_text(s_dots, "...");
  lv_obj_align(s_dots, LV_ALIGN_CENTER, 0, 44);
  lv_obj_add_flag(s_dots, LV_OBJ_FLAG_HIDDEN);

  s_zzz = lv_label_create(s_scr);
  lv_label_set_text(s_zzz, "z z z");
  lv_obj_align(s_zzz, LV_ALIGN_CENTER, 78, -78);
  lv_obj_add_flag(s_zzz, LV_OBJ_FLAG_HIDDEN);

  // indikator baterije (dole)
  s_batt_bar = make_round(s_scr, 64, 12, 6);
  lv_obj_set_style_bg_color(s_batt_bar, lv_color_hex(0x2A2A2A), 0);
  lv_obj_align(s_batt_bar, LV_ALIGN_CENTER, 0, 152);
  s_batt_fill = make_round(s_scr, 56, 6, 3);
  s_batt_fill = s_batt_fill;
  lv_obj_align(s_batt_fill, LV_ALIGN_CENTER, 0, 152);
  s_batt_lbl = lv_label_create(s_scr);
  lv_label_set_text(s_batt_lbl, "");
  lv_obj_set_style_text_font(s_batt_lbl, &font_cyr_16, 0);
  lv_obj_align(s_batt_lbl, LV_ALIGN_CENTER, 0, 132);
  lv_obj_add_flag(s_batt_lbl, LV_OBJ_FLAG_HIDDEN);
  show(s_batt_bar, false); show(s_batt_fill, false);

  // status label (npr. "Nema Wi-Fi")
  s_status = lv_label_create(s_scr);
  lv_label_set_text(s_status, "");
  lv_obj_set_style_text_color(s_status, lv_color_hex(0xFFD54A), 0);
  lv_obj_set_style_text_font(s_status, &font_cyr_16, 0);
  lv_obj_align(s_status, LV_ALIGN_CENTER, 0, -122);
  lv_obj_add_flag(s_status, LV_OBJ_FLAG_HIDDEN);

  // setup overlay (captive portal): QR + uputstvo (ASCII zbog fonta)
  s_setup = lv_obj_create(s_scr);
  lv_obj_clear_flag(s_setup, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_size(s_setup, 360, 360);
  lv_obj_center(s_setup);
  lv_obj_set_style_radius(s_setup, 0, 0);
  lv_obj_set_style_border_width(s_setup, 0, 0);
  lv_obj_set_style_bg_color(s_setup, lv_color_black(), 0);
  lv_obj_set_style_bg_opa(s_setup, LV_OPA_COVER, 0);
  lv_obj_add_flag(s_setup, LV_OBJ_FLAG_HIDDEN);
  s_setup_lbl = lv_label_create(s_setup);
  lv_obj_set_style_text_color(s_setup_lbl, lv_color_white(), 0);
  lv_obj_set_style_text_font(s_setup_lbl, &font_cyr_16, 0);
  lv_obj_set_style_text_align(s_setup_lbl, LV_TEXT_ALIGN_CENTER, 0);
  lv_label_set_long_mode(s_setup_lbl, LV_LABEL_LONG_WRAP);
  lv_obj_set_width(s_setup_lbl, 300);
  lv_obj_align(s_setup_lbl, LV_ALIGN_CENTER, 0, -86);
  lv_label_set_text(s_setup_lbl, "");
  s_setup_qr = lv_qrcode_create(s_setup, 128, lv_color_white(), lv_color_black());
  lv_obj_align(s_setup_qr, LV_ALIGN_CENTER, 0, 74);

  s_next_blink = lv_tick_get() + 2500;
  s_timer = lv_timer_create(tick_cb, 40, NULL);
  apply();
}

void face_set_state(const char *state) {
  if (!state) return;
  if (!strcmp(state, "listening"))      s_state = S_LISTENING;
  else if (!strcmp(state, "thinking"))  s_state = S_THINKING;
  else if (!strcmp(state, "speaking"))  s_state = S_SPEAKING;
  else                                  s_state = S_IDLE;
  apply();
}

void face_set_emotion(const char *emote) {
  if (!emote) return;
  if      (!strcmp(emote, "happy"))     s_emotion = E_HAPPY;
  else if (!strcmp(emote, "sad"))       s_emotion = E_SAD;
  else if (!strcmp(emote, "surprised")) s_emotion = E_SURPRISED;
  else if (!strcmp(emote, "thinking"))  s_emotion = E_THINKING;
  else if (!strcmp(emote, "sleepy"))    s_emotion = E_SLEEPY;
  else if (!strcmp(emote, "curious"))   s_emotion = E_CURIOUS;
  else if (!strcmp(emote, "love"))      s_emotion = E_LOVE;
  else                                  s_emotion = E_NEUTRAL;
  s_emotion_hold_until = lv_tick_get() + 6000;   // emocija ostaje vidljiva bez govora 6 s
  apply();
}

void face_say(const char *emote, const char *text, uint32_t speaking_ms) {
  face_set_emotion(emote);
  s_state = S_SPEAKING;
  size_t n = text ? strlen(text) : 0;
  uint32_t ms = speaking_ms;
  if (ms == 0) {
    ms = (uint32_t)(n * 55);
    if (ms < 1600) ms = 1600;
    if (ms > 12000) ms = 12000;
  }
  s_speak_end = lv_tick_get() + ms;
  s_mouth_phase = 0;
  s_mouth_shape = 0;
  apply();
}

void face_loop() {
  lv_timer_handler();
}


void face_set_battery(int percent) {
  if (!s_batt_bar) return;
  if (percent < 0) {
    show(s_batt_bar, false); show(s_batt_fill, false); show(s_batt_lbl, false);
    return;
  }
  if (percent > 100) percent = 100;
  show(s_batt_bar, true); show(s_batt_fill, true); show(s_batt_lbl, true);
  lv_label_set_text_fmt(s_batt_lbl, "%d%%", percent);
  int w = (56 * percent + 50) / 100;
  if (w < 4) w = 4;
  lv_obj_set_width(s_batt_fill, w);
  lv_obj_align(s_batt_fill, LV_ALIGN_CENTER, (w - 64) / 2, 152);
  lv_color_t c = percent > 30 ? lv_color_hex(0x9BE15D)
                : (percent > 15 ? lv_color_hex(0xFFD54A) : lv_color_hex(0xFF6B6B));
  lv_obj_set_style_bg_color(s_batt_fill, c, 0);
  lv_obj_set_style_text_color(s_batt_lbl, c, 0);
}


void face_show_setup(bool show, const char *ssid, const char *pass, const char *url) {
  if (!s_setup) return;
  if (!show) {
    lv_obj_add_flag(s_setup, LV_OBJ_FLAG_HIDDEN);
    apply();
    return;
  }
  char txt[256];
  snprintf(txt, sizeof(txt),
           "Wi-Fi подешавање\n1) Повежи се на:\n%s\nшифра: %s\n2) Скенирај QR или отвори\n%s",
           ssid ? ssid : "", pass ? pass : "", url ? url : "");
  lv_label_set_text(s_setup_lbl, txt);
  const char *data = url ? url : "http://192.168.4.1";
  lv_qrcode_update(s_setup_qr, data, strlen(data));
  lv_obj_clear_flag(s_setup, LV_OBJ_FLAG_HIDDEN);
}

void face_set_status(const char *msg) {
  if (!s_status) return;
  if (!msg || !*msg) {
    lv_obj_add_flag(s_status, LV_OBJ_FLAG_HIDDEN);
    return;
  }
  lv_label_set_text(s_status, msg);
  lv_obj_clear_flag(s_status, LV_OBJ_FLAG_HIDDEN);
}
