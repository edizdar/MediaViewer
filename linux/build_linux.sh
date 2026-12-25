#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

VERSION="$(python3 -c 'import re; print(re.search(r"__version__\s*=\s*\"([^\"]+)\"", open("app/__init__.py", encoding="utf-8").read()).group(1))')"
ARCH_UNAME="$(uname -m)"
echo "Building Media Viewer v${VERSION} for Linux (${ARCH_UNAME})..."

if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

pyinstaller --clean -y MediaViewer_linux.spec

mkdir -p dist/release
OUT_TAR="dist/release/MediaViewer_v${VERSION}_linux_${ARCH_UNAME}.tar.gz"
tar -C dist -czf "${OUT_TAR}" mediaviewer-linux
echo "Created: ${OUT_TAR}"

if command -v dpkg-deb >/dev/null 2>&1; then
    DEB_ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
    DEB_ROOT="dist/deb_pkg"
    rm -rf "${DEB_ROOT}"
    mkdir -p "${DEB_ROOT}/DEBIAN"
    chmod 755 "${DEB_ROOT}/DEBIAN"
    mkdir -p "${DEB_ROOT}/opt/mediaviewer"
    mkdir -p "${DEB_ROOT}/usr/bin"
    mkdir -p "${DEB_ROOT}/usr/share/applications"
    mkdir -p "${DEB_ROOT}/usr/share/icons/hicolor/512x512/apps"

    cp -a dist/mediaviewer-linux/. "${DEB_ROOT}/opt/mediaviewer/"
    ln -sf /opt/mediaviewer/mediaviewer "${DEB_ROOT}/usr/bin/mediaviewer"
    cp linux/mediaviewer.desktop "${DEB_ROOT}/usr/share/applications/mediaviewer.desktop"
    cp assets/icon.png "${DEB_ROOT}/usr/share/icons/hicolor/512x512/apps/mediaviewer.png"

    cat > "${DEB_ROOT}/DEBIAN/control" <<EOF
Package: mediaviewer
Version: ${VERSION}
Section: graphics
Priority: optional
Architecture: ${DEB_ARCH}
Depends: libgl1, libxkbcommon-x11-0, libxcb-cursor0 | libxcb-xinerama0
Maintainer: Erol Dizdar <https://www.eroldizdar.tr>
Description: Modern photo, animated image, video, audio and IPTV viewer.
EOF

    OUT_DEB="dist/release/MediaViewer_v${VERSION}_${DEB_ARCH}.deb"
    dpkg-deb --root-owner-group --build "${DEB_ROOT}" "${OUT_DEB}"
    echo "Created: ${OUT_DEB}"
fi

echo "Done."
