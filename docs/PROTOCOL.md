# Remi Protocol v1 — izvor istine za hostove i robote

Ovo je ugovor između **Remi OS hosta** (Python sada; Swift/Kotlin/šta god kasnije) i **robota**.
Sve implementacije moraju da poštuju ovo; robot profili i model katalog su podaci, ne kod.

## 1. Mreža i uparivanje

- Host sluša HTTP+WS na `0.0.0.0:8770` (config `server.port`).
- Upravljanje (`/setup`, `/panel`, `/api/*`) je **samo loopback**; sa LAN-a 403.
- `/health` je javno i bezbedno (naziv, verzija, setup_complete, backend, model, tts).
- `/stats` traži `?token=<server token>`.
- Robot se autentikuje **tokenom** (`server.token`, random 32 znaka) — prvom porukom na `/ws`.
- **mDNS/discovery:** host oglašava servis `_remi._tcp.local.` (server `remi.local.`, port 8770)
  sa TXT: `path=/ws`, `api=/v1`, `version=<verzija>`. Robot može da koristi `remi.local` umesto IP-a
  (Windows 10+ ga razume; ESP32 firmware za sada dobija IP kroz QR/portal).
- **QR/portal payload:**
  - `ws://<LAN-IP>:8770/ws` + token + `http://<LAN-IP>:8770/v1` (wizard prikazuje);
  - `remi://pair?host=<ip>&port=<port>&token=<token>` (mašinski);
  - `http://192.168.4.1/?host=<ip>&port=<port>&token=<token>` — link za telefon na robotovoj
    `Remi-Setup` mreži; otvara robot portal sa prefilovanim poljima (host/port/token);
  - `http://<LAN-IP>:8770/sim?token=<token>` — simulator robota u browseru (računar/telefon kao
    robot; vidi sekciju 2.1); `pairing.sim_url` u `/api/setup/state` i wizard-u.

## 2. WebSocket `/ws` (Remi protokol)

### Robot → host

| Poruka | Značenje |
|---|---|
| `{"hello":"remi","token":"<token>"}` | obavezna prva poruka; pogrešan token → close `4401` |
| `{"cmd":"wake_start"}` ili `{"wake_start":true}` | početak VAD segmenta (briše bafer) |
| binarni frame | PCM s16le, 16 kHz, mono (akumulira se do 20 s) |
| `{"cmd":"wake_end"}` ili `{"wake_end":true}` | kraj segmenta → STT + wake provera + odgovor |
| `{"cmd":"wake_cancel"}` ili `{"wake_cancel":true}` | prekratak segment; briše bafer |
| `{"end":true}` | push-to-talk (BOOT dugme): bez wake reči |
| `{"ask":"<tekst>"}` ili `{"cmd":"ask","text":"<tekst>"}` | tekstualni unos (simulator/PWA): preskače STT i wake reč, isti LLM/TTS/pravila |
| `{"reset":true}` | briše istoriju razgovora i bafer |
| `{"ping":true}` | ignorisano (keep-alive) |

### Host → robot

| Poruka | Značenje |
|---|---|
| `{"cmd":"state","state":"idle\|listening\|thinking\|speaking"}` | stanje lica |
| `{"cmd":"say","text":"...","emote":"neutral","speaking_ms":2400}` | lice/govor; `emote` ∈ neutral, happy, sad, surprised, thinking, sleepy, curious, love |
| `{"cmd":"emote","emote":"happy"}` | promena emocije u toku govora |
| `{"cmd":"audio_start","fmt":"s16le","rate":16000,"channels":1,"bytes":N}` | početak PCM toka |
| binarni frame (≤1024 B, 32 ms) | PCM chunkovi, server tempo-drži ~realno vreme (lead 0.7 s) |
| `{"cmd":"audio_end"}` | kraj zvuka |
| `{"cmd":"move","dir":"forward\|backward\|left\|right","ms":800}` | pokret (opciono; robot sam čuva prepreke) |

- Wake: host transkribuje, traži `remi|rimi|remy|reni|remmi` (varijante Whisper-a); samo poziv
  → pozdrav „Hej! Tu sam!"; bez wake → ignoriše i vraća `state idle`.
