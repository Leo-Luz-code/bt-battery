#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXT_UUID="bt-battery-monitor@local"
EXT_SRC="$PROJECT_DIR/gnome-extension/$EXT_UUID"
EXT_DEST_DIR="$HOME/.local/share/gnome-shell/extensions"
EXT_DEST="$EXT_DEST_DIR/$EXT_UUID"
BIN_DIR="$HOME/.local/bin"
BIN_LINK="$BIN_DIR/bt-battery"

check_deps() {
    local missing=()

    if ! command -v python3 >/dev/null 2>&1; then
        missing+=("python3")
    else
        if ! python3 -c "import dbus" >/dev/null 2>&1; then
            missing+=("python3-dbus")
        fi
        if ! python3 -c "import gi" >/dev/null 2>&1; then
            missing+=("python3-gi")
        fi
    fi

    if ! command -v glib-compile-schemas >/dev/null 2>&1; then
        missing+=("libglib2.0-bin")
    fi

    if [ "${#missing[@]}" -gt 0 ]; then
        echo "Erro: dependências ausentes: ${missing[*]}"
        echo "No Ubuntu/Debian, instale com:"
        echo "  sudo apt update && sudo apt install -y ${missing[*]}"
        exit 1
    fi
}

check_deps

mkdir -p "$EXT_DEST_DIR" "$BIN_DIR"

# Compila os schemas GSettings da extensão
glib-compile-schemas "$EXT_SRC/schemas"
echo "Schemas GSettings compilados."

# Instala (symlink) a extensão do GNOME Shell
rm -rf "$EXT_DEST"
ln -s "$EXT_SRC" "$EXT_DEST"
echo "Extensão vinculada em: $EXT_DEST"

# Cria comando bt-battery em ~/.local/bin
cat > "$BIN_LINK" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$PROJECT_DIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m bt_battery "\$@"
EOF
chmod +x "$BIN_LINK"
echo "CLI instalada em: $BIN_LINK"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    echo "Dica: adicione $BIN_DIR ao seu PATH para usar 'bt-battery' direto no terminal."
fi

if command -v gnome-extensions >/dev/null 2>&1; then
    if gnome-extensions enable "$EXT_UUID" 2>/dev/null; then
        echo "Extensão '$EXT_UUID' habilitada!"
    else
        echo "Aviso: 'gnome-extensions enable $EXT_UUID' ainda não encontrou a extensão na sessão atual."
        echo "No Wayland, encerre a sessão (logout) e entre novamente para o GNOME Shell carregar a nova extensão, depois execute:"
        echo "  gnome-extensions enable $EXT_UUID"
    fi
fi
