#!/usr/bin/env bash
# Linux (GNOME/Wayland), só para desenvolvimento: cria o atalho loengo-dev.desktop para a dock
# mostrar o ícone do Loengo em vez do genérico (a janela de `pnpm dev` usa o app_id loengo-dev).
# O Loengo instalado (.deb/AppImage) traz o seu próprio atalho (loengo.desktop).
#
# Uso: apps/desktop/scripts/dev-desktop-entry.sh        (remover: --remove)
set -euo pipefail
dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
file="$dir/loengo-dev.desktop"
if [ "${1:-}" = "--remove" ]; then rm -f "$file"; echo "removido: $file"; exit 0; fi
icon="$(cd "$(dirname "$0")/.." && pwd)/build/icon.png"
mkdir -p "$dir"
cat > "$file" <<ENTRY
[Desktop Entry]
Type=Application
Name=Loengo (dev)
Icon=$icon
Exec=false
NoDisplay=true
StartupWMClass=loengo-dev
ENTRY
command -v update-desktop-database >/dev/null && update-desktop-database "$dir" 2>/dev/null || true
echo "criado: $file"