- Tekstualni unos (`ask`): isti odgovor kao glas (LLM streaming → `say`/`audio_start`/PCM/
  `audio_end`), poštuje roditeljski limit/tiho vreme, upisuje usage/memoriju i istoriju;
  prazan `ask` se ignoriše.

### 2.1 Simulator robota (`/sim`) — računar/telefon kao robot

- Stranica `GET /sim` (LAN ili loopback; token se šalje na `/ws`, čita iz `?token=` i pamti u
  browseru) je klijent istog `/ws` protokola: prikazuje stanje/emocije, tekstualni unos
  (`{"ask":"..."}`) i push-to-talk mikrofon (16 kHz PCM chunkovi + `{"end":true}`).
- Audio odgovor se pušta iz PCM chunkova (`audio_start`…`audio_end`, s16le 16 kHz mono).
- Mikrofon u browseru je dozvoljen na `http://127.0.0.1`/`localhost` ili preko HTTPS-a; preko
  običnog LAN `http://` browser blokira `getUserMedia`, pa telefon preko LAN-a koristi tekst.
- Simulator je i referentni klijent za testiranje: `scripts/browser_smoke.py` prolazi kroz
  povezivanje i slanje poruke `Zdravo` (očekuje odgovor lažnog LLM-a).
- LLM tagovi `<emote:...>` i `<move:dir:ms>` se uklanjaju pre TTS-a; `say.text` je čist tekst.
- Roditeljski režim (limit/tiho vreme) vraća `say` sa `emote:"sleepy"` i bez LLM-a.
- Memorija o detetu se ažurira u pozadini posle odgovora; log je lokalni JSONL.

## 3. HTTP OpenAI-kompatibilni `/v1/*` (za gotove robote)

- `GET /v1/models` i `POST /v1/chat/completions` (stream i non-stream) se prosleđuju izabranom
  LLM backendu (llama-server/Ollama/LM Studio/remote).
- Auth: `Authorization: Bearer <server token>` **ili** `?token=<token>`; bez tokena 401.
- Ka LLM backendu se šalje njegov `api_key` (ne token robota).
- Model u zahtevu može biti bilo koji string (proxy koristi izabrani backend); `model` u
  odgovoru je onaj koji backend vrati.
- Persona, roditeljska pravila i memorija se **ne** primenjuju na `/v1` (to je sirov model za
  robote koji imaju svoj prompt) — dokumentovati roditelju.

### 3.1 OpenAI Audio API (adapter za firmware-e koji zovu Whisper/TTS)

- `POST /v1/audio/transcriptions` — multipart `file` (wav/mp3/m4a/ogg/flac...), opciono
  `language` (npr. `sr`) i `response_format` = `json` (default, `{"text": "..."}`) ili `text`
  (čist tekst). Radi lokalno preko faster-whisper (`runtime.engine.stt.transcribe_file`).
  Bez `language` koristi se `config.stt.language`.
- `POST /v1/audio/speech` — JSON `{"input": "...", "response_format": "wav|pcm|mp3"}`.
  `wav` (16 kHz mono s16le RIFF, **podrazumevano**) i `pcm` (sirov s16le 16 kHz mono) rade bez
  ijednog eksternog alata; `mp3` zahteva `ffmpeg` (Windows instalater ga pakuje; na Linuxu
  `apt install ffmpeg`), inače 503 sa jasnom porukom. `input` max 4096 znakova.
- Auth i LAN pristup su isti kao za `/v1/*` (Bearer token ili `?token=`; bez tokena 401).
- Ograničenja: za razliku od OpenAI-a, `response_format` default je `wav` (ne `mp3`), a
  `verbose_json`/`srt`/`vtt`/`opus`/`aac`/`flac` nisu podržani. Kao i `/v1`, sirovo je:
  persona/roditeljski režim se ne primenjuju na audio endpointima.
- Testovi: `tests/test_openai_audio.py` (fake STT/TTS + realan ffmpeg mp3) i
  `tests/test_stt.py` (`decode_audio_bytes` — 44.1 kHz stereo → 16 kHz mono float32).

## 4. Lokalni management API (loopback)

- `POST /api/setup/config` — izmene config-a (llm/tts/parental/robot/consent); `setup_complete`
  se ne prima ovde.
- `GET /api/setup/state` — hardver, modeli, preporuke, llm status, tts, pairing, download,
  povezani roboti, robot profili.
