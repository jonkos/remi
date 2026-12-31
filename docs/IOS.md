# Remi OS — iOS plan i priprema (companion + brain)

> Cilj: roditelj na iPhone-u ima companion aplikaciju (uparivanje robota, roditeljski panel,
> status), a kasnije i „brain" režim (iPhone kao mozak robota dok je app otvorena/na punjaču).
> Arhitektura i iOS ograničenja su u [`PLATFORMS.md`](PLATFORMS.md); protokol u
> [`PROTOCOL.md`](PROTOCOL.md). Ovaj dokument je konkretan handoff za razvoj (M1/M2).

## Stanje (31.12.2026)

| Deo | Stanje |
|---|---|
| PWA companion (`/companion?token=...`) + tokenom zaštićen `/api/companion/*` | ✅ radi u Safari/Chrome, testirano (pytest + headless browser) |
| PWA simulator robota (`/sim?token=...`) | ✅ tekst na telefonu; mikrofon preko LAN http-a blokira browser (traži HTTPS/localhost) |
| `ios/RemiCompanionKit` (Swift paket: pairing parser, companion API klijent, Codable modeli, testovi) | ✅ kompajlira se i testira u CI-ju (`ios-swift`, macOS runner, `swift test`) |
| Ugovor server ↔ Swift (JSON fixture + Python contract test) | ✅ `remi-os/tests/test_companion_contract.py` |
| Native SwiftUI app (M1) | 🔜 sledeći korak — treba macOS + Xcode (na Linuxu se iOS ne kompajlira) |
| Native brain (M2: llama.cpp/whisper/TTS na iPhone-u) | 🔜 plan dole; ograničen foreground/charging |

## M1 — iOS companion (SwiftUI)

Cilj: App Store-friendly aplikacija koja upravlja robotom preko Remi OS-a na računaru/Pi-ju
(mozak ostaje na hostu).

### Ekrani
1. **Uparivanje** — QR skener (`AVCaptureSession`) čita QR iz wizard-a:
   - `remi://pair?host=<ip>&port=<port>&token=<token>` (mašinski payload),
   - ili `http://<ip>:<port>/companion?token=...` / `/sim?token=...`.
   `RemiPairing.parse(qr)` → `host/port/token`; token u **Keychain**, ne u UserDefaults.
2. **Pregled (dashboard)** — `CompanionClient.fetchState()`:
   - dnevna upotreba (minuti, pitanja, buđenja), preostalo vreme, `blocked`,
   - poslednji razgovori (danas), povezani roboti,
   - uparivanje: `ws_url`, `api_base`, `companion_url`, `sim_url`.
3. **Roditeljska podešavanja** — `updateSettings(ParentalSettingsPatch(...))`:
   dnevni limit (min), tiho vreme (`bedtime_start`, `bedtime_end`); validacija je na serveru
   (greška → `badStatus`/poruka).
4. **Panel (opciono)** — `WKWebView` sa `pairing.companionURL` (postojeći mobilni panel);
   alternativa je native SwiftUI (iznad) — bolja za App Store i offline prikaz.

### Tehnički detalji
- Swift paket: `ios/RemiCompanionKit` (Foundation only; iOS 16+/macOS 13+, Swift 5.9+);
  `swift test` u CI-ju pokriva pairing parser, modele (fixture) i klijent (URLProtocol stub).
- **Mreža:** lokalni LAN `http://` — potreban `NSLocalNetworkUsageDescription` (iOS 14+ traži
  dozvolu za lokalnu mrežu) i ATS izuzetak za lokalne adrese (`NSAppTransportSecurity` →
  `NSAllowsLocalNetworking`); bez oblaka i naloga.
- **Bezbednost:** token je jedini secret; `Authorization: Bearer <token>`; token rotacija u
  wizard-u menja i companion pristup (stari token → 401). Ne logovati token/URL sa tokenom.
- **iOS 26+ (opciono):** `UIApplication`/`AVFoundation` za kamerni QR skener; za M1 nema
  potrebe za LLM-om na telefonu.
