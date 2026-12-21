"""Media Viewer — A photo and video viewer for Windows.

Usage:
    python main.py              # Launch with welcome screen
    python main.py <file>       # Open a specific file on launch
"""

import os
import sys
from pathlib import Path

# Configure Qt Multimedia FFmpeg backend:
# Directly decodes all modern formats (HEVC/H.265, H.264, VP9, AV1, MKV, MP4, AVI, MOV, 3GPP, OGG, M4A)
# with platform-appropriate hardware acceleration and seamless CPU fallback ('none').
os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"
if sys.platform == "win32":
    os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = "d3d11va,dxva2,none"
elif sys.platform == "darwin":
    os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = "videotoolbox,none"
else:
    os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = "vaapi,vdpau,cuda,none"

# Windows Taskbar AppUserModelID: Ensures taskbar displays application logo instead of generic window icon
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("eroldizdar.mediaviewer.app.v1")
    except Exception:
        pass

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QTimer

from app import APP_TITLE, get_app_icon
from app.main_window import MainWindow


def _sync_windows_open_with_registration() -> None:
    """Keep Windows 'Open With' (Birlikte Aç) registry paths synced to the running portable EXE."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    try:
        import ctypes
        import winreg

        exe_path = str(Path(sys.executable).resolve())
        exe_name = Path(exe_path).name
        desired_cmd = f'"{exe_path}" "%1"'
        apps_root = r"Software\Classes\Applications"
        changed = False

        def _update_cmd(app_key_name: str, create_if_missing: bool = False) -> None:
            nonlocal changed
            subkey_path = f"{apps_root}\\{app_key_name}\\shell\\open\\command"
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                    try:
                        cur_val, _ = winreg.QueryValueEx(key, "")
                    except FileNotFoundError:
                        cur_val = ""
                    if cur_val != desired_cmd:
                        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, desired_cmd)
                        changed = True
            except FileNotFoundError:
                if create_if_missing:
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey_path) as key:
                        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, desired_cmd)
                        changed = True

        # 1. Sync Applications\MediaViewer.exe (create if running as MediaViewer.exe, or update if already present)
        _update_cmd("MediaViewer.exe", create_if_missing=(exe_name.lower() == "mediaviewer.exe"))

        # 2. If running as a versioned filename (e.g. MediaViewer_v1.4.4.exe), sync its own key if present
        if exe_name.lower() != "mediaviewer.exe":
            _update_cmd(exe_name, create_if_missing=False)

        # 3. Redirect legacy versioned keys (e.g. MediaViewer_v1.3.5.exe for .webp) to the current EXE
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, apps_root, 0, winreg.KEY_READ) as root_key:
                idx = 0
                while True:
                    try:
                        sub_name = winreg.EnumKey(root_key, idx)
                        idx += 1
                    except OSError:
                        break
                    low = sub_name.lower()
                    if low.startswith("mediaviewer_v") and low.endswith(".exe") and low != exe_name.lower():
                        _update_cmd(sub_name, create_if_missing=False)
        except OSError:
            pass

        if changed:
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def main() -> None:
    """Application entry point."""
    # High DPI support
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setOrganizationName("MediaViewer")

    # Set application & taskbar icon
    app_icon = get_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    # Enable mouse tracking globally for fullscreen toolbar toggle
    app.setStyleSheet("")  # Ensure stylesheet system is initialized

    window = MainWindow()
    window.show()
    QTimer.singleShot(500, _sync_windows_open_with_registration)

    # Open file from command line argument after first window paint
    if len(sys.argv) > 1:
        file_path = Path(sys.argv[1])
        if file_path.is_file():
            QTimer.singleShot(0, lambda p=file_path: window.open_file(p))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
