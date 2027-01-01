# Remi OS — checklist za test na pravim uređajima (Windows / RPi / ESP32)

> Cilj: prije nego što se `v0.1.4-preview` (ili sledeći release) proglasi „radi za roditelje“,
> prođi ovu listu na **stvarnom hardveru**. CI već pokriva build, frozen selftest, API smoke,
> browser smoke i arm64 runner; ovde su stvari koje CI ne može da vidi (UAC/SmartScreen, pravi
> zvuk, Wi-Fi/firewall, pravi robot, systemd na RPi-ju).
>
> Trajanje: Windows ~45 min, RPi ~30 min, ESP32 ~20 min. Označi `[x]` kad prođe; ako padne,
> upiši datum, OS, korak, očekivano/viđeno i priloži log (bez tokena/ključeva!).

## 0. Priprema (zajedničko)

- [ ] Preuzmi **`v0.1.4-preview`** release (sadrži engleski UI, Pro licencu, profile dece i robot jezik sr/en/es/de/fr) ili najnovije
      CI artefakte (`RemiOS-Setup-windows`, `RemiOS-linux-x64`/`-arm64` na Actions runu);
      sačuvaj `SHA256SUMS.txt`. Stariji `v0.1.3-preview` (nema profile dece), `v0.1.2-preview`
      (nema de/fr) i `v0.1.0-preview` (nema EN UI ni Pro licencu) ne koristi za ovu checklistu.
- [ ] Proveri SHA-256 preuzetih fajlova:
      - Windows: `Get-FileHash .\RemiOS-Setup.exe -Algorithm SHA256`
      - Linux/RPi: `sha256sum RemiOS-linux-x64.tar.gz` / `RemiOS-linux-arm64.tar.gz`
      vrednosti moraju da odgovaraju `SHA256SUMS.txt` (hashevi su i u GitHub release opisu).
- [ ] Telefon sa Wi-Fi (iOS Safari ili Android Chrome) za companion/simulator.
- [ ] Robot: Waveshare ESP32-S3-Touch-LCD-1.85C-BOX + USB-C **data** kabl + punjač/baterija;
      ili drugi ESP32-S3 sa našim firmware-om.
- [ ] RPi 4/5 (4+ GB RAM) sa 64-bit Raspberry Pi OS **Trixie** na SD kartici + mreža (Ethernet ili
      Wi-Fi); za Bookworm test vidi sekciju 3b.
- [ ] Beleži vreme: meri koliko traje od pokretanja instalatera do prvog odgovora robota.

## 1. Windows 10/11 x64

### 1.1 Instalacija
- [ ] Dvoklik na `RemiOS-Setup.exe` — pojavljuje se SmartScreen upozorenje (instalater nije
      potpisan); **More info → Run anyway** radi.
- [ ] UAC dijalog se pojavljuje; **Yes** nastavlja instalaciju (traži se samo zbog firewall
      pravila za TCP 8770 i prečica).
- [ ] Instalacija završava bez greške; `%LOCALAPPDATA%\Programs\RemiOS\RemiOS.exe` postoji;
      prečica „Remi OS“ je u Start meniju (i na desktopu ako je izabrano).
- [ ] Firewall pravilo postoji:
      `netsh advfirewall firewall show rule name="Remi OS (robot)"` → `Enabled: Yes`,
      `Direction: In`, `LocalPort: 8770`, `Profiles: Any`.
- [ ] Browser se otvara na `http://127.0.0.1:8770/setup`; ako ne — otvori ručno i proveri
      `./RemiOS/RemiOS`? (na Windowsu: Start → Remi OS ili `RemiOS.exe serve --no-browser`).
- [ ] Server ne pravi duplikat: ponovni klik na prečicu dok već radi samo otvara browser
      (`_already_running`).

### 1.2 Wizard (koraci 1–5)

