# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, str(Path('.').resolve()))
from app import __version__

all_datas = [('assets/icon.ico', 'assets'), ('assets/icon.png', 'assets')]
all_binaries = []
all_hiddenimports = [
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
    'PySide6.QtSvg',
    'numpy',
    'cv2',
    'PIL',
    'app.image_loader',
    'app.stream_recorder',
    'app.photo_editor_dialog',
    'send2trash',
]

for pkg in ('pillow_jxl', 'pillow_heif', 'rawpy', 'imageio_ffmpeg'):
    try:
        d, b, h = collect_all(pkg)
        all_datas += d
        all_binaries += b
        all_hiddenimports += h
    except Exception:
        all_hiddenimports.append(pkg)

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=all_binaries,
    datas=all_datas,
    hiddenimports=list(dict.fromkeys(all_hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# Include all Qt multimedia plugins (both windowsmediaplugin and ffmpegmediaplugin)
# so the application has full Windows Media Foundation native acceleration as well as FFmpeg capabilities.

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='MediaViewer',
    icon='assets/icon.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
