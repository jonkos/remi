# Remi OS — tehnička arhitektura (v0.1)

> Proizvod: **Remi OS** — jednostavan za instalaciju na Windows računaru (kasnije i RPi/Linux),
> pretvara računar roditelja u lokalni „mozak" robota: STT → lokalni LLM → TTS + pravila +
> roditeljski režim + uparivanje robota. Roditelj kupuje hardver (ESP32/RPi ili gotov robot) ili
> samo instalira Remi OS i poveže robota; LLM se servira lokalno, bez oblaka.

## Cilj MVP-a

1. **Windows instalater jednim klikom** (`RemiOS-Setup.exe`) — sve u paketu (Python runtime, server,
   setup wizard, podrška za LLM); bez ručnog Python-a, bez terminala.
2. **Setup wizard u browseru** (`http://127.0.0.1:8770/setup`): detekcija hardvera → izbor modela →
   download sa progresom → test mozga i glasa → uparivanje robota (WS URL + token + QR) → gotovo.
3. **Lokalni LLM**: ugrađen `llama-server` (llama.cpp) sa automatskim izborom modela po RAM/VRAM,
   ili već postojeći **Ollama** / **LM Studio**, ili bilo koji **remote** OpenAI-kompatibilni endpoint.
4. **Mozak za robota**: postojeći Remi WebSocket protokol (`/ws`, kompatibilan sa firmware-om) +
   **OpenAI-kompatibilni `/v1`** za gotove robote koji pričaju OpenAI API (chat/models proxy +
   Audio API adapter: `/v1/audio/transcriptions` i `/v1/audio/speech`).
5. **Govor**: faster-whisper (STT) i Piper (offline TTS) za **srpski, engleski, španski, nemački i
   francuski**; jezik robota se bira u wizard-u (persona, glas, STT jezik i wake reč). StyleTTS2 i
   espeak-ng fallback opciono.
6. **Privatnost**: modeli, glasovi, razgovori i memorija ostaju na računaru roditelja
   (`%LOCALAPPDATA%\RemiOS`); nema naloga i nema oblaka.

## Procesna slika

```
RemiOS.exe (PyInstaller onedir, frozen Python)
└─ remi_os serve (FastAPI + uvicorn, 0.0.0.0:8770)          ← jedini proces koji dete/roditelj vidi
   ├─ /setup, /panel  (samo loopback)                        ← setup wizard + roditeljski panel
   ├─ /ws             (LAN, token auth)                      ← Remi robot firmware
   ├─ /v1/*           (LAN, token auth)                      ← OpenAI-kompatibilni proxy za gotove robote
   ├─ /health         (javno, bezbedno)
   ├─ LLM supervisor  ──► llama-server.exe (127.0.0.1:18080) (ako je backend=builtin)
   │                     ili Ollama (127.0.0.1:11434) / LM Studio (127.0.0.1:1234) / remote
   ├─ STT: faster-whisper (in-process, CTranslate2)
   └─ TTS: Piper (in-process), StyleTTS2 worker (opciono), espeak-ng (fallback)
```

Sve što je „pametno" (LLM) je na roditeljskom računaru; robot je akvizitor zvuka, ekran i motor.
Novi proizvod ne dira postojeći `server/remi_server.py` (legacy; nije potreban za Remi OS).

## Portovi

| Port | Proces | Izloženost |
|---|---|---|
| 8770 | Remi OS server | LAN (robot), UI samo loopback |
| 18080 | llama-server (builtin) | isključivo 127.0.0.1 |
| 11434 | Ollama (ako ga korisnik ima) | 127.0.0.1 |
| 1234 | LM Studio (ako ga korisnik ima) | 127.0.0.1 |

## Struktura podataka (`%LOCALAPPDATA%\RemiOS`, override: `REMI_OS_HOME`)

```
RemiOS/
├── config.json              # jedina konfiguracija (vidi dole)
├── data/
│   ├── memory.json          # memorija o detetu (lokalno)
│   └── usage.json           # dnevna upotreba
├── logs/
│   ├── conversations.jsonl  # razgovori (lokalno, 0600)
│   └── remi-os.log
├── persona/remi.md          # system prompt (podrazumevani se kopira iz paketa; + remi.en/es/de/fr.md)
├── data/profiles.json       # profili dece (memorija, aktivan profil; chmod 600)
├── models/                  # GGUF modeli (download kroz wizard)
├── voices/piper/            # Piper glas (.onnx + .json)
└── cache/                   # TTS keš, whisper modeli
```

## Konfiguracija (`config.json`)