> UI je podrazumevano **engleski** (`Welcome to Remi OS` → `Start →` → …). Srpski dobijaš sa
> `?lang=sr` ili linkom **Srpski** u footeru. Nazivi ispod su engleski (srpski u zagradi).

- [ ] Korak 1 (`Welcome`): hardver je detektovan (OS, RAM, CPU jezgra, GPU ako postoji).
- [ ] Korak 2: izaberi **ugrađeni model** (predlog po RAM/VRAM) — ili Ollama/LM Studio/remote
      ako ih imaš. Za prvi test preporučeno ugrađeni (Qwen3 1.7B/4B) da se testira ceo put.
- [ ] Korak 3: preuzimanje modela ide sa progresom; **pauziraj/ubij proces pa nastavi** —
      download se nastavlja (resume `.part`) i SHA-256 se proverava; posle „Start the brain“ →
      „Brain running: …“ (srp. „Mozak radi“).
- [ ] Korak 4:
  - [ ] **Robot language** (English / Deutsch / Español / Français / Srpski): izaberi jezik —
        upisuje se u config, `Wake word` u info liniji se menja (`Hey Remi` / `Hallo Remi` /
        `Hola Remi` / `Salut Rémi` / `Hej Remi`), a glas za taj jezik se sam preuzme ako nije u
        paketu (progres u „Voice …“); status na kraju `Voice is ready.` i nestane dugme
        „Download voice“. Srpski, engleski i španski glas su već u paketu; nemački (thorsten high)
        i francuski (siwis medium) se preuzimaju pri prvom izboru (treba internet tada);
  - [ ] „Test the brain“ vraća smislen odgovor na pitanje na izabranom jeziku robota
        (EN „Hello! What's your name?“, DE „Hallo! Wie heißt du?“, ES „¡Hola! ¿Cómo te llamas?“,
        FR „Bonjour ! Comment tu t'appelles ?“, SR „Zdravo! Kako se zoveš?“);
  - [ ] „Play voice“ se **čuje** na zvučniku (Piper glas izabranog jezika: amy / thorsten /
        davefx / siwis / serbski_institut; ne espeak); za nemački i francuski proveri da su reči
        razumljive i izgovor tačan (npr. „Roboterfreund“, „Rémi“);
  - [ ] „Prepare speech recognition“ preuzme STT model (status: `STT model is ready` / spremno);
  - [ ] saglasnost se čekira i pamti posle reload-a.
- [ ] Korak 5:
  - [ ] izaberi profil „Remi robot“ — prikazuje se QR i `ws://<IP>:8770/ws`, token;
  - [ ] izaberi profil „Računar kao robot“ — prikazuje se `http://<IP>:8770/sim?token=...`;
  - [ ] QR se skenira telefonom (kamera) i vodi na `http://192.168.4.1/?host=...&port=...&token=...`
        (dok je telefon na `Remi-Setup` mreži) — proveri da su polja popunjena;
  - [ ] „Finish setup ✓“ → „Remi OS is ready! 🎉“ (srp. „Remi OS je spreman!“).
- [ ] Reload wizard-a posle završetka: prikazuje „Setup is already complete“ i link ka panelu
      (srp. „Podešavanje je već završeno“).

### 1.3 Panel (loopback)
- [ ] `http://127.0.0.1:8770/panel` — „Today“ pokazuje upotrebu (0 min na startu), limit,
      tiho vreme, poslednji razgovori (prazno), roboti.
- [ ] **Child profiles** kartica (Core): „Profiles: 1 / 1 · Core (1 profile)“; postoji samo
      „Child 1“; polje „Child's name“ i „Age“; „Add profile“ je onemogućen (ili javlja 402
      poruku); hint kaže da Pro daje do 4 profila.
- [ ] Izmeni ime/uzrast prvog profila → „Save“ → reload → ostaje; „Use“ nije aktivan dok je
      profil već aktivan.
