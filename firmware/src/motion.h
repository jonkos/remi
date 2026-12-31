#pragma once
#include <stdint.h>

// Inicijalizacija pina + gptimer ISR za STEP/DIR
void motion_init();

// dir: "forward" | "backward" | "left" | "right"; ms = trajanje
// Vraća false ako je odbijeno (prepreka napred)
bool motion_move(const char *dir, int ms);

// Pozivati u loop(): meri HC-SR04 na svakih ~90 ms, blokira napred ako je prepreka
void motion_update();

void motion_stop();

// -1 ako nema merenja, inače udaljenost u cm
int motion_distance_cm();
bool motion_blocked();
