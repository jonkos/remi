#include "audio.h"
#include "pins.h"
#include <Arduino.h>
#include "driver/i2s_std.h"
#include "esp_heap_caps.h"

#define AUDIO_RING_BYTES 32768
#define AUDIO_BLOCK_MONO 256      // 256 mono semplova -> 512 stereo frejmova = 2048 B

static i2s_chan_handle_t s_tx = nullptr;
static uint8_t *s_ring = nullptr;
static uint32_t s_head = 0;
static uint32_t s_tail = 0;
static int16_t s_out[AUDIO_BLOCK_MONO * 2];
static uint8_t s_mono[AUDIO_BLOCK_MONO * 2];
static bool s_started = false;

void audio_init() {
  s_ring = (uint8_t *)heap_caps_malloc(AUDIO_RING_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!s_ring) s_ring = (uint8_t *)malloc(AUDIO_RING_BYTES);
  if (!s_ring) { Serial.println("[AUDIO] nema RAM-a"); return; }
  s_head = s_tail = 0;

  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  chan_cfg.dma_desc_num = 8;
  chan_cfg.dma_frame_num = 512;
  if (i2s_new_channel(&chan_cfg, &s_tx, NULL) != ESP_OK) {
    Serial.println("[AUDIO] i2s_new_channel fail");
    return;
  }
  i2s_std_config_t cfg = {};
  cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000);
  cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO);
  cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  cfg.gpio_cfg.bclk = (gpio_num_t)PIN_SPK_BCK;
  cfg.gpio_cfg.ws   = (gpio_num_t)PIN_SPK_LRCK;
  cfg.gpio_cfg.dout = (gpio_num_t)PIN_SPK_DIN;
  cfg.gpio_cfg.din  = I2S_GPIO_UNUSED;
  if (i2s_channel_init_std_mode(s_tx, &cfg) != ESP_OK) {
    Serial.println("[AUDIO] i2s init fail");
    return;
  }
  i2s_channel_enable(s_tx);
  s_started = true;
  Serial.println("[AUDIO] speaker OK");
}

void audio_reset() { s_head = s_tail = 0; }

void audio_enqueue(const uint8_t *data, size_t len) {
  if (!s_ring || !data) return;
  for (size_t i = 0; i < len; i++) {
    uint32_t next = (s_head + 1) % AUDIO_RING_BYTES;
    if (next == s_tail) break;             // pun - odbaci ostatak
    s_ring[s_head] = data[i];
    s_head = next;
  }
}

bool audio_playing() { return s_head != s_tail; }

uint32_t audio_buffered_ms() {
  uint32_t n = (s_head + AUDIO_RING_BYTES - s_tail) % AUDIO_RING_BYTES;
  return n / 32;
}

void audio_pump() {
  if (!s_started || s_head == s_tail) return;

  while (true) {
    uint32_t avail = (s_head + AUDIO_RING_BYTES - s_tail) % AUDIO_RING_BYTES;
    if (avail < 2) break;
    uint32_t n = avail > AUDIO_BLOCK_MONO * 2 ? AUDIO_BLOCK_MONO * 2 : avail;
    if (n & 1) n--;
    uint32_t t = s_tail;
    for (uint32_t i = 0; i < n; i++) {
      s_mono[i] = s_ring[t];
      t = (t + 1) % AUDIO_RING_BYTES;
    }
    uint32_t samples = n / 2;
    int16_t *m = (int16_t *)s_mono;
    for (uint32_t i = 0; i < samples; i++) {
      s_out[2 * i] = m[i];
      s_out[2 * i + 1] = m[i];
    }
    size_t written = 0;
    esp_err_t r = i2s_channel_write(s_tx, s_out, samples * 4, &written, 0);
    if (r == ESP_OK && written == samples * 4) {
      s_tail = t;   // potrošeno
    } else {
      break;        // DMA pun - probaj u sledećem loop-u (ne gubi podatke)
    }
  }
}
