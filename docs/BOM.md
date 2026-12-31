# BOM — kupovina za Remi v2 (NEMA17 pancake)

Cene su sa sajtova na dan provere (RSD, sa PDV-om, bez poštarine).
Korpa je podeljena: **Malina** (glava) i **Elektromodul** (sve ostalo elektronike).

## 1) Malina314 — glava

| Deo | Kol | Cena | Link |
|---|---|---|---|
| Waveshare ESP32-S3-Touch-LCD-1.85C-BOX | 1 | 4.690 RSD | https://malina314.com/proizvod/esp32-s3-touch-lcd-1-85c-box/ |

Uz BOX: 2× SH1.0 4PIN kablovi (100 mm), 3.7V Li-Ion baterija, zvučnik 4Ω 5W.

## 2) Elektromodul.rs — baza (NEMA17)

| # | Deo | Kol | Cena/kom | Ukupno | Link |
|---|---|---|---|---|---|
| 1 | TMC2209 Motor Driver StepStick (tih) | 2 | 650 | 1.300 | https://elektromodul.rs/tmc2209-motor-driver-3d-printer-najbolja-cena-srbija/ |
| 2 | HC-SR04 ultrazvučni senzor | 1 | 250 | 250 | https://elektromodul.rs/hc-sr04-module-ultrasonic-wave-detector-ranging/ |
| 3 | 3×18650 kućište za baterije sa žicama, 11.1V | 1 | 160 | 160 | https://elektromodul.rs/3x18650-kuciste-sa-zicama/ |
| 4 | 18650 TerraE 30E 3000mAh (7.6A) | 3 | 380 | 1.140 | https://elektromodul.rs/18650-3000mah-3-6v-li-ion-punjiva-baterija-terrae-30e-7-6a/ |
| 5 | 3S 12V 10A BMS zaštitni modul | 1 | 370 | 370 | https://elektromodul.rs/3s-12v-10a-bms/ |
| 6 | Punjač 3S 12.6V Type-C 2A (boost) | 1 | 340 | 340 | https://elektromodul.rs/lipo-li-ion-punjac-type-c-na-126v-3s-2a-cena/ |
| 7 | DC-DC step-down MP1584EN 3A (5V) | 1 | 220 | 220 | https://elektromodul.rs/dc-dc-step-down-modul-mp1584en-3a-ultra-mali/ |
| 8 | Rocker prekidač KCD11 2 pin 3A | 1 | 46 | 46 | https://elektromodul.rs/kcd11-rocker-prekidac-2-pin-3a-250v/ |
| 9 | Držač osigurača BLX-A 5×20 mm | 1 | 60 | 60 | https://elektromodul.rs/drzac-osiguraca-blx-a-5x20mm-sa-poklopcem-cena-srbija/ |
| 10 | Stakleni osigurač 5×20 mm 5A | 1 | 50 | 50 | https://elektromodul.rs/stakleni-osigurac-5x20mm-5a/ |
| 11 | Dupont kablovi 120 kom (3 vrste, 10 cm) | 1 | 720 | 720 | https://elektromodul.rs/arduino-kablici-tri-vrste-10cm-cena-srbija/ |
| 12 | Termo bužir set 127 kom crni 2:1 | 1 | 350 | 350 | https://elektromodul.rs/termo-buzir-set-127-kom-21-crni/ |
| 13 | XT30 konektori par (muški/ženski) | 1 | 120 | 120 | https://elektromodul.rs/xt30-muki-enski-konektori-utikai-za-baterije/ |
| 14 | Elektrolitski kondenzator 16V 100µF | 2 | 28 | 56 | https://elektromodul.rs/aluminijumski-kondenzator-16v100uf/ |
| | **Ukupno Elektromodul** | | | **5.182 RSD** | |

**Alternative za drajver** (ako želiš jeftinije):
- DRV8825 (2A, sa hladnjakom) — 400 RSD × 2 = 800 RSD (zuji): https://elektromodul.rs/drv8825-step-motor-driver/
- A4988 (1A) — 320 RSD × 2 = 640 RSD: https://elektromodul.rs/stepstick-pololu-a4988-stepper-motor-driver-module/
- TMC2208 (tih) — 800 RSD × 2 = 1.600 RSD: https://elektromodul.rs/tmc2208-ultra-tihi-driver-modul-za-stepper-motore/

## 3) Još treba (nije na Elektromodulu)

| Deo | Kol | Gde | ~Cena |
|---|---|---|---|
| **Točak Ø70 — štampati** (`cad/v2/out/print/remi_v2_wheel_print.stl`) | 2 | P1S, PETG | 0 RSD (materijal ~50 g) |
| M3 set-šraf (grub) ×6 mm ili M3×6 | 4 | za točkove (2 po točku, u pilot Ø2.6) | 50–150 RSD |
| Kuglica Ø15 mm (čelična ležajna) | 1 | gvožđara / prodavnica ležajeva; **ili štampati Ø15 kuglu** (traži se od tebe) | 100–200 RSD ili 0 |
| M3×6 (8 kom), M3×10 (4), M3×8 (3), M3×35 + matica | — | gvožđara / farbara / AliExpress | 300–500 RSD |
| 2×14 1.27 mm ženski konektor (za 28-pin header glave) | 1 | AliExpress („2x14 1.27mm female header“) ili lemilicom žice direktno | 100–300 RSD |
| Velcro traka 8–10 mm × 300 mm | 2 | gvožđara | 100–200 RSD |
| Gumena traka za žleb točka (stara guma bicikla 4 mm) | 2 | opciono — bolji grip | 0 RSD |
| Opciono: 608 ležaj (za zadnji točkić umesto kuglice) | 1 | prodavnica ležajeva | 80–150 RSD |

## 4) Ukupno

| Stavka | RSD |
|---|---|
| Malina — glava 1.85C-BOX | 4.690 |
| Elektromodul — elektronika baze | 5.192 |
| Kuglica + šrafovi + konektor + vezice | ~600–1.200 |
| **Ukupno** | **~10.500–11.100 RSD (~90–95 €)** |
| + filament PETG (~110–130 g) | — |

## 5) Važne napomene

- **NEMA17 pancake 2×** — imaš; 42.3×42.3×~21.5, osovina Ø5×24, 1.8°, 1A, ~0.16 Nm.
- **Drajveri**: VIO na 3V3 sa 28-pin headera, VM na 3S (11.1V) kroz prekidač/osigurač.
  Struja na ~0.8–1A (Vref prema uputstvu drajvera). 100 µF kondenzator uz svaki drajver.
- **Punjenje**: 3S BMS + 12.6V punjač; XT30 za paket.
- **5V**: MP1584 na 5V za HC-SR04 (2× AA? ne — iz 3S). ECHO kroz razdelnik 1k/2k.
- **GND**: glava, drajveri, buck, baterija — zajednička masa.
- **26-pin/28-pin header**: 1.27 mm konektor nema na Elektromodulu; poruči uz točkove.
- **Točkovi su sada štampani** (`cad/v2/out/print/remi_v2_wheel_print.stl`): Ø70×20,
  Ø5.15 provrt, 2× M3 set-šraf (pilot Ø2.6), žleb za gumenu traku; štampati sa unutrašnjom
  stranom na ploči, 3 zida + 20% infill (oko 25–30 g/PETG po točku).
- **Moguće dodatne uštede**: DRV8825 umesto TMC2209 (−500 RSD, glasniji), preskoči XT30 i
  Dupont ako imaš žice (−840 RSD), štampana kuglica umesto čelične (−150 RSD).
