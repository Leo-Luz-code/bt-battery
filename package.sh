#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXT_UUID="bt-battery-monitor@local"
EXT_SRC="$PROJECT_DIR/gnome-extension/$EXT_UUID"
OUT_DIR="$PROJECT_DIR/dist"

mkdir -p "$OUT_DIR"

if command -v glib-compile-schemas >/dev/null 2>&1; then
    glib-compile-schemas "$EXT_SRC/schemas"
fi

gnome-extensions pack "$EXT_SRC" \
    --extra-source="$EXT_SRC/stylesheet.css" \
    --schema="$EXT_SRC/schemas/org.gnome.shell.extensions.bt-battery-monitor.gschema.xml" \
    --out-dir="$OUT_DIR" \
    --force

echo "Pacote gerado em: $OUT_DIR/$EXT_UUID.shell-extension.zip"