```jsonc
{
  "version": 1,
  "setup_complete": false,
  "language": "en",                     // jezik UI-a: en | sr (podrazumevano en)
  "server": { "host": "0.0.0.0", "port": 8770, "token": "<random, generisan pri prvom startu>" },
  "llm": {
    "backend": "builtin",        // builtin | ollama | lmstudio | remote
    "base_url": "",              // prazno = izvedi iz backenda (builtin: 127.0.0.1:18080/v1)
    "api_key": "local",
    "model": "",                 // catalog id (builtin) ili naziv modela kod Ollama/LM Studio/remote
    "reasoning_effort": "none",
    "temperature": 0.6,
    "max_tokens": 400,
    "context_size": 4096,
    "gpu_layers": null,          // null = auto (svi slojevi na GPU ako je moguće)
    "port": 18080
  },
  "stt": { "model": "small", "language": "en", "device": "auto", "compute_type": "int8" },
  "tts": { "engine": "piper", "voice": "en_US-amy-medium", "rate": "+0%" },
  "robot": { "name": "Remi", "profile": "remi-esp32", "language": "en" },  // language: sr | en | es | de | fr
  "parental": { "daily_limit_min": 30, "bedtime_start": "21:00", "bedtime_end": "07:00" },
  "consent": { "parent_ack": false }
}
```

- `base_url` za `builtin`/`ollama`/`lmstudio` se izvodi; `remote` ga mora imati.
- `language` je jezik **UI-a** (wizard/panel/simulator + poruke API-ja): podrazumevano `en`.
  Može se zameniti po zahtevu: `?lang=en|sr` ili header `X-Remi-Lang` (prednost: `?lang` >
  header > `config.json`). Static EN fajlovi (`*.en.html`/`*.en.js`) se generišu iz srpskih
  izvora skriptom `remi-os/scripts/build_ui_en.py` (test `tests/test_i18n.py` proverava
  sinhronizaciju). Srpski ostaje izvor u kodu i za `language: "sr"`.
  CLI (`doctor`/`selftest`/`license`) je i dalje na srpskom.
- `robot.language` je jezik **robota** (odvojeno od jezika UI-a): `sr` (Srpski), `en` (English,
  podrazumevano za nov config), `es` (Español), `de` (Deutsch) ili `fr` (Français). Bira personu
  (`persona/remi.md`, `remi.en.md`, `remi.es.md`, `remi.de.md`, `remi.fr.md`), podrazumevani glas
  (`sr_RS-serbski_institut-medium`, `en_US-amy-medium`, `es_ES-davefx-medium`,
  `de_DE-thorsten-high`, `fr_FR-siwis-medium`), `stt.language`, wake reč (`Hej Remi` / `Hey Remi` /
  `Hola Remi` / `Hallo Remi` / `Salut Rémi`), ack/block/greeting fraze, test poruke i jezik
  izvršavanja memorije. `POST /api/setup/config {"robot": {"language": "de"}}` automatski
  sinhronizuje `stt.language` i `tts.voice` (osim ako isti patch eksplicitno zada drugačije). Stari
  config bez `robot.language` zadržava dotadašnji jezik (npr. `sr` ako je `stt.language`/`tts.voice`
  bio srpski). U paketima su sr/en/es glasovi; de/fr i svaki glas koji fali wizard preuzme preko
  `GET /api/setup/voice` + `POST /api/setup/prepare-voice` (isto i u venv instalaciji).
  Napomena za francuski: ime se u francuskim tekstovima piše „Rémi“ (izgovor /ʁemi/ je tačan, i
  STT ga tako prepoznaje); wake regex prihvata Remi/Rémi/Remy/Rémy/Renmi.
- Token se menja iz wizard-a (`POST /api/setup/token/rotate`); QR sadrži `ws://<LAN-IP>:8770/ws` + token.
- Env promene sužavaju se na `REMI_OS_HOME` (test/portable), `REMI_OS_BIN_DIR` i `REMI_OS_MDNS` (0 = bez mDNS-a);
  sve ostalo ide kroz `config.json`.
- Jedini izvor istine za konfiguraciju (uključujući roditeljske limite i saglasnost) je `config.json`;
  stari `parental.json` iz legacy servera se ne koristi.
- `robot.profile` (default `remi-esp32`) bira profil iz `remi_os/robots.py`; wizard u koraku 5 prikazuje
  uputstva za izabrani robot (QR za Remi ESP32, Base URL + token za OpenAI-kompatibilne, RPi koraci…).

## Model katalog (builtin, Qwen3 GGUF, Apache-2.0)

| id | model | kvant | veličina | min RAM | min VRAM | napomena |
|---|---|---|---|---|---|---|
| `qwen3-1.7b-q4` | Qwen3-1.7B | Q4_K_M | ~1.1 GB | 4 GB | — | slabe mašine / bez GPU |
| `qwen3-4b-q4` | Qwen3-4B-Instruct-2507 | Q4_K_M | ~2.5 GB | 8 GB | 4 GB | **podrazumevano** za 8 GB RAM |
| `qwen3-8b-q4` | Qwen3-8B | Q4_K_M | ~5.0 GB | 12 GB | 6 GB | bolji kvalitet |

