# Remi OS

Lokalni „mozak" za dečjeg robota: **STT → lokalni LLM → TTS** + pravila + roditeljski režim,
sa setup wizard-om i Windows instalaterom. Sve ostaje na računaru roditelja — nema naloga,
nema oblaka, nema pretplate. Roditelj donosi hardver (ESP32/RPi ili gotov robot), a Remi OS
servira model robotu preko Wi-Fi/LAN-a.

Arhitektura: [`../docs/REMiOS.md`](../docs/REMiOS.md) · platforme/hardver/iOS:
[`../docs/PLATFORMS.md`](../docs/PLATFORMS.md) · protokol:
[`../docs/PROTOCOL.md`](../docs/PROTOCOL.md) · checklist za pravi hardver:
[`../docs/RELEASE_TEST_CHECKLIST.md`](../docs/RELEASE_TEST_CHECKLIST.md).

## Šta Remi OS radi

- **LLM backend** (jedan od):
  - `builtin` — ugrađeni `llama-server` (llama.cpp) + Qwen3 GGUF model koji wizard preuzme
    (automatski izbor po RAM/VRAM);
  - `ollama` (127.0.0.1:11434), `lmstudio` (127.0.0.1:1234) — ako ih roditelj već ima;
  - `remote` — bilo koji OpenAI-kompatibilni endpoint (npr. veći model na drugoj mašini).
- **Govor**: faster-whisper (STT) i Piper (TTS, offline glasovi ~63–114 MB) za **srpski, engleski,
  španski, nemački i francuski**; jezik robota se bira u wizard-u (persona, glas, STT jezik, wake
  reč). StyleTTS2 i espeak-ng su opcioni fallback-ovi. edge-tts/gTTS se **ne** koriste.
- **Robot**: WebSocket `/ws` protokol kompatibilan sa Remi firmware-om (v3/v4) — wake reč
  „Hej Remi", PTT preko BOOT dugmeta, PCM audio 16 kHz, emocije i pokreti.
- **Gotovi roboti**: OpenAI-kompatibilni `/v1/*` (token auth) — robotu se kao base URL upiše
  `http://<IP-računara>:8770/v1` i token; uz chat/models radi i **OpenAI Audio API**:
  `POST /v1/audio/transcriptions` (Whisper-kompatibilno, lokalni faster-whisper) i
  `POST /v1/audio/speech` (TTS-kompatibilno, lokalni Piper; `wav`/`pcm`/`mp3`, default `wav`).
- **Simulator robota** u browseru (`/sim`): računar ili telefon kao robot — isti `/ws` protokol
  (tekstualni unos, push-to-talk mikrofon 16 kHz PCM, prikaz stanja/emocija, puštanje odgovora);
  bez robota za isprobavanje i testiranje (profil „Računar kao robot“ / „Telefon kao lice“).
- **Setup wizard** u browseru (`/setup`) i **roditeljski panel** (`/panel`): dnevni limit,
  tiho vreme, statistika, poslednji razgovori, uparivanje robota (QR + token).
- **Profili dece** (Core: 1, Family Pro: do 4): ime, uzrast, memorija i poslednji razgovori po
  detetu; aktivan profil se bira u panelu/telefonu i određuje šta robot pamti i govori. Stari
  `memory.json` se automatski migrira u prvi profil.
- **Jezik UI-a (EN/SR)**: podrazumevano engleski (`config.json` → `language: "en"`), srpski
  ostaje dostupan (`language: "sr"` ili `?lang=sr` / header `X-Remi-Lang`). EN stranice
  (`*.en.html`/`*.en.js`) generiše `scripts/build_ui_en.py`; izvor je srpski.
- **Jezik robota (SR/EN/ES/DE/FR)**: `robot.language` bira personu (`persona/remi.md`,
  `remi.en.md`, `remi.es.md`, `remi.de.md`, `remi.fr.md`), glas (`sr_RS-serbski_institut-medium`,
  `en_US-amy-medium`, `es_ES-davefx-medium`, `de_DE-thorsten-high`, `fr_FR-siwis-medium`), STT
  jezik, wake reč (`Hej Remi` / `Hey Remi` / `Hola Remi` / `Hallo Remi` / `Salut Rémi`),
  ack/block/greeting fraze i jezik memorije. U wizard-u (korak 4) je „Robot language“ i „Download
  voice“; u paketima su sr/en/es glasovi, a de/fr (i svaki koji fali) wizard preuzme pri izboru
  jezika. CLI ispis je i dalje srpski.
