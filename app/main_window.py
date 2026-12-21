"""Main window — assembles all widgets and manages application logic."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QEvent, QSettings, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QDragEnterEvent, QDropEvent, QCursor, QImage
from PySide6.QtWidgets import (
    QMainWindow,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QStackedWidget,
    QLabel,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QProgressDialog,
    QSizePolicy,
    QApplication,
    QLineEdit,
    QTextEdit,
    QPlainTextEdit,
    QAbstractSpinBox,
    QComboBox,
)

from app import APP_TITLE, get_app_icon
from app.file_manager import FileManager
from app.image_viewer import ImageViewer
from app.video_player import VideoPlayer
from app.image_adjustments import AdjustmentsPanel
from app.playlist import PlaylistPanel
from app.toolbar import TopToolbar, BottomToolbar
from app.styles import DARK_THEME
from app.updater import (
    UpdateNotificationBanner,
    UpdateCheckWorker,
    UpdateInfo,
)
from app.localization import loc, get_localization


class WelcomeWidget(QWidget):
    """Welcome screen shown when no file is open."""

    open_file_requested = Signal()
    open_iptv_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._title = QLabel(f"📷  {APP_TITLE}")
        self._title.setObjectName("welcomeLabel")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title.setStyleSheet("font-size: 28px; font-weight: bold; color: #89b4fa;")
        layout.addWidget(self._title)

        self._subtitle = QLabel()
        self._subtitle.setObjectName("welcomeLabel")
        self._subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._subtitle.setStyleSheet("font-size: 14px; margin-top: 12px;")
        layout.addWidget(self._subtitle)

        btn_row = QHBoxLayout()
        btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_row.setSpacing(12)

        self._open_file_btn = QPushButton()
        self._open_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_file_btn.setStyleSheet(
            "QPushButton { background-color: #3b82f6; color: white; font-weight: bold; "
            "padding: 10px 20px; border-radius: 8px; font-size: 13px; }"
            "QPushButton:hover { background-color: #2563eb; }"
        )
        self._open_file_btn.clicked.connect(self.open_file_requested.emit)
        btn_row.addWidget(self._open_file_btn)

        self._open_iptv_btn = QPushButton()
        self._open_iptv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_iptv_btn.setStyleSheet(
            "QPushButton { background-color: #1e293b; color: #38bdf8; font-weight: bold; "
            "padding: 10px 20px; border-radius: 8px; border: 1px solid #38bdf8; font-size: 13px; }"
            "QPushButton:hover { background-color: #0f172a; }"
        )
        self._open_iptv_btn.clicked.connect(self.open_iptv_requested.emit)
        btn_row.addWidget(self._open_iptv_btn)

        layout.addSpacing(20)
        layout.addLayout(btn_row)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        is_tr = get_localization().current_language == "tr"
        self._title.setText(f"📷  {APP_TITLE}")
        self._subtitle.setText(loc("welcome_subtitle"))
        self._open_file_btn.setText("📂  Dosya Aç (Foto / Video / Ses)" if is_tr else "📂  Open File (Photo / Video / Audio)")
        self._open_iptv_btn.setText("📺  IPTV / M3U / Ağ Akışı Aç" if is_tr else "📺  Open IPTV / M3U / Stream")


class MainWindow(QMainWindow):
    """Main application window for the Media Viewer."""

    def __init__(self) -> None:
        super().__init__()

        self.setWindowTitle(APP_TITLE)
        app_icon = get_app_icon()
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)

        self.setMinimumSize(800, 600)
        self.resize(1200, 800)

        # Apply dark theme
        self.setStyleSheet(DARK_THEME)

        # Enable drag and drop
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        # ── Core components ──
        self._file_manager = FileManager()
        self._image_viewer = ImageViewer()
        self._video_player = VideoPlayer()
        self._welcome = WelcomeWidget()
        self._welcome.open_file_requested.connect(self.open_file_dialog)
        self._welcome.open_iptv_requested.connect(self.open_network_stream_dialog)
        self._adjustments_panel = AdjustmentsPanel()
        self._adjustments_panel.setVisible(False)
        self._playlist_panel = PlaylistPanel()
        self._playlist_panel.setVisible(False)

        # Track current image dimensions
        self._current_image_size: Optional[tuple[int, int]] = None

        # ── Layout ──
        central = QWidget(self)
        central.setMouseTracking(True)
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top toolbar
        self._top_toolbar = TopToolbar()
        main_layout.addWidget(self._top_toolbar)

        # Update notification banner (hidden by default)
        self._update_banner = UpdateNotificationBanner(self)
        self._update_banner.view_details_requested.connect(self._show_update_dialog)
        self._update_banner.download_requested.connect(self._start_update_download)
        main_layout.addWidget(self._update_banner)

        # ── Content area: playlist | stack | adjustments ──
        content_area = QHBoxLayout()
        content_area.setContentsMargins(0, 0, 0, 0)
        content_area.setSpacing(0)

        # Playlist panel (left side, toggled)
        content_area.addWidget(self._playlist_panel)

        # Stacked widget for content
        self._stack = QStackedWidget()
        self._stack.addWidget(self._welcome)      # index 0
        self._stack.addWidget(self._image_viewer)  # index 1
        self._stack.addWidget(self._video_player)  # index 2
        self._stack.setCurrentIndex(0)
        self._stack.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        content_area.addWidget(self._stack, stretch=1)

        # Adjustments panel (right side, toggled)
        content_area.addWidget(self._adjustments_panel)

        main_layout.addLayout(content_area, stretch=1)

        # Bottom toolbar
        self._bottom_toolbar = BottomToolbar()
        main_layout.addWidget(self._bottom_toolbar)

        # ── Fullscreen Overlay Floating Controls (Hidden by default) ──
        self._fs_exit_btn = QPushButton(loc("fs_exit_btn"), central)
        self._fs_exit_btn.setObjectName("fsExitBtn")
        self._fs_exit_btn.setToolTip(loc("fs_exit_tip"))
        self._fs_exit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fs_exit_btn.hide()
        self._fs_exit_btn.clicked.connect(self._exit_fullscreen)

        self._fs_prev_btn = QPushButton("❮", central)
        self._fs_prev_btn.setObjectName("fsNavBtn")
        self._fs_prev_btn.setToolTip(loc("prev_tip"))
        self._fs_prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fs_prev_btn.hide()
        self._fs_prev_btn.clicked.connect(self._on_nav_prev)

        self._fs_next_btn = QPushButton("❯", central)
        self._fs_next_btn.setObjectName("fsNavBtn")
        self._fs_next_btn.setToolTip(loc("next_tip"))
        self._fs_next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fs_next_btn.hide()
        self._fs_next_btn.clicked.connect(self._on_nav_next)

        # Timer to monitor cursor position in fullscreen (runs only in fullscreen)
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(50)  # Check every 50ms
        self._hover_timer.timeout.connect(self._check_fullscreen_hover)

        self._connect_signals()
        self._setup_shortcuts()

        # Display & Editing mode (Simple vs Advanced)
        self._settings = QSettings("MediaViewer", "MediaViewer")
        saved_mode = self._settings.value("app_mode", "advanced")
        self.set_mode(saved_mode)
        self._retranslate_ui()

        # Install application-level event filter for guaranteed key routing
        QApplication.instance().installEventFilter(self)

        # Silent background update check 2.5s after launch (zero UI blocking)
        QTimer.singleShot(2500, self._start_background_update_check)

    def _start_background_update_check(self) -> None:
        """Silently query GitHub in background to check if an update is available."""
        self._update_worker = UpdateCheckWorker(self)
        self._update_worker.finished_check.connect(self._on_background_update_check_finished)
        self._update_worker.start()

    def _on_background_update_check_finished(
        self, success: bool, info: Optional[UpdateInfo], msg: str
    ) -> None:
        if success and info and info.is_newer:
            self._update_banner.show_update(info)

    def _show_update_dialog(self, info: UpdateInfo, auto_start: bool = False) -> None:
        """Display the update changelog modal."""
        from app.updater import UpdateDialog
        dlg = UpdateDialog(info, self, auto_start=auto_start)
        dlg.exec()

    def _start_update_download(self, info: UpdateInfo) -> None:
        """Start in-place self-update if running as frozen Windows exe, else open browser."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from app.updater import can_self_update

        if can_self_update(info.download_url):
            self._show_update_dialog(info, auto_start=True)
        else:
            QDesktopServices.openUrl(QUrl(info.download_url))

    def _connect_signals(self) -> None:
        """Wire up all signals between components."""
        # Top toolbar
        self._top_toolbar.open_file_clicked.connect(self.open_file_dialog)
        self._top_toolbar.open_stream_clicked.connect(self.open_network_stream_dialog)
        self._top_toolbar.record_stream_clicked.connect(self._video_player.toggle_stream_recording)
        self._top_toolbar.save_bookmark_clicked.connect(self.save_current_stream_to_bookmarks)
        self._top_toolbar.previous_clicked.connect(self._on_nav_prev)
        self._top_toolbar.next_clicked.connect(self._on_nav_next)
        self._top_toolbar.fullscreen_clicked.connect(self._toggle_fullscreen)
        self._top_toolbar.playlist_toggled.connect(self._toggle_playlist)
        self._top_toolbar.help_clicked.connect(self._show_help_dialog)
        self._top_toolbar.language_clicked.connect(self._toggle_language)
        self._top_toolbar.language_selected.connect(self._set_language)
        self._top_toolbar.mode_toggled.connect(self._toggle_mode)
        self._top_toolbar.mode_selected.connect(self._on_mode_selected)
        self._top_toolbar.check_updates_clicked.connect(self._manual_check_for_updates)
        self._top_toolbar.about_clicked.connect(self._show_about_dialog)

        # Bottom toolbar
        self._bottom_toolbar.zoom_in_clicked.connect(self._image_viewer.zoom_in)
        self._bottom_toolbar.zoom_out_clicked.connect(self._image_viewer.zoom_out)
        self._bottom_toolbar.fit_clicked.connect(self._image_viewer.fit_to_window)
        self._bottom_toolbar.original_clicked.connect(self._image_viewer.original_size)
        self._bottom_toolbar.rotate_cw_clicked.connect(self._image_viewer.rotate_cw)
        self._bottom_toolbar.rotate_ccw_clicked.connect(self._image_viewer.rotate_ccw)
        self._bottom_toolbar.crop_clicked.connect(self._toggle_image_crop)
        self._bottom_toolbar.upscale_clicked.connect(self._show_upscale_dialog)
        self._bottom_toolbar.edit_photo_clicked.connect(self._open_photo_editor)
        self._bottom_toolbar.delete_clicked.connect(self._delete_current_file)
        self._bottom_toolbar.adjustments_toggled.connect(self._toggle_adjustments)

        # Image viewer
        self._image_viewer.zoom_changed.connect(self._bottom_toolbar.set_zoom_level)
        self._image_viewer.double_clicked.connect(self._toggle_fullscreen)
        self._image_viewer.image_loaded.connect(self._on_image_loaded)
        self._image_viewer.crop_save_requested.connect(self._save_cropped_image)

        # Video player
        self._video_player.double_clicked.connect(self._toggle_fullscreen)
        self._video_player.playback_error.connect(self._on_playback_error)
        self._video_player.trim_save_requested.connect(self._execute_video_trim)
        self._video_player.enhance_save_requested.connect(self._execute_video_enhance)

        # Adjustments panel
        self._adjustments_panel.adjustments_changed.connect(
            self._on_adjustments_changed
        )
        self._adjustments_panel.save_clicked.connect(self._save_adjusted_image)

        # Playlist panel
        self._playlist_panel.file_selected.connect(
            lambda path: self.open_file(path)
        )
        self._playlist_panel._add_current_btn.clicked.connect(
            self._add_current_to_playlist
        )

    def _setup_shortcuts(self) -> None:
        """Register keyboard shortcuts."""
        shortcuts = {
            "Ctrl+O": self.open_file_dialog,
            "Ctrl+U": self.open_network_stream_dialog,
            "Ctrl+S": self._on_save_shortcut,
            "Ctrl++": self._image_viewer.zoom_in,
            "Ctrl+=": self._image_viewer.zoom_in,
            "Ctrl+-": self._image_viewer.zoom_out,
            "Ctrl+0": self._image_viewer.original_size,
            "Ctrl+F": self._image_viewer.fit_to_window,
            "R": self._image_viewer.rotate_cw,
            "Shift+R": self._image_viewer.rotate_ccw,
            "C": self._toggle_image_crop,
            "T": self._toggle_video_trim,
            "E": self._on_enhance_shortcut,
            "S": self._on_snapshot_shortcut,
            "Delete": self._delete_current_file,
            "Ctrl+J": self._toggle_adjustments,
            "Ctrl+L": self._toggle_playlist,
            "Ctrl+E": self._open_photo_editor,
            "Ctrl+Shift+U": self._show_upscale_dialog,
            "Ctrl+R": self._video_player.toggle_stream_recording,
            "F1": self._show_help_dialog,
            "Alt+M": self._top_toolbar._show_main_menu,
            "F10": self._top_toolbar._show_main_menu,
        }

        for key, slot in shortcuts.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(slot)

    # ── Global Event Filter for Keys ───────────────────────────────────

    def eventFilter(self, watched, event) -> bool:
        """Intercept key presses globally so child widgets cannot swallow them."""
        if event.type() == QEvent.Type.KeyPress:
            # Never steal keys when a modal dialog, popup menu, or text input has focus
            if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
                return super().eventFilter(watched, event)
            if QApplication.activeWindow() is not self:
                return super().eventFilter(watched, event)
            focus_widget = QApplication.focusWidget()
            if isinstance(focus_widget, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)):
                return super().eventFilter(watched, event)

            key = event.key()
            in_video = self._stack.currentIndex() == 2
            video_zoomed = in_video and self._video_player.is_zoomed

            if key == Qt.Key.Key_Left:
                if video_zoomed:
                    self._video_player.pan_left()
                else:
                    self._on_nav_prev()
                return True

            elif key == Qt.Key.Key_Right:
                if video_zoomed:
                    self._video_player.pan_right()
                else:
                    self._on_nav_next()
                return True

            elif key == Qt.Key.Key_Up:
                if video_zoomed:
                    self._video_player.pan_up()
                    return True

            elif key == Qt.Key.Key_Down:
                if video_zoomed:
                    self._video_player.pan_down()
                    return True

            elif key == Qt.Key.Key_Space:
                if in_video:
                    self._video_player.play_pause()
                elif (
                    self._stack.currentIndex() == 1
                    and self._image_viewer.is_animated
                ):
                    self._image_viewer.toggle_animation()
                else:
                    self._on_nav_next()
                return True

            elif key == Qt.Key.Key_Comma:
                if self._stack.currentIndex() == 1 and (
                    self._image_viewer.is_animated or self._image_viewer.is_multipage
                ):
                    self._image_viewer.step_frame(-1)
                    return True

            elif key == Qt.Key.Key_Period:
                if self._stack.currentIndex() == 1 and (
                    self._image_viewer.is_animated or self._image_viewer.is_multipage
                ):
                    self._image_viewer.step_frame(1)
                    return True

            elif key == Qt.Key.Key_Escape:
                if self._image_viewer.is_cropping:
                    self._image_viewer.cancel_crop()
                    return True
                if in_video and self._video_player.is_trimming:
                    self._video_player.toggle_trim()
                    return True
                if self.isFullScreen():
                    self._exit_fullscreen()
                    return True

            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._image_viewer.is_cropping:
                    self._image_viewer.apply_crop()
                    return True

            elif key == Qt.Key.Key_F11:
                self._toggle_fullscreen()
                return True

            elif key == Qt.Key.Key_F1:
                self._show_help_dialog()
                return True

            elif key == Qt.Key.Key_S and in_video:
                self._on_snapshot_shortcut()
                return True

            if in_video:
                if self._video_player.is_trimming:
                    if key == Qt.Key.Key_I:
                        self._video_player.set_trim_in_point()
                        return True
                    elif key == Qt.Key.Key_O:
                        self._video_player.set_trim_out_point()
                        return True

                text = event.text()
                if text == "[" or key == Qt.Key.Key_BracketLeft or text == "<":
                    self._video_player.decrease_speed()
                    return True
                elif text == "]" or key == Qt.Key.Key_BracketRight or text == ">":
                    self._video_player.increase_speed()
                    return True
                elif text == "\\" or key in (Qt.Key.Key_Backslash, Qt.Key.Key_Backspace):
                    self._video_player.reset_speed()
                    return True

        return super().eventFilter(watched, event)

    # ── Fullscreen Hover Detection (Only reveals when mouse is in zone) ──

    def _update_overlay_positions(self) -> None:
        """Calculate geometry for exit and nav buttons."""
        w = self.centralWidget().width()
        h = self.centralWidget().height()

        # Exit button at top-right
        btn_w = 96
        btn_h = 36
        self._fs_exit_btn.resize(btn_w, btn_h)
        self._fs_exit_btn.move(w - btn_w - 20, 16)

        # Nav buttons on left and right edges, vertically centered
        nav_w, nav_h = 46, 74
        self._fs_prev_btn.resize(nav_w, nav_h)
        self._fs_prev_btn.move(14, (h - nav_h) // 2)

        self._fs_next_btn.resize(nav_w, nav_h)
        self._fs_next_btn.move(w - nav_w - 14, (h - nav_h) // 2)

    def _check_fullscreen_hover(self) -> None:
        """Poll cursor position in fullscreen. Show buttons ONLY when cursor hovers in their zone."""
        if not self.isFullScreen():
            self._fs_exit_btn.hide()
            self._fs_prev_btn.hide()
            self._fs_next_btn.hide()
            self._hover_timer.stop()
            return

        # Get local coordinates of mouse relative to centralWidget
        global_pos = QCursor.pos()
        local_pos = self.centralWidget().mapFromGlobal(global_pos)
        x = local_pos.x()
        y = local_pos.y()
        w = self.centralWidget().width()
        h = self.centralWidget().height()

        # If cursor is outside the window, hide all
        if not (0 <= x <= w and 0 <= y <= h):
            self._fs_exit_btn.hide()
            self._fs_prev_btn.hide()
            self._fs_next_btn.hide()
            return

        self._update_overlay_positions()

        # 1. Top-Right: Exit button zone (only top-right corner)
        in_exit_zone = (x >= w - 160 and y <= 65) or self._fs_exit_btn.underMouse()
        if in_exit_zone:
            if not self._fs_exit_btn.isVisible():
                self._fs_exit_btn.show()
            self._fs_exit_btn.raise_()
        else:
            if self._fs_exit_btn.isVisible():
                self._fs_exit_btn.hide()

        # Check if multiple files exist for navigation
        has_multiple = (
            (self._playlist_panel.is_active and self._playlist_panel.manager.count > 1)
            or self._file_manager.file_count > 1
        )

        # 2. Left Edge: Prev button zone
        in_prev_zone = has_multiple and (
            (x <= 80 and h * 0.15 <= y <= h * 0.85) or self._fs_prev_btn.underMouse()
        )
        if in_prev_zone:
            if not self._fs_prev_btn.isVisible():
                self._fs_prev_btn.show()
            self._fs_prev_btn.raise_()
        else:
            if self._fs_prev_btn.isVisible():
                self._fs_prev_btn.hide()

        # 3. Right Edge: Next button zone
        in_next_zone = has_multiple and (
            (x >= w - 80 and h * 0.15 <= y <= h * 0.85) or self._fs_next_btn.underMouse()
        )
        if in_next_zone:
            if not self._fs_next_btn.isVisible():
                self._fs_next_btn.show()
            self._fs_next_btn.raise_()
        else:
            if self._fs_next_btn.isVisible():
                self._fs_next_btn.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isFullScreen():
            self._update_overlay_positions()

    # ── Navigation Dispatchers ──────────────────────────────────────────

    def _on_nav_next(self) -> None:
        """Go to the next file (playlist takes priority if active)."""
        if self._playlist_panel.is_active:
            self._playlist_next()
        else:
            self._next_file()

    def _on_nav_prev(self) -> None:
        """Go to the previous file (playlist takes priority if active)."""
        if self._playlist_panel.is_active:
            self._playlist_previous()
        else:
            self._previous_file()

    # ── File Operations ─────────────────────────────────────────────────

    def open_file_dialog(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            loc("open_dialog_title"),
            "",
            self._file_manager.get_file_filter(),
        )
        if file_path:
            self.open_file(file_path)

    def open_network_stream_dialog(self) -> None:
        """Open the network stream dialog."""
        from app.network_stream_dialog import NetworkStreamDialog
        dialog = NetworkStreamDialog(self)
        dialog.stream_selected.connect(self.open_stream)
        dialog.m3u_file_selected.connect(lambda p: self._load_m3u_playlist(Path(p)))
        dialog.exec()

    def open_stream(self, url: str, name: str = "", buffer_mode: str = "balanced") -> None:
        """Play a network stream in the video player."""
        if not url:
            return

        self._image_viewer.clear()
        self._video_player.cleanup()

        self._stack.setCurrentIndex(2)
        self._bottom_toolbar.show_video_controls()
        self._adjustments_panel.set_save_visible(False)
        display_name = name or url.split("/")[-1].split("?")[0] or "Canlı Ağ Akışı"
        self._video_player.set_stream_name(display_name)
        self._video_player.load_video(url)
        self._video_player.play()

        mode_str = "⚡ Düşük Gecikme" if buffer_mode == "low_latency" else "⚖️ Dengeli"
        self._top_toolbar.set_file_info(f"📺 [{mode_str}] {display_name}", 0, 1)
        self.setWindowTitle(f"MediaViewer - {display_name}")

    def save_current_stream_to_bookmarks(self) -> None:
        """Save the currently playing stream to saved streams list."""
        url = getattr(self._video_player, "_stream_raw_url", "")
        if not url:
            QMessageBox.information(self, "Bilgi", "Şu anda oynatılan bir canlı ağ akışı yok.")
            return

        from PySide6.QtWidgets import QInputDialog
        cur_name = getattr(self._video_player, "_stream_display_name", "") or url.split("/")[-1].split("?")[0]
        name, ok = QInputDialog.getText(
            self,
            "Akışı Kayıtlılara Ekle",
            "Kanal / Akış Adı:",
            QLineEdit.EchoMode.Normal,
            cur_name
        )
        if ok and name.strip():
            from app.network_stream_dialog import NetworkStreamDialog
            dlg = NetworkStreamDialog(self)
            dlg._saved_streams = [s for s in dlg._saved_streams if s.get("url") != url]
            dlg._saved_streams.insert(0, {
                "name": name.strip(),
                "url": url,
                "buffer_mode": "low_latency" if url.lower().startswith("rtsp://") else "balanced"
            })
            dlg._save_streams_to_disk()
            QMessageBox.information(self, "Başarılı", f"'{name.strip()}' kayıtlı akışlar listesine eklendi.")

    def _load_m3u_playlist(self, path: Path) -> None:
        """Parse an M3U or M3U8 playlist file, populate playlist panel, and play first item."""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception as e:
            QMessageBox.warning(self, "Hata", f"M3U dosyası okunamadı:\n{e}")
            return

        lines = content.splitlines()
        entries: list[tuple[str, str]] = []  # list of (title, target)
        pending_title = ""

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#EXTINF:"):
                # Parse title after comma: #EXTINF:-1 tvg-name="TRT",TRT 1
                comma_idx = line.rfind(",")
                if comma_idx != -1 and comma_idx < len(line) - 1:
                    pending_title = line[comma_idx + 1:].strip()
                else:
                    pending_title = f"Kanal {len(entries) + 1}"
            elif not line.startswith("#"):
                # Stream URL or local path
                item_title = pending_title if pending_title else (Path(line).stem if "://" not in line else line.split("/")[-1].split("?")[0])
                pending_title = ""
                entries.append((item_title, line))

        if not entries:
            QMessageBox.information(self, "Bilgi", "M3U oynatma listesinde geçerli akış/dosya bulunamadı.")
            return

        # Show playlist panel and populate items
        self._playlist_panel.setVisible(True)
        self._playlist_panel.load_m3u(entries, name=path.stem)

        # Open and play first item
        first_title, first_target = entries[0]
        if first_target.startswith(("http://", "https://", "rtsp://", "rtmp://")):
            self.open_stream(first_target, name=first_title)
        else:
            resolved_p = (path.parent / first_target).resolve() if not Path(first_target).is_absolute() else Path(first_target)
            if resolved_p.exists():
                self.open_file(resolved_p)
            else:
                self.open_stream(first_target, name=first_title)

    def open_file(self, path: str | Path) -> None:
        """Open and display the given file or URL."""
        path_str = str(path).strip()
        if path_str.startswith(("http://", "https://", "rtsp://", "rtmp://")):
            title = ""
            if hasattr(self, "_playlist_panel") and self._playlist_panel.is_active:
                title = self._playlist_panel.manager._titles.get(path_str, "")
            self.open_stream(path_str, name=title)
            return

        path = Path(path).resolve()

        if not path.is_file():
            QMessageBox.warning(self, loc("error_title"), loc("file_not_found").format(path))
            return

        if path.suffix.lower() in (".m3u", ".m3u8"):
            self._load_m3u_playlist(path)
            return

        # Stop any current video playback
        self._video_player.cleanup()

        # Load file manager with directory contents
        self._file_manager.load_from_file(path)

        if self._file_manager.is_image(path):
            self._show_image(path)
        elif self._file_manager.is_playable_media(path):
            self._show_video(path)
        else:
            QMessageBox.warning(
                self,
                loc("unsupported_format_title"),
                loc("unsupported_format_msg").format(path.suffix),
            )
            return

        self._update_toolbar_info()

    def _show_image(self, path: Path) -> None:
        success = self._image_viewer.load_image(path)
        if not success:
            QMessageBox.warning(
                self,
                loc("error_title"),
                loc("image_load_failed").format(path),
            )
            return

        self._stack.setCurrentIndex(1)
        self._bottom_toolbar.show_image_controls()
        self._adjustments_panel.set_save_visible(True)
        self.setWindowTitle(f"{path.name} — {APP_TITLE}")

        if self._adjustments_panel.has_adjustments():
            self._adjustments_panel.reset()

    def _show_video(self, path: Path) -> None:
        self._video_player.load_video(path)
        self._stack.setCurrentIndex(2)
        self._bottom_toolbar.show_video_controls()
        self._adjustments_panel.set_save_visible(False)
        self._current_image_size = None
        self._bottom_toolbar.set_file_info(self._file_manager.get_file_size_str(path))
        self.setWindowTitle(f"{path.name} — {APP_TITLE}")

        if self._adjustments_panel.has_adjustments():
            self._adjustments_panel.reset()
        else:
            self._video_player.apply_adjustments(0, 0, 1.0)

    def _on_playback_error(self, err_msg: str) -> None:
        """Handle video/audio playback error."""
        QMessageBox.warning(
            self,
            loc("video_error_title"),
            loc("video_error_msg").format(err_msg),
        )

    def _on_image_loaded(self, width: int, height: int) -> None:
        self._current_image_size = (width, height)
        size_str = self._file_manager.get_file_size_str()
        self._bottom_toolbar.set_file_info(f"{width}×{height}  •  {size_str}")

    def _update_toolbar_info(self) -> None:
        current = self._file_manager.current_file
        if current:
            if self._playlist_panel.is_active:
                mgr = self._playlist_panel.manager
                self._top_toolbar.set_file_info(
                    f"📋 {current.name}",
                    mgr.current_index,
                    mgr.count,
                )
            else:
                self._top_toolbar.set_file_info(
                    current.name,
                    self._file_manager.current_index,
                    self._file_manager.file_count,
                )
        else:
            self._top_toolbar.clear()

    # ── Directory Navigation ────────────────────────────────────────────

    def _next_file(self) -> None:
        path = self._file_manager.next_file()
        if path:
            self._navigate_to(path)

    def _previous_file(self) -> None:
        path = self._file_manager.previous_file()
        if path:
            self._navigate_to(path)

    def _navigate_to(self, path: Path) -> None:
        self._video_player.cleanup()

        if self._file_manager.is_image(path):
            self._show_image(path)
        elif self._file_manager.is_playable_media(path):
            self._show_video(path)

        self._update_toolbar_info()

    # ── Playlist Navigation ─────────────────────────────────────────────

    def _playlist_next(self) -> None:
        path_str = self._playlist_panel.next_file()
        if path_str:
            if path_str.lower().startswith(("http://", "https://", "rtsp://", "rtmp://", "udp://")):
                self.open_stream(path_str)
            else:
                self._open_playlist_file(Path(path_str))

    def _playlist_previous(self) -> None:
        path_str = self._playlist_panel.previous_file()
        if path_str:
            if path_str.lower().startswith(("http://", "https://", "rtsp://", "rtmp://", "udp://")):
                self.open_stream(path_str)
            else:
                self._open_playlist_file(Path(path_str))

    def _open_playlist_file(self, path: Path) -> None:
        """Open a file from the playlist without modifying file_manager navigation."""
        if not path.is_file():
            return

        self._video_player.cleanup()
        self._file_manager.load_from_file(path)

        if self._file_manager.is_image(path):
            self._show_image(path)
        elif self._file_manager.is_playable_media(path):
            self._show_video(path)

        self._update_toolbar_info()

    def _add_current_to_playlist(self) -> None:
        current = self._file_manager.current_file
        if current:
            self._playlist_panel.add_current_file(current)

    # ── Fullscreen ──────────────────────────────────────────────────────

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _enter_fullscreen(self) -> None:
        self._top_toolbar.setVisible(False)
        self._bottom_toolbar.setVisible(False)
        self._adjustments_panel.setVisible(False)
        self._playlist_panel.setVisible(False)
        # Ensure buttons start hidden
        self._fs_exit_btn.hide()
        self._fs_prev_btn.hide()
        self._fs_next_btn.hide()
        self.showFullScreen()
        # Start hover detection timer
        self._hover_timer.start()

    def _exit_fullscreen(self) -> None:
        if not self.isFullScreen():
            return
        self._hover_timer.stop()
        self._fs_exit_btn.hide()
        self._fs_prev_btn.hide()
        self._fs_next_btn.hide()
        self._top_toolbar.setVisible(True)
        self._bottom_toolbar.setVisible(True)
        self.showNormal()

    # ── Panel Toggles ───────────────────────────────────────────────────

    def _toggle_adjustments(self) -> None:
        visible = not self._adjustments_panel.isVisible()
        self._adjustments_panel.setVisible(visible)

    def _toggle_playlist(self) -> None:
        visible = not self._playlist_panel.isVisible()
        self._playlist_panel.setVisible(visible)
        if visible:
            self._update_toolbar_info()

    def _on_adjustments_changed(
        self, brightness: int, contrast: int, gamma: float, sharpness: int = 0
    ) -> None:
        if self._stack.currentIndex() == 1:
            self._image_viewer.apply_adjustments(brightness, contrast, gamma, sharpness)
        elif self._stack.currentIndex() == 2:
            self._video_player.apply_adjustments(brightness, contrast, gamma)

    def _show_help_dialog(self) -> None:
        """Open the User Guide and FAQ Dialog."""
        from app.help_dialog import HelpDialog
        dlg = HelpDialog(self)
        dlg.exec()

    def _toggle_language(self) -> None:
        """Toggle active language between Auto -> EN -> TR -> Auto and refresh UI."""
        get_localization().toggle_language()
        self._top_toolbar.retranslate_ui()
        self._bottom_toolbar.retranslate_ui()
        self._retranslate_ui()
        self._show_toast(get_localization().get_toast_message())

    def _set_language(self, lang_code: str) -> None:
        """Set language specifically ('auto', 'tr', or 'en')."""
        loc_mgr = get_localization()
        loc_mgr.set_mode(lang_code)
        self._top_toolbar.retranslate_ui()
        self._bottom_toolbar.retranslate_ui()
        self._retranslate_ui()
        self._show_toast(loc_mgr.get_toast_message())

    def _manual_check_for_updates(self) -> None:
        """Trigger an on-demand update check and notify the user."""
        from app import __version__
        cur_lang = get_localization().current_language
        self._show_toast("Güncellemeler denetleniyor..." if cur_lang == "tr" else "Checking for updates...")
        self._manual_update_worker = UpdateCheckWorker(self)

        def on_finished(success: bool, info: Optional[UpdateInfo], msg: str) -> None:
            if success and info is not None and info.is_newer:
                self._show_update_dialog(info)
            else:
                if success:
                    txt = f"En son sürümü kullanıyorsunuz (v{__version__})" if cur_lang == "tr" else f"You are using the latest version (v{__version__})"
                else:
                    txt = "Güncelleme sunucusuna bağlanılamadı" if cur_lang == "tr" else "Could not reach update server"
                self._show_toast(txt)

        self._manual_update_worker.finished_check.connect(on_finished)
        self._manual_update_worker.start()

    def _show_about_dialog(self) -> None:
        """Show About & Developer Information dialog."""
        from PySide6.QtWidgets import QMessageBox
        from app import __version__
        cur_lang = get_localization().current_language
        title = "Hakkında & Geliştirici" if cur_lang == "tr" else "About & Developer"
        text = (
            f"<h3>MediaViewer v{__version__}</h3>"
            f"<p>{'Hızlı, modern ve güçlü medya görüntüleyici & düzenleyici.' if cur_lang == 'tr' else 'Fast, modern, and powerful media viewer & editor.'}</p>"
            f"<p><b>{'Geliştirici' if cur_lang == 'tr' else 'Developer'}:</b> Erol Dizdar<br>"
            f"<b>Web:</b> <a href='https://www.eroldizdar.tr' style='color: #89b4fa;'>https://www.eroldizdar.tr</a><br>"
            f"<b>GitHub:</b> <a href='https://github.com/edizdar/MediaViewer' style='color: #89b4fa;'>github.com/edizdar/MediaViewer</a></p>"
            f"<hr>"
            f"<p style='color: #a6adc8; font-size: 11px;'>{'Resim, Video, Ses ve RTSP / HLS / M3U Ağ Akışları Desteği' if cur_lang == 'tr' else 'Images, Videos, Audio, and RTSP / HLS / M3U Stream Support'}</p>"
        )
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(title)
        msg_box.setTextFormat(Qt.TextFormat.RichText)
        msg_box.setText(text)
        msg_box.setIcon(QMessageBox.Icon.Information)
        msg_box.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg_box.exec()

    def _retranslate_ui(self) -> None:
        """Update window title and child texts on language change."""
        self._fs_exit_btn.setText(loc("fs_exit_btn"))
        self._fs_exit_btn.setToolTip(loc("fs_exit_tip"))
        self._fs_prev_btn.setToolTip(loc("prev_tip"))
        self._fs_next_btn.setToolTip(loc("next_tip"))
        if hasattr(self, "_welcome"):
            self._welcome.retranslate_ui()
        if hasattr(self, "_adjustments_panel") and hasattr(self._adjustments_panel, "retranslate_ui"):
            self._adjustments_panel.retranslate_ui()
        if hasattr(self, "_image_viewer") and hasattr(self._image_viewer, "retranslate_ui"):
            self._image_viewer.retranslate_ui()
        if hasattr(self, "_video_player") and hasattr(self._video_player, "retranslate_ui"):
            self._video_player.retranslate_ui()
        if self._file_manager.current_file is None:
            self.setWindowTitle(APP_TITLE)
        else:
            self.setWindowTitle(f"{self._file_manager.current_file.name} — {APP_TITLE}")

    def _show_toast(self, message: str, duration_ms: int = 1800) -> None:
        """Display a subtle floating overlay toast notification."""
        if not hasattr(self, "_toast_widget"):
            self._toast_widget = QLabel(self)
            self._toast_widget.setStyleSheet(
                """
                QLabel {
                    background-color: #1e1e2e;
                    color: #89b4fa;
                    border: 1px solid #89b4fa;
                    border-radius: 8px;
                    padding: 8px 18px;
                    font-size: 13px;
                    font-weight: bold;
                }
                """
            )
            self._toast_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._toast_widget.setText(message)
        self._toast_widget.adjustSize()
        x = (self.width() - self._toast_widget.width()) // 2
        y = 52
        self._toast_widget.move(x, y)
        self._toast_widget.show()
        self._toast_widget.raise_()
        QTimer.singleShot(duration_ms, self._toast_widget.hide)

    def _show_upscale_dialog(self) -> None:
        """Open the Smart HD Upscaling Dialog for the current image."""
        if self._stack.currentIndex() != 1:
            QMessageBox.information(
                self,
                "HD Büyütme",
                "HD Akıllı Büyütme özelliği yalnızca fotoğraflarda kullanılabilir.\n"
                "Lütfen bir fotoğraf açın.",
            )
            return

        img = self._image_viewer.get_current_image()
        if img is None:
            return

        from app.upscale_dialog import UpscaleDialog
        dlg = UpscaleDialog(img, self._file_manager.current_file, self)
        dlg.upscaled_image_ready.connect(lambda p: self.open_file(p))
        dlg.exec()

    def _on_snapshot_shortcut(self) -> None:
        """Capture video snapshot when in video mode."""
        if self._stack.currentIndex() == 2:
            self._video_player.capture_frame_and_save()

    def _save_adjusted_image(self) -> None:
        """Save the color-adjusted photo to disk."""
        if self._stack.currentIndex() != 1:
            return

        current = self._file_manager.current_file
        if current is None or not self._file_manager.is_image(current):
            return

        img = self._image_viewer.get_current_image()
        if img is None:
            return

        default_name = f"{current.stem}_adjusted{current.suffix}"
        default_path = str(current.parent / default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Ayarlanmış Fotoğrafı Kaydet",
            default_path,
            f"Fotoğraf (*{current.suffix});;Tüm Dosyalar (*)",
        )
        if save_path:
            success = img.save(save_path)
            if success:
                QMessageBox.information(
                    self,
                    "Kaydedildi",
                    f"Fotoğraf başarıyla kaydedildi:\n{Path(save_path).name}",
                )
                # Rescan directory to pick up the new file
                self._file_manager.load_from_file(Path(save_path))
                self._update_toolbar_info()
            else:
                QMessageBox.warning(
                    self,
                    "Hata",
                    "Fotoğraf kaydedilemedi!",
                )

    def _open_photo_editor(self) -> None:
        """Open the comprehensive Photo Studio Editor for the current image."""
        if self._stack.currentIndex() != 1:
            return
        cur_img = getattr(self._image_viewer, "_original_image", None)
        if cur_img is None or cur_img.isNull():
            return
        from app.photo_editor_dialog import PhotoEditorDialog

        dlg = PhotoEditorDialog(cur_img, self._file_manager.current_file, self)
        dlg.image_saved.connect(lambda saved_path: self.open_file(saved_path))
        dlg.exec()

    def _toggle_image_crop(self) -> None:
        """Toggle interactive crop mode on images."""
        if self._stack.currentIndex() != 1:
            return
        if self._image_viewer.is_cropping:
            self._image_viewer.cancel_crop()
        else:
            self._image_viewer.start_crop()

    def _toggle_video_trim(self) -> None:
        """Toggle video trim controls."""
        if self._stack.currentIndex() != 2:
            return
        self._video_player.toggle_trim()

    def _on_save_shortcut(self) -> None:
        """Save shortcut (Ctrl+S) dispatcher."""
        if self._image_viewer.is_cropping:
            self._image_viewer.save_crop()
        else:
            self._save_adjusted_image()

    def _save_cropped_image(self, cropped_image: QImage) -> None:
        """Save the cropped image to disk."""
        current = self._file_manager.current_file
        if current is None:
            default_name = "kırpılan_resim.jpg"
            default_path = str(Path.home() / default_name)
            suffix = ".jpg"
        else:
            default_name = f"{current.stem}_crop{current.suffix}"
            default_path = str(current.parent / default_name)
            suffix = current.suffix

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Kırpılan Fotoğrafı Kaydet",
            default_path,
            f"Fotoğraf (*{suffix});;Tüm Dosyalar (*)",
        )
        if save_path:
            success = cropped_image.save(save_path)
            if success:
                self._image_viewer.cancel_crop()
                QMessageBox.information(
                    self,
                    "Kaydedildi",
                    f"Fotoğraf başarıyla kırpıldı ve kaydedildi:\n{Path(save_path).name}",
                )
                self._file_manager.load_from_file(Path(save_path))
                self.open_file(save_path)
            else:
                QMessageBox.warning(
                    self,
                    "Hata",
                    "Fotoğraf kaydedilemedi!",
                )

    def _execute_video_trim(
        self,
        video_path: Path,
        start_sec: float,
        end_sec: float,
        crop_box: Optional[tuple[int, int, int, int]] = None,
    ) -> None:
        """Execute video trimming and/or spatial cropping via FFmpeg in a background thread."""
        from app.video_trim import get_ffmpeg_executable, VideoTrimWorker
        ffmpeg_exe = get_ffmpeg_executable()
        if not ffmpeg_exe:
            QMessageBox.warning(
                self,
                "FFmpeg Bulunamadı",
                "Video kesme işlemi için FFmpeg bileşeni bulunamadı.\n"
                "Lütfen FFmpeg'in kurulu olduğundan emin olun.",
            )
            return

        tag_suffix = "_crop" if crop_box is not None else "_trim"
        default_name = f"{video_path.stem}{tag_suffix}{video_path.suffix}"
        default_path = str(video_path.parent / default_name)

        save_title = "Kırpılan Videoyu Kaydet" if crop_box is not None else "Kesilen Videoyu Kaydet"
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            save_title,
            default_path,
            f"Video (*{video_path.suffix});;Tüm Dosyalar (*)",
        )
        if not save_path:
            return

        out_path = Path(save_path)
        if out_path.resolve() == video_path.resolve():
            QMessageBox.warning(
                self,
                "Geçersiz Dosya Adı",
                "Orijinal dosyanın üzerine doğrudan yazılamaz.\nLütfen farklı bir dosya adı seçin.",
            )
            return

        # Show modal waiting progress dialog
        status_msg = (
            "Video alanı ve süresi kırpılıyor, lütfen bekleyin..."
            if crop_box is not None
            else "Video kesiliyor ve kaydediliyor, lütfen bekleyin..."
        )
        progress = QProgressDialog(
            status_msg,
            None,
            0,
            0,
            self,
        )
        progress.setWindowTitle("Video İşleniyor")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()

        # Stop playback during trim
        self._video_player.pause()

        # Run worker
        self._trim_worker = VideoTrimWorker(
            ffmpeg_exe=ffmpeg_exe,
            input_path=video_path,
            output_path=out_path,
            start_sec=start_sec,
            end_sec=end_sec,
            crop_box=crop_box,
            parent=self,
        )

        def on_trim_finished(success: bool, msg: str, final_path: str):
            progress.close()
            if success:
                reply = QMessageBox.question(
                    self,
                    "İşlem Tamamlandı",
                    f"Video başarıyla kaydedildi:\n{out_path.name}\n\n"
                    "Yeni videoyu şimdi açmak ister misiniz?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self.open_file(final_path)
            else:
                QMessageBox.critical(
                    self,
                    "İşlem Hatası",
                    f"Video işlenemedi:\n{msg}",
                )

        self._trim_worker.finished.connect(on_trim_finished)
        self._trim_worker.start()

    def _convert_video_to_compatible(self, video_path: Path) -> None:
        """Convert an unplayable or black-screen video to standard H.264 MP4."""
        from app.video_trim import get_ffmpeg_executable, VideoTranscodeWorker
        ffmpeg_exe = get_ffmpeg_executable()
        if not ffmpeg_exe:
            QMessageBox.warning(
                self,
                "FFmpeg Bulunamadı",
                "Video dönüştürme işlemi için dahili FFmpeg bileşeni bulunamadı.\n"
                "Lütfen uygulamanın dosyalarının eksiksiz olduğundan emin olun.",
            )
            return

        default_name = f"{video_path.stem}_uyumlu.mp4"
        default_path = str(video_path.parent / default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Uyumlu MP4 Olarak Kaydet",
            default_path,
            "MP4 Video (*.mp4);;Tüm Dosyalar (*)",
        )
        if not save_path:
            return

        out_path = Path(save_path)
        if out_path.resolve() == video_path.resolve():
            QMessageBox.warning(
                self,
                "Geçersiz Dosya Adı",
                "Orijinal dosyanın üzerine doğrudan yazılamaz.\nLütfen farklı bir dosya adı seçin.",
            )
            return

        progress = QProgressDialog(
            "Video standart H.264 MP4 formatına dönüştürülüyor...\nLütfen bekleyin.",
            None,
            0,
            0,
            self,
        )
        progress.setWindowTitle("Video Dönüştürülüyor")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()

        self._video_player.pause()

        self._transcode_worker = VideoTranscodeWorker(
            ffmpeg_exe=ffmpeg_exe,
            input_path=video_path,
            output_path=out_path,
            parent=self,
        )

        def on_transcode_finished(success: bool, msg: str, final_path: str):
            progress.close()
            if success:
                reply = QMessageBox.question(
                    self,
                    "Dönüştürme Tamamlandı",
                    f"Video başarıyla standart MP4 formatına dönüştürüldü:\n{out_path.name}\n\n"
                    "Dönüştürülen videoyu şimdi açmak ister misiniz?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self.open_file(final_path)
            else:
                QMessageBox.critical(
                    self,
                    "Dönüştürme Hatası",
                    f"Video dönüştürülemedi:\n{msg}",
                )

        self._transcode_worker.finished.connect(on_transcode_finished)
        self._transcode_worker.start()

    def _on_enhance_shortcut(self) -> None:
        """Toggle smart enhance in video mode or apply smart adjustment in image mode."""
        if self._stack.currentIndex() == 2:
            self._video_player.toggle_smart_enhance()
        elif self._stack.currentIndex() == 1:
            self._adjustments_panel.apply_smart_enhance()
            if self._adjustments_panel.isHidden():
                self._toggle_adjustments()

    def _execute_video_enhance(self, video_path: Path) -> None:
        """Enhance video quality, denoise, and sharpen via FFmpeg in a background thread."""
        from app.video_trim import get_ffmpeg_executable, VideoEnhanceWorker
        ffmpeg_exe = get_ffmpeg_executable()
        if not ffmpeg_exe:
            QMessageBox.warning(
                self,
                "FFmpeg Bulunamadı",
                "Video iyileştirme işlemi için FFmpeg bileşeni bulunamadı.\n"
                "Lütfen FFmpeg'in kurulu olduğundan emin olun.",
            )
            return

        default_name = f"{video_path.stem}_iyilestirilmis.mp4"
        default_path = str(video_path.parent / default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "İyileştirilmiş Videoyu Kaydet",
            default_path,
            "MP4 Video (*.mp4);;Tüm Dosyalar (*)",
        )
        if not save_path:
            return

        out_path = Path(save_path)
        if out_path.resolve() == video_path.resolve():
            QMessageBox.warning(
                self,
                "Geçersiz Dosya Adı",
                "Orijinal dosyanın üzerine doğrudan yazılamaz.\nLütfen farklı bir dosya adı seçin.",
            )
            return

        progress = QProgressDialog(
            "Video parazitleri temizleniyor, kenarlar netleştiriliyor ve renkler canlandırılıyor...\nLütfen bekleyin.",
            None,
            0,
            0,
            self,
        )
        progress.setWindowTitle("Video İyileştiriliyor")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.show()

        self._video_player.pause()

        self._enhance_worker = VideoEnhanceWorker(
            ffmpeg_exe=ffmpeg_exe,
            input_path=video_path,
            output_path=out_path,
            parent=self,
        )

        def on_enhance_finished(success: bool, msg: str, final_path: str):
            progress.close()
            if success:
                reply = QMessageBox.question(
                    self,
                    "İşlem Tamamlandı",
                    f"Video kalitesi başarıyla artırıldı ve kaydedildi:\n{out_path.name}\n\n"
                    "İyileştirilmiş videoyu şimdi açmak ister misiniz?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self.open_file(final_path)
            else:
                QMessageBox.critical(
                    self,
                    "İşlem Hatası",
                    f"Video iyileştirilemedi:\n{msg}",
                )

        self._enhance_worker.finished.connect(on_enhance_finished)
        self._enhance_worker.start()

    # ── Delete ──────────────────────────────────────────────────────────

    def _delete_current_file(self) -> None:
        current = self._file_manager.current_file
        if current is None:
            return

        reply = QMessageBox.question(
            self,
            loc("delete_confirm_title"),
            loc("delete_confirm_msg").format(current.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        file_to_delete = current
        # Release any open media file handle before deleting (required on Windows)
        if self._stack.currentIndex() == 2:
            self._video_player.cleanup()

        try:
            from send2trash import send2trash

            send2trash(str(file_to_delete))
        except ImportError:
            try:
                file_to_delete.unlink()
            except OSError as e:
                QMessageBox.warning(self, loc("error_title"), loc("delete_failed").format(e))
                return
        except Exception as e:
            QMessageBox.warning(self, loc("error_title"), loc("delete_failed").format(e))
            return

        next_path = self._file_manager.delete_current()

        if next_path:
            self._navigate_to(next_path)
            self._update_toolbar_info()
        else:
            self._stack.setCurrentIndex(0)
            self._top_toolbar.clear()
            self._bottom_toolbar.clear()
            self.setWindowTitle(APP_TITLE)

    # ── Drag & Drop ─────────────────────────────────────────────────────

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        for url in urls:
            if url.isLocalFile():
                file_path = url.toLocalFile()
                suffix = Path(file_path).suffix.lower()
                if suffix in FileManager.ALL_EXTENSIONS:
                    self.open_file(file_path)
                    return
        event.ignore()

    def _on_mode_selected(self, mode: str) -> None:
        """Handle explicit mode selection from menu and persist to settings."""
        self.set_mode(mode)
        if hasattr(self, "_settings"):
            self._settings.setValue("app_mode", mode)
        msg = loc("toast_mode_simple") if mode == "simple" else loc("toast_mode_advanced")
        self._show_toast(msg)

    def _toggle_mode(self) -> None:
        """Toggle between Simple (viewing only) and Advanced (editing tools) mode."""
        current = getattr(self, "_current_mode", "advanced")
        new_mode = "simple" if current == "advanced" else "advanced"
        self._on_mode_selected(new_mode)

    def set_mode(self, mode: str) -> None:
        """Apply simple or advanced mode to toolbars and panels."""
        self._current_mode = mode
        if hasattr(self, "_top_toolbar"):
            self._top_toolbar.set_mode(mode)
        is_advanced = mode == "advanced"
        if hasattr(self, "_bottom_toolbar"):
            self._bottom_toolbar.set_editing_visible(is_advanced)
        if not is_advanced and hasattr(self, "_adjustments_panel"):
            self._adjustments_panel.setVisible(False)

    def closeEvent(self, event) -> None:
        """Safely terminate any background FFmpeg workers and players on exit."""
        if hasattr(self, "_video_player") and self._video_player:
            self._video_player.cleanup()
        for worker_attr in ("_update_worker", "_manual_update_worker"):
            w = getattr(self, worker_attr, None)
            if w is not None and w.isRunning():
                w.quit()
                w.wait(500)
        if hasattr(self, "_trim_worker") and self._trim_worker and self._trim_worker.isRunning():
            self._trim_worker.terminate()
            self._trim_worker.wait(1000)
        if (
            hasattr(self, "_transcode_worker")
            and self._transcode_worker
            and self._transcode_worker.isRunning()
        ):
            self._transcode_worker.terminate()
            self._transcode_worker.wait(1000)
        if (
            hasattr(self, "_enhance_worker")
            and self._enhance_worker
            and self._enhance_worker.isRunning()
        ):
            self._enhance_worker.terminate()
            self._enhance_worker.wait(1000)
        super().closeEvent(event)