Naš 35B model (na jačoj mašini) nije u katalogu za download — za njega se bira backend
`remote`/`ollama` (postojeći llama-server) ili se u katalog kasnije doda pinovan URL.

Izbor: najveći model koji staje u VRAM (ako GPU postoji) ili RAM (CPU), uz rezervu.
Download: resumable (`.part`), SHA-256 provera (HF LFS oid), progres u wizard-u.

## LLM manager

- `detect()`: provera llama-server binara, Ollama (`/api/tags`), LM Studio (`/v1/models`), remote.
- `start()`: builtin → spawn `llama-server.exe -m <gguf> --host 127.0.0.1 --port 18080 -c <ctx> -ngl <auto>`;
  čeka `/health`; ruši proces na izlasku (graceful → kill).
- `activate()`: pri startu aplikacije pokrene izabrani backend u pozadini (ne blokira UI).
- `status()`: `{backend, available, model, base_url, detail}`.
- `test-llm`: pravi mali chat completion; vraća odgovor ili grešku.
- Promena backenda/željenog modela restartuje samo LLM supervisor.

## Remi server (engine)

Port `server/remi_server.py` u `remi_os.engine` sa istim protokolom i ponašanjem:
- WS: `hello`+`token`, `wake_start/wake_cancel/wake_end`, `end` (PTT), `reset`, binarni PCM 16 kHz s16le;
- server → robot: `state`, `say`, `emote`, `audio_start/audio_end`, `move`;
- persona/system prompt iz `persona/remi.md` (+ memorija o detetu);
- streaming LLM → TTS po rečenici → PCM chunkovi sa lead-ahead;
- roditeljski režim (limit, tiho vreme), usage, logovi, memorija;
- sve putanje iz `AppPaths` (nema hardkodovanih apsolutnih putanja), Windows-kompatibilno
  (`CREATE_NO_WINDOW` za podprocese, bez `chmod` pretpostavki, `sys.executable` za TTS worker).

## OpenAI-kompatibilni `/v1` proxy (za gotove robote)

- Server izlaže `POST /v1/chat/completions` (stream i non-stream) ka izabranom LLM backendu;
  zahteva `Authorization: Bearer <token>` ili query token (isto kao robot).
- **Audio adapter** (za firmware-e koji zovu OpenAI Whisper/TTS API):
  - `POST /v1/audio/transcriptions` — multipart `file` → lokalni faster-whisper;
    `response_format=json` (default, `{"text": ...}`) ili `text`, opciono `language`.
  - `POST /v1/audio/speech` — `{"input": ..., "response_format": "wav|pcm|mp3"}` → lokalni Piper;
    `wav` (default, 16 kHz mono s16le) i `pcm` bez ikakvih alata, `mp3` preko ffmpeg-a (503 ako
    ga nema). `input` max 4096 znakova.
  - Dekodiranje uploadovanog audio fajla radi `remi_os.stt.decode_audio_bytes` (PyAV direktno,
    bez `faster_whisper.audio.decode_audio` jer njen `metadata_errors` kwarg puca na PyAV ≥ 19).
  - Isti token/LAN režim kao `/v1`; kao i `/v1`, sirovo (bez persone i roditeljskog režima).
- Time „gotov robot" (npr. ESP32 chatbot firmware koji pita za OpenAI base URL) može da koristi
  Remi OS bez našeg firmware-a; `/health` i wizard prikazuju ovaj URL.

## Setup wizard API (sve pod `/api/setup`, samo loopback)

- `GET /api/setup/state` → `{setup_complete, hardware, models, recommended_model_ids, llm, tts, voice,
  robot_language, robot_languages, wake_word, pairing, download}`
- `POST /api/setup/config` `{llm?, tts?, parental?, robot?, consent?}` → `{ok, config}`
- `POST /api/setup/download-model` `{model_id}` → pokreće download u pozadini
- `GET /api/setup/download` → `{active, model_id, done_bytes, total_bytes, percent, error}`
- `POST /api/setup/download-cancel` → prekida aktivni download
- `POST /api/setup/start-llm` → pokreće/proverava izabrani LLM backend (može potrajati do ~150 s)
- `POST /api/setup/test-llm` → `{ok, reply, error}`
- `GET /api/setup/stt` → `{model, ready, status}`; `POST /api/setup/prepare-stt` → preuzima
  faster-whisper STT model u `cache/whisper/` u pozadini (status: `active/ready/error`)
- `GET /api/setup/voice` → status glasa za izabrani jezik robota + lista jezika
  (`{language, wake_word, voice, languages, piper}`); `POST /api/setup/prepare-voice` `{language?}`
  → preuzima Piper glas u `voices/piper/` u pozadini (`{ok, started, voice, ...}`)