- **Roditeljski panel na telefonu (iOS/Android PWA):** wizard (korak 5) prikaže QR
  `http://<IP>:8770/companion?token=...`; panel se otvara u Safari/Chrome i može na početni
  ekran. Komunikacija ide preko tokenom zaštićenog `/api/companion/*` (LAN), dok `/setup`,
  `/panel`, `/api/setup/*` i `/api/parental/*` ostaju isključivo na loopback-u.
- **PWA**: `manifest.webmanifest` + ikone (`static/icons/`), `start_url=/companion`.
- **Privatnost**: upravljački UI/API rade samo sa loopback-a; robot se autentikuje tokenom;
  podaci su u `%LOCALAPPDATA%\RemiOS` (Windows) / `~/.local/share/remi-os` (Linux).

## Brzi start (razvoj)

```bash
cd remi-os
uv venv && uv pip install -e ".[dev]"        # ili: pip install -e ".[dev]"
python -m remi_os serve --no-browser          # http://127.0.0.1:8770/setup
python -m remi_os doctor                      # dijagnostika
python -m remi_os selftest                    # UI, opcioni moduli (STT/TTS), glas, alati
pytest -q
```

STT/TTS ekstra: `pip install -e ".[stt,tts]"` (faster-whisper, piper-tts). Bez njih radi sve
osim prepoznavanja govora / glasa.

Podrazumevano: server sluša `0.0.0.0:8770` (robot sa LAN-a), LLM `builtin` na
`127.0.0.1:18080`. Sve se menja kroz `config.json` (wizard ili ručno):

```jsonc
{
  "version": 1,
  "setup_complete": false,
  "language": "en",
  "server": {"host": "0.0.0.0", "port": 8770, "token": "<random>"},
  "llm": {"backend": "builtin", "model": "", "base_url": "", "port": 18080,
          "context_size": 4096, "max_tokens": 400, "temperature": 0.6, "gpu_layers": null},
  "stt": {"model": "small", "language": "en", "device": "auto", "compute_type": "int8"},
  "tts": {"engine": "piper", "voice": "en_US-amy-medium"},
  "robot": {"name": "Remi", "profile": "remi-esp32", "language": "en"},
  "parental": {"daily_limit_min": 30, "bedtime_start": "21:00", "bedtime_end": "07:00"},
  "consent": {"parent_ack": false}
}
```

Lokacija podataka: Windows `%LOCALAPPDATA%\RemiOS`, Linux `~/.local/share/remi-os`
(override: `REMI_OS_HOME`). Sadržaj: `config.json`, `data/` (`profiles.json` — profili dece i
memorija, upotreba, licenca), `logs/`, `models/` (GGUF), `voices/piper/`, `persona/remi*.md`,
`cache/whisper/`.

## Katalog modela (builtin)

| id | model | veličina | min RAM | min VRAM |
|---|---|---|---|---|
| `qwen3-1.7b-q4` | Qwen3-1.7B Q4_K_M | ~1.1 GB | 4 GB | — |
| `qwen3-4b-q4` | Qwen3-4B-Instruct-2507 Q4_K_M | ~2.5 GB | 8 GB | 4 GB |
| `qwen3-8b-q4` | Qwen3-8B Q4_K_M | ~5.0 GB | 12 GB | 6 GB |

Izvor: `remi_os/llm/catalog.py` (pinovani HF URL-ovi, SHA-256 iz LFS oid-a). Preuzimanje je u
wizard-u (resumable `.part`, SHA-256 provera, progres). Naš 35B model nije u katalogu — za
njega izaberi `remote`/`ollama` (postojeći llama-server).

## Uparivanje robota

U wizard-u, korak 5, prvo izaberi **profil robota** (`remi_os/robots.py`):
Remi ESP32 robot, DIY ESP32-S3, gotov robot sa OpenAI API-jem, Raspberry Pi kao mozak…
Wizard prikaže tačna uputstva za izabrani profil (placeholdere `{api_base}`, `{token}`,
`{ws_url}`, `{model}` popunjava iz trenutnog stanja).

