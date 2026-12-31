#!/usr/bin/env bash
# Remi OS - systemd user servis iz raspakovanog portable paketa (bez Pythona).
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXE="$DIR/RemiOS"
if [ ! -x "$EXE" ]; then
  echo "Nema izvrsnog fajla: $EXE" >&2
  exit 1
fi
if [ "$(id -u)" -eq 0 ]; then
  echo "Nemoj kao root - pokreni kao obican korisnik (systemd --user)." >&2
  exit 1
fi

DATA_DIR="${REMI_OS_DATA:-$HOME/.local/share/remi-os}"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/remi-os.service"
mkdir -p "$UNIT_DIR" "$DATA_DIR"

cat > "$UNIT" <<EOF
[Unit]
Description=Remi OS (lokalni mozak za robota)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Environment=REMI_OS_HOME=$DATA_DIR
ExecStart=$EXE serve --host 0.0.0.0 --no-browser
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable remi-os.service
systemctl --user restart remi-os.service

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo "Remi OS je pokrenut (systemd user servis remi-os.service)."
echo "  Setup wizard (otvori na ovom racunaru): http://127.0.0.1:8770/setup"
echo "  Robot/racunar u LAN-u:                  ws://${IP:-<IP>}:8770/ws (token iz wizard-a)"
echo "  Roditeljski panel na telefonu:          QR u wizard-u (\"/companion?token=...\")"
echo "  Status:   systemctl --user status remi-os.service"
echo "  Logovi:   journalctl --user -u remi-os.service -f"
echo "  Podaci:   $DATA_DIR"
echo ""
echo "Za rad bez prijave korisnika: loginctl enable-linger $USER"
