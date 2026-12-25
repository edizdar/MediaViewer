#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

INSTALL_DIR="${HOME}/.local/share/mediaviewer"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${HOME}/.local/share/applications"
ICON_DIR="${HOME}/.local/share/icons/hicolor/512x512/apps"

if [ ! -d "${ROOT_DIR}/dist/mediaviewer-linux" ]; then
    echo "Error: dist/mediaviewer-linux not found. Run linux/build_linux.sh first." >&2
    exit 1
fi

rm -rf "${INSTALL_DIR}"
mkdir -p "${INSTALL_DIR}" "${BIN_DIR}" "${APPS_DIR}" "${ICON_DIR}"

cp -a "${ROOT_DIR}/dist/mediaviewer-linux/." "${INSTALL_DIR}/"
ln -sf "${INSTALL_DIR}/mediaviewer" "${BIN_DIR}/mediaviewer"
cp "${ROOT_DIR}/assets/icon.png" "${ICON_DIR}/mediaviewer.png"
python3 - "${ROOT_DIR}/linux/mediaviewer.desktop" "${APPS_DIR}/mediaviewer.desktop" "${BIN_DIR}/mediaviewer" <<'PYEOF'
import sys
from pathlib import Path
src, dst, bin_path = sys.argv[1], sys.argv[2], sys.argv[3]
if any(c in bin_path for c in ' \t\'"\\$`&|;<>()?*#~='):
    escaped = bin_path.replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('`', '\\`')
    quoted = f'"{escaped}"'
else:
    quoted = bin_path
text = Path(src).read_text(encoding='utf-8')
lines = [
    f"Exec={quoted} %f" if line.startswith("Exec=") else line
    for line in text.splitlines()
]
Path(dst).write_text("\n".join(lines) + "\n", encoding='utf-8')
PYEOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APPS_DIR}" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" || true
fi

echo "Installed Media Viewer to ${INSTALL_DIR}"
echo "Launcher: ${APPS_DIR}/mediaviewer.desktop"