- `POST /api/setup/test-tts` `{text?}` → `{ok, audio_url, error}` (`GET /api/setup/audio/<id>.wav`);
  podrazumevani tekst je na jeziku robota
- `POST /api/setup/token/rotate` → novi token
- `POST /api/setup/complete` → `{ok}`
- `GET /api/setup/qr.svg?data=...` → QR (SVG) za uparivanje

Roditeljski panel (loopback): `GET /api/parental/state`, `POST /api/parental/settings`,
`GET /api/parental/profiles`, `POST /api/parental/profiles`, `/profiles/select`, `/profiles/update`,
`/profiles/delete` (companion ekvivalenti pod `/api/companion/*`, token).

## Instalater (Windows)

- PyInstaller **onedir** (`dist/RemiOS/RemiOS.exe`) — u paketu `remi_os`, statički UI, `persona/remi.md`,
  podrazumevani `.env`/config šablon, ikona.
- **Inno Setup** (`installer/windows/remios.iss`): instalira u `{localappdata}\Programs\RemiOS`,
  shortcut na desktop/Start meni, opcija „Pokreni odmah", firewall pravilo za TCP 8770 (LAN robot),
  uninstaller čisti podatke samo na zahtev; modeli/glasovi se ne pakuju (download kroz wizard).
- `packaging/manifest.json` je pinovana lista eksternih binara/downloada (llama.cpp, ffmpeg, Piper,
  glas, whisper) sa URL-ovima i SHA-256; `packaging/fetch_assets.py` ih preuzima u `assets/<os>/`.
- Build: `installer/windows/build.ps1` (PyInstaller → Inno Setup → `dist-installer/RemiOS-Setup.exe`).
- Autostart: opcionalno (Startup shortcut / Task Scheduler) — tek posle uspešnog setup-a.

## Hardver za model (preporuka)

| Mašina | Model | Napomena |
|---|---|---|
| 4 GB RAM, bez GPU | Qwen3-1.7B Q4 | sporo, ali radi |
| 8 GB RAM / 4 GB VRAM | Qwen3-4B Q4 | podrazumevano, ~5–15 tok/s na CPU, brže na GPU |
| 16 GB RAM / 8 GB VRAM | Qwen3-8B Q4 | bolji kvalitet |
| 32 GB + 16 GB VRAM | Remi 35B Q3 | jača mašina |

Za STT: `small` (~0.5 GB, ~0.5–1 s CPU) podrazumevano; `base` za slabe mašine.
Za TTS: Piper srpski (~77 MB) — offline i brzo; StyleTTS2 (~300 MB + PyTorch) opciono.

## Licencni filter (za komercijalni paket)

- **Sme:** Qwen (Apache-2.0), llama.cpp (MIT), faster-whisper (MIT), Piper (MIT; glas po kartici),
  StyleTTS2 srpski (Apache-2.0 — proveriti glasove), espeak-ng (GPL — fallback, proveriti).
- **Ne sme:** gTTS, edge-tts (nezvanično), OmniVoice (CC-BY-NC), F5 (neprodukciono).
- Sve komponente treće strane imaju `NOTICE`/licence u instalateru.

## Firmware / uparivanje

- **Urađeno (main.cpp, v4)**: host/port/token se čuvaju u NVS (`remicfg`) kroz captive portal
  `Remi-Setup`; polja u portalu se mogu prefilovati preko `/?host=...&port=...&token=...`.
  Build-time `REMI_HOST/PORT/TOKEN` ostaju fallback, a WSS endpoint je opcion (prazan
  `REMI_WSS_HOST` = LAN only). Firmware se build-uje (oba env-a).
- **Jedan klik za ESP32 (urađeno)**: `[env:remi185_factory]` (bez Wi-Fi/server podataka) +
  `firmware/scripts/build_factory.py` (esptool merge) → `site/flash/remi185-factory.bin`,
  `site/flash/index.html` + `manifest.json` (ESP Web Tools/WebSerial, Chrome/Edge).
- **mDNS (urađeno)**: server oglašava `_remi._tcp.local.` i `remi.local` (`remi_os/discovery.py`,
  zeroconf, opciono/`REMI_OS_MDNS=0`).
- **Otvoreno**: više ESP32-S3 board profila (prebuilt binovi), adapteri za popularne firmware-e
  (Xiaozhi…), iOS/Android host — vidi [`PLATFORMS.md`](PLATFORMS.md) i [`PROTOCOL.md`](PROTOCOL.md).

## Pokretanje u razvoju

```bash
cd remi/remi-os
uv venv && uv pip install -e ".[dev]"     # ili: pip install -e ".[dev]"
python -m remi_os serve --port 8770        # otvara /setup u browseru
python -m remi_os doctor                   # dijagnostika (hardver, backend, model, glas)
pytest -q
```