- [ ] Sa Pro test ključem (licenca aktivna): limit je 4; dodaj 2–3 profila (npr. Mila, Luka);
      izaberi Luka kao aktivan → u „Recent conversations“ piše „— Luka“ i vide se samo Lukini
      razgovori; vrati Mila → vide se Milini; robot u `/sim` koristi memoriju aktivnog deteta
      (npr. ime).
- [ ] Obriši profil (npr. Luka) → nestaje iz liste, njegovi razgovori se brišu; poslednji profil
      se ne može obrisati (dugme disabled / poruka).
- [ ] Sa telefona (`/companion?token=...`): ista kartica radi (dodavanje/izbor/izmena/brisanje)
      i vidi se ograničenje 1/4 prema licenci na računaru.
- [ ] Stara instalacija sa `data/memory.json`: posle nadogradnje prvi profil preuzima ime/uzrast/
      memoriju, `memory.json` nestaje, razgovori bez `profile` polja se prikazuju pod prvim
      profilom.
- [ ] Promeni dnevni limit (npr. 15 min) i tiho vreme → „Save“ → reload → vrednosti ostaju.
- [ ] „Show“ token i „Copy“ rade; language link u footeru menja na srpski i nazad.
- [ ] „Remi OS Pro license“ kartica: status „No license key (Core is free and open source).“;
      [ ] unesi neispravan ključ → jasna greška (Creem odbija, npr. „License not found“ /
          „Activation limit reached“), ništa se ne čuva;
      [ ] (opciono, sa Creem **test-mode** proizvodom) unesi ispravan test ključ → „Pro license
          activated. Thank you!“; „Check license“ prolazi; „Deactivate this device“ briše ključ.
- [ ] Sa drugog računara/telefona `http://<IP>:8770/panel` → 403; `/setup` → 403; `/api/*` → 403
      (osim `/companion` stranice i `/api/companion/*` sa tokenom).

### 1.4 Companion panel na telefonu
- [ ] Skeniraj companion QR iz wizarda → `/companion?token=...` se otvara u Safari/Chrome.
- [ ] Token se briše iz URL-a i pamti (`localStorage`); reload radi bez tokena u URL-u.
- [ ] Prikazuje upotrebu, limite, poslednje razgovore; izmena limita sa telefona se sačuva i
      vidi na računaru.
- [ ] „Setup“ dugme je onemogućeno na telefonu; QR za uparivanje robota skriven;
      kartica „Pro license“ sakrivena.
- [ ] Pogrešan/uklonjen token → 401 poruka („Accessing the panel from a phone requires the
      token…“; srp. „Pristup panelu sa telefona traži token…“).

### 1.5 Simulator `/sim`
- [ ] `http://127.0.0.1:8770/sim` na računaru: token se sam popuni (iz `?token=`), status
      „Connected“; `?token=` je uklonjen iz URL-a.
- [ ] Tekst: pošalji „Hej Remi, kako si?“ → odgovor stiže u chat i lice menja emociju (🙂/😄).
- [ ] Mikrofon: klik na „Hold and speak“ (srp. „Drži i govori“) → dozvola mikrofona → izgovori „Hej Remi, koji je glavni
      grad Srbije?“ → klik za kraj → odgovor (tekst/audio). **Ako je TTS uključen, čuje se audio;
      ako je `tts.engine=none`, vidi se samo tekst** — probaj oba.
- [ ] Audio playback: sa uključenim glasom u `/sim` (localhost) čuje se odgovor bez seckanja.
- [ ] Reset/dugme „Connect“ ponovo povezuje WS (prekini internet? ne — samo reload stranice).
- [ ] Na telefonu preko LAN-a `http://<IP>:8770/sim?token=...`: tekst radi; mikrofon je blokiran
      od browsera (objašnjenje u UI-u) — to je očekivano.
- [ ] Roditeljski limit/tiho vreme važe i u simulatoru: ako je limit dostignut, odgovor je
      „umoran/sleepy“ poruka; ako je tiho vreme, robot ne odgovara.

