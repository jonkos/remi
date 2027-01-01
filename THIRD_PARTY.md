# Third-party components, licenses and attribution

This repository is MIT-licensed (see `LICENSE`). It also contains or depends on third-party
components with their own licenses. This file is an attribution/pointer list, not legal advice;
verify licenses yourself before distributing binaries or using content commercially.

## Firmware (`firmware/`)

| Component | License | Notes |
|---|---|---|
| LVGL 8.3.11 | MIT | https://github.com/lvgl/lvgl |
| Links2004 WebSockets (ArduinoWebSockets) 2.7.3 | LGPL-2.1 | https://github.com/Links2004/arduinoWebSockets |
| ArduinoJson 7.x | MIT | https://github.com/bblanchon/ArduinoJson |
| Arduino core for ESP32 / ESP-IDF (pioarduino) | LGPL-2.1 / Apache-2.0 | toolchain/platform, not vendored |
| `esp_lcd_st77916.c` (display panel driver) | Apache-2.0, © 2023 Espressif Systems | SPDX headers in the file |
| Display/touch/I2C/IO-expander/BAT driver files (`Display_ST77916.*`, `LVGL_Driver.*`, `Touch_CST816.*`, `I2C_Driver.*`, `TCA9554PWR.*`, `BAT_Driver.*`) | Adapted from the Waveshare ESP32-S3 1.85C-BOX example and `VolosR/mp3Waveshare185` | Credit to their authors. No explicit license was found in `mp3Waveshare185` when checked (31.12.2026) — verify before redistribution/commercial use, or re-implement the drivers |
| `face.cpp` / `face.h` | MIT (this repository) | Remi-specific LVGL face |

Not vendored in this repo: PlatformIO, `esptool` (used to build the factory image), the ESP-IDF
framework, and the web flasher library `esp-web-tools` (loaded by `site/flash/index.html`).

## Remi OS Python package (`remi-os/`)

Base dependencies (`remi-os/pyproject.toml`), license per package metadata:

| Package | License |
|---|---|
| fastapi | MIT |
| uvicorn | BSD-3-Clause |
| python-dotenv | BSD-3-Clause |
| openai | Apache-2.0 |
| numpy | BSD-3-Clause (bundled notices include 0BSD/MIT/CC0-1.0) |
| httpx | BSD-3-Clause |
| qrcode | BSD-3-Clause |
| zeroconf | LGPL-2.1-or-later |
| python-multipart | Apache-2.0 (form parsing for `/v1/audio/transcriptions`) |
| fastapi / starlette / pydantic transitive deps | MIT / BSD / MIT |

Optional extras (`pip install -e ".[stt,tts]"`):

| Package | License | Notes |
|---|---|---|
| faster-whisper | MIT | STT |
| ctranslate2 | MIT | inference runtime |
| onnxruntime | MIT | used by Piper / faster-whisper ecosystem |
| av | BSD-3-Clause | media I/O |
| tokenizers | Apache-2.0 | |
| huggingface-hub | Apache-2.0 | model downloads |
| **piper-tts** (package `piper_tts`, 1.9.x, from OHF-voice/piper1-gpl) | **GPL-3.0-or-later** | ⚠️ Unlike the original MIT `rhasspy/piper` C++ project, the current Python package metadata declares GPL-3.0-or-later. It is an *optional* dependency not vendored here; check obligations before bundling it into closed-source/commercial builds |
| `piper` (older package name) | check version | legacy compatibility fallback |

Build tools (used to build installers, not redistributed as source):

| Tool | License |
|---|---|
| PyInstaller | GPL-2.0-or-later with special exception allowing distribution of built non-free apps |
| Inno Setup | Inno Setup License (BSD-like) |
| pytest | MIT |

External binaries downloaded by `remi-os/packaging/fetch_assets.py` (not stored in this repo;
pinned by URL + SHA-256 in `remi-os/packaging/manifest.json`):

| Asset | License |
|---|---|
| llama.cpp `llama-server` (b13850, Windows x64 CPU/Vulkan/CUDA builds, Linux x64/arm64 CPU builds) | MIT |
| FFmpeg 8.1.4 builds (BtbN, LGPL variant: Windows x64, Linux x64/arm64) | LGPL (as built) |
| Piper voice `sr_RS-serbski_institut-medium` | See `MODEL_CARD` in `rhasspy/piper-voices`; not included here |
| Piper voice `en_US-amy-medium` | See `MODEL_CARD` in `rhasspy/piper-voices` (mimic3-voices); not included here |
| Piper voice `es_ES-davefx-medium` | CC0 dataset per `MODEL_CARD` in `rhasspy/piper-voices`; not included here |
| Piper voice `de_DE-thorsten-high` | CC0 per `MODEL_CARD` in `rhasspy/piper-voices`; not included here (downloaded by the wizard) |
| Piper voice `fr_FR-siwis-medium` | CC-BY 4.0 per `MODEL_CARD` in `rhasspy/piper-voices`; not included here (downloaded by the wizard) |

## Models and voices (not in this repository)

- **Qwen3 GGUF models** referenced by the catalog: Apache-2.0 (per model card);
  download links and SHA-256 are in `remi-os/remi_os/llm/catalog.py`.
- **Piper voices** (`rhasspy/piper-voices`): the packages bundle Serbian, English and Spanish
  voices (`sr_RS-serbski_institut-medium`, `en_US-amy-medium`, `es_ES-davefx-medium`); German
  (`de_DE-thorsten-high`) and French (`fr_FR-siwis-medium`) voices are downloaded by the wizard.
  Check each voice's `MODEL_CARD` for license and attribution; do not assume MIT.
- **Remi-specific voice samples and internal notes** are not part of this repository.

## Other

- `server/` is the legacy Remi server, kept for reference; it has the same MIT license as the
  rest of the repository and the same third-party dependencies where used.
- `cad/` files were created for this project (MIT). They reference third-party models only in
  the `preview`/assembly scenes (e.g. NEMA17 stepper geometry); check those if redistributing.
- `site/flash/remi185-factory.bin` is a prebuilt image of `firmware/` (MIT together with the
  components listed above).
- `site/index.html` uses no external scripts; `site/flash/index.html` loads `esp-web-tools`
  from unpkg (MIT, its own license applies).
