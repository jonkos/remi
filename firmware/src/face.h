#pragma once
#include <stdint.h>

// Lice robota na 360x360 okruglom ekranu (LVGL 8.3)
// Stanja: "idle" | "listening" | "thinking" | "speaking"
// Emocije: neutral | happy | sad | surprised | thinking | sleepy | curious | love

void face_init();
void face_set_state(const char *state);
void face_set_emotion(const char *emote);
void face_say(const char *emote, const char *text, uint32_t speaking_ms = 0);  // speaking + emocija + trajanje
void face_loop();
void face_set_battery(int percent);  // 0..100, ili -1 = nema baterije/sakrij
void face_show_setup(bool show, const char *ssid, const char *pass, const char *url);
void face_set_status(const char *msg);  // kratak tekst na vrhu; "" = sakrij