## Šta nije u MVP-u

- Cloud nalog, naplata, licencni server (Pro) — tek posle validacije.
- Marketplace sadržaja, profili više dece, B2B panel.
- Autoupdate, code signing, telemetrija.
- Podrška za svaki gotov robot (samo OpenAI-kompatibilni endpoint za sada).

## Stanje (31.12.2026) — šta je urađeno i provereno

- ✅ `remi-os/` paket: `paths`, `config` (validacija/atomski upis), `hardware`, `llm`
  (katalog Qwen3 1.7B/4B/8B, resumable downloader sa SHA-256, manager za builtin/Ollama/
  LM Studio/remote), `stt` (faster-whisper), `tts` (Piper/espeak/StyleTTS2 opciono),
  `engine` (port legacy servera), `ws_routes` (`/ws` prihvata i `{"cmd":"wake_end"}` iz
  firmware-a v4 i stari `{"wake_end":true}`), `app` (wizard/panel loopback + `/v1` OpenAI
  proxy sa tokenom), `runtime`, `cli` (`serve`, `doctor`, `version`).
- ✅ Wizard i panel UI (`remi_os/wizard/static/`): 5 koraka, izbor backenda/modela, download
  sa progresom, test mozga/glasa, saglasnost, QR za Remi-Setup portal, rotacija tokena;
  panel: upotreba, limiti, tiho vreme, poslednji razgovori, roboti, uparivanje.
- ✅ Windows pakovanje: `installer/windows/` (entry, PyInstaller spec onedir, Inno Setup 6,
  `build.ps1`), `packaging/manifest.json` (llama.cpp b13850 CPU/Vulkan/CUDA 12.4, FFmpeg
  8.1.4 LGPL, srpski Piper glas — URL 200 + SHA-256), `packaging/fetch_assets.py`.
  **Verifikovano u GitHub Actions (`windows-latest`, run 52920711052)**: PyInstaller +
  Inno Setup → `RemiOS-Setup.exe` (~230 MB) + `RemiOS.exe selftest` exit 0 (faster-whisper,
  ctranslate2, onnxruntime, piper-tts, zeroconf, ffmpeg.exe, llama-server.exe, Piper TTS 91 KB
  PCM). U CI-ju prolazi i tihi install/uninstall test: installer exit 0, firewall pravilo za 8770
  dodato i uklonjeno, Start meni prečica, instalirani `RemiOS.exe selftest` OK (Piper TTS ~92 KB
  PCM), uninstall briše exe/prečice/pravilo. Instalater traži UAC (admin) zbog firewall pravila.
  Artifact: Actions → `RemiOS-Setup-windows` (~230 MB).
- ✅ Linux/RPi: dva puta:
  - **portable paket** `RemiOS-linux-x64.tar.gz` / `RemiOS-linux-arm64.tar.gz`
    (`installer/linux/build.sh`): PyInstaller onedir + llama-server + ffmpeg + srpski Piper glas
    + `install-service.sh` (systemd user servis); bez Pythona. `fetch_assets.py` sada podržava
    `tar`/`.tar.xz` (symlink `.so` lanci se upisuju kao obični fajlovi, čuva se `+x` bit) i
    platforme `linux` (x64) i `linux-arm64`; `detect_platform` na aarch64 automatski bira
    `linux-arm64`. U CI-ju (`build-linux`, `build-linux-arm64`): frozen `selftest` + API smoke
    (`scripts/api_smoke.py`) + browser smoke (x64) + artifact `RemiOS-linux-x64`/`-arm64`
    (~342 MB). Lokalno provereno: frozen selftest (Piper 94 KB PCM, llama-server/ffmpeg nađeni)
    + API smoke (Piper wav/mp3 preko spakovanog ffmpeg-a, companion, wizard). glibc: x64 ≥ 2.34
    (Debian 12 Bookworm+), arm64 ≥ 2.38 (RPi OS Trixie / Ubuntu 24.04+).
  - `installer/linux-rpi/install.sh` (venv + systemd user servis; eksperimentalno);
    `--no-systemd` režim je testiran u CI-ju (venv + paket sa STT/TTS + CLI `version`/`selftest` +
    unit fajl). Skripta odbija 32-bit ARM (`armv7l`) i Python < 3.11, sa jasnom porukom i uputstvom
    (testirano u `tests/test_install_script.py`); `REMI_OS_ARCH`/`REMI_OS_PYTHON` su test override-i.
    U CI-ju se proverava i da se `faster-whisper>=1.0` i `piper-tts>=1.2.0` (sa
    `ctranslate2`, `onnxruntime`, `av`, `tokenizers`) resolvuju kao **aarch64 (manylinux) wheels za
    Python 3.11 / RPi OS Bookworm**, a job **`test-linux-arm64` na pravom arm64 runneru
    (`ubuntu-24.04-arm`)** prolazi pytest + import check (faster-whisper, piper-tts, onnxruntime,
    ctranslate2, av) + `install.sh --no-systemd` + selftest. Pravi RPi uređaj, `systemctl --user`
    na njemu i RPi `.img` još nisu testirani.
