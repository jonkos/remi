# Remi OS — jednostavno uputstvo za instalaciju

> Sajt sa ovim uputstvom i demo videom: **https://jonkos.github.io/remi/** (izvor: `site/index.html`).
> Preuzimanja: GitHub Release **`v0.1.0-preview`** (Windows, Linux x64, Raspberry Pi 64-bit).
> Ovo je rani preview (v0.1) — API, paketi i uputstvo se mogu menjati.

Remi OS je **lokalni mozak za dečjeg robota**: prepoznavanje govora (faster-whisper) → lokalni
LLM (ugrađeni llama.cpp / Ollama / LM Studio / drugi OpenAI-kompatibilni server) → srpski glas
(Piper), uz roditeljski režim, panel na telefonu i simulator robota u browseru. Sve ostaje na
tvom računaru — bez oblaka i bez naloga.

## Šta ti treba

- **Računar:** Windows 10/11 x64, Linux x64 ili Raspberry Pi 4/5 (64-bit, 4+ GB RAM).
- **Internet samo prvi put:** wizard preuzme model (GGUF, 1–5 GB) i STT model (~0,5 GB).
  Instalater/paket već sadrži `llama-server`, `ffmpeg` i srpski Piper glas; posle radi offline.
- **Robot nije obavezan:** bez robota probaj **simulator `/sim`** u browseru (tekst, mikrofon i
  zvučnik računara; na telefonu preko LAN-a tekst).

## Windows 10/11

