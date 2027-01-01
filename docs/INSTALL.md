# Remi OS — installation guide

Remi OS is the local "brain" for the Remi robot: speech-to-text (faster-whisper), a local LLM
(built-in llama.cpp, Ollama, LM Studio or any OpenAI-compatible server) and Serbian text-to-speech
(Piper), with a browser setup wizard, a parent panel, a phone companion view and a browser robot
simulator (`/sim`). Everything runs on your own computer — no account, no cloud.

Prebuilt packages are attached to the GitHub Release
[`v0.1.3-preview`](https://github.com/jonkos/remi/releases/tag/v0.1.3-preview)
(`SHA256SUMS.txt` is there too). This is an early preview (v0.1); APIs and packages may change.

## Requirements

- **Windows 10/11 x64**, **Linux x64**, or **Raspberry Pi 4/5 (64-bit, 4+ GB RAM)**.
- **Internet only for the first setup**: the wizard downloads the LLM model (1–5 GB) and the
  speech-recognition model (~0.5 GB). The installer/package already contains `llama-server`,
  `ffmpeg` and the Serbian Piper voice; after setup it works offline.
- **A robot is optional**: without one, use the browser simulator `/sim` (text, or microphone and
  speaker on the computer; a phone on the same Wi-Fi can chat by text).

## Windows 10/11

1. Download
   [`RemiOS-Setup.exe`](https://github.com/jonkos/remi/releases/download/v0.1.3-preview/RemiOS-Setup.exe)
   (~229 MB).
2. Run it. The installer is not code-signed yet, so Windows SmartScreen may show
   "Windows protected your PC": click **More info → Run anyway**. Accept the UAC prompt — the
   installer needs administrator rights only to add a firewall rule for TCP 8770 (so the robot on
   your Wi-Fi can reach the computer) and create shortcuts. It installs per-user into
   `%LOCALAPPDATA%\Programs\RemiOS`.
3. The setup wizard opens in your browser at `http://127.0.0.1:8770/setup` (or start it from the
   "Remi OS" shortcut).
4. Follow the wizard (steps 1–5):
   1. computer overview (model suggestion based on RAM/VRAM),
   2. **brain**: built-in model (the wizard downloads a Qwen3 GGUF) or Ollama / LM Studio / another
      OpenAI-compatible server,
   3. download/start the model, or test the connection,
   4. test the brain and voice, optionally prepare speech recognition (STT model), accept the
      parental notice,
   5. connect a robot (QR for Remi/ESP32, Base URL for an OpenAI-compatible robot, Raspberry Pi) or
      open the simulator.

Parent panel: `http://127.0.0.1:8770/panel`. Data: `%LOCALAPPDATA%\RemiOS` (uninstall removes the
program, not your data). The management UI is reachable only from the local computer; robots
authenticate with the server token.

## Linux x64

1. Download
   [`RemiOS-linux-x64.tar.gz`](https://github.com/jonkos/remi/releases/download/v0.1.3-preview/RemiOS-linux-x64.tar.gz)
   (~346 MB).
2. Extract and run (no Python needed):

   ```bash
   tar xzf RemiOS-linux-x64.tar.gz
   cd RemiOS
   ./RemiOS selftest             # checks modules, voice, llama-server, ffmpeg
   ./RemiOS/install-service.sh   # systemd user service (runs in the background)
   # or run manually without a service:
   ./RemiOS/RemiOS serve --host 0.0.0.0 --no-browser
   ```

3. Open `http://127.0.0.1:8770/setup` in a browser on that computer and follow the wizard.
4. Optional: `loginctl enable-linger $USER` (keep the service running without a login); if you use
   ufw: `sudo ufw allow 8770/tcp`.

Requirement: x64 Linux, **glibc ≥ 2.34** (Debian 12 Bookworm / Ubuntu 22.04 or newer). For older
systems or installing from source: `bash remi-os/installer/linux-rpi/install.sh` (needs Python
3.11+).

## Raspberry Pi 4/5 (64-bit)

1. Use **64-bit Raspberry Pi OS Trixie** (or newer) on a Pi 4/5 with 4+ GB RAM. Download
   [`RemiOS-linux-arm64.tar.gz`](https://github.com/jonkos/remi/releases/download/v0.1.3-preview/RemiOS-linux-arm64.tar.gz)
   (~300 MB).
2. On the Pi:

   ```bash
   tar xzf RemiOS-linux-arm64.tar.gz
   cd RemiOS
   ./RemiOS selftest
   ./RemiOS/install-service.sh
   loginctl enable-linger $USER   # keep running without a login
   ```

3. Open the wizard **on the Pi itself**: `http://127.0.0.1:8770/setup` (browser on the Pi, VNC or
   an SSH tunnel). Scan the QR code from the wizard for the phone parent panel.
4. Connect the robot to `ws://<Pi-IP>:8770/ws` + token, or an OpenAI-compatible robot to
   `http://<Pi-IP>:8770/v1` + token.

**Bookworm note:** the arm64 package and bundled `llama-server` require **glibc ≥ 2.38** (RPi OS
Trixie / Ubuntu 24.04+). On older Bookworm, use
`bash remi-os/installer/linux-rpi/install.sh` (Python 3.11+, venv); the wizard and voice work, and
for the LLM use Ollama or a remote server (or upgrade to Trixie). 32-bit ARM is not supported.
Suggested models: 4 GB RAM → Qwen3 1.7B, 8 GB → Qwen3 4B. Models are stored in
`~/.local/share/remi-os/models`.

## No robot yet — browser simulator `/sim`

- On the computer running Remi OS open `http://127.0.0.1:8770/sim`: type a message or press
  "Hold to talk" (computer microphone → 16 kHz PCM; the reply plays on the speaker).
- On a phone (same Wi-Fi): `http://<computer-IP>:8770/sim?token=...` (link and token are in the
  wizard, step 5). Text works immediately; the browser blocks the microphone on plain `http://`
  LAN pages (it needs HTTPS or localhost), so use the computer or a robot for voice.
- Same WebSocket protocol, rules and parental limits as on the robot.

## Robot: one-click ESP32 flashing or an existing robot

- **New ESP32-S3 (Waveshare 1.85C-BOX):** in **Chrome/Edge** on a desktop computer open the
  flasher (`site/flash/` in this repository), connect the robot over USB-C and click **Install**.
  The robot then starts the **Remi-Setup** network (password `remi1234`); in the wizard (step 5)
  scan the QR code with a phone on that network, pick Wi-Fi and click "Save and connect".
- **Existing Remi robot:** skip flashing; just scan the QR code from the wizard on its
  `Remi-Setup` network.
- **Existing robot / firmware with OpenAI settings:** in the wizard choose the "OpenAI-compatible
  robot" profile and enter `http://<computer-IP>:8770/v1` + token in the robot.
- More details: [`PLATFORMS.md`](PLATFORMS.md), [`PROTOCOL.md`](PROTOCOL.md), [`REMiOS.md`](REMiOS.md).

## Verify the download

`SHA256SUMS.txt` is in the release. Windows:
`Get-FileHash .\RemiOS-Setup.exe -Algorithm SHA256`; Linux:
`sha256sum RemiOS-linux-x64.tar.gz`.

## Troubleshooting

- **Robot cannot see the computer:** make sure both are on the same Wi-Fi and that the firewall
  rule for TCP 8770 exists (the Windows installer adds it; on Linux `sudo ufw allow 8770/tcp` if
  ufw is enabled).
- **No voice:** check the voice files in `voices/piper` and `ffmpeg`; `./RemiOS selftest` prints
  what is missing.
- **Slow replies on CPU:** normal for 4B/8B models without a GPU; use a smaller model or Ollama /
  a remote server.
- **SmartScreen / UAC:** the installer is unsigned; use "More info → Run anyway". UAC is only for
  the firewall rule.
- **Where is my data:** Windows `%LOCALAPPDATA%\RemiOS`; Linux/RPi `~/.local/share/remi-os`
  (uninstall keeps your data; delete the folder manually if you want).
- **macOS/iOS:** the parent panel and simulator work in Safari/Chrome (PWA); a Swift package for a
  future iOS companion app is in `ios/RemiCompanionKit`; a native iOS brain and a macOS installer
  are planned ([`IOS.md`](IOS.md), [`PLATFORMS.md`](PLATFORMS.md)).
