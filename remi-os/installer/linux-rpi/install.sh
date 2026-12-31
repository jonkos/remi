#!/usr/bin/env bash
# Remi OS za Raspberry Pi / Linux (eksperimentalno).
# Instalira paket u venv, pravi systemd user servis i pali ga.
#
#   bash installer/linux-rpi/install.sh
#   bash installer/linux-rpi/install.sh --no-systemd   # venv + paket + unit fajl, bez systemctl (CI/test)
#   REMI_OS_DATA=~/.local/share/remi-os bash installer/linux-rpi/install.sh
#
# Napomene:
# - Radi kao obican korisnik (NE kao root); za systemd --user.
# - Za rad bez prijave: loginctl enable-linger "$USER"
# - Model (GGUF) se ne skida ovde; bira se kroz setup wizard:
#   http://127.0.0.1:8770/setup
# - RPi image (gotov .img) je planiran kasnije; ovo je developerska instalacija.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"           # remi-os/
DATA_DIR="${REMI_OS_DATA:-$HOME/.local/share/remi-os}"
VENV="$DATA_DIR/venv"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/remi-os.service"
NO_SYSTEMD=0

for arg in "$@"; do
  case "$arg" in
    --no-systemd) NO_SYSTEMD=1 ;;
    -h|--help)
      echo "Upotreba: $0 [--no-systemd]"
      echo "  --no-systemd  ne dira systemd --user (venv, paket i unit fajl se i dalje prave)"
      exit 0
      ;;
    *)
      echo "Nepoznat argument: $arg (vidi --help)" >&2
      exit 2
      ;;
  esac
done

if [ "$(id -u)" -eq 0 ]; then
  echo "Nemoj kao root - pokreni kao obican korisnik (sudo je samo za apt pakete ako ih trazis)." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Treba python3 (>=3.11). Na Raspberry Pi OS: sudo apt install python3 python3-venv python3-pip" >&2
  exit 1
fi

mkdir -p "$DATA_DIR"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install "$APP_DIR[stt,tts]"

mkdir -p "$UNIT_DIR"
cat > "$UNIT" <<EOF
[Unit]
Description=Remi OS (lokalni mozak za robota)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=REMI_OS_HOME=$DATA_DIR
ExecStart=$VENV/bin/remi-os serve --host 0.0.0.0 --no-browser
Restart=on-failure
RestartSec=3
# Blazi sandbox: proces ne vidi sistemske tajne; podaci su u DATA_DIR
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
EOF

if [ "$NO_SYSTEMD" = "0" ]; then
  systemctl --user daemon-reload
  systemctl --user enable remi-os.service
  systemctl --user restart remi-os.service
else
  echo "Preskocen systemd (--no-systemd); unit fajl je napisan u: $UNIT"
fi

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo ""
if [ "$NO_SYSTEMD" = "0" ]; then
  echo "Remi OS je pokrenut (systemd user servis remi-os.service)."
else
  echo "Remi OS je instaliran (systemd nije pokrenut, --no-systemd)."
  echo "  Rucno pokretanje: REMI_OS_HOME=$DATA_DIR $VENV/bin/remi-os serve --host 0.0.0.0 --no-browser"
fi
echo "  Setup wizard (otvori na Pi-ju): http://127.0.0.1:8770/setup"
echo "  Robot/Racunar u LAN-u:          ws://${IP:-<IP>}:8770/ws (token iz wizard-a)"
echo "  Roditeljski panel na telefonu:  QR u wizard-u (\"/companion?token=...\")"
echo "  Status:        systemctl --user status remi-os.service"
echo "  Logovi:        journalctl --user -u remi-os.service -f"
echo "  Podaci:        $DATA_DIR"
echo ""
echo "Za rad bez prijave korisnika: loginctl enable-linger $USER"
