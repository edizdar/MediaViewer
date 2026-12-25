"""Update checker and notification system for Media Viewer using GitHub Releases API."""

import html as html_mod
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
)

from app import __version__, APP_NAME
from app.localization import loc

REPO_URL = "https://api.github.com/repos/edizdar/MediaViewer/releases/latest"
RELEASE_PAGE_URL = "https://github.com/edizdar/MediaViewer/releases"

_ORPHANED_THREADS: set[QThread] = set()


def _is_https_url(url: str) -> bool:
    """Return True if url is a well-formed https:// URL."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
        return parsed.scheme.lower() == "https" and bool(parsed.netloc)
    except Exception:
        return False


def detach_running_thread(thread: QThread) -> None:
    """Safely detach a still-running QThread so closing its parent widget never aborts Qt."""
    if not thread.isRunning():
        thread.deleteLater()
        return
    thread.setParent(None)
    _ORPHANED_THREADS.add(thread)

    def _cleanup() -> None:
        _ORPHANED_THREADS.discard(thread)
        thread.deleteLater()

    thread.finished.connect(_cleanup)


def parse_version(v_str: str) -> Tuple[int, ...]:
    """Convert version strings like 'v1.2.0' or '1.2.0' into comparable integer tuples."""
    v_clean = re.sub(r"^[vV]", "", v_str.strip())
    parts = []
    for p in v_clean.split("."):
        digits = re.findall(r"\d+", p)
        parts.append(int(digits[0]) if digits else 0)
    return tuple(parts)


@dataclass
class UpdateInfo:
    tag_name: str
    release_name: str
    body: str
    html_url: str
    download_url: str
    is_newer: bool
    current_version: str


def is_installed_onedir() -> bool:
    """Return True if running from a frozen --onedir installation (has sibling _internal directory)."""
    if sys.platform != "win32" or not bool(getattr(sys, "frozen", False)):
        return False
    exe_dir = Path(sys.executable).resolve().parent
    return (exe_dir / "_internal").is_dir() or (exe_dir / "unins000.exe").is_file()


def select_exe_asset_url(assets: list, fallback_url: str, prefer_installer: Optional[bool] = None) -> str:
    """Pick the matching release asset for the current platform (Windows .exe / Linux .AppImage|.deb|.tar.gz)."""
    dict_assets = [a for a in assets if isinstance(a, dict)]
    if sys.platform.startswith("linux"):
        for ext in (".appimage", ".deb", ".tar.gz"):
            for a in dict_assets:
                name_low = (a.get("name") or "").lower()
                if name_low.endswith(ext):
                    return a.get("browser_download_url") or fallback_url
        return fallback_url

    want_setup = is_installed_onedir() if prefer_installer is None else prefer_installer
    exe_assets = [a for a in dict_assets if (a.get("name") or "").lower().endswith(".exe")]
    if want_setup:
        for a in exe_assets:
            if "setup" in (a.get("name") or "").lower():
                return a.get("browser_download_url") or fallback_url
        return fallback_url
    for a in exe_assets:
        name_low = (a.get("name") or "").lower()
        if "setup" not in name_low:
            return a.get("browser_download_url") or fallback_url
    return fallback_url


def check_github_for_updates(timeout: int = 4) -> Optional[UpdateInfo]:
    """Query GitHub API to check for a newer release."""
    try:
        req = urllib.request.Request(
            REPO_URL,
            headers={"User-Agent": "MediaViewer-Update-Checker", "Accept": "application/vnd.github.v3+json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        tag = str(data.get("tag_name") or "")
        name = str(data.get("name") or tag)
        body = str(data.get("body") or "")
        raw_html_url = str(data.get("html_url") or RELEASE_PAGE_URL)
        html_url = raw_html_url if _is_https_url(raw_html_url) else RELEASE_PAGE_URL

        # Find direct asset download URL matching installation type (Setup vs Portable)
        assets = data.get("assets", [])
        if not isinstance(assets, list):
            assets = []
        raw_download_url = select_exe_asset_url(assets, html_url)
        download_url = raw_download_url if _is_https_url(raw_download_url) else html_url

        latest_tuple = parse_version(tag)
        current_tuple = parse_version(__version__)

        is_newer = latest_tuple > current_tuple

        return UpdateInfo(
            tag_name=tag,
            release_name=name,
            body=body,
            html_url=html_url,
            download_url=download_url,
            is_newer=is_newer,
            current_version=__version__,
        )
    except Exception:
        return None


class UpdateCheckWorker(QThread):
    """Background worker thread to check for updates without blocking the UI."""

    # Emitted when check completes: (success, UpdateInfo or None, message)
    finished_check = Signal(bool, object, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        info = check_github_for_updates(timeout=5)
        if self._cancelled:
            return
        if info is not None:
            if info.is_newer:
                self.finished_check.emit(True, info, loc("update_dialog_header").format(info.tag_name))
            else:
                self.finished_check.emit(True, info, loc("update_already_latest").format(__version__))
        else:
            self.finished_check.emit(False, None, loc("update_failed"))


def can_self_update(download_url: str) -> bool:
    """Return True if running as a frozen Windows .exe and download_url points to an HTTPS .exe."""
    if not (
        sys.platform == "win32"
        and bool(getattr(sys, "frozen", False))
        and Path(sys.executable).suffix.lower() == ".exe"
        and _is_https_url(download_url)
    ):
        return False
    return urllib.parse.urlparse(download_url).path.lower().endswith(".exe")


def _pick_temp_download_path(target_exe: Path) -> Path:
    """Choose a writable temp path for downloading the new executable."""
    if is_installed_onedir():
        return Path(tempfile.gettempdir()) / f"MediaViewer_Setup_update_{os.getpid()}.exe"
    candidate = target_exe.with_name(f"{target_exe.stem}.update_tmp.exe")
    try:
        candidate.parent.mkdir(parents=True, exist_ok=True)
        with open(candidate, "wb"):
            pass
        candidate.unlink(missing_ok=True)
        return candidate
    except OSError:
        return Path(tempfile.gettempdir()) / f"MediaViewer_update_{os.getpid()}.exe"


class UpdateDownloadWorker(QThread):
    """Downloads a new MediaViewer.exe in the background with progress and validation."""

    progress = Signal(int, int)  # (downloaded_bytes, total_bytes)
    finished_download = Signal(bool, str, str)  # (success, temp_exe_path, error_msg)

    def __init__(self, download_url: str, target_exe: Path, parent=None) -> None:
        super().__init__(parent)
        self._download_url = download_url
        self._target_exe = target_exe
        self._cancelled = False
        self._resp = None

    def cancel(self) -> None:
        self._cancelled = True
        resp = self._resp
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass

    def run(self) -> None:
        if not _is_https_url(self._download_url):
            self.finished_download.emit(False, "", "Invalid HTTPS download URL.")
            return
        temp_path = _pick_temp_download_path(self._target_exe)
        try:
            req = urllib.request.Request(
                self._download_url,
                headers={"User-Agent": "MediaViewer-Updater"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                self._resp = resp
                total_str = resp.headers.get("Content-Length")
                total_bytes = int(total_str) if total_str and total_str.isdigit() else 0
                downloaded = 0
                last_emit = 0.0

                with open(temp_path, "wb") as out_f:
                    while True:
                        if self._cancelled:
                            break
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if now - last_emit >= 0.1 or (total_bytes > 0 and downloaded >= total_bytes):
                            self.progress.emit(downloaded, total_bytes)
                            last_emit = now
            self._resp = None

            if self._cancelled:
                temp_path.unlink(missing_ok=True)
                return

            # Validate downloaded executable
            if not temp_path.is_file():
                self.finished_download.emit(False, "", loc("update_err_create"))
                return

            actual_size = temp_path.stat().st_size
            if actual_size < 1_000_000:
                temp_path.unlink(missing_ok=True)
                self.finished_download.emit(False, "", loc("update_err_too_small"))
                return

            if total_bytes > 0 and actual_size != total_bytes:
                temp_path.unlink(missing_ok=True)
                self.finished_download.emit(False, "", loc("update_err_incomplete"))
                return

            with open(temp_path, "rb") as check_f:
                magic = check_f.read(2)
            if magic != b"MZ":
                temp_path.unlink(missing_ok=True)
                self.finished_download.emit(False, "", loc("update_err_invalid_exe"))
                return

            self.progress.emit(actual_size, total_bytes or actual_size)
            self.finished_download.emit(True, str(temp_path), "")
        except Exception as e:
            self._resp = None
            temp_path.unlink(missing_ok=True)
            if not self._cancelled:
                self.finished_download.emit(False, "", str(e))


def _escape_batch_value(value: str) -> str:
    """Sanitize and escape a path for safe assignment inside `set "VAR=..."` in Windows .bat files."""
    clean = value.replace("\r", "").replace("\n", "").replace('"', "")
    return clean.replace("%", "%%")


def _build_updater_batch_script(target_exe: Path, new_exe_path: Path, pid: int) -> str:
    """Build a UTF-8 Windows batch script that replaces target_exe after pid exits and relaunches it."""
    target_str = _escape_batch_value(str(target_exe))
    new_str = _escape_batch_value(str(new_exe_path))
    safe_pid = int(pid)
    return (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f'set "TARGET={target_str}"\r\n'
        f'set "NEWFILE={new_str}"\r\n'
        f'set "PID={safe_pid}"\r\n'
        "\r\n"
        "set /a tries=0\r\n"
        ":wait_loop\r\n"
        'tasklist /FI "PID eq %PID%" /FO CSV /NH 2>nul | findstr /C:",\\"%PID%\\"," >nul\r\n'
        "if not errorlevel 1 (\r\n"
        "    set /a tries+=1\r\n"
        "    if %tries% LSS 25 (\r\n"
        "        ping 127.0.0.1 -n 2 >nul\r\n"
        "        goto wait_loop\r\n"
        "    )\r\n"
        ")\r\n"
        "\r\n"
        "set /a move_tries=0\r\n"
        ":move_loop\r\n"
        'move /Y "%NEWFILE%" "%TARGET%" >nul 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        '    copy /Y "%NEWFILE%" "%TARGET%" >nul 2>&1\r\n'
        "    if not errorlevel 1 (\r\n"
        '        del /F /Q "%NEWFILE%" >nul 2>&1\r\n'
        "        goto launch\r\n"
        "    )\r\n"
        "    set /a move_tries+=1\r\n"
        "    if %move_tries% LSS 20 (\r\n"
        "        ping 127.0.0.1 -n 2 >nul\r\n"
        "        goto move_loop\r\n"
        "    )\r\n"
        "    goto cleanup\r\n"
        ")\r\n"
        "\r\n"
        ":launch\r\n"
        'start "" "%TARGET%"\r\n'
        "\r\n"
        ":cleanup\r\n"
        'del /F /Q "%~f0" >nul 2>&1\r\n'
    )


def apply_windows_self_update(
    new_exe_path: Path, target_exe: Optional[Path] = None
) -> bool:
    """Apply update: launch installer directly for installed builds, or replace portable EXE via batch."""
    resolved_new = new_exe_path.resolve()
    if is_installed_onedir() or "setup" in resolved_new.name.lower():
        try:
            os.startfile(str(resolved_new))
        except OSError:
            subprocess.Popen([str(resolved_new)], close_fds=True)
        return True

    target = (target_exe or Path(sys.executable)).resolve()
    bat_path = Path(tempfile.gettempdir()) / f"mediaviewer_updater_{os.getpid()}.bat"
    script_content = _build_updater_batch_script(target, resolved_new, os.getpid())
    bat_path.write_text(script_content, encoding="utf-8")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "DETACHED_PROCESS", 0
    )
    subprocess.Popen(
        ["cmd.exe", "/c", str(bat_path)],
        creationflags=creation_flags,
        close_fds=True,
    )
    return True


class UpdateDialog(QDialog):
    """Modern modal dialog displaying detailed update changelog and in-place self-update."""

    def __init__(self, info: UpdateInfo, parent=None, auto_start: bool = False) -> None:
        super().__init__(parent)
        self._info = info
        self._can_self_update = can_self_update(info.download_url)
        self._fallback_to_browser = False
        self._download_worker: Optional[UpdateDownloadWorker] = None
        self.setWindowTitle(loc("update_dialog_title"))
        self.resize(580, 460)

        self.setStyleSheet(
            """
            QDialog {
                background-color: #1e1e2e;
                color: #cdd6f4;
            }
            QLabel#updateTitle {
                color: #89b4fa;
                font-size: 17px;
                font-weight: bold;
            }
            QLabel#verLabel {
                color: #a6adc8;
                font-size: 13px;
            }
            QLabel#statusLabel {
                color: #89b4fa;
                font-size: 12px;
            }
            QProgressBar {
                background-color: #181825;
                border: 1px solid #313244;
                border-radius: 6px;
                height: 14px;
                text-align: center;
                color: #cdd6f4;
                font-size: 11px;
            }
            QProgressBar::chunk {
                background-color: #3b82f6;
                border-radius: 5px;
            }
            QTextBrowser {
                background-color: #181825;
                color: #cdd6f4;
                border: 1px solid #313244;
                border-radius: 8px;
                padding: 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 13px;
                line-height: 1.5;
            }
            QPushButton#downloadBtn {
                background-color: #0078d4;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 9px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton#downloadBtn:hover {
                background-color: #106ebe;
            }
            QPushButton#downloadBtn:disabled {
                background-color: #45475a;
                color: #9399b2;
            }
            QPushButton#laterBtn {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton#laterBtn:hover {
                background-color: #45475a;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(12)

        # Header
        top_row = QHBoxLayout()
        icon_lbl = QLabel("🎉")
        icon_lbl.setStyleSheet("font-size: 26px;")
        top_row.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel(loc("update_dialog_header").format(info.tag_name))
        title.setObjectName("updateTitle")
        title_box.addWidget(title)

        ver = QLabel(loc("update_dialog_sub").format(__version__, info.tag_name))
        ver.setObjectName("verLabel")
        title_box.addWidget(ver)
        top_row.addLayout(title_box)
        top_row.addStretch()
        layout.addLayout(top_row)

        # Changelog Body
        body_label = QLabel(loc("update_dialog_notes"))
        layout.addWidget(body_label)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        # Format body markdown-like headers and bullets to HTML
        formatted_body = self._format_changelog_html(info.body)
        browser.setHtml(formatted_body)
        layout.addWidget(browser)

        # Progress UI (hidden until download starts)
        self._status_label = QLabel("")
        self._status_label.setObjectName("statusLabel")
        self._status_label.hide()
        layout.addWidget(self._status_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.hide()
        layout.addWidget(self._progress_bar)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self._later_btn = QPushButton(loc("update_dialog_later"))
        self._later_btn.setObjectName("laterBtn")
        self._later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._later_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self._later_btn)

        dl_text = (
            loc("update_dialog_install_btn")
            if self._can_self_update
            else loc("update_dialog_dl_btn")
        )
        self._download_btn = QPushButton(dl_text)
        self._download_btn.setObjectName("downloadBtn")
        self._download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._download_btn.clicked.connect(self._on_download_clicked)
        btn_layout.addWidget(self._download_btn)

        layout.addLayout(btn_layout)

        if auto_start and self._can_self_update:
            QTimer.singleShot(100, self._on_download_clicked)

    def _format_changelog_html(self, text: str) -> str:
        if not text:
            return loc("update_dialog_no_notes")
        escaped = html_mod.escape(text)
        formatted = escaped.replace("\r\n", "\n").replace("\n", "<br>")
        formatted = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", formatted)
        return f"<div style='color: #cdd6f4;'>{formatted}</div>"

    def _on_download_clicked(self) -> None:
        if not self._can_self_update or self._fallback_to_browser:
            if _is_https_url(self._info.download_url):
                QDesktopServices.openUrl(QUrl(self._info.download_url))
            self.accept()
            return

        if self._download_worker is not None and self._download_worker.isRunning():
            return

        self._download_btn.setEnabled(False)
        self._later_btn.setText(loc("update_dialog_cancel"))
        self._status_label.setStyleSheet("color: #89b4fa; font-size: 12px;")
        self._status_label.setText(loc("update_downloading_unknown").format(0.0))
        self._status_label.show()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.show()

        self._download_worker = UpdateDownloadWorker(
            self._info.download_url,
            Path(sys.executable).resolve(),
            self,
        )
        self._download_worker.progress.connect(self._on_download_progress)
        self._download_worker.finished_download.connect(self._on_download_finished)
        self._download_worker.start()

    def _on_download_progress(self, downloaded: int, total: int) -> None:
        dl_mb = downloaded / (1024 * 1024)
        if total > 0:
            total_mb = total / (1024 * 1024)
            pct = min(100, int((downloaded * 100) / total))
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(pct)
            self._status_label.setText(
                loc("update_downloading").format(dl_mb, total_mb, pct)
            )
        else:
            self._progress_bar.setRange(0, 0)
            self._status_label.setText(loc("update_downloading_unknown").format(dl_mb))

    def _on_download_finished(self, success: bool, temp_path: str, error_msg: str) -> None:
        if success and temp_path:
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(100)
            self._status_label.setStyleSheet("color: #a6e3a1; font-size: 12px;")
            self._status_label.setText(loc("update_applying"))
            self._later_btn.setEnabled(False)
            try:
                apply_windows_self_update(Path(temp_path))
                self.accept()
                app = QApplication.instance()
                if app is not None:
                    QTimer.singleShot(0, app.quit)
                return
            except Exception as e:
                error_msg = str(e)

        self._status_label.setStyleSheet("color: #f38ba8; font-size: 12px;")
        self._status_label.setText(loc("update_download_failed").format(error_msg))
        self._fallback_to_browser = True
        self._download_btn.setText(loc("update_open_browser"))
        self._download_btn.setEnabled(True)
        self._later_btn.setText(loc("update_dialog_later"))
        self._later_btn.setEnabled(True)

    def _cleanup_worker(self) -> None:
        worker = self._download_worker
        self._download_worker = None
        if worker is not None:
            try:
                worker.progress.disconnect(self._on_download_progress)
            except (RuntimeError, TypeError):
                pass
            try:
                worker.finished_download.disconnect(self._on_download_finished)
            except (RuntimeError, TypeError):
                pass
            if worker.isRunning():
                worker.cancel()
                worker.wait(1500)
                if worker.isRunning():
                    detach_running_thread(worker)
                    return
            worker.deleteLater()

    def done(self, result: int) -> None:
        self._cleanup_worker()
        super().done(result)


