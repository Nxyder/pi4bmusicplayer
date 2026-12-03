#!/bin/bash
set -e

echo "1. Benodigde pakketten installeren..."
sudo apt-get update
sudo apt-get install -y python3 mpg123 bluez

echo "2. Uitvoerrechten geven aan player.py..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "$SCRIPT_DIR/player.py"

echo "3. Systemd service aanmaken voor autonoom draaien..."
SERVICE_FILE="/etc/systemd/system/bt-auto-player.service"

sudo bash -c "cat > $SERVICE_FILE" <<EOF
[Unit]
Description=Autonome Bluetooth Audio Player (Philips TAH2500)
After=network-online.target bluetooth.service sound.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
Environment="XDG_RUNTIME_DIR=/run/user/$(id -u)"
ExecStart=/usr/bin/python3 $SCRIPT_DIR/player.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

echo "4. Service inschakelen en starten..."
sudo systemctl daemon-reload
sudo systemctl enable bt-auto-player.service
sudo systemctl restart bt-auto-player.service

# Zorg dat user-services (zoals PipeWire audio) actief blijven zonder ingelogde sessie
sudo loginctl enable-linger $USER

echo "Klaar! De service draait nu op de achtergrond."
echo "Bekijk de live logs met: journalctl -u bt-auto-player.service -f"
