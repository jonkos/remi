#!/usr/bin/env bash
# Remi OS - Linux build (PyInstaller onedir + llama-server + ffmpeg + Piper glas -> tar.gz).
# Podrzano: Linux x64 (x86_64) i arm64 (aarch64, npr. Raspberry Pi 4/5 64-bit).
#
#   bash installer/linux/build.sh
#   bash installer/linux/build.sh --venv .venv --skip-venv
#
# Rezultat: dist/RemiOS/ (portable app) i dist-installer/RemiOS-linux-<arch>.tar.gz
# Napomena: PyInstaller ne ume da cross-kompajlira - build za arm64 mora da se vrti na arm64.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"           # remi-os/
VENV="${REMI_OS_BUILD_VENV:-$APP_DIR/.venv-linux}"
SKIP_VENV=0
SKIP_FETCH=0

while [ $# -gt 0 ]; do
  case "$1" in
    --skip-venv) SKIP_VENV=1; shift ;;
    --skip-fetch) SKIP_FETCH=1; shift ;;
    --venv)
      if [ $# -lt 2 ]; then echo "Nedostaje putanja za --venv" >&2; exit 2; fi
      VENV="$2"; shift 2 ;;
    -h|--help)
      echo "Upotreba: $0 [--skip-venv] [--skip-fetch] [--venv DIR]"
      echo "  --skip-venv   ne pravi/instalira venv (koristi postojeci: --venv ili REMI_OS_BUILD_VENV)"
      echo "  --skip-fetch  ne skida eksterne alate (llama-server, ffmpeg, Piper glas)"
      exit 0 ;;
    *)
      echo "Nepoznat argument: $1 (vidi --help)" >&2
      exit 2 ;;
  esac
done

MACHINE="${REMI_OS_ARCH:-$(uname -m)}"
case "$MACHINE" in
  x86_64|amd64) PLATFORM="linux"; ARCH_NAME="x64" ;;
  aarch64|arm64) PLATFORM="linux-arm64"; ARCH_NAME="arm64" ;;
  *)
    echo "Nepodrzana arhitektura: $MACHINE (podrzano: x86_64, aarch64)." >&2
    exit 1 ;;
esac

PY="$VENV/bin/python"
if [ "$SKIP_VENV" = "0" ]; then
  if [ ! -x "$PY" ]; then
    echo "Pravim venv: $VENV"
    python3 -m venv "$VENV"
  fi
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -e "$APP_DIR[stt,tts,dev]" pyinstaller
fi
if [ ! -x "$PY" ]; then
  echo "Nema Pythona u venv-u: $PY (pokreni bez --skip-venv ili prosledi --venv)" >&2
  exit 1
fi

if [ "$SKIP_FETCH" = "0" ]; then
  echo "Preuzimam eksterne alate za $PLATFORM (llama-server, ffmpeg, Piper glas)..."
  "$PY" "$APP_DIR/packaging/fetch_assets.py" --platform "$PLATFORM"
fi

echo "PyInstaller..."
cd "$APP_DIR"
"$PY" -m PyInstaller --noconfirm --clean installer/windows/remios.spec \
  --distpath "$APP_DIR/dist" --workpath "$APP_DIR/build/pyi"

DIST_APP="$APP_DIR/dist/RemiOS"
ASSETS="$APP_DIR/packaging/assets/$PLATFORM"
mkdir -p "$DIST_APP/bin" "$DIST_APP/voices/piper"

if [ -f "$ASSETS/llama/cpu/llama-server" ]; then
  cp -a "$ASSETS/llama/cpu/." "$DIST_APP/bin/"
  chmod +x "$DIST_APP/bin/llama-server"
  echo "llama-server + biblioteke -> bin/"
else
  echo "GRESKA: nema $ASSETS/llama/cpu/llama-server (pokreni fetch_assets.py)" >&2
  exit 1
fi

if [ -f "$ASSETS/ffmpeg/ffmpeg" ]; then
  cp -a "$ASSETS/ffmpeg/ffmpeg" "$DIST_APP/bin/ffmpeg"
  chmod +x "$DIST_APP/bin/ffmpeg"
  echo "ffmpeg -> bin/"
else
  echo "GRESKA: nema $ASSETS/ffmpeg/ffmpeg (pokreni fetch_assets.py)" >&2
  exit 1
fi

VOICES="sr_RS-serbski_institut-medium en_US-amy-medium es_ES-davefx-medium"
for V in $VOICES; do
  if [ ! -f "$ASSETS/voices/piper/$V.onnx" ]; then
    echo "GRESKA: nema $ASSETS/voices/piper/$V.onnx (pokreni fetch_assets.py)" >&2
    exit 1
  fi
done
cp -a "$ASSETS/voices/piper/." "$DIST_APP/voices/piper/"
echo "Piper glasovi (sr/en/es) -> voices/piper/"

cp -a "$SCRIPT_DIR/install-service.sh" "$DIST_APP/install-service.sh"
chmod +x "$DIST_APP/install-service.sh"

cat > "$DIST_APP/README.txt" <<'EOF'
Remi OS - portable Linux paket
==============================

Nije potreban Python, ni pip, ni internet za pokretanje (model se skida kroz wizard).

1) Raspakuj i pokreni:
     tar xzf RemiOS-linux-<arch>.tar.gz
     ./RemiOS/RemiOS selftest          # provera (moduli, glas, alati)
     ./RemiOS/RemiOS serve --host 0.0.0.0 --no-browser
   Setup wizard: http://127.0.0.1:8770/setup

2) Ili instaliraj kao systemd user servis (pokrece se u pozadini):
     ./RemiOS/install-service.sh
   Status:  systemctl --user status remi-os.service
   Logovi:  journalctl --user -u remi-os.service -f
   Podaci:  ~/.local/share/remi-os (override: REMI_OS_HOME)

3) Za rad bez prijave korisnika: loginctl enable-linger "$USER"

Napomene:
- U paketu su llama-server (ugradjeni LLM backend), ffmpeg (mp3/resample) i Piper glasovi (srpski, engleski, španski).
- Model (GGUF) i STT model se preuzimaju kroz setup wizard (prvi put treba internet).
- arm64 paket i ukljuceni llama-server zahtevaju glibc >= 2.38 (Raspberry Pi OS Trixie /
  Ubuntu 24.04+); x64 llama-server radi na glibc >= 2.34 (Debian 12 Bookworm / Ubuntu 22.04+).
- Na starijem RPi OS (Bookworm) koristi installer/linux-rpi/install.sh iz repozitorijuma.
EOF

OUT_DIR="$APP_DIR/dist-installer"
mkdir -p "$OUT_DIR"
TAR="$OUT_DIR/RemiOS-linux-$ARCH_NAME.tar.gz"
echo "Pravim tarball: $TAR"
tar -C "$APP_DIR/dist" -czf "$TAR" RemiOS
sha256sum "$TAR" | tee "$TAR.sha256"
echo ""
echo "Gotovo: $TAR"
