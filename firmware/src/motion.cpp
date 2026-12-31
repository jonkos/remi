#include "motion.h"
#include "pins.h"
#include <Arduino.h>
#include "driver/gptimer.h"
#include "driver/gpio.h"
#include <math.h>

// Timer: 1 MHz, alarm svakih 50 us; half-period stepa 6 tickova = 300 us
// -> pun step 600 us -> 1667 steps/s -> ~229 mm/s (1/8 mikrosteping, točak Ø70)
#define ALARM_US          50
#define HALF_PERIOD_TICKS 6

static gptimer_handle_t s_timer = nullptr;
static volatile int32_t  s_toggles[2] = {0, 0};
static volatile uint32_t s_acc[2]     = {0, 0};
static volatile bool     s_level[2]   = {false, false};
static const int s_step_pin[2] = {PIN_STEP_L, PIN_STEP_R};
static const int s_dir_pin[2]  = {PIN_DIR_L,  PIN_DIR_R};

static uint32_t s_last_active = 0;
static uint32_t s_last_measure = 0;
static int      s_dist_cm = -1;
static bool     s_blocked = false;
static uint8_t  s_evade_phase = 0;      // 0=nema, 1=vraca se, 2=skrece
static uint32_t s_evade_t = 0;
static bool     s_turn_side = false;

static bool IRAM_ATTR on_alarm(gptimer_handle_t, const gptimer_alarm_event_data_t *, void *) {
  for (int i = 0; i < 2; i++) {
    if (s_toggles[i] > 0) {
      uint32_t a = s_acc[i] + 1;
      s_acc[i] = a;
      if (a >= HALF_PERIOD_TICKS) {
        s_acc[i] = 0;
        s_level[i] = !s_level[i];
        gpio_set_level((gpio_num_t)s_step_pin[i], s_level[i] ? 1 : 0);
        s_toggles[i] = s_toggles[i] - 1;
        if (s_toggles[i] == 0) {
          s_level[i] = false;
          gpio_set_level((gpio_num_t)s_step_pin[i], 0);
        }
      }
    }
  }
  return false;
}

void motion_init() {
  pinMode(PIN_STEP_L, OUTPUT); digitalWrite(PIN_STEP_L, LOW);
  pinMode(PIN_DIR_L,  OUTPUT);
  pinMode(PIN_STEP_R, OUTPUT); digitalWrite(PIN_STEP_R, LOW);
  pinMode(PIN_DIR_R,  OUTPUT);
  pinMode(PIN_EN,     OUTPUT); digitalWrite(PIN_EN, HIGH);   // drajveri ugašeni
  pinMode(PIN_TRIG,   OUTPUT); digitalWrite(PIN_TRIG, LOW);
  pinMode(PIN_ECHO,   INPUT);

  gptimer_config_t cfg = {};
  cfg.clk_src = GPTIMER_CLK_SRC_DEFAULT;
  cfg.direction = GPTIMER_COUNT_UP;
  cfg.resolution_hz = 1000000;
  gptimer_new_timer(&cfg, &s_timer);
  gptimer_event_callbacks_t cbs = {};
  cbs.on_alarm = on_alarm;
  gptimer_register_event_callbacks(s_timer, &cbs, nullptr);
  gptimer_alarm_config_t alarm = {};
  alarm.alarm_count = ALARM_US;
  alarm.reload_count = 0;
  alarm.flags.auto_reload_on_alarm = true;
  gptimer_set_alarm_action(s_timer, &alarm);
  gptimer_enable(s_timer);
  gptimer_start(s_timer);
}

static void set_dir(int motor, bool fwd) {
  bool lvl = fwd ? (motor == 0 ? DIR_L_FWD : DIR_R_FWD)
                 : !(motor == 0 ? DIR_L_FWD : DIR_R_FWD);
  digitalWrite(s_dir_pin[motor], lvl ? HIGH : LOW);
}

void motion_stop() {
  s_toggles[0] = 0;
  s_toggles[1] = 0;
  gpio_set_level((gpio_num_t)PIN_STEP_L, 0);
  gpio_set_level((gpio_num_t)PIN_STEP_R, 0);
}

bool motion_move(const char *dir, int ms) {
  if (!dir || ms <= 0) return false;
  bool l_fwd = false, r_fwd = false;
  if (!strcmp(dir, "forward"))       { l_fwd = true;  r_fwd = true;  }
  else if (!strcmp(dir, "backward")) { l_fwd = false; r_fwd = false; }
  else if (!strcmp(dir, "left"))     { l_fwd = false; r_fwd = true;  }
  else if (!strcmp(dir, "right"))    { l_fwd = true;  r_fwd = false; }
  else return false;

  // prepreka napred blokira samo kretanje napred
  if (l_fwd && r_fwd && s_blocked) return false;

  int32_t steps = (int32_t)lroundf((float)ms * SPEED_MM_S / 1000.0f * STEPS_PER_MM);
  if (steps < 1) steps = 1;

  motion_stop();
  set_dir(0, l_fwd);
  set_dir(1, r_fwd);
  digitalWrite(PIN_EN, LOW);            // uključi drajvere
  s_acc[0] = 0; s_acc[1] = 0;
  s_level[0] = false; s_level[1] = false;
  s_toggles[0] = 2 * steps;
  s_toggles[1] = 2 * steps;
  s_last_active = millis();
  return true;
}

static int measure_cm() {
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long dur = pulseIn(PIN_ECHO, HIGH, 25000UL);
  if (dur == 0) return -1;
  return (int)(dur / 58.0f);
}

void motion_update() {
  uint32_t now = millis();

  // faze automatskog izbegavanja: vrati se -> skreni
  if (s_evade_phase == 1 && (int32_t)(now - s_evade_t) >= 0) {
    s_turn_side = !s_turn_side;
    motion_move(s_turn_side ? "left" : "right", EVADE_TURN_MS);
    s_evade_phase = 2;
    s_evade_t = now + EVADE_TURN_MS + 40;
  } else if (s_evade_phase == 2 && (int32_t)(now - s_evade_t) >= 0) {
    s_evade_phase = 0;
  }

  if (now - s_last_measure >= MEASURE_PERIOD_MS) {
    s_last_measure = now;
    s_dist_cm = measure_cm();
    if (s_dist_cm > 0 && s_dist_cm < STOP_DIST_CM) {
      s_blocked = true;
      if (s_evade_phase == 0) {
        motion_stop();
        motion_move("backward", EVADE_BACK_MS);
        s_evade_phase = 1;
        s_evade_t = now + EVADE_BACK_MS + 40;
        Serial.printf("[EVADE] prepreka %d cm -> nazad + skreni\n", s_dist_cm);
      }
    } else if (s_dist_cm > CLEAR_DIST_CM || s_dist_cm < 0) {
      s_blocked = false;
    }
  }

  // posle 1.2 s mirovanja ugasi drajvere (manje grejanja, manja potrošnja)
  bool idle = (s_toggles[0] == 0 && s_toggles[1] == 0);
  if (idle && now - s_last_active > 1200) {
    digitalWrite(PIN_EN, HIGH);
  }
}

int motion_distance_cm() { return s_dist_cm; }
bool motion_blocked()    { return s_blocked; }