1. Remi/ESP32: QR je link `http://192.168.4.1/?host=<IP>&port=8770&token=<token>`.
2. Robot bez Wi-Fi diže **Remi-Setup** AP (šifra `remi1234`); telefon se poveže, skenira QR i
   portal je popunjen (SSID, lozinka, host, port, token) → „Sačuvaj i poveži".
3. Firmware (v4) čuva `host/port/token` u NVS (`remicfg`) — nema rekompajliranja.
   Novi ESP32: `site/flash/` — factory firmware se flešuje jednim klikom iz Chrome/Edge (WebSerial).
4. Gotovi roboti / bilo koji OpenAI-kompatibilni firmware: Base URL `http://<IP>:8770/v1`,
   API key/token = server token, model bilo koji string. Ako firmware zove i audio API:
   `/v1/audio/transcriptions` (STT) i `/v1/audio/speech` (TTS) su na istom base URL-u i tokenu.
5. Za ručno povezivanje: `ws://<IP>:8770/ws` + token.
6. **Simulator robota** (bez robota): otvori `http://127.0.0.1:8770/sim` na računaru ili
   `http://<IP>:8770/sim?token=...` na telefonu (tekst). Isti WS protokol, pravila i roditeljski
   limiti; mikrofon u browseru radi na localhostu ili preko HTTPS-a. QR/link je u wizard-u
   (`pairing.sim_url`).
7. **mDNS**: server oglašava `_remi._tcp.local.` i host `remi.local` (zeroconf), pa robot/klijent
   može da koristi `http://remi.local:8770/v1` umesto IP-a (gde OS to podržava).
   Isključivanje: `REMI_OS_MDNS=0`.

## Pro licenca (Creem) — opciono

Core je besplatan i open source. Pro licenca je Creem licencni ključ (kupovina preko Creem
checkout linka na sajtu); aplikacija ga proverava direktno kod Creem-a preko client API-ja
(`/v1/client/licenses/*`, **bez** API key-a — API key se nikad ne stavlja u aplikaciju).

```bash
remi-os license status
remi-os license activate CREEM-XXXXX-XXXXX-XXXXX --name moj-laptop
remi-os license validate
remi-os license deactivate
```

- U panelu: kartica **„Remi OS Pro licenca“** (samo loopback; skrivena u companion režimu):
  unesi ključ → Aktiviraj / Proveri licencu / Deaktiviraj uređaj.
- Stanje: `<podaci>/data/license.json` (chmod 600); ključ se ne loguje.
- Offline grace: ako mreža padne, poslednje uspešno stanje važi još **14 dana**; posle toga Pro
  se pauzira dok se ne proveri, a Core i dalje radi. **Core ne traži ključ** i ne zove Creem.
- Env: `REMI_CREEM_PRODUCT_ID` (opciono; ako je zadat, ključ mora biti za taj proizvod),
  `REMI_CREEM_API` (default `https://api.creem.io`; test `https://test-api.creem.io`),
  `REMI_LICENSE_INSTANCE_NAME` (default hostname).
- API (loopback): `GET /api/license`, `POST /api/license/activate|validate|deactivate`.
- Ponuda i cene su na sajtu projekta (kada bude objavljen); Core ostaje besplatan i bez ključa.

## Windows instalater