- `POST /api/setup/download-model`, `GET /api/setup/download`, `POST /api/setup/download-cancel`.
- `POST /api/setup/start-llm` (pokreće/proverava backend; do ~150 s), `POST /api/setup/test-llm`,
  `POST /api/setup/test-tts` + `GET /api/setup/audio/<id>.wav`.
- `POST /api/setup/token/rotate` (stari token prestaje da važi za nove konekcije),
  `POST /api/setup/complete`, `GET /api/setup/qr.svg?data=...`.
- `GET /api/parental/state`, `POST /api/parental/settings`.

## 4.1 Companion API — roditeljski panel sa telefona (LAN, token)

- Stranica: `GET /companion` (LAN dozvoljen; ista `panel.html`/`panel.js` kao `/panel`). Token se
  prosleđuje kroz `?token=<server token>` (QR iz wizard-a: `pairing.companion_url`), JS ga upisuje
  u `localStorage` i briše iz URL-a. Bez tokena (na računaru) koristi se loopback `/api/parental/*`.
- API (token obavezan: `Authorization: Bearer <token>` ili `?token=<token>`; pogrešan/nema → 401):
  - `GET /api/companion/state` → isti oblik kao `/api/parental/state` (usage, limiti, tiho vreme,
    blocked, recent, pairing, robots).
  - `POST /api/companion/settings` → ista validacija kao `/api/parental/settings`
    (`daily_limit_min`, `bedtime_start`, `bedtime_end`).
- Ostalo ostaje zatvoreno: `/`, `/setup`, `/panel`, `/api/setup/*`, `/api/parental/*` → sa LAN-a 403.
- Token rotacija (`/api/setup/token/rotate`, samo sa računara) menja i companion pristup; stari
  token dobija 401 (postojeće robot WS konekcije ostaju do prekida).
- PWA manifest (`/manifest.webmanifest`) ima `start_url: /companion`; na telefonu „Add to Home
  Screen“ otvara companion panel; na računaru isti URL radi kroz loopback bez tokena.

## 4.2 Pro licenca (Creem; samo loopback)

- `GET /api/license` → keširano stanje: `{pro, state, message, key_masked, instance_name,
  product_id, last_checked, valid_until, activated_at, offline}`; `state` ∈
  `none | active | invalid | expired_offline` (`pro` je `true` samo za `active`).
- `POST /api/license/activate` `{key, instance_name?}` → aktivira Creem licencni ključ na ovom
  uređaju preko client API-ja (`POST https://api.creem.io/v1/client/licenses/activate`, **bez**
  API key-a) i čuva `key/instance_id/product_id` u `<podaci>/data/license.json` (chmod 600).
  Greške: 400 (neispravan ključ / limit aktivacija / pogrešan proizvod), 502 (Creem/mreža).
- `POST /api/license/validate` → provera (`/v1/client/licenses/validate`); na mrežnu grešku ili
  429/5xx zadržava poslednje uspešno stanje do **14 dana** (offline grace); 404/400/„disabled“/
  „expired“/deaktiviran uređaj → `invalid`. Server pri startu tiho osveži ako je ključ unet.
- `POST /api/license/deactivate` → oslobađa aktivaciju na ovom uređaju
  (`/v1/client/licenses/deactivate`) i briše lokalno stanje.
- CLI: `remi-os license status | activate <KEY> [--name <uređaj>] | validate | deactivate`.
- **Core ne traži ključ** i ne zove Creem; `data/license.json` je jedini podatak o licenci.
  `/api/license/*` je zaštićen loopback middleware-om (kao `/api/setup/*`).
- Opcione env varijable: `REMI_CREEM_PRODUCT_ID` (ako je zadata, ključ mora biti za taj
  proizvod), `REMI_CREEM_API` (default `https://api.creem.io`; test `https://test-api.creem.io`),
  `REMI_LICENSE_INSTANCE_NAME` (default hostname).

## 4.2.1 Profili dece (Core: 1, Family Pro: do 4)

- `profiles.json` u `<podaci>/data/` (chmod 600) čuva listu profila i `active_id`. Svaki profil:
  `id, name, child_name, age, interests, facts, last_story, created_at`. Stari `memory.json` se
  migrira u profil `default` i uklanja.