- ✅ Firmware: NVS `remicfg` + portal polja (host/port/token) + prefill link; `pio run`
  prolazi za `remi185` i `remi185_ota`.
- ✅ Legacy `server/remi_server.py`: ispravljen wake protokol da prihvata i `{"cmd":...}`.
- ✅ Testovi: `pytest` u `remi-os/` (177 test: config, hardver/katalog, downloader,
  manager, wizard/panel API + LAN guard, `/v1` proxy + streaming/SSE i `GET /v1/models`,
  OpenAI Audio API (transcriptions/speech, token, LAN, mp3), `/ws` + tekstualni `ask`,
  engine `process_text` (bez STT-a, prazan tekst, roditeljski blok), simulacija robota
  (`/sim` stranica + pairing `sim_url` + profili), TTS, STT dekodiranje
  (PyAV 44.1 kHz stereo → 16 kHz mono), flasher/factory asseti, install.sh guardovi,
  fetch_assets tar/symlink/exec + auto-arm64, Linux build/install-service skripte,
  i18n: `tr()` po jeziku zahteva, EN/SR UI stranice, EN sinhronizacija statičkih fajlova,
  poruke API-ja/licence/robota/kataloga na izabranom jeziku + `?lang`/`X-Remi-Lang` prioritet).
  Ručno/end-to-end: realan 35B llama-server preko `test-llm`, Piper TTS WAV preko API-ja,
  headless Chromium prolaz kroz ceo wizard (remote backend) i panel; realan audio e2e:
  `/v1/audio/speech` (Piper wav 2.8 s + mp3) → `/v1/audio/transcriptions` (faster-whisper tiny) OK.
- ✅ Dodato posle prve runde: robot profili (`remi_os/robots.py`) + izbor robota u wizard-u;
  mDNS (`remi.local`, `_remi._tcp`); factory firmware build + `site/flash/` one-click flasher;
  `docs/PLATFORMS.md` (multi-platform/iOS plan) i `docs/PROTOCOL.md` (ugovor).
- ✅ STT priprema: wizard (korak 4) preuzima faster-whisper model unapred
  (`GET /api/setup/stt`, `POST /api/setup/prepare-stt`, `remi_os/stt.py`); ako je
  `device="auto"` a GPU put pukne (npr. `libcublas`), STT automatski prelazi na CPU.
- ✅ PyInstaller frozen build proveren na Linuxu sa istim `remios.spec`: `selftest` u frozen
  app-u prolazi (faster-whisper, ctranslate2, onnxruntime, piper-tts, zeroconf, Piper sinteza);
  frozen WS e2e (STT tiny → realan 35B LLM → Piper TTS → audio) prolazi; log se piše u
  `<podaci>/logs/remi-os.log`. Windows/Inno faza je verifikovana u GitHub Actions CI-ju (dole).
- ✅ GitHub Actions CI (`.github/workflows/ci.yml`): Linux testovi (177) + provera aarch64
  wheel-a za RPi (Python 3.11) + `install.sh --no-systemd` test (venv/paket/CLI/unit fajl) +
  headless **browser smoke** (Linux; wizard + companion + simulator `/sim`) + **`ios-swift`**
  (`swift test` na macOS runneru za `ios/RemiCompanionKit`) + **`test-linux-arm64`** (pravi arm64 runner: pytest,
  import check, install.sh, selftest) + **`build-linux`/`build-linux-arm64`** (portable tarball,
  frozen selftest, API smoke, browser smoke x64, artifact `RemiOS-linux-x64`/`-arm64`) +
  Windows installer build + frozen selftest + tihi install + **runtime API smoke** (health,
  /setup, /api/setup/state, manifest, test-tts, companion API, audio speech wav/mp3,
  transcriptions multipart) + headless **browser wizard smoke** nad instaliranim serverom
  (Windows, Edge/Chrome) + uninstall + artifact `RemiOS-Setup-windows`.
- ✅ PWA: `manifest.webmanifest` + ikone (`static/icons/`) + `/manifest.webmanifest` ruta; head meta
  za iOS „Add to Home Screen” (UI je i dalje loopback-only).