### 1.6 Pravi LLM (ugrađeni) — kvalitet i stabilnost
- [ ] Sa ugrađenim modelom pitaj 5 pitanja zaredom (srpski): odgovori su razumljivi, bez
      ponavljanja/curenja; proveri brzinu (tok/s) na svom CPU/GPU.
- [ ] Promeni **Robot language** na English, pa Español, Deutsch, Français: `Test the brain`
      odgovara na tom jeziku; u `/sim` pošalji poruku na tom jeziku i dobiješ odgovor na tom jeziku;
      audio odgovor (ako je glas uključen) je na tom jeziku.
- [ ] Wake reč u praksi (ako imaš robot): `Hey Remi, …`, `Hola Remi, …`, `Hallo Remi, …` i
      `Salut Rémi, …` pokreću odgovor; `Hej Remi` radi i dalje za srpski (i kao tolerancija).
- [ ] Reload wizard-a/panela posle promene jezika: jezik robota ostaje sačuvan u `config.json`
      (`robot.language`, `stt.language`, `tts.voice`).
- [ ] Dugi razgovor (10+ pitanja) pamti kontekst i ne ruši server.
- [ ] Restart računara: server se sam podiže (ako je autostart uključen) i llama-server se sam
      startuje; `/sim` radi bez ponovnog wizard-a.
- [ ] Provera logova: `%LOCALAPPDATA%\RemiOS\logs\remi-os.log` i `llama-server.log` — nema
      neočekivanih traceback-ova (upozorenja o modelu/GPU su OK).
- [ ] (Opciono) GPU: ako mašina ima NVIDIA/AMD/Intel — proveri da llama-server koristi GPU
      (brzina), i da ne puca na CPU fallback-u.

### 1.7 Deinstalacija
- [ ] Uninstall (Settings → Apps ili `unins000.exe`): program, prečice, startup skraćenica i
      firewall pravilo se brišu; **`%LOCALAPPDATA%\RemiOS` (podaci, modeli, memorija, ključ)
      ostaje**.
- [ ] Ponovna instalacija preko istih podataka: wizard/panel preuzimaju postojeći config, model
      više ne mora ponovo da se skida; memorija/razgovori su tu.

## 2. Linux x64

- [ ] Preuzmi `RemiOS-linux-x64.tar.gz`, `sha256sum` odgovara; raspakuj.
- [ ] `./RemiOS selftest` → `Rezultat: OK` (UI, PWA ikone, persona, qrcode, faster-whisper,
      ctranslate2, onnxruntime, piper-tts, zeroconf, ffmpeg, llama-server, Piper glas, TTS proba).
- [ ] `./RemiOS install-service.sh` → kreira i pokreće `remi-os.service` (systemd `--user`):
      `systemctl --user status remi-os.service` je `active (running)`.
- [ ] `loginctl enable-linger $USER` (opciono); reboot → servis se sam vratio.
- [ ] Wizard na `http://127.0.0.1:8770/setup` — isto kao Windows: izaberi ugrađeni model, preuzmi,
      pokreni, testiraj mozak/glas; `/sim` radi (mikrofon na localhostu).
- [ ] Firewall: ako je ufw uključen i **nije** dozvoljen 8770 — robot/telefon sa LAN-a ne stiže;
      `sudo ufw allow 8770/tcp` rešava; proveri `/companion` sa telefona.
- [ ] `journalctl --user -u remi-os.service -n 50` — bez traceback-ova.
- [ ] Deinstalacija/zaustavljanje: `systemctl --user disable --now remi-os.service`;
      podaci u `~/.local/share/remi-os` ostaju.

## 3. Raspberry Pi 4/5 (64-bit Trixie)