1. Preuzmi [`RemiOS-Setup.exe`](https://github.com/jonkos/remi/releases/download/v0.1.0-preview/RemiOS-Setup.exe) (~229 MB).
2. Pokreni instalater. Ako Windows prikaže SmartScreen („Windows protected your PC“):
   **More info → Run anyway** (instalater još nije potpisan). UAC („Yes“) je potreban da bi
   instalater dodao **firewall pravilo za TCP 8770** (da robot u Wi-Fi mreži može da se poveže)
   i prečice. Instalira se u `%LOCALAPPDATA%\Programs\RemiOS`.
3. Wizard se otvara u browseru na `http://127.0.0.1:8770/setup` (ili prečica „Remi OS“).
4. Prođi wizard (1–5):
   1. pregled računara (predlog modela po RAM/VRAM),
   2. **mozak**: ugrađeni model (wizard preuzme Qwen3 GGUF) ili Ollama / LM Studio / drugi server,
   3. preuzimanje/pokretanje modela ili provera veze,
   4. test mozga i glasa, priprema prepoznavanja govora (STT), saglasnost,
   5. poveži robota (QR za Remi/ESP32, Base URL za OpenAI-kompatibilni robot, RPi) ili otvori
      **simulator**.

Panel za roditelje: `http://127.0.0.1:8770/panel` · podaci: `%LOCALAPPDATA%\RemiOS`
(deinstalacija briše program, ne i podatke) · UI radi samo sa tog računara; robot se autentikuje
tokenom.

## Linux x64

1. Preuzmi [`RemiOS-linux-x64.tar.gz`](https://github.com/jonkos/remi/releases/download/v0.1.0-preview/RemiOS-linux-x64.tar.gz) (~346 MB).
2. Raspakuj i pokreni (bez Pythona):

   ```bash
   tar xzf RemiOS-linux-x64.tar.gz
   cd RemiOS
   ./RemiOS selftest             # provera: moduli, glas, llama-server, ffmpeg
   ./RemiOS/install-service.sh   # systemd user servis (pokreće se u pozadini)
   # ili ručno, bez servisa:
   ./RemiOS/RemiOS serve --host 0.0.0.0 --no-browser
   ```

3. Otvori `http://127.0.0.1:8770/setup` u browseru na tom računaru i prođi wizard kao na Windowsu.
4. Opciono: `loginctl enable-linger $USER` (servis radi i bez prijave); ako imaš ufw:
   `sudo ufw allow 8770/tcp`.

Zahtev: x64 Linux, **glibc ≥ 2.34** (Debian 12 Bookworm / Ubuntu 22.04 i noviji). Stariji sistemi
ili instalacija iz izvora: `bash remi-os/installer/linux-rpi/install.sh` (traži Python 3.11+).

## Raspberry Pi 4/5 (64-bit)

1. Pripremi **64-bit Raspberry Pi OS Trixie** (ili noviji), Pi 4/5 sa 4+ GB RAM. Preuzmi
   [`RemiOS-linux-arm64.tar.gz`](https://github.com/jonkos/remi/releases/download/v0.1.0-preview/RemiOS-linux-arm64.tar.gz) (~300 MB).
2. Na Pi-ju:

   ```bash
   tar xzf RemiOS-linux-arm64.tar.gz
   cd RemiOS
   ./RemiOS selftest
   ./RemiOS/install-service.sh
   loginctl enable-linger $USER   # da radi i bez prijave
   ```

3. Wizard otvori **na samom Pi-ju**: `http://127.0.0.1:8770/setup` (browser na Pi-ju, VNC ili SSH
   tunel). Za panel na telefonu skeniraj QR iz wizarda.
4. Robot poveži na `ws://<IP-Pi-ja>:8770/ws` + token, ili OpenAI-kompatibilni robot na
   `http://<IP-Pi-ja>:8770/v1` + token.

> **Bookworm:** arm64 paket i ugrađeni `llama-server` traže **glibc ≥ 2.38** (RPi OS Trixie /
> Ubuntu 24.04+). Na starijem Bookworm-u koristi
> `bash remi-os/installer/linux-rpi/install.sh` (Python 3.11+, venv) — wizard i glas rade, a za
> model koristi Ollamu ili udaljeni server (ili pređi na Trixie). 32-bit ARM nije podržan.

Preporuka modela: 4 GB RAM → Qwen3 1.7B, 8 GB → Qwen3 4B. Modeli: `~/.local/share/remi-os/models`.

## Bez robota — simulator `/sim`

- Na računaru gde je Remi OS pokrenut otvori `http://127.0.0.1:8770/sim`: kucaj poruku ili
  pritisni **„Drži i govori“** (mikrofon računara → 16 kHz PCM, odgovor kroz zvučnik).
- Na telefonu (ista Wi-Fi): `http://<IP-računara>:8770/sim?token=...` (link/token iz wizarda,
  korak 5). Tekst radi odmah; mikrofon na telefonu preko običnog `http://` LAN-a browser blokira
  (traži HTTPS ili localhost) — za glas koristi računar ili robota.
- Isti WebSocket protokol (`/ws`), ista pravila i roditeljski limiti kao na robotu.

## Robot: ESP32 jednim klikom ili gotov robot

- **Novi ESP32-S3 (Waveshare 1.85C-BOX):** u **Chrome/Edge** na računaru otvori
  [`site/flash/`](../site/flash/) (na sajtu: `/remi/flash/`), poveži robot USB-C kablom i klikni
  **Install**. Robot zatim diže **Remi-Setup** mrežu (šifra `remi1234`); u wizardu (korak 5)
  skeniraj QR telefonom na tu mrežu → portal se otvara sa upisanim podacima → izaberi Wi-Fi →
  „Sačuvaj i poveži“.
- **Već imaš Remi robot:** preskoči flešovanje, skeniraj QR iz wizarda na `Remi-Setup` mreži.
- **Gotov robot / drugi firmware sa OpenAI podešavanjem:** u wizardu izaberi profil „Gotov robot
  / firmware sa OpenAI API-jem“ i u robotu upiši `http://<IP-računara>:8770/v1` + token.
- Više detalja: [`PLATFORMS.md`](PLATFORMS.md), [`PROTOCOL.md`](PROTOCOL.md), [`REMiOS.md`](REMiOS.md).

## Provera preuzimanja

`SHA256SUMS.txt` je u Release-u; Windows `Get-FileHash .\RemiOS-Setup.exe -Algorithm SHA256`,
Linux `sha256sum RemiOS-linux-x64.tar.gz`. Vrednosti su u `site/index.html` (FAQ → „Provera
preuzimanja“).

## Česta pitanja / problemi

- **Robot ne vidi računar:** proveri da su na istoj Wi-Fi mreži i da je firewall pravilo za TCP
  8770 dodato (Windows instalater ga dodaje; na Linuxu `sudo ufw allow 8770/tcp` ako koristiš ufw).
- **TTS ne radi:** proveri glas u `voices/piper` (u paketu je srpski glas) i `ffmpeg`; `./RemiOS
  selftest` ispisuje šta nedostaje.
- **Lančani model je spor na CPU:** normalno za 4B/8B bez GPU; izaberi manji model ili Ollamu /
  udaljeni server.
- **SmartScreen/UAC:** instalater nije potpisan; „More info → Run anyway“; UAC je za firewall
  pravilo.
- **Gde su podaci:** Windows `%LOCALAPPDATA%\RemiOS`; Linux/RPi `~/.local/share/remi-os`
  (podaci ostaju posle deinstalacije; obriši ručno ako želiš).
- **Podrška za macOS/iOS:** panel i simulator rade u Safari/Chrome-u (PWA); Swift paket za buduću
  iOS companion aplikaciju je u `ios/RemiCompanionKit`; native iOS brain i macOS instalater su u
  planu (`docs/IOS.md`, `docs/PLATFORMS.md`).