- ✅ Inno Setup: `PrivilegesRequired=admin` (UAC) zbog firewall pravila za 8770.
- ✅ Companion panel na telefonu (iOS/Android PWA preko LAN-a): `/companion?token=...` (QR u
  wizard-u, korak 5), tokenom zaštićen `GET /api/companion/state` + `POST /api/companion/settings`
  (Bearer ili `?token=`); `/setup`, `/panel`, `/api/setup/*`, `/api/parental/*` ostaju loopback.
  Panel JS u companion režimu pamti token u localStorage, čisti token iz URL-a i skriva setup/QR/
  rotaciju tokena. Testirano: pytest LAN guard + headless Chromium (učitavanje, reload bez tokena).
- ✅ iOS priprema: Swift paket `ios/RemiCompanionKit` (Foundation-only; iOS 16+/macOS 13+):
  `RemiPairing` (parser za `remi://pair` i `/companion`/`/sim` linkove), `CompanionClient`
  (async/await za `/api/companion/state` i `/api/companion/settings`, Bearer token) i Codable
  modeli. JSON fixture `companion_state.json` je zajednički ugovor: Swift testovi ga dekodiraju,
  a `tests/test_companion_contract.py` proverava da server vraća isti oblik (ključevi + tipovi).
  CI job `ios-swift` (`swift test` na macOS runneru). Handoff plan (M1 SwiftUI koraci, M2 brain
  ograničenja, Info.plist/ATS/Keychain): `docs/IOS.md`.
- ✅ Simulator robota u browseru (`/sim`, PWA): računar/telefon kao robot na istom `/ws` protokolu —
  tekstualni unos (`{"ask":"..."}` → engine `process_text`, bez STT-a/wake), push-to-talk mikrofon
  (16 kHz PCM + `{"end":true}`), prikaz stanja/emocija i puštanje PCM odgovora; token iz
  `?token=` se čisti iz URL-a i pamti u browseru. `pairing.sim_url` u `/api/setup/state` i wizard
  koraku 5 (kartica „Simulator robota“); profili `pc-audio` i `phone-pwa` sada **supported**
  (mikrofon na telefonu preko LAN http-a traži HTTPS/localhost — dokumentovano). Browser smoke
  (Linux/Windows/frozen Linux) sada vozi i `/sim` round-trip (pošalji „Zdravo“ → odgovor lažnog LLM-a).
  Lokalno: browser smoke „wizard + companion + simulator OK“.
- ✅ OpenAI Audio API adapter: `/v1/audio/transcriptions` (faster-whisper) i `/v1/audio/speech`
  (Piper; wav/pcm/mp3) za gotove robote/firmware-e koji zovu Whisper/TTS umesto Remi WS-a.
  `python-multipart` dodat u zavisnosti (i u PyInstaller hiddenimports); `response_format`
  default je `wav` (dokumentovana razlika od OpenAI-ja). Realan e2e (Piper → WAV/MP3 →
  faster-whisper tiny) prošao lokalno.
- ✅ GitHub Releases: **`v0.1.4-preview`** (commit `99c82d4`, CI run `53100296858`, verzija
  0.1.4) sa paketima `RemiOS-Setup.exe` (~341 MB), `RemiOS-linux-x64.tar.gz` (~458 MB),
  `RemiOS-linux-arm64.tar.gz` (~412 MB) i `SHA256SUMS.txt`; linkovi rade (HTTP 200), hashevi
  provereni (`sha256sum -c`), a paketi sadrže EN UI, Pro licencu, profile dece (Core 1 / Pro 4),
  sr/en/es glasove i izbor robota sr/en/es/de/fr (de/fr glasovi se preuzmu kroz wizard).
  Stariji `v0.1.3-preview` (bez profila), `v0.1.2-preview`, `v0.1.1-preview` i `v0.1.0-preview`
  ostaju dostupni.
- 📝 Sajt i video: prva verzija sajta (srpski, GitHub Pages) i auto-snimljeni demo sa Piper
  naracijom su **odbačeni po feedback-u vlasnika** („AI slop“, narator nije zvučao srpski, sajt
  ne ide na GitHub). GitHub Pages je isključen i workflow `pages.yml` uklonjen; `site/index.html`
  i `site/demo/` su uklonjeni iz repoa; `site/flash/` (flešer) je preveden na engleski;
  `docs/INSTALL.md` je prepisan na engleski (jednostavno uputstvo). Novi EN-first sajt se
  priprema van javnog repoa, za sopstveni domen (stranice: početna, instalacija, cene, uslovi
  korišćenja, privatnost, povraćaj; statički build za bilo koji hosting).
  `remi-os/scripts/record_demo.py` ostaje (sada preporučeno `--no-voice` + ljudski glas);
  demo video još nije finalan.
