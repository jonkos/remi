# Remi OS — platforme, hardver i „jedan klik" (v0.1, 31.12.2026)

> Cilj: roditelj nabavi hardver (ili već ima gotov robot), **jednim klikom** instalira Remi OS i
> upari robota — bez terminala, bez Python-a, bez ručnog upisivanja IP adresa. Isto jezgro radi
> na raznim računarima i sa raznim robotima.

## Dve ose „sveobuhvatnosti"

1. **Gde se vrti mozak (host):** Windows, Linux/RPi, macOS, kasnije iOS/Android.
2. **Šta je robot (uređaj):** naš ESP32 firmware, drugi ESP32/DIY, gotovi roboti koji pričaju
   OpenAI API, RPi robot, telefon kao lice, kasnije adapteri za popularne firmware-e.

Protokol je izvor istine: [`PROTOCOL.md`](PROTOCOL.md). Host implementacija (Python sada;
Swift/Kotlin kasnije) mora da govori isti `/ws` + `/v1`; model katalog i robot profili su
podaci (JSON/Python katalog) da se ne dupliraju po platformama.

## Matrica podrške (stanje 31.12.2026)

### Host (gde je mozak)

| Platforma | Kako se instalira | Stanje |
|---|---|---|
| **Windows 10/11 x64** | `RemiOS-Setup.exe` (PyInstaller + Inno Setup, `installer/windows/build.ps1`) | ✅ GitHub Actions `windows-latest`: build + frozen selftest (Piper TTS) + **tihi install/uninstall smoke test** (firewall pravilo, Start meni prečica, installed selftest, uklanjanje) + installer artifact (~230 MB); instalacija traži UAC; ručni GUI test (UAC/SmartScreen) još sledi |
| **Linux / Raspberry Pi** | **(a)** portable `RemiOS-linux-x64.tar.gz` / `RemiOS-linux-arm64.tar.gz` (`installer/linux/build.sh`, u paketu llama-server + ffmpeg + Piper glas, `install-service.sh` za systemd) — bez Pythona; **(b)** `bash installer/linux-rpi/install.sh` (venv + systemd) | ✅ CI: `build-linux` (x64) + `build-linux-arm64` + `test-linux-arm64` (pravi aarch64 runner: wheels, pytest, install.sh, selftest) + frozen selftest + API smoke + browser smoke (x64) + artifact `RemiOS-linux-x64`/`RemiOS-linux-arm64` (~340 MB); glibc: x64 ≥ 2.34 (Bookworm+), arm64 ≥ 2.38 (RPi OS Trixie / Ubuntu 24.04+); pravi RPi uređaj, `systemctl --user` na njemu i RPi `.img` 🔜 |
| **macOS** | `uv venv && uv pip install -e .` + `remi-os serve` | ⚠️ Python paket radi na Linuxu/teorijski macOS-u; `.dmg` instalater 🔜 (llama.cpp Metal kroz `llama-server` mac build) |
| **iOS** | vidi analizu dole | 🔜 plan: companion prvo, „brain" kasnije |
| **Android** | Kotlin app (llama.cpp) ili PWA; foreground service dozvoljava „uvek-on" | 🔜 plan |

### Robot (uređaj)

