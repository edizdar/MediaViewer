# Media Viewer — app package
from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtGui import QIcon

__version__ = "1.6.1"
APP_NAME = "Media Viewer"
APP_TITLE = f"Media Viewer v{__version__}"


def get_app_icon() -> "QIcon":
    """Find and return the application QIcon."""
    from PySide6.QtGui import QIcon

    # Check bundled PyInstaller _MEIPASS or source directory
    base_dirs = []
    if hasattr(sys, "_MEIPASS"):
        base_dirs.append(Path(sys._MEIPASS))
    base_dirs.append(Path(__file__).resolve().parent.parent)

    icon_names = ("icon.ico", "icon.png") if sys.platform == "win32" else ("icon.png", "icon.ico")
    for b in base_dirs:
        for fname in icon_names:
            p = b / "assets" / fname
            if p.is_file():
                icon = QIcon(str(p))
                if not icon.isNull():
                    return icon
    return QIcon()
