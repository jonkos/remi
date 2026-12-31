#pragma once
// Remi - pinovi za Waveshare ESP32-S3-Touch-LCD-1.85C-BOX
// Izvor: Waveshare wiki (Internal Hardware Connection) + šema (J7 28-pin konektor).
//
// Zauzeto na ploči:
//   LCD  : 40(SCK), 46,45,42,41(D0..D3), 21(CS), 18(TE), 5(BL PWM)  - u Display_ST77916.h
//   Touch: 10(SCL), 11(SDA), 4(INT), RST=EXIO1                       - I2C_Driver.h / Touch_CST816.h
//   RTC  : 10/11, INT=EXIO4; Expander TCA9554 @0x20 (EXIO1 TP_RST, EXIO2 LCD_RST, EXIO3 SD_CS)
//   SD   : 14,16,17 (ne koristimo)
//   MIC  : 2(WS), 15(SCK), 39(SD)  (ICS-43434)
//   DAC  : 47(DIN), 38(LRCK), 48(BCK) (PCM5101)
//   USB  : 19/20 (native USB-C, Serial)
//
// Slobodno na 28-pin konektoru: GPIO 6,7,9,12,13, 43/44(UART), EXIO5..8.

// --- Stepper drajveri (TMC2209 / DRV8825) -------------------------
#define PIN_STEP_L   6
#define PIN_DIR_L    7
#define PIN_STEP_R   12
#define PIN_DIR_R    13
#define PIN_EN       9      // zajednički ENABLE za oba drajvera (active LOW)

// Ako se neki točak vrti u pogrešnu stranu, zameni 1<->0 ovde:
#define DIR_L_FWD    1
#define DIR_R_FWD    1

// --- HC-SR04 ultrazvuk -------------------------------------------
#define PIN_TRIG     43
#define PIN_ECHO     44     // ECHO kroz razdelnik 1k/2k na 3.3V!

// --- Mikrofon (I2S RX, ICS-43434) --------------------------------
#define PIN_MIC_WS   2
#define PIN_MIC_SCK  15
#define PIN_MIC_SD   39

// --- Zvucnik (PCM5101 DAC, I2S TX) --------------------------------
#define PIN_SPK_DIN  47
#define PIN_SPK_LRCK 38
#define PIN_SPK_BCK  48

// --- Automatsko izbegavanje prepreke (vrati se + skreni) ---------
#define EVADE_BACK_MS 320
#define EVADE_TURN_MS 480

// --- Wake dugme = BOOT taster (GPIO0) ----------------------------
#define PIN_BTN_WAKE 0

// --- Mehanički parametri (v2 točak Ø70, 1/8 mikrosteping) -------
#define WHEEL_CIRC_MM     219.911f   // pi * 70
#define MOTOR_FULL_STEPS  200.0f
#define MOTOR_MICROSTEP   8.0f       // TMC2209 MS1/MS2 (ili DRV8825): 1/8
#define STEPS_PER_MM      (MOTOR_FULL_STEPS * MOTOR_MICROSTEP / WHEEL_CIRC_MM)
#define SPEED_MM_S        200.0f     // brzina vožnje
// --- VAD (lokalno slusanje u IDLE za wake rec "Hej Remi") --------
#define VAD_RMS_ON        400.0f   // prag za pocetak govora (16-bit uzorci); podesiti na terenu
#define VAD_RMS_OFF       180.0f
#define VAD_SILENCE_MS     700
#define VAD_MIN_SPEECH_MS  300
#define VAD_COOLDOWN_MS    900     // pauza posle govora robota (da ne cuje eho)

#define STOP_DIST_CM      22.0f
#define CLEAR_DIST_CM     30.0f
#define MEASURE_PERIOD_MS 90