### 3a. Trixie tarball (preporučeno)
- [ ] `uname -m` = `aarch64`; `cat /etc/os-release` pokazuje Trixie (glibc ≥ 2.38).
- [ ] `sha256sum RemiOS-linux-arm64.tar.gz` odgovara; raspakuj; `./RemiOS selftest` → OK.
- [ ] `./RemiOS install-service.sh`; `loginctl enable-linger $USER`;
      `systemctl --user status remi-os.service` → active.
- [ ] Wizard otvori **na Pi-ju** (`http://127.0.0.1:8770/setup` preko browsera na Pi-ju, VNC-a
      ili SSH tunela: `ssh -L 8770:127.0.0.1:8770 pi@<ip>` pa na računaru `http://127.0.0.1:8770/setup`).
- [ ] Izaberi model po RAM-u (4 GB → Qwen3 1.7B; 8 GB → 4B); izmeri vreme prvog odgovora i
      tok/s (realno je sporo na CPU — zabeleži brojke).
- [ ] Test glasa (Piper) se čuje na zvučniku Pi-ja (ako je priključen) ili barem API vrati WAV.
- [ ] Simulator na Pi-ju: `http://127.0.0.1:8770/sim` (browser na Pi-ju) — tekst/mikrofon.
- [ ] Sa telefona/računara u LAN-u: `http://<IP-Pi-ja>:8770/companion?token=...` radi;
      `http://<IP-Pi-ja>:8770/setup` je 403.
- [ ] Robot se povezuje na `ws://<IP-Pi-ja>:8770/ws` (prođi ESP32 sekciju sa Pi-jem kao hostom).
- [ ] Ponovo pokreni Pi (`sudo reboot`) → servis se sam podigao, llama-server radi, robot/telefon
      mogu da se povežu bez ručnog starta.
- [ ] `journalctl --user -u remi-os.service -n 50` — bez grešaka.
- [ ] Deinstalacija servisa + provera da podaci ostaju.

### 3b. Bookworm fallback (32-bit nije podržan)
- [ ] Na RPi OS **Bookworm** (glibc 2.36): arm64 tarball **neće** pokrenuti ugrađeni
      `llama-server` (traži glibc ≥ 2.38) — očekivano; dokumentovano.
- [ ] Alternativa: `bash remi-os/installer/linux-rpi/install.sh` (Python 3.11+; venv + systemd
      unit) → wizard radi (Piper glas), LLM prebaci na Ollama/remote (ili podigni na Trixie).

## 4. ESP32 firmware + pravi robot

- [ ] Na računaru (Chrome/Edge, desktop) otvori flešer: `https://<domen>/flash/` **ili** lokalno
      `cd site && python -m http.server 8787` → `http://localhost:8787/flash/` (HTTPS ili
      localhost su obavezni za WebSerial).
- [ ] Poveži robot USB-C **data** kablom; u Chrome/Edge izaberi uređaj; klik „Install Remi
      firmware“ → flešovanje završava bez greške; uređaj se restartuje.
- [ ] Robot bez Wi-Fi diže mrežu **Remi-Setup** (šifra `remi1234`); telefon se povezuje na nju.
- [ ] Wizard (korak 5) → profil „Remi robot“ → skeniraj QR telefonom na `Remi-Setup` mreži →
      otvara se `http://192.168.4.1/` sa popunjenim host/port/token; izaberi Wi-Fi mrežu, upiši
      lozinku, „Sačuvaj i poveži“ → robot se restartuje.
- [ ] Robot se povezuje na Remi OS (`/panel` → povezani roboti: 1; WebSocket konekcija u logu).
- [ ] Na robotu:
  - [ ] lice prikazuje idle; probudi ga glasom **„Hej Remi“** (kratko pitanje) → odgovor stiže
        kao audio, lice menja emociju (npr. happy/sad prema `<emote:...>`);
  - [ ] BOOT dugme (push-to-talk): drži, govori, pusti → odgovor bez wake reči;
  - [ ] „Hej Remi“ bez pitanja → pozdrav; bez wake reči → ignoriše i vrati idle;
  - [ ] prekratak VAD segment (wake_cancel) → ne šalje ništa;
  - [ ] reset razgovora (ako je dostupno u UI-ju) briše istoriju;
  - [ ] zvuk je jasan (Piper), bez prekida; kašnjenje je prihvatljivo (zabeleži ~ sekunde);
  - [ ] ako si dodao pokret: „kreni napred“ → `<move:forward:800>` radi (i HC-SR04 zaštita staje).