| Robot | Kako se povezuje | Stanje |
|---|---|---|
| **Remi robot** — ESP32-S3 Waveshare 1.85C-BOX, naš firmware | firmware v4 + QR iz wizard-a (portal `Remi-Setup`), WS `/ws` | ✅ podržano; **one-click flešer** `site/flash/` (factory build) ✅ |
| **DIY ESP32-S3** | naš firmware (pinovi u `pins.h`), zatim isti portal + QR | ✅ podržano (build iz izvora) |
| **Gotov robot / firmware sa OpenAI API-jem** (Base URL + API key u podešavanjima: StackChan, razni ESP32 AI chatbot firmware-i…) | u robotu upiši `http://<host>:8770/v1` + token iz wizard-a | ✅ podržano (proxy `/v1` + Audio API `/v1/audio/transcriptions` / `/v1/audio/speech`); uputstva u profilu robota u wizard-u |
| **Raspberry Pi robot** | Remi OS na Pi-ju + simulator `/sim` u browseru na Pi-ju (mikrofon/zvučnik) ili USB mikrofon/zvučnik | ✅ server + simulator rade (eksperimentalno); native lokalni zvuk (bez browsera) 🔜 |
| **Telefon/tablet kao lice robota (PWA)** | browser (radi i na iOS Safari) + Remi WS: `/sim?token=...`, tekstualni unos; mikrofon traži HTTPS/localhost | ✅ podržano za tekst/„lice" (PWA `/sim`); mikrofon na telefonu preko LAN-a 🔜 (HTTPS) |
| **Xiaozhi / StackChan specifični protokoli** | adapteri (Xiaozhi WS/MQTT) | 🔜 planirano; do tada ako firmware podržava OpenAI Base URL — radi kroz `/v1` |
| **Računar kao robot** (mikrofon + zvučnik) | browser simulator `/sim` na računaru: push-to-talk mikrofon → 16 kHz PCM, odgovor se pušta kroz zvučnik | ✅ podržano (profil „Računar kao robot"); isti WS protokol i pravila kao robot |

## Kako „jedan klik" izgleda po scenariju

1. **Windows + Remi (najčešće):** preuzmi `RemiOS-Setup.exe` → Next → browser otvori wizard →
   „Preuzmi model" → „Pokreni mozak" → QR → telefon na `Remi-Setup` → skeniraj → izaberi Wi-Fi →
   robot radi. (Prvi put treba internet za model.)
2. **Novi ESP32 (bez firmware-a):** `site/flash/` u Chrome/Edge (desktop) → USB → „Install" →
   flešuje factory build (bez Wi-Fi/server podataka) → robot diže `Remi-Setup` → QR iz wizard-a.
3. **Gotov robot sa OpenAI podešavanjem:** u njegovoj aplikaciji/web UI upiši Base URL i token
   iz wizard-a (profil robota u koraku 5 daje tačna polja). Nema našeg firmware-a; nema lica/emocija.
4. **RPi kao mozak:** raspakuj `RemiOS-linux-arm64.tar.gz` i pokreni `./RemiOS/install-service.sh`
   (ili `install.sh` iz repoa; kasnije gotov `.img` na SD karticu) → wizard na
   `127.0.0.1:8770/setup` → robot na `ws://<IP-Pi-ja>:8770/ws`, ili u gotovom robotu
   `http://<IP-Pi-ja>:8770/v1` + token. Isto važi i za Linux x64 (`RemiOS-linux-x64.tar.gz`).
5. **macOS:** `uv`/`pip` install + `remi-os serve` (privremeno); `.dmg` kasnije.
6. **iOS:** trenutno **panel/wizard radi u Safari-ju** kao običan web (loopback na samom uređaju
   ne pomaže jer server nije na iPhone-u); prava priča su faze dole.
7. **Bez robota (isprobavanje / „računar kao robot"):** otvori `http://127.0.0.1:8770/sim` na
   računaru (mikrofon + zvučnik, push-to-talk) ili `/sim?token=...` na telefonu (tekst) — isti
   WebSocket protokol, pravila i roditeljski limiti kao na robotu.

## iOS analiza — šta je realno

### Opcije

| Opcija | Šta je | Realnost |
|---|---|---|
| **A. Companion/controller** (SwiftUI app) | QR uparivanje robota, roditeljski panel, status, izveštaji; mozak je na Windows/RPi | ✅ pripremljeno: `ios/RemiCompanionKit` (Swift paket: QR pairing parser, companion API klijent, Codable modeli; `swift test` u CI-ju) + JSON ugovor sa serverom; SwiftUI UI sledeći korak (vidi `docs/IOS.md`) |
| **B. PWA companion** (Safari/Chrome, „Add to Home Screen") | roditeljski panel na telefonu preko LAN-a (token); panel/telefon kao lice kasnije | ✅ `/companion?token=...` + tokenom zaštićen `/api/companion/*` (QR u wizard-u, PWA manifest `start_url=/companion`); mikrofon preko HTTP LAN-a Safari blokira (traži HTTPS) |
| **C. „Brain" app na iPhone-u** | Swift app sa ugrađenim llama.cpp (Metal), lokalni HTTP/WS server, whisper.cpp STT, TTS, isti `/ws` + `/v1` | ⚠️ izvodljivo, ali **samo dok je app u foreground-u / na punjaču** („Remi Dock" režim). iOS suspenduje app u pozadini; audio background mode može da ga drži, ali je podložno App Review-u |
| **D. Apple Foundation Models (iOS 26+)** | LLM preko Apple on-device modela umesto download-a | ⚠️ kasnije kao dodatni backend; kvalitet srpskog, persona tagovi `<emote>/<move>` i prompt pravila treba proveriti; nije zamena za llama.cpp po kontroli |

### Ograničenja koje ne treba gurati pod tepih
- **Pozadina:** iOS nema „server kao servis"; app se zamrzava kad izgubi foreground. Za dečji
  robot to znači: iPhone mora biti otvoren/na punjaču (dok dete priča) — nije „uvek-on" kao PC/RPi.
- **Mreža:** lokalni server radi uz „Local Network" dozvolu; iPhone mora biti na istoj Wi-Fi mreži.
- **Baterija/toplota:** on-device LLM (3B–4B Q4) + STT/TTS su zahtevni; telefon se greje/troši.
- **App Store:** native server + on-device model je dozvoljen (postoje takvi app-ovi), ali
  preuzimanje modela/koda mora biti u skladu sa pravilima; bez side-load koda.
- **Build:** treba macOS + Xcode; na Linuxu se iOS ne kompajlira (zato je ovo plan, ne kod).

### Preporučeni put za iOS
1. **M0 (urađeno):** web panel/wizard + PWA manifest i ikone + **companion panel na telefonu**
   (`/companion?token=...`, tokenom zaštićen LAN API `/api/companion/*`, QR u wizard-u).
   Nije pravi brain; telefonski panel radi preko Safari/Chrome PWA.
2. **M1 — iOS companion (SwiftUI):** WKWebView sa Remi OS panelom + QR skener za uparivanje +
   lokalna mreža; App Store recenzija laka. Ovo omogućava roditelju da svime upravlja sa iPhone-a.
   **Urađeno:** Swift paket `ios/RemiCompanionKit` (pairing parser za `remi://pair` i
   `/companion`/`/sim` linkove, `CompanionClient` za `/api/companion/state` i
   `/api/companion/settings`, Codable modeli sa fixture-om) + CI job `ios-swift` (`swift test` na
   macOS runneru) + Python contract test (`tests/test_companion_contract.py`); detaljan handoff:
   [`IOS.md`](IOS.md).
3. **M2 — iOS Brain:** Swift + llama.cpp (Swift package, Metal) + whisper.cpp + TTS (Piper ONNX
   ili AVSpeechSynthesizer ako srpski zadovoljava) + mali HTTP/WS server; isti `PROTOCOL.md`.
   Jasno u UI: „Remi radi dok je aplikacija otvorena i telefon na punjaču" + Wi-Fi/zaključavanje
   ekrana isključeno; TestFlight pilot.
4. **M3 — Android** (Kotlin, foreground notification = uvek-on kandidat; dobar za stari telefon).
5. Kasnije: Apple Foundation Models kao LLM backend (opciono, bez skidanja modela).

## „Jedan klik" — tehnički sastojci

- **Instalateri:** Windows Inno Setup (postoji), Linux x64/arm64 portable `.tar.gz` (postoji,
  CI artifact; sadrži llama-server + ffmpeg + Piper glas + `install-service.sh`), RPi `.img`
  (plan), macOS `.dmg` (plan), iOS App Store (plan), Android APK (plan).
- **Firmware:** factory build za ESP32-S3 + `site/flash/` (ESP Web Tools, WebSerial; Chrome/Edge
  desktop). Više board-ova = prebuilt binovi + ESP Web Tools manifest po board-u.
- **Uparivanje:** QR sa wizard-a → robot portal sa prefilovanim host/port/token (postoji);
  za gotove robote Base URL + token; mDNS `remi.local` (servis `_remi._tcp`) da robot ne mora
  da zna IP (implementirano u serveru, opciono; Windows 10+ ga razume).
- **Mreža:** firewall pravilo (Windows instalater već dodaje za 8770, `profile=any`); UI radi
  samo sa loopback-a, robot ide tokenom; mDNS ne otkriva ništa osetljivo.
- **Modeli:** download kroz wizard (postoji); posle prvog puta radi offline; STT model se
  preuzme pri prvom govoru (plan: pre-download u wizard-u).
- **Katalog robota u wizard-u:** `remi_os/robots.py` — korisnik izabere robota u koraku 5 i
  dobije tačna uputstva (QR za Remi ESP32, Base URL + token za OpenAI-kompatibilne, RPi koraci).

## Šta NE obećavati (da ne bismo izgubili poverenje)
- Ne „radi na svakom robotu": obećavamo (a) naš firmware na ESP32-S3, (b) OpenAI-kompatibilne
  robote, (c) Remi OS kao host na Windows/Linux/RPi. Ostalo su adapteri po prioritetu.
- iOS: ne obećavati „uvek-on" brain u pozadini; to je „dok je app otvorena / na punjaču".
- „Jedan klik" pretpostavlja internet pri prvoj pripremi (modeli) i desktop browser za
  flešovanje ESP32 (Chrome/Edge; Safari/Firefox ne rade WebSerial).

## Roadmap (prioritet)

- **P0 (sada):** Windows build proveriti na Windowsu; ESP one-click flasher (factory bin);
  robot profili u wizard-u; mDNS `remi.local`; pre-download STT modela.
- **P1:** iOS companion (SwiftUI) kao nadogradnja PWA companion-a; još board-ova (ESP32-S3-BOX-3, StackChan/AtomS3, M5Stack…), gotova uputstva za
  popularne gotove robote; macOS `.dmg`; RPi `.img`; Xiaozhi adapter (po potražnji).
- **P2:** Android companion; PWA service worker/offline; push obaveštenja; iOS brain (llama.cpp, foreground/dock).
- **P3:** iOS/Android on-device brain (llama.cpp); telefon kao lice robota (PWA);
  računar kao robot (USB mic/speaker); Foundation Models backend.

## Povezano
[`PROTOCOL.md`](PROTOCOL.md) · [`REMiOS.md`](REMiOS.md)
