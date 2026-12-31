# Remi firmware v3 — ESP32-S3-Touch-LCD-1.85C-BOX

- **Lice/emocije**: LVGL 8.3 na ST77916 (360×360 okrugli ekran) — oči, treptanje, usta;
  stanja `idle`, `listening`, `thinking`, `speaking`; emocije `neutral`, `happy`, `sad`,
  `surprised`, `thinking`, `sleepy`, `curious`, `love`.
- **Pogon**: 2× NEMA17 pancake preko 2× step drajvera (STEP/DIR, 1/8 mikrosteping), neblokirajuće
  kretanje iz gptimer ISR-a (~229 mm/s na Ø70 točku).
- **Prepreke**: HC-SR04 se meri svakih 90 ms i tokom vožnje; na <22 cm zaustavlja robota i
  blokira kretanje napred dok se ne očisti (>30 cm). Skretanje u mestu i vožnja nazad su dozvoljeni.
- **Audio**: mikrofon ICS-43434 (I2S) → WebSocket ka serveru (16 kHz int16 mono).
- **Zvuk**: PCM5101 DAC (BCK=48, LRCK=38, DIN=47), PCM s16le 16 kHz mono iz WebSocket
  binarnih frejmova; server šalje `audio_start` → binarni chunkovi → `audio_end`.
- **Touch (CST816)**: tap = osmeh, duži tap = spava (tap budi), swipe L/R = emocije,
  swipe gore = love, swipe dole = sad.
- **Prepreke — izbegavanje**: <22 cm → stane, vrati se 320 ms, skrene 480 ms
  (naizmenično levo/desno), nastavlja kad je >30 cm; forward zahtev dok je prepreka
  se odbija.
- **Wake word „Hej Remi"** (server-side): u IDLE stanju ESP32 lokalno meri RMS
  (VAD). Kad čuje govor → šalje `wake_start` + PCM chunkove; posle 700 ms tišine →
  `wake_end` (ili `wake_cancel` ako je bilo prekratko). Server transkribuje,
  proverava wake reč („remi/rimi/remy" + opciono „hej/ej") i odgovara; ako wake reči
  nema — ignoriše. Tokom THINKING/SPEAKING mikrofon se ne šalje (samo se čita/odbacuje
  da se ukloni eho), uz 900 ms pauze posle govora. BOOT dugme ostaje ručni PTT
  (`{"end":true}` — bez wake reči). Pragovi u `pins.h`: `VAD_RMS_ON/OFF`.
- **Server**: `{"cmd":"state","state":...}`, `{"cmd":"say","text":...,"emote":...,
  "speaking_ms":...}`, `{"cmd":"emote","emote":...}` (promena emocije u toku govora),
  `{"cmd":"audio_start",...}` + binarni PCM + `{"cmd":"audio_end"}`,
  `{"cmd":"move","dir":"forward|backward|left|right","ms":...}`.
- **Baterija**: BAT_ADC (GPIO8) → procenat na licu (bar + %, crveno <15%, skriveno bez baterije).
- **OTA**: `pio run -e remi185_ota -t upload` (hostname `remi`, šifra u `REMI_OTA_PASS`);
  particije `partitions_16mb_ota.csv` (app0/app1 po 3 MB).

## Pinout (28-pin 1.27 mm konektor J7 + interni)

| Funkcija | GPIO | Napomena |
|---|---|---|
| STEP levo | 6 | TMC2209/DRV8825 STEP |
| DIR levo | 7 | |
| STEP desno | 12 | |
| DIR desno | 13 | |
| ENABLE (oba) | 9 | active LOW; firmware gasi drajvere posle 1.2 s mirovanja |
| HC-SR04 TRIG | 43 | UART0 TX pin — neslobodan samo ako koristiš UART0 |
| HC-SR04 ECHO | 44 | **kroz razdelnik 1k/2k na 3.3V** (senzor na 5V) |
| Wake dugme | 0 | BOOT taster na ploči |

Zauzeto na ploči (ne diraj): LCD 40,46,45,42,41,21,18,5 · Touch/I2C 10,11,4 ·
TF 14,16,17 · MIC 2,15,39 · DAC 47,38,48 · USB 19,20.
Slobodno još: GPIO 1, 3 (strapping — pažljivo), 8 (BAT_ADC, treba skinuti R18), EXIO5–8.

## Drajveri — povezivanje

- VIO (logika) svih drajvera → **3V3** sa headera; GND zajednička masa sa glavom i baterijom.
- VM → 3S paket (11.1V) kroz prekidač i osigurač 5A; **100 µF 35V** elektrolit uz svaki drajver (VM–GND).
- Struja: podesiti na ~0.8–1 A (TMC2209: Vref; DRV8825/A4988: Vref pot).
- Mikrosteping 1/8 (odgovara firmware-u):
  - TMC2209: MS1 = GND, MS2 = GND (default 1/8; interpolira na 256)
  - DRV8825: MS1 = HIGH, MS2 = LOW, MS3 = LOW
  - A4988: MS1 = HIGH, MS2 = LOW, MS3 = LOW
- STEP/DIR/EN pinovi drajvera ↔ tabela gore; EN oba drajvera zajedno na GPIO9 (active LOW).
- HC-SR04: VCC na 5V (sa MP1584), GND, TRIG direktno na GPIO43, ECHO → 1k na GPIO44 i 2k na GND.

## Build

```bash
cd remi/firmware
pio run                 # build (skida pioarduino platformu Arduino 3.2.1 / IDF 5.4)
pio run -t upload       # flešovanje (USB-C kabl)
pio device monitor      # logovi 115200
```

