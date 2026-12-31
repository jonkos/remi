#pragma once
#include <stdint.h>
#include <stddef.h>

// Reprodukcija PCM s16le 16 kHz mono (od servera, preko WebSocket binarnih frejmova)
// na PCM5101 DAC (BCK=48, LRCK=38, DIN=47, stereo dupliranje).
void audio_init();
void audio_reset();
void audio_enqueue(const uint8_t *data, size_t len);
void audio_pump();
bool audio_playing();
uint32_t audio_buffered_ms();