- [ ] Stabilnost: 10+ pitanja zaredom, bez prekida WS veze; robot preživi restart ruterа i
      ponovo se poveže (ako je tako konfigurisano) ili ga ponovo upari QR-om.
- [ ] Firewall test (Windows): robot se povezuje sa drugog uređaja u LAN-u dok je firewall
      uključen (pravilo „Remi OS (robot)“ postoji). Privremeno ga isključi → veza ne radi (da
      potvrdiš da pravilo zaista igra ulogu) pa ga vrati.
- [ ] mDNS (opciono): sa računara na kome OS podržava mDNS `ping remi.local` / `http://remi.local:8770/health`;
      na Windowsu može tražiti Bonjour; na ESP32 firmware za sada koristi IP iz QR-a.
- [ ] **Gotov robot / drugi firmware (OpenAI Base URL):** u wizardu izaberi profil „Gotov robot“,
      u robotu upiši `http://<IP-računara>:8770/v1` + token; proveri da odgovara (i da
      `/v1/models` radi). Ako firmware traži Whisper/TTS API: `/v1/audio/transcriptions` i
      `/v1/audio/speech` sa istim tokenom.

## 5. Kriterijumi za prolaz (release gate)

**Blokira release ako padne:**
- SmartScreen/UAC blokira instalaciju (nema „Run anyway“ puta) ili installer exit ≠ 0;
- wizard ne može da završi sa ugrađenim modelom (download/start/test) na tipičnoj mašini;
- nema zvuka na robotu ili se robot ne povezuje sa Windows mašine kroz firewall;
- flešer ne može da flešuje factory bin na podržani ESP32-S3;
- `/setup`/`/panel`/`/api/setup/*` dostupni sa LAN-a bez loopback-a (osim `/companion` + token);
- Core prestaje da radi bez licencnog ključa (nema mreže/Creem).

**Poznati, prihvaćeni limiti (dokumentovati u release notes, nisu blocker):**
- Windows instalater nije potpisan → SmartScreen „More info → Run anyway“;
- RPi arm64 tarball traži Trixie (glibc ≥ 2.38); Bookworm → `install.sh` + Ollama/remote;
- 32-bit ARM nije podržan; macOS instalater i native iOS app nisu u ovom release-u;
- Xiaozhi/StackChan specifični adapteri nisu implementirani (OpenAI Base URL radi);
- UI je trenutno na engleskom/srpskom prema `config.language` (podrazumevano EN);
- dečji glas/robot govori srpski (Piper srpski glas; persona na srpskom).

## 6. Šablon za prijavu problema

```
Datum:
OS / verzija (npr. Windows 11 23H2, RPi OS Trixie 64-bit, macOS…):
Hardver (RAM/GPU/model robota/ESP32 ploča):
Remi OS verzija / commit:
Koraci reprodukcije:
  1.
  2.
Očekivano:
Viđeno:
Logovi (bez tokena/ključeva!): %LOCALAPPDATA%\RemiOS\logs\remi-os.log (Win),
  ~/.local/share/remi-os/logs/remi-os.log (Linux/RPi), llama-server.log, selftest.log
Screenshot / video (ako pomaže):
```

## 7. Gde se beleži rezultat

- Za svaki release: kopiraj ovaj checklist u issue „Release test vX“ i popuni; blokirajuće
  stavke idu u release notes; poznati limiti u „Known limitations“.