class UpdateNotificationBanner(QFrame):
    """Non-intrusive floating banner that slides in at the top of the main window."""

    view_details_requested = Signal(object)  # emitted with UpdateInfo
    download_requested = Signal(object)  # emitted with UpdateInfo

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("updateBanner")
        self._info: Optional[UpdateInfo] = None
        self.hide()

        self.setStyleSheet(
            """
            QFrame#updateBanner {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1e3a8a, stop:1 #1e1e2e);
                border-bottom: 2px solid #3b82f6;
                padding: 6px 14px;
            }
            QLabel#bannerText {
                color: #ffffff;
                font-size: 13px;
                font-weight: 500;
            }
            QPushButton#actionBtn {
                background-color: #3b82f6;
                color: #ffffff;
                border: none;
                border-radius: 4px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#actionBtn:hover {
                background-color: #2563eb;
            }
            QPushButton#secondaryBtn {
                background-color: rgba(255, 255, 255, 0.1);
                color: #e2e8f0;
                border: 1px solid rgba(255, 255, 255, 0.2);
                border-radius: 4px;
                padding: 4px 10px;
                font-size: 12px;
            }
            QPushButton#secondaryBtn:hover {
                background-color: rgba(255, 255, 255, 0.2);
                color: #ffffff;
            }
            QPushButton#dismissBtn {
                background: transparent;
                color: #94a3b8;
                border: none;
                font-size: 14px;
                font-weight: bold;
                padding: 2px 6px;
            }
            QPushButton#dismissBtn:hover {
                color: #f87171;
            }
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(10)

        # Message
        self._msg_label = QLabel()
        self._msg_label.setObjectName("bannerText")
        layout.addWidget(self._msg_label)

        layout.addStretch()

        # View details button
        self._details_btn = QPushButton(loc("update_banner_details"))
        self._details_btn.setObjectName("secondaryBtn")
        self._details_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._details_btn.clicked.connect(self._on_details_clicked)
        layout.addWidget(self._details_btn)

        # Quick download button
        self._download_btn = QPushButton(loc("update_banner_download"))
        self._download_btn.setObjectName("actionBtn")
        self._download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._download_btn.clicked.connect(self._on_download_clicked)
        layout.addWidget(self._download_btn)

        # Dismiss button
        self._dismiss_btn = QPushButton("✕")
        self._dismiss_btn.setObjectName("dismissBtn")
        self._dismiss_btn.setToolTip(loc("update_banner_dismiss_tip"))
        self._dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dismiss_btn.clicked.connect(self.hide)
        layout.addWidget(self._dismiss_btn)

    def retranslate_ui(self) -> None:
        self._details_btn.setText(loc("update_banner_details"))
        self._download_btn.setText(loc("update_banner_download"))
        self._dismiss_btn.setToolTip(loc("update_banner_dismiss_tip"))
        if self._info is not None:
            self._msg_label.setText(
                loc("update_banner_msg").format(self._info.tag_name, __version__)
            )

    def show_update(self, info: UpdateInfo) -> None:
        self._info = info
        self.retranslate_ui()
        self.show()

    def _on_details_clicked(self) -> None:
        if self._info:
            self.view_details_requested.emit(self._info)

    def _on_download_clicked(self) -> None:
        if self._info:
            self.download_requested.emit(self._info)
