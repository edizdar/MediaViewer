#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

VERSION="$(python3 -c 'import app; print(app.__version__)')"
echo "Building Media Viewer v${VERSION} for Linux..."

if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

pyinstaller --clean -y MediaViewer_linux.spec

mkdir -p dist/release
OUT_TAR="dist/release/MediaViewer_v${VERSION}_linux_x86_64.tar.gz"
tar -C dist -czf "${OUT_TAR}" mediaviewer-linux
echo "Created: ${OUT_TAR}"

if command -v dpkg-deb >/dev/null 2>&1; then
    DEB_ROOT="dist/deb_pkg"
    rm -rf "${DEB_ROOT}"
    mkdir -p "${DEB_ROOT}/DEBIAN"
    mkdir -p "${DEB_ROOT}/opt/mediaviewer"
    mkdir -p "${DEB_ROOT}/usr/local/bin"
    mkdir -p "${DEB_ROOT}/usr/share/applications"
    mkdir -p "${DEB_ROOT}/usr/share/icons/hicolor/512x512/apps"

    cp -a dist/mediaviewer-linux/. "${DEB_ROOT}/opt/mediaviewer/"
    ln -sf /opt/mediaviewer/mediaviewer "${DEB_ROOT}/usr/local/bin/mediaviewer"
    cp linux/mediaviewer.desktop "${DEB_ROOT}/usr/share/applications/mediaviewer.desktop"
    cp assets/icon.png "${DEB_ROOT}/usr/share/icons/hicolor/512x512/apps/mediaviewer.png"

    cat > "${DEB_ROOT}/DEBIAN/control" <<EOF
Package: mediaviewer
Version: ${VERSION}
Section: graphics
Priority: optional
Architecture: amd64
Depends: libgl1, libxkbcommon-x11-0, libxcb-cursor0 | libxcb-xinerama0
Maintainer: Erol Dizdar <https://www.eroldizdar.tr>
Description: Modern photo, animated image, video, audio and IPTV viewer.
EOF

    OUT_DEB="dist/release/MediaViewer_v${VERSION}_amd64.deb"
    dpkg-deb --root-owner-group --build "${DEB_ROOT}" "${OUT_DEB}"
    echo "Created: ${OUT_DEB}"
fi

echo "Done."