### Factory build — „jedan klik" flešovanje iz browsera

- `[env:remi185_factory]` = build **bez Wi-Fi i bez server podataka** (prazni `REMI_WIFI_*`,
  `REMI_HOST`, `REMI_TOKEN`, `REMI_WSS_HOST`); sve se upisuje kroz `Remi-Setup` portal.
  Napomena: `build_flags` u factory env-u je pun spisak (ne nasleđuje se iz `remi185`).
- `python firmware/scripts/build_factory.py` → `pio run -e remi185_factory` + esptool
  `merge-bin` (bootloader 0x0, partition table 0x8000, boot_app0 0xe000, app 0x10000)
  → `site/flash/remi185-factory.bin`.
- `site/flash/index.html` + `manifest.json` = ESP Web Tools stranica (Chrome/Edge na računaru,
  USB, dugme „Instaliraj Remi firmware"); stranica mora na HTTPS ili localhost.
- Ručno flešovanje istog bina: `esptool.py --chip esp32s3 write_flash 0x0 remi185-factory.bin`.

Wi-Fi/SSID/host/token se podešavaju u `platformio.ini` (`build_flags`), ali **za Remi OS
ih roditelj menja kroz captive portal bez rekompajliranja** (vidi dole).
```
-DREMI_WIFI_SSID="tvoj_wifi"
-DREMI_WIFI_PASS="sifra"
-DREMI_HOST="192.168.1.100"   # podrazumevana IP za LAN (ako nema NVS vrednosti)
-DREMI_TOKEN="change-me-remi-token"  # podrazumevani token (ako nema NVS vrednosti)
```

## Wi-Fi provisioning (gostujuće mreže) i rad van kuće

- Robot pamti **do 6 mreža** (NVS namespace `remiwifi`). Na paljenju redom pokušava
  sačuvane mreže (6 s po mreži); prva koja se poveže ostaje.
- Ako nijedna ne radi (npr. kod drugа/babe) **ili ako se drži BOOT dugme ~1 s pri paljenju**:
  robot diže AP **`Remi-Setup`** (šifra `remi1234`), prikazuje QR (`http://192.168.4.1`) i
  uputstvo na ekranu. Telefon se poveže na Remi-Setup → izabere mrežu + upiše lozinku →
  „Sačuvaj i poveži“ → robot se restartuje i povezuje. Portala ima i DNSServer (captive portal
  redirect za telefone).
- **Remi OS server u portalu**: portal ima i polja „IP računara“, „port“ i „token“ (iz Remi OS
  setup wizard-a). Čuvaju se u NVS namespace `remicfg` (`host`, `port`, `token`) i koriste se
  umesto build-time `REMI_HOST`/`REMI_PORT`/`REMI_TOKEN`. Polja se mogu prefilovati linkom
  `http://192.168.4.1/?host=<IP>&port=8770&token=<token>` (npr. QR sa računara). Ako se
  polja ostave prazna, ostaje postojeća/NVS/build vrednost. Kada nema ni servera ni mreže,
  lice prikazuje „Нема сервера“.
- **Server van kuće** (opciono, samo ako je `REMI_WSS_HOST` popunjen build flag): WS failover —
  LAN `ws://<host>:<port>/ws`, posle 2 neuspeha prelazi na WSS (`REMI_WSS_*`). Za potrošački
  Remi OS build ostavi `REMI_WSS_HOST=""` (LAN only; kasnije Tailscale/cloud relay).
- Ako mreža nestane tokom rada: 15 s posle gubitka počinje portal; minijaturni status
  „Nema Wi-Fi“ na vrhu lica.
- Na reconnect na Wi-Fi vraća se na LAN endpoint. Token (iz NVS-a ili `REMI_TOKEN`) je obavezan i za WSS.
- Funnel (opciono, npr. Tailscale): `sudo tailscale funnel --bg --https=10000 --set-path /remi http://127.0.0.1:8770`
  (javno je samo `/remi`; `/stats` traži token, `/health` je bezopasan).
- `REMI_WIFI_AP_SSID/PASS`, `REMI_WSS_HOST/PORT/PATH` su u `platformio.ini` build_flags.

## Ćirilica na ekranu

- LVGL ugrađeni font (Montserrat) nema ćirilicu → dodat je generisani font
  `src/font_cyr_16.c` (DejaVuSans-Bold 16 px, 4 bpp, `lv_font_conv`), opseg:
  ASCII + ćirilica 0x400–0x45F (укључујући Ђ Ћ Љ Њ Џ) + типична интерпункција.
- Сви екрански текстови („Нема Wi-Fi“, портал „Wi-Fi подешавање…“, проценат батерије)
  користе тај фонт. И HTML страница портала је на ћирилици.
- Ако се мења фонт/величина: `npx -y lv_font_conv --font <ttf> --size 16 --bpp 4
  --format lvgl --range 0x20-0x7E --range 0x400-0x45F --range 0x2010-0x2026
  --lv-font-name font_cyr_16 --lv-include lvgl.h -o src/font_cyr_16.c`.

## Napomene

- Displej/touch drajveri su preuzeti iz Waveshare 1.85C primera
  (`Display_ST77916.*`, `esp_lcd_st77916.*`, `LVGL_Driver.*`, `Touch_CST816.*`,
  `I2C_Driver.*`, `TCA9554PWR.*`, original: github.com/VolosR/mp3Waveshare185).
- Lice: `face.cpp` (LVGL objekti; može da se menja bez taknuti ostatak koda).
- Servo/glava nije u v3.
- Ako se neki točak vrti pogrešno: zameni `DIR_L_FWD`/`DIR_R_FWD` u `pins.h`.