- API (loopback `/api/parental/*`, companion token `/api/companion/*`):
  - `GET  .../profiles` → `{ok, active_id, limit, pro, items:[{id,name,age,created_at}]}`
  - `POST .../profiles` `{name, age?}` → novi profil; ako je dostignut limit → **402** sa porukom
    (Core limit 1, Pro limit 4); ime je obavezno (max 40), uzrast max 20
  - `POST .../profiles/select` `{id}` → menja aktivan profil
  - `POST .../profiles/update` `{id, name?, age?}` → izmena
  - `POST .../profiles/delete` `{id}` → briše profil (najmanje jedan mora ostati) i njegove
    razgovore iz `conversations.jsonl`
- Aktivan profil određuje `system_prompt` (memorija), `memory_update` (upis u profil) i
  `recent_questions`/`GET .../state.recent`; `conversations.jsonl` zapisi imaju `profile` polje
  (stari zapisi bez polja se tretiraju kao `default`).
- Pro status se čita iz licence (`is_pro()`); ako licenca istekne, postojeći profili ostaju
  upotrebljivi, ali dodavanje novih je blokirano dok je broj ≥ limit.

## 4.3 Jezik UI-a (en/sr)

- `config.json` → `language` (default `en`); po zahtevu se menja sa `?lang=en|sr` ili header-om
  `X-Remi-Lang: en|sr`; prioritet: `?lang` > `X-Remi-Lang` > `config.language` > `en`.
- `GET /setup`, `/panel`, `/companion`, `/sim` serviraju `*.en.html` za `en` (srpski `*.html` je
  izvor i služi za `sr`); EN JS fajlovi su `app.en.js`, `panel.en.js`, `sim.en.js`
  (`scripts/build_ui_en.py`, `--check` u testovima).
- API poruke (`detail` u greškama, `message` u statusima/licenci, robot profili, katalog modela)
  prate jezik zahteva; `/manifest.webmanifest` vraća `lang`/`description` za izabrani jezik.
- Ostaje neprevedeno (odvojen sloj): CLI ispis.
- **Jezik robota** je odvojen od jezika UI-a: `config.json` → `robot.language` ∈
  `sr | en | es | de | fr` (podrazumevano `en` za nov config; stari config bez polja zadržava
  jezik iz `stt.language`/`tts.voice`). Određuje personu (`persona/remi.md`, `remi.en.md`,
  `remi.es.md`, `remi.de.md`, `remi.fr.md`), Piper glas (`sr_RS-serbski_institut-medium`,
  `en_US-amy-medium`, `es_ES-davefx-medium`, `de_DE-thorsten-high`, `fr_FR-siwis-medium`),
  `stt.language`, wake reč (`Hej Remi`/`Hey Remi`/`Hola Remi`/`Hallo Remi`/`Salut Rémi`),
  ack/greeting/block fraze, test pitanja i jezik obrade memorije.
  `POST /api/setup/config {"robot":{"language":"de"}}` sinhronizuje `stt.language` i `tts.voice`
  (osim eksplicitnog override-a u istom patch-u).
- Wake provera prihvata pozdravne prefikse svih jezika (`hej/ej`, `hey/hi/hello/ok`, `hola/oye/…`,
  `hallo/moin/servus`, `salut/bonjour/coucou/…`) + ime robota (`Remi`/`Rémi`/`Remy`/`Renmi` i
  Whisper varijante); `wake_end` bez prepoznatog imena se ignoriše.
- Glasovi: `GET /api/setup/voice` i `POST /api/setup/prepare-voice` (loopback); katalog i SHA-256
  su u `remi_os/voices.py`; sr/en/es glasovi su u paketima, de/fr (i svaki koji fali) wizard
  preuzme po izboru jezika. Francuski tekstovi koriste „Rémi“ radi tačnog izgovora.
- Testovi: `tests/test_i18n.py`, `tests/test_robot_language.py`.

## 5. Kompatibilnost

- Firmware v4 (ESP32-S3 1.85C-BOX) ↔ Remi OS protocol v1: potvrđeno (testovi `test_ws.py`).
- Legacy `server/remi_server.py`: prihvata i `{"cmd":...}` i stari `{"wake_*":true}` oblik.
- Novi host (Swift/Kotlin) je usklađen ako poštuje sekcije 1–4 i prolazi iste test-vektore
  (poruke gore + `hello`/4401 + PCM tok).
