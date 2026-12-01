#!/usr/bin/env bash
set -euo pipefail

EXT_UUID="bt-battery-monitor@local"
EXT_DEST="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"
BIN_LINK="$HOME/.local/bin/bt-battery"

if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now bt-battery.service 2>/dev/null || true
fi
rm -f "$HOME/.config/systemd/user/bt-battery.service"

if command -v gnome-extensions >/dev/null 2>&1; then
    gnome-extensions disable "$EXT_UUID" 2>/dev/null || true
fi

if [ -L "$EXT_DEST" ] || [ -d "$EXT_DEST" ]; then
    rm -rf "$EXT_DEST"
    echo "Extensão removida: $EXT_DEST"
fi

if [ -f "$BIN_LINK" ] || [ -L "$BIN_LINK" ]; then
    rm -f "$BIN_LINK"
    echo "CLI removida: $BIN_LINK"
fi