- **Testiranje:** Swift testovi (CI `ios-swift`) + Python contract test
  (`test_companion_contract.py` čuva da server JSON odgovara Swift modelima); ručno na
  simulatoru uređaja.

## M2 — iOS brain (iPhone kao mozak robota)

Cilj: telefon je host za robota (isti `/ws` + `/v1` protokol), bez računara.

- **Komponente (sve u Swift-u / Swift paketima):**
  - LLM: llama.cpp (Swift package, Metal) + GGUF model (Qwen3 1.7B/4B Q4, ~1–2.5 GB);
  - STT: whisper.cpp (ili Apple Speech na mreži — ne za privatnost); srpski model;
  - TTS: Piper ONNX preko onnxruntime (ako iOS build postoji) ili `AVSpeechSynthesizer`
    (srpski glas — proveriti kvalitet) kao fallback;
  - mreža: `NWListener`/`Network.framework` HTTP + WebSocket server na `0.0.0.0:8770`
    (isti `PROTOCOL.md`: `/ws`, `/v1/*`, `/health`, `/companion`), mDNS preko `NWBrowser`/
    Bonjour (`_remi._tcp`) opciono;
  - upravljanje: Swift port `engine` logike (persona, roditeljski limit, memorija, `<emote>`/`<move>`
    tagovi, audio chunkovi 16 kHz PCM) — može paralelno sa Python verzijom; test-vektori iz
    `tests/test_ws.py` + `PROTOCOL.md`.
- **Ograničenja (dokumentovati roditelju u UI-u):**
  - app se zamrzava u pozadini — radi **samo dok je otvorena i na punjaču** („Remi Dock" režim);
  - potrebna dozvola za lokalnu mrežu; Wi-Fi mora biti ista mreža;
  - telefon se greje/troši bateriju; model 3B–4B Q4 je realan maksimum za iPhone;
  - App Store: preuzimanje modela/audio sadržaja mora biti u skladu sa pravilima; bez
    side-load koda; background audio mode je podložan App Review-u.
- **Preduslov za rad:** macOS + Xcode + Apple Developer nalog (TestFlight pilot); na Linuxu se
  iOS ne kompajlira — zato je M2 plan, ne kod u ovom repou.
- **Alternativa bez App Store-a:** PWA `/sim` na telefonu (tekst; mikrofon traži HTTPS) i
  doprinos postojećem PWA-u (service worker, offline cache) — vidi `PLATFORMS.md`.

## M3 — šta posle

- Android companion (Kotlin, foreground service = „uvek-on" kandidat) i/ili PWA service worker.
- Apple Foundation Models (iOS 26+) kao opcioni LLM backend (kvalitet srpskog + naši prompt
  tagovi treba proveriti); nije zamena za llama.cpp po kontroli i privatnosti modela.
- Zajednički Swift protokol test-vektori za M2 (kao što sada `test_companion_contract.py` čuva
  companion ugovor).

## Brzi pregled ruta koje iOS koristi

| Ruta | Auth | Svrha |
|---|---|---|
| `GET /api/companion/state` | Bearer token (LAN) | usage, limiti, tiho vreme, recent, pairing, robots |
| `POST /api/companion/settings` | Bearer token (LAN) | izmena `daily_limit_min`, `bedtime_start`, `bedtime_end` |
| `GET /companion?token=...` | token u URL-u (JS čisti) | PWA panel (WKWebView opcija) |
| `GET /sim?token=...` | token u URL-u (JS čisti) | PWA simulator robota (tekst; mikrofon HTTPS) |
| `WS /ws` | `{"hello":"remi","token":...}` | robot protokol (M2 brain host ga servira) |
| `GET/POST /v1/*` | Bearer token | OpenAI chat + Audio API (M2 brain host) |

Povezano: [`PLATFORMS.md`](PLATFORMS.md) · [`PROTOCOL.md`](PROTOCOL.md) · [`REMiOS.md`](REMiOS.md) ·
[`../ios/README.md`](../ios/README.md)