Zahtevi na build mašini: Windows 10/11 x64, Python 3.11+, internet, [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
powershell -ExecutionPolicy Bypass -File installer\windows\build.ps1
# -> dist\RemiOS\ (PyInstaller onedir) i dist-installer\RemiOS-Setup.exe
```

`build.ps1` radi: venv `.venv-win` + `pip install -e ".[stt,tts,dev]" pyinstaller` →
`packaging/fetch_assets.py --platform windows` → PyInstaller (`installer/windows/remios.spec`) →
kopira `llama-server` + `ffmpeg` u `dist\RemiOS\bin\` i Piper glas u `dist\RemiOS\voices\piper\`
→ Inno Setup (`remios.iss`).

- Instalira u `%LOCALAPPDATA%\Programs\RemiOS` (traži UAC potvrdu zbog firewall pravila), pravi precicu na desktopu
  (opciono), autostart (opciono) i **firewall pravilo za TCP 8770 (profile=any)**; uninstaller
  briše pravilo ali NE briše podatke roditelja (`%LOCALAPPDATA%\RemiOS`).
- `-LlamaBackend cpu|vulkan|cuda` bira koji llama.cpp build ide u paket (default `cpu` —
  radi svuda; `vulkan` je ~31 MB i ubrzava na većini GPU-ova; `cuda` je ~390 MB za NVIDIA).
- Eksterni alati su pinovani u `packaging/manifest.json` (URL + SHA-256):
  llama.cpp b13850 (CPU/Vulkan/CUDA 12.4), FFmpeg 8.1.4 LGPL (BtbN), srpski Piper glas
  (`rhasspy/piper-voices`). `python packaging/fetch_assets.py --list` / `--check` / `--only NAME`.
- PyInstaller pakuje i `faster-whisper` (ctranslate2/onnxruntime) i `piper-tts`; STT model
  se u wizard-u može preuzeti dugmetom „Pripremi prepoznavanje govora" (korak 4,
  `POST /api/setup/prepare-stt`, model u `cache/whisper/`); ako se preskoči, preuzme se pri
  prvom prepoznavanju govora (internet tada treba).
- Code signing/ikonu treba dodati kasnije (u `remios.iss` i `remios.spec` postoje mesta).
- `RemiOS.exe` bez argumenata = `serve`; `RemiOS.exe doctor` / `selftest` / `version` rade
  kao CLI komande (korisno za dijagnostiku). Log servera se uvek piše i u
  `<podaci>/logs/remi-os.log` (bitno za windowed exe bez konzole).

**Frozen build (PyInstaller) — provereno na Linuxu kao priprema za Windows:** ista
`remios.spec` napravi `dist-linux/RemiOS/RemiOS` (`--distpath dist-linux --workpath
build/pyi-linux`); `selftest` u frozen app-u prolazi (UI, persona, qrcode, faster-whisper,
ctranslate2, onnxruntime, piper-tts, zeroconf, Piper sinteza). Frozen server je prošao i
ceo WS tok sa pravim modelima: STT (faster-whisper tiny, uz automatski CPU fallback kada
GPU put pukne zbog `libcublas`), LLM (realan 35B preko remote endpointa) → Piper TTS audio
→ `emote`/`audio_end`/`state idle`, a log je upisan u `<podaci>/logs/remi-os.log`.

**Windows build je proveren u GitHub Actions (`windows-latest`):** `build.ps1` je prošao ceo
tok — venv + `.[stt,tts,dev]` + PyInstaller, `fetch_assets.py` (llama.cpp CPU, FFmpeg, srpski
Piper glas), PyInstaller onedir, kopiranje binara/glasa i Inno Setup 6. Rezultat:
`RemiOS-Setup.exe` (~230 MB, artifact `RemiOS-Setup-windows` u Actions-u). Frozen
`RemiOS.exe selftest` u CI-ju vraća exit 0: UI, persona, qrcode, faster-whisper, ctranslate2,
onnxruntime, piper-tts, zeroconf, `ffmpeg.exe` i `llama-server.exe` u `bin/`, Piper glas i
realna TTS sinteza (Piper, ~90 KB PCM). U CI-ju prolazi i headless browser smoke wizarda
(Windows runner, Edge/Chrome, nad instaliranim serverom) i tihi install/uninstall test:
instalater exit 0, firewall pravilo za 8770 dodato i uklonjeno, Start meni prečica,
instalirani `RemiOS.exe selftest` OK (Piper TTS ~92 KB PCM), uninstall briše exe/prečice/pravilo.
Instalater traži UAC (admin) zbog firewall pravila;
instalacija je i dalje u `%LOCALAPPDATA%\Programs\RemiOS`. Code signing/ikona još nisu
uradio; manifest URL-ovi su provereni (HTTP 200) i pinovani SHA-256 vrednostima.

## Raspberry Pi / Linux (eksperimentalno)

### Portable paket (bez Pythona, jedno raspakivanje)

```bash
bash installer/linux/build.sh        # na Linuxu x64 ili arm64 (RPi 4/5 64-bit)
# -> dist/RemiOS/ i dist-installer/RemiOS-linux-<x64|arm64>.tar.gz (+ .sha256)
```

U paketu su PyInstaller app, `llama-server` + biblioteke, `ffmpeg`, srpski Piper glas i
`install-service.sh` (systemd `--user` servis). Na ciljnoj mašini:

```bash
tar xzf RemiOS-linux-x64.tar.gz       # ili -arm64
./RemiOS/RemiOS selftest
./RemiOS/RemiOS serve --host 0.0.0.0 --no-browser   # http://127.0.0.1:8770/setup
# ili, kao servis u pozadini:
./RemiOS/install-service.sh
```

- Zahtevi (glibc): x64 ≥ 2.34 (Debian 12 Bookworm / Ubuntu 22.04+), arm64 ≥ 2.38
  (Raspberry Pi OS Trixie / Ubuntu 24.04+) — zbog pinovanog llama.cpp builda.
- `packaging/fetch_assets.py --platform linux|linux-arm64` skida pinovane alate
  (`packaging/manifest.json`; podrška za `tar`/`.tar.xz`, symlink `.so` lance i `+x` bit).
  `--platform` može i bez vrednosti: na aarch64 automatski bira `linux-arm64`.
- U CI-ju se grade i proveravaju `RemiOS-linux-x64` (selftest + API smoke + browser smoke) i
  `RemiOS-linux-arm64` (selftest + API smoke, na pravom arm64 runneru).

### Skripta (venv + systemd)

```bash
bash installer/linux-rpi/install.sh
# systemd --user servis remi-os.service; podaci u ~/.local/share/remi-os
# setup: http://127.0.0.1:8770/setup (otvori na Pi-ju)
```

Za rad bez prijave: `loginctl enable-linger $USER`. RPi image je planiran kasnije.
Potreban je **64-bit** Raspberry Pi OS (Bookworm/Trixie, Python ≥ 3.11; Pi 4/5); skripta odbija
32-bit ARM (`armv7l`) i stariji Python sa jasnom porukom. U CI-ju se proverava i da se STT/TTS
zavisnosti (`faster-whisper`, `piper-tts`) resolvuju kao `aarch64` wheels za Python 3.11, a
job `test-linux-arm64` (runner `ubuntu-24.04-arm`) prolazi pytest + `install.sh --no-systemd` +
selftest na pravoj arm64 arhitekturi.

## Testovi

```bash
cd remi-os && python -m pytest -q
```

Pokriveno: config validacija/upis, hardver preporuke, katalog, downloader (resume/SHA na
lokalnom HTTP serveru), LLM manager (lazni OpenAI server), wizard/panel API, OpenAI proxy
(uključujući streaming/SSE i `GET /v1/models`), OpenAI Audio API (`/v1/audio/transcriptions`
i `/v1/audio/speech`, token/LAN guard, wav/pcm/mp3 sa realnim ffmpeg-om), `/ws` auth, wake tok i
tekstualni `ask`, engine (wake/tagovi/memorija/upotreba/roditeljski režim; `process_text`),
simulator (`/sim`, `sim_url`, podržani profili), robot profili, mDNS, STT
priprema, CPU fallback i PyAV dekodiranje (44.1 kHz stereo → 16 kHz mono), packaging helperi
(zip/tar, symlink + exec bit, auto-arm64), `install.sh` guardovi (armv7/Python verzija),
Linux build/install-service skripte, flasher/factory assets, Pro licenca (Creem client API,
offline grace, API + CLI), companion ugovor sa iOS Swift
kitom (`tests/test_companion_contract.py` + `ios/RemiCompanionKit/Tests/.../companion_state.json`),
CLI, i18n (`tests/test_i18n.py`: `tr()` kontekst, `?lang`/`X-Remi-Lang` prioritet, EN/SR
UI stranice, sinhronizacija EN fajlova, EN/SR robot profili i katalog, manifest),
jezik robota (`tests/test_robot_language.py`: sr/en/es config + sinhronizacija, wake reči,
persone/memorija, TTS keš po jeziku, katalog i download glasa preko lažnog HTTP servera, API
tokovi, manifest glasova) i realna Piper sinteza (ako je glas dostupan na mašini).
Trenutno: 177 testova.

iOS Swift paket se testira odvojeno (macOS/Xcode): `cd ../ios/RemiCompanionKit && swift test`
(CI job `ios-swift`).

**Runtime API smoke (frozen server):**
```bash
python scripts/api_smoke.py --base-url http://127.0.0.1:8797
```
Proverava `/health`, `/setup`, `/api/setup/state`, PWA manifest, Piper `test-tts`,
`/v1/audio/speech` (wav + mp3), multipart `/v1/audio/transcriptions` (bez fajla → 400) i
companion API sa/bez tokena. CI ga pokreće nad frozen Linux serverom (x64 i arm64).

**Browser E2E (headless, opciono; treba `websockets`, dolazi uz `uvicorn[standard]`):**
```bash
# terminal 1: svež server
REMI_OS_HOME=$(mktemp -d) python -m remi_os serve --no-browser --host 127.0.0.1 --port 8796
# terminal 2:
python scripts/browser_smoke.py --base-url http://127.0.0.1:8796
# (browser se auto-detektuje; ili --browser /putanja/do/chrome  /  REMI_BROWSER=...)
```
Skript podiže lažni OpenAI server, prolazi ceo wizard (remote backend → „Proveri vezu“,
test mozga, saglasnost, profil robota, companion QR, završetak), proverava
`/companion?token=...` panel (token u localStorage, čist URL) i simulator `/sim?token=...`
(WS povezivanje + slanje poruke „Zdravo“ → odgovor lažnog LLM-a). CI ga pokreće na Linuxu
i na Windowsu (instalirani server, Edge/Chrome) i nad frozen Linux paketom.

## Licencni filter (komplet bez NC/nezvaničnih komponenti)

- **Sme**: Qwen (Apache-2.0), llama.cpp (MIT), faster-whisper (MIT), Piper glas (proveriti
  MODEL_CARD/atribuciju; `piper-tts` paket je GPL-3.0-or-later — opciona zavisnost, vidi
  `../THIRD_PARTY.md`), StyleTTS2 srpski (Apache-2.0; opciono), espeak-ng (GPL).
- **Ne sme u komercijalni paket**: edge-tts, gTTS (nezvanično), OmniVoice (CC-BY-NC),
  F5 srpski (neprodukciono).

## Troubleshooting

- **Robot ne vidi računar**: proveri da su na istoj mreži i da je firewall pravilo za TCP 8770
  dodato (instalater to radi; ručno: `netsh advfirewall firewall add rule name="Remi OS (robot)"
  dir=in action=allow protocol=TCP localport=8770 profile=any`).
- **Wizard se ne otvara sa telefona**: to je namerno — `/setup` i `/panel` rade samo sa
  računara (loopback). Otvori ih na računaru; robotu treba samo `ws://IP:8770/ws` + token.
- **`llama-server binar nije pronadjen`**: pokreni `build.ps1` bez `-SkipFetch` ili stavi
  `llama-server.exe` + DLL-ove u `bin/` pored `RemiOS.exe` (dev: `REMI_OS_BIN_DIR`).
- **Model se ne podešava**: proveri `python -m remi_os doctor`; na Windowsu GPU detekcija koristi
  `nvidia-smi` (ako postoji); bez GPU-a `-ngl 0` (CPU).
- **Nema zvuka**: proveri da je glas u `<podaci>/voices/piper/sr_RS-serbski_institut-medium.onnx`
  (+ `.json`) i da `piper-tts` radi (`pip install -e ".[tts]"`); `ffmpeg` je u `bin/` za resample.
- **STT prvi put sporo**: faster-whisper skida `small` model u `<podaci>/cache/whisper/`.
  U wizard-u (korak 4) možeš ga preuzeti unapred dugmetom „Pripremi prepoznavanje govora".
  Ako na mašini postoji NVIDIA drajver bez CUDA runtime-a (`libcublas`), STT `device="auto"`
  automatski prelazi na CPU i nastavlja da radi (u logu piše `[stt] auto uredjaj nije uspeo`).
- **Prekinut download modela**: samo pritisni ponovo u wizard-u — nastavlja od `.part`.
- **Logovi**: `<podaci>/logs/remi-os.log` (server, engine, uvicorn) i
  `<podaci>/logs/llama-server.log`; u frozen/Windows exe-u log se piše u fajl i bez konzole.
- **Dijagnostika paketa**: `RemiOS.exe selftest` (ili `python -m remi_os selftest`) proverava
  UI fajlove, opcione module (STT/TTS), Piper glas i alate; `doctor` daje hardver/LLM status.