- ✅ Pro licenca (Creem): `remi_os/license.py` (Creem client license API bez API key-a;
  activate/validate/deactivate; offline grace 14 dana; `data/license.json` chmod 600), rute
  `GET /api/license` + `POST /api/license/activate|validate|deactivate` (samo loopback), kartica
  „Remi OS Pro licenca“ u panelu (skrivena u companion režimu), CLI
  `remi-os license status|activate <KEY>|validate|deactivate`; pri startu servera tiha provera.
  Core radi bez ključa. Testovi: `tests/test_license.py` (10, lažni Creem server + API + CLI + jezik poruka).
  Ponuda i cene su na sajtu projekta (kada bude objavljen); Core ostaje besplatan i bez ključa.
- ✅ Engleski UI (podrazumevano) + srpski i dalje dostupan: `remi_os/i18n.py` (`tr()` po
  request kontekstu; `?lang=` > `X-Remi-Lang` > `config.language`; default `en`), EN stranice
  `index.en.html`/`panel.en.html`/`sim.en.html` + `*.en.js` (generiše
  `scripts/build_ui_en.py`, `--check` u testovima), link za jezik u setup/panel footeru
  (čuva `language` u config kroz `/api/setup/config`; na telefonu/companion-u `?lang=`),
  engleski prevodi: wizard/panel/simulator UI, API greške, license poruke, robot profili,
  katalog modela, downloader/STT/LLM manager statusi; `browser_smoke.py` vozi EN UI.
  Ostaje srpsko: CLI ispis; UI može biti EN/SR nezavisno od jezika robota (sr/en/es).
- ✅ Jezik robota (sr/en/es/de/fr): `remi_os/robot_language.py` (poruke, wake reči, memorija, test
  promptovi), persone `persona/remi.md` + `remi.en.md` + `remi.es.md` + `remi.de.md` + `remi.fr.md`,
  `remi_os/voices.py` (katalog i download Piper glasova, pinned SHA-256), wizard „Robot language" +
  „Download voice" (`GET /api/setup/voice`, `POST /api/setup/prepare-voice`), automatska
  sinhronizacija `stt.language` i `tts.voice`, `engine`/`tts`/`manager` biraju jezik u vreme poziva.
  U paketima su sr/en/es glasovi (`packaging/manifest.json`, required); de/fr su pinovani kao
  opcioni (wizard ih preuzme pri izboru jezika) da paket ne raste ~177 MB. Testovi:
  `tests/test_robot_language.py` (config, wake svih jezika, persone/memorija, TTS keš po jeziku,
  katalog i download glasa preko lažnog HTTP servera, API tokovi, manifest glasova). Realno ručno
  provereno: svi glasovi (en/es/de/fr preuzeti kroz API; sr lokalni) + `test-tts` WAV; nemački
  `de_DE-thorsten-high` i francuski `fr_FR-siwis-medium` su provereni i Whisper transkripcijom
  (medium model): nemački „Roboterfreund“ i francuski „Rémi, ton ami robot“ se prepoznaju tačno.
- ✅ Profili dece (prva Pro funkcija): `remi_os/profiles.py` (`ProfileStore`, `data/profiles.json`
  chmod 600, atomski upis; stari `memory.json` se migrira u prvi profil i uklanja). Core: 1 profil;
  Family Pro: do 4 (limit se proverava pri kreiranju; postojeći profili ostaju i posle isteka
  licence, samo se novi ne mogu dodavati). Svaki profil ima ime, uzrast, memoriju (interesi,
  činjenice, poslednja priča) i svoju istoriju razgovora (`conversations.jsonl` dobija `profile`
  polje; brisanje profila briše i njegove razgovore). `system_prompt`/`memory_update`/`log_turn`/
  `recent_questions` rade po aktivnom profilu. Panel (i companion sa telefona) ima karticu
  „Profili dece“ (lista, izbor aktivnog, izmena imena/uzrasta, dodavanje, brisanje) + API
  `GET/POST /api/parental/profiles`, `/profiles/select|update|delete` i isto pod
  `/api/companion/*` (token). Testovi: `tests/test_profiles.py` (store, migracija, limiti,
  engine prompt/istorija po profilu, API Core/Pro gating, companion token/LAN, purge istorije).
- ✅ Checklist za stvarni hardver: `docs/RELEASE_TEST_CHECKLIST.md` (Windows GUI/UAC/SmartScreen,
  LAN robot kroz firewall, Linux, RPi Trixie + Bookworm fallback, ESP32 flešovanje, release gate,
  issue šablon).
- 🔜 Sledeće: ručni GUI test instalacije na pravoj Windows mašini (UAC dijalog, SmartScreen, model download u wizardu, stvarni LAN robot kroz firewall);
  test na pravom RPi-u (arm64, systemd --user) i RPi `.img`; test flešovanja na stvarnom ESP32
  (po checklisti); licencni/atribucioni fajlovi; code signing; Pro funkcije (multi-child profili
  i dr.) posle pilot validacije; iOS companion/brain (vidi PLATFORMS.md).
