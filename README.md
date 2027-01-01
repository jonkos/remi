# Remi — open robot companion for kids

**Remi** is an open-source local AI robot companion:

- **Remi robot** — an ESP32-S3 robot with a round screen face, microphone, speaker and two
  stepper-driven wheels (`firmware/`, `cad/`).
- **Remi OS** — a small local "brain" that runs on a Windows / Linux / Raspberry Pi computer
  and connects the robot to a local LLM (llama.cpp, Ollama, LM Studio, or any
  OpenAI-compatible server). Speech recognition (faster-whisper), speech synthesis (Piper),
  memory, parental controls and a browser setup wizard stay on your machine. No account, no
  cloud required (`remi-os/`).

> **Status:** early developer preview (v0.1). APIs, firmware and docs may change.
> Project documentation is currently mostly in Serbian (`docs/`); English summaries are in
> each README.
>
> **Install:** [`docs/INSTALL.md`](docs/INSTALL.md) (English) — step-by-step setup for Windows,
> Linux and Raspberry Pi. Prebuilt packages are in GitHub Release
> [`v0.1.4-preview`](https://github.com/jonkos/remi/releases/tag/v0.1.4-preview).

## Repository layout

| Path | What it is |
|---|---|
| `remi-os/` | Remi OS — Python package with setup wizard, parent panel, LLM backend manager, STT/TTS, WebSocket protocol for robots, OpenAI-compatible `/v1` proxy, Windows/Linux/Raspberry Pi installers, tests |
| `firmware/` | ESP32-S3 firmware for the Waveshare 1.85C-BOX (LVGL face, I2S mic, PCM5101 audio, steppers, HC-SR04, Wi-Fi portal, OTA) + factory build script for browser flashing |
| `cad/` | Parametric 3D models (Sculta-Pipe) and printable STL files for the robot base (v1 and v2) |
| `site/flash/` | One-click ESP32 firmware flasher (ESP Web Tools) and the factory image |
| `ios/` | `RemiCompanionKit` — Swift package for the future iOS companion app (pairing QR parser, companion API client, Codable models, tests; builds with `swift test` on macOS) |
| `server/` | Legacy single-file Remi server; superseded by `remi-os/`, kept for reference |
| `docs/` | `REMiOS.md` (architecture), `PROTOCOL.md` (robot↔host protocol), `PLATFORMS.md` (platform/hardware support and iOS plan), `IOS.md` (iOS companion/brain handoff), `BOM.md` (bill of materials), `RELEASE_TEST_CHECKLIST.md` (real-device Windows/RPi/ESP32 test checklist) |

**Not included in this repository:** LLM model weights (GGUF), Piper voice files, TTS voice
samples, and internal business/marketing notes. Models and voices are downloaded by the Remi OS
setup wizard or supplied by the user; see [`THIRD_PARTY.md`](THIRD_PARTY.md) for their licenses.

## Quick start — Remi OS on a computer

Requirements: Python 3.11+, internet for the first model download.

```bash
cd remi-os
uv venv && uv pip install -e ".[dev]"     # or: pip install -e ".[dev]"
python -m remi_os serve                    # opens http://127.0.0.1:8770/setup
python -m remi_os doctor                   # hardware / LLM backend diagnostics
python -m remi_os selftest                 # UI files, optional modules, voice, tools
pytest -q                                  # tests
```

- Optional speech extras: `pip install -e ".[stt,tts]"` (faster-whisper + Piper TTS).
- For the built-in LLM backend, put the `llama-server` binary (`llama.cpp`) and `ffmpeg` into
  `remi-os/bin/` (or use Ollama / LM Studio / a remote OpenAI-compatible endpoint).
- The setup wizard downloads a model (Qwen3 GGUF catalog), prepares the STT model, tests the
  brain and voice, and shows a QR code to pair the robot.
- The web UI defaults to **English**; Serbian is available via `config.json`
  (`"language": "sr"`) or `?lang=sr` (the footer of the wizard and panel has an English/Srpski
  switch).
- The **robot language** is separate and chosen in the wizard (step 4): **English** (default for
  new setups), **German**, **Spanish**, **French** or **Serbian**. It sets the persona, Piper
  voice, speech-recognition language and wake word (`Hey Remi` / `Hallo Remi` / `Hola Remi` /
  `Salut Rémi` / `Hej Remi`), and test prompts/memory follow it. The packages include the Serbian,
  English and Spanish voices; the German (`de_DE-thorsten-high`) and French (`fr_FR-siwis-medium`)
  voices, like any missing voice in a plain Python/venv install, are downloaded by the wizard when
  selected. CLI output is still Serbian.
- **Child profiles:** each child has their own memory and recent conversations; the active
  profile is selected in the parent panel (desktop or phone). Core supports **1 profile**;
  **Family Pro** supports up to **4**. Existing `memory.json` data is migrated into the first
  profile automatically, and deleting a profile removes its locally stored conversations.
- The web UI is a PWA (`manifest.webmanifest` + icons). The wizard shows a QR for the **parent
  panel on a phone**: `/companion?token=...` (Safari/Chrome on the same Wi-Fi, add to home
  screen); its LAN API `/api/companion/*` is token-protected, while `/setup`, `/panel` and
  `/api/setup/*` stay loopback-only.
- **No robot yet?** Open the built-in simulator `/sim` (wizard shows the link with the token):
  the same WebSocket protocol as the ESP32 robot — type a message, or use push-to-talk with the
  computer microphone and speaker; a phone on the same Wi-Fi can chat by text. Browser
  microphone access requires `http://127.0.0.1`/localhost or HTTPS.

### Windows installer

Built on a Windows 10/11 machine with Python 3.11+, internet and Inno Setup 6:

```powershell
powershell -ExecutionPolicy Bypass -File remi-os\installer\windows\build.ps1
# -> remi-os\dist\RemiOS\ and remi-os\dist-installer\RemiOS-Setup.exe
```

`build.ps1` creates a venv, installs the package with STT/TTS extras + PyInstaller, downloads
pinned external tools (`remi-os/packaging/manifest.json`), runs PyInstaller (onedir), copies
`llama-server` + `ffmpeg` into `dist\RemiOS\bin\` and the Piper voices (Serbian, English,
Spanish) into `dist\RemiOS\voices\piper\`, then builds the Inno Setup installer (Start-menu/desktop shortcuts,
optional autostart, firewall rule for TCP 8770). The Windows installer is built and smoke-tested in CI
(GitHub Actions `windows-latest`): the frozen `RemiOS.exe selftest` passes (STT/TTS modules,
bundled `ffmpeg.exe`/`llama-server.exe`, Piper TTS synthesis), the installer is uploaded as
the `RemiOS-Setup-windows` artifact, a **silent install/uninstall smoke test** passes
(firewall rule for TCP 8770 added and removed, Start-menu shortcut, installed-app selftest,
clean uninstall), and a **headless browser wizard smoke** runs against the installed server
(wizard with a fake local LLM, robot profile selection, companion QR and `/companion` panel).
A manual GUI install test on a real home network (UAC prompt, SmartScreen, model download in
the wizard, robot over LAN) is still to be done — follow
[`docs/RELEASE_TEST_CHECKLIST.md`](docs/RELEASE_TEST_CHECKLIST.md). See `remi-os/README.md`.

### Raspberry Pi / Linux

```bash
bash remi-os/installer/linux-rpi/install.sh
# systemd --user service `remi-os.service`, data in ~/.local/share/remi-os
```

Use a **64-bit** Raspberry Pi OS (Bookworm or Trixie, Python ≥3.11; Pi 4/5 recommended). CI
verifies that the STT/TTS extras (`faster-whisper>=1.0`, `piper-tts>=1.2.0` and their native
dependencies) resolve as `aarch64` manylinux wheels for Python 3.11. 32-bit armv7 is not supported.
The script checks the architecture and Python version up front and fails with instructions
otherwise. A native arm64 CI job (`ubuntu-24.04-arm`) runs the test suite, the installer with
`--no-systemd` and `selftest`; a run on a real Pi (systemd `--user`) and a ready-made `.img`
are still to come.

**Portable Linux package (no Python required):**

```bash
bash remi-os/installer/linux/build.sh   # on x64 or arm64 Linux
# -> remi-os/dist-installer/RemiOS-linux-x64.tar.gz or RemiOS-linux-arm64.tar.gz
```

The tarball bundles the PyInstaller app, `llama-server` + libraries, `ffmpeg`, the Serbian,
English and Spanish Piper voices and `install-service.sh` (systemd user service). Extract it and run
`./RemiOS/RemiOS selftest`, `./RemiOS/RemiOS serve --host 0.0.0.0 --no-browser` or
`./RemiOS/install-service.sh`. glibc requirements: x64 ≥ 2.34 (Debian 12 / Ubuntu 22.04+),
arm64 ≥ 2.38 (Raspberry Pi OS Trixie / Ubuntu 24.04+). CI builds and smoke-tests both tarballs
(`RemiOS-linux-x64`, `RemiOS-linux-arm64` artifacts); the pinned downloads are listed in
`remi-os/packaging/manifest.json` with SHA-256.

## Firmware and one-click flashing

```bash
cd firmware
pio run                              # build (PlatformIO + pioarduino)
pio run -t upload                    # flash over USB (after setting your build flags)
python scripts/build_factory.py      # factory image -> site/flash/remi185-factory.bin
```

`[env:remi185_factory]` builds with empty Wi-Fi/server defaults; all network settings are entered
through the robot's captive portal (`Remi-Setup`, password `remi1234`). Open
`site/flash/index.html` in Chrome/Edge on a desktop (HTTPS or localhost), connect the robot via
USB and click **Install**. The page uses ESP Web Tools (WebSerial).

Default values in `firmware/platformio.ini` (`REMI_HOST`, `REMI_TOKEN`, `REMI_OTA_PASS`) are
**examples** — change them for your network, or let the Remi-Setup portal store them in NVS.
The firmware's `REMI_WSS_*` remote relay is optional and disabled by default.

### Pairing a robot

In Remi OS wizard (step 5), choose a robot profile:

- **Remi / DIY ESP32-S3** — scan the QR code while your phone is on the robot's `Remi-Setup`
  network; the portal opens with host/port/token pre-filled.
- **OpenAI-compatible robot** — set Base URL to `http://<host>:8770/v1` and the API key/token
  shown in the wizard. Chat (`/v1/chat/completions`, streaming), model list (`/v1/models`) and
  the OpenAI Audio API (`/v1/audio/transcriptions`, `/v1/audio/speech` with `wav`/`pcm`/`mp3`)
  are available behind the same token, backed by the local faster-whisper and Piper.
- **Computer / phone as the robot** — open the `/sim` simulator (wizard gives the link with the
  token); it speaks the same `/ws` protocol, so the robot is not required to try Remi OS.
- **Raspberry Pi as the brain** — run Remi OS directly on the Pi and let the robot connect over
  WebSocket `ws://<host>:8770/ws`.

See `docs/PROTOCOL.md` for the WebSocket protocol and `docs/REMiOS.md` for the architecture.

## Docs

- [`docs/REMiOS.md`](docs/REMiOS.md) — architecture and product plan for Remi OS
- [`docs/PROTOCOL.md`](docs/PROTOCOL.md) — Remi Protocol v1 (WebSocket + OpenAI proxy + pairing)
- [`docs/PLATFORMS.md`](docs/PLATFORMS.md) — supported hosts/robots, iOS plan, "one click" flows
- [`docs/IOS.md`](docs/IOS.md) — iOS companion/brain plan and handoff (Swift kit, M1/M2)
- [`docs/INSTALL.md`](docs/INSTALL.md) — simple installation guide (Windows / Linux / Raspberry Pi)
- [`ios/README.md`](ios/README.md) — `RemiCompanionKit` Swift package (pairing + companion API)
- [`docs/BOM.md`](docs/BOM.md) — bill of materials for the robot hardware
- [`cad/README.md`](cad/README.md), [`cad/v2/README.md`](cad/v2/README.md) — 3D printing notes
- [`firmware/README.md`](firmware/README.md), [`remi-os/README.md`](remi-os/README.md)

## License

Code in this repository is released under the **MIT License** — see [`LICENSE`](LICENSE).
Firmware drivers derived from Waveshare/Espressif examples, third-party libraries and the
optional dependencies keep their own licenses; details are in [`THIRD_PARTY.md`](THIRD_PARTY.md).
Model weights and voices (not included here) are licensed separately; check each model/voice
card before redistributing or using commercially (e.g. Qwen3 is Apache-2.0; the new
`piper-tts` Python package is GPL-3.0-or-later, unlike the older MIT `piper` C++ project).

## Contributing

Issues and pull requests are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md). Please do not
commit secrets, personal data, model weights, voice files or recordings of children.
