"""Playlist panel and manager for the Media Viewer application."""

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFrame,
    QFileDialog,
    QMessageBox,
    QAbstractItemView,
    QSizePolicy,
)

from app.file_manager import FileManager
from app.localization import loc

STREAM_SCHEMES = (
    "http://",
    "https://",
    "rtsp://",
    "rtsps://",
    "rtmp://",
    "rtmps://",
    "udp://",
    "mms://",
)


def is_stream_url(target: Path | str) -> bool:
    """Return True if target is a supported network stream URL."""
    return str(target).strip().lower().startswith(STREAM_SCHEMES)


def parse_extinf_title(line: str, fallback: str = "") -> str:
    """Extract channel/item title from an #EXTINF line, ignoring commas inside quoted attributes."""
    in_quotes = False
    comma_idx = -1
    for i, ch in enumerate(line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            comma_idx = i
            break
    if comma_idx != -1 and comma_idx < len(line) - 1:
        title = line[comma_idx + 1:].strip()
        if title:
            return title
    return fallback


# ── Playlist file format ────────────────────────────────────────────────
PLAYLIST_FILTER = (
    "M3U Çalma Listesi (*.m3u8 *.m3u);;MediaViewer Listesi (*.mvpl);;Tüm Dosyalar (*)"
)


def get_playlist_filter() -> str:
    """Return localized file dialog filter for playlists."""
    return loc("playlist_filter")


class PlaylistManager:
    """Data model: an ordered list of media file paths or stream URLs with a cursor."""

    def __init__(self) -> None:
        self._files: list[Path | str] = []
        self._titles: dict[str, str] = {}
        self._current_index: int = -1
        self._name: str = loc("playlist_default_name")
        self._save_path: Optional[Path] = None
        self._modified: bool = False

    # ── Properties ──────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = value

    @property
    def files(self) -> list[Path | str]:
        return list(self._files)

    @property
    def count(self) -> int:
        return len(self._files)

    @property
    def current_index(self) -> int:
        return self._current_index

    @property
    def current_file(self) -> Optional[Path | str]:
        if 0 <= self._current_index < len(self._files):
            return self._files[self._current_index]
        return None

    @property
    def is_empty(self) -> bool:
        return len(self._files) == 0

    @property
    def is_modified(self) -> bool:
        return self._modified

    @property
    def save_path(self) -> Optional[Path]:
        return self._save_path

    # ── Mutation ────────────────────────────────────────────────────────

    def get_title(self, target: Path | str) -> str:
        key = str(target)
        if key in self._titles:
            return self._titles[key]
        if isinstance(target, Path):
            return target.name
        return target.split("?")[0].rstrip("/").split("/")[-1] or target

    def add_entry(self, target: Path | str, title: str = "") -> None:
        """Add a single file path or stream URL to the playlist."""
        target_str = str(target).strip()
        if not target_str:
            return
        if is_stream_url(target_str):
            self._files.append(target_str)
            if title:
                self._titles[target_str] = title
            self._modified = True
            if self._current_index == -1:
                self._current_index = 0
        else:
            p = Path(target_str).resolve()
            self._files.append(p)
            if title:
                self._titles[str(p)] = title
            self._modified = True
            if self._current_index == -1:
                self._current_index = 0

    def add_file(self, path: Path) -> None:
        """Add a single file to the end of the playlist."""
        self.add_entry(path)

    def add_files(self, paths: list[Path]) -> None:
        for p in paths:
            self.add_file(p)

    def remove_at(self, index: int) -> None:
        if 0 <= index < len(self._files):
            removed = self._files.pop(index)
            removed_key = str(removed)
            if all(str(f) != removed_key for f in self._files):
                self._titles.pop(removed_key, None)
            self._modified = True
            if not self._files:
                self._current_index = -1
            elif index < self._current_index:
                self._current_index -= 1
            elif self._current_index >= len(self._files):
                self._current_index = len(self._files) - 1

    def remove_matching(self, target: Path | str) -> bool:
        """Remove all playlist entries matching the given path/URL."""
        target_key = str(target if is_stream_url(target) else Path(target).resolve())
        removed_any = False
        for i in range(len(self._files) - 1, -1, -1):
            if str(self._files[i]) == target_key:
                self.remove_at(i)
                removed_any = True
        return removed_any

    def reorder(self, new_files: list[Path | str]) -> None:
        """Sync internal file order after drag-and-drop reordering."""
        cur_item = self.current_file
        self._files = list(new_files)
        self._modified = True
        if not self._files:
            self._current_index = -1
        elif cur_item is not None:
            try:
                self._current_index = self._files.index(cur_item)
            except ValueError:
                self._current_index = min(max(self._current_index, 0), len(self._files) - 1)

    def move_up(self, index: int) -> bool:
        if 0 < index < len(self._files):
            self._files[index], self._files[index - 1] = (
                self._files[index - 1],
                self._files[index],
            )
            self._modified = True
            if self._current_index == index:
                self._current_index = index - 1
            elif self._current_index == index - 1:
                self._current_index = index
            return True
        return False

    def move_down(self, index: int) -> bool:
        if 0 <= index < len(self._files) - 1:
            self._files[index], self._files[index + 1] = (
                self._files[index + 1],
                self._files[index],
            )
            self._modified = True
            if self._current_index == index:
                self._current_index = index + 1
            elif self._current_index == index + 1:
                self._current_index = index
            return True
        return False

    def clear(self) -> None:
        self._files.clear()
        self._titles.clear()
        self._current_index = -1
        self._modified = True

    # ── Navigation ──────────────────────────────────────────────────────

    def go_to(self, index: int) -> Optional[Path | str]:
        if 0 <= index < len(self._files):
            self._current_index = index
            return self.current_file
        return None

    def next_file(self) -> Optional[Path | str]:
        if not self._files:
            return None
        self._current_index = (self._current_index + 1) % len(self._files)
        return self.current_file

    def previous_file(self) -> Optional[Path | str]:
        if not self._files:
            return None
        self._current_index = (self._current_index - 1) % len(self._files)
        return self.current_file

    # ── Persistence ─────────────────────────────────────────────────────

    def save(self, path: Path) -> None:
        path = Path(path)
        if path.suffix.lower() in (".m3u", ".m3u8"):
            lines = ["#EXTM3U"]
            for f in self._files:
                f_str = str(f)
                title = self._titles.get(
                    f_str,
                    Path(f_str).stem
                    if not is_stream_url(f_str)
                    else f_str.split("?")[0].rstrip("/").split("/")[-1] or loc("stream_default_name"),
                )
                lines.append(f"#EXTINF:-1,{title}")
                lines.append(f_str)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        else:
            data = {
                "name": self._name,
                "files": [str(f) for f in self._files],
                "titles": self._titles,
            }
            if not path.suffix:
                path = path.with_suffix(".mvpl")
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self._save_path = path
        self._modified = False

    def load(self, path: Path) -> bool:
        try:
            p_path = Path(path)
            raw_text = p_path.read_text(encoding="utf-8-sig", errors="ignore")
            if p_path.suffix.lower() in (".m3u", ".m3u8") or raw_text.lstrip().startswith("#EXTM3U"):
                self._name = p_path.stem
                self._files = []
                self._titles = {}
                pending_title: Optional[str] = None
                for raw_line in raw_text.splitlines():
                    line = raw_line.strip()
                    if not line:
                        continue
                    if line.startswith("#EXTINF:"):
                        parsed_title = parse_extinf_title(line)
                        if parsed_title:
                            pending_title = parsed_title
                    elif line.startswith("#"):
                        continue
                    else:
                        if is_stream_url(line):
                            self._files.append(line)
                            if pending_title:
                                self._titles[line] = pending_title
                        else:
                            local_p = Path(line)
                            if not local_p.is_absolute():
                                local_p = (p_path.parent / local_p).resolve()
                            if local_p.exists():
                                self._files.append(local_p)
                                if pending_title:
                                    self._titles[str(local_p)] = pending_title
                        pending_title = None
                self._current_index = 0 if self._files else -1
                self._save_path = p_path
                self._modified = False
                return True

            data = json.loads(raw_text)
            if not isinstance(data, dict):
                return False
            raw_files = data.get("files", [])
            if not isinstance(raw_files, list):
                return False
            raw_titles = data.get("titles", {})
            self._name = str(data.get("name") or p_path.stem)
            self._titles = (
                {str(k): str(v) for k, v in raw_titles.items()}
                if isinstance(raw_titles, dict)
                else {}
            )
            self._files = []
            for f in raw_files:
                f_str = str(f).strip()
                if not f_str:
                    continue
                if is_stream_url(f_str):
                    self._files.append(f_str)
                else:
                    p = Path(f_str)
                    if p.exists():
                        self._files.append(p)
            self._current_index = 0 if self._files else -1
            self._save_path = p_path
            self._modified = False
            return True
        except (json.JSONDecodeError, KeyError, TypeError, ValueError, OSError):
            return False

    def new(self, name: Optional[str] = None) -> None:
        self._files.clear()
        self._titles.clear()
        self._current_index = -1
        self._name = name if name is not None else loc("playlist_default_name")
        self._save_path = None
        self._modified = False


# ── Helpers ─────────────────────────────────────────────────────────────

def _file_icon(path: Path | str) -> str:
    """Return an emoji icon based on file or stream type."""
    if is_stream_url(path):
        return "📺"
    path_str = str(path).lower()
    ext = Path(path_str.split("?")[0]).suffix.lower()
    if ext in FileManager.IMAGE_EXTENSIONS:
        return "🖼"
    elif ext in FileManager.VIDEO_EXTENSIONS:
        return "🎬"
    elif ext in FileManager.AUDIO_EXTENSIONS:
        return "🎵"
    return "📄"


def _small_button(text: str, tooltip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedHeight(28)
    btn.setStyleSheet(
        """
        QPushButton {
            background-color: #313244;
            color: #cdd6f4;
            border: 1px solid #45475a;
            border-radius: 4px;
            padding: 2px 8px;
            font-size: 12px;
        }
        QPushButton:hover {
            background-color: #45475a;
            border-color: #89b4fa;
        }
        QPushButton:pressed {
            background-color: #585b70;
        }
        """
    )
    return btn


# ── Panel Widget ────────────────────────────────────────────────────────


class PlaylistPanel(QWidget):
    """Left-side panel for managing and navigating playlists."""

    file_selected = Signal(str)       # path of file to open
    playlist_changed = Signal(bool)   # True if playlist has items (active)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("playlistPanel")
        self.setFixedWidth(260)
        self.setStyleSheet(
            """
            QWidget#playlistPanel {
                background-color: #181825;
                border-right: 1px solid #313244;
            }
            """
        )

        self._manager = PlaylistManager()
        self._using_default_name = True
        self._setup_ui()
        self._connect_signals()

    @property
    def manager(self) -> PlaylistManager:
        return self._manager

    @property
    def is_active(self) -> bool:
        """True when the playlist has items and the panel is shown (not explicitly hidden)."""
        return not self.isHidden() and not self._manager.is_empty

    # ── UI ──────────────────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        # Title
        self._title_label = QLabel(loc("playlist_title"))
        self._title_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #cdd6f4; padding-bottom: 2px;"
        )
        layout.addWidget(self._title_label)

        # Playlist name
        self._name_label = QLabel(loc("playlist_default_name"))
        self._name_label.setStyleSheet(
            "font-size: 12px; color: #a6adc8; padding-bottom: 4px;"
        )
        layout.addWidget(self._name_label)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #313244; max-height: 1px;")
        layout.addWidget(sep)

        # ── Top buttons: New, Open, Save ──
        top_row = QHBoxLayout()
        top_row.setSpacing(4)

        self._new_btn = _small_button(loc("playlist_new_btn"), loc("playlist_new_tip"))
        top_row.addWidget(self._new_btn)

        self._open_btn = _small_button(loc("playlist_open_btn"), loc("playlist_open_tip"))
        top_row.addWidget(self._open_btn)

        self._save_btn = _small_button(loc("playlist_save_btn"), loc("playlist_save_tip"))
        top_row.addWidget(self._save_btn)

        layout.addLayout(top_row)

        # ── File list ──
        self._list_widget = QListWidget()
        self._list_widget.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._list_widget.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self._list_widget.setStyleSheet(
            """
            QListWidget {
                background-color: #1e1e2e;
                border: 1px solid #313244;
                border-radius: 4px;
                color: #cdd6f4;
                font-size: 12px;
                outline: none;
            }
            QListWidget::item {
                padding: 5px 8px;
                border-bottom: 1px solid #313244;
            }
            QListWidget::item:selected {
                background-color: #313244;
                color: #89b4fa;
            }
            QListWidget::item:hover {
                background-color: #282839;
            }
            """
        )
        layout.addWidget(self._list_widget, stretch=1)

        # ── Item count ──
        self._count_label = QLabel(loc("playlist_count").format(0))
        self._count_label.setStyleSheet("font-size: 11px; color: #6c7086;")
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._count_label)

        # ── Bottom buttons: Add, Remove, Move, Clear ──
        add_row = QHBoxLayout()
        add_row.setSpacing(4)

        self._add_current_btn = _small_button(
            loc("playlist_add_current_btn"), loc("playlist_add_current_tip")
        )
        add_row.addWidget(self._add_current_btn)

        self._add_files_btn = _small_button(
            loc("playlist_add_files_btn"), loc("playlist_add_files_tip")
        )
        add_row.addWidget(self._add_files_btn)

        layout.addLayout(add_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(4)

        self._remove_btn = _small_button("✕", loc("playlist_remove_tip"))
        self._remove_btn.setFixedWidth(36)
        action_row.addWidget(self._remove_btn)

        self._up_btn = _small_button("▲", loc("playlist_move_up_tip"))
        self._up_btn.setFixedWidth(36)
        action_row.addWidget(self._up_btn)

        self._down_btn = _small_button("▼", loc("playlist_move_down_tip"))
        self._down_btn.setFixedWidth(36)
        action_row.addWidget(self._down_btn)

        action_row.addStretch()

        self._clear_btn = _small_button(loc("playlist_clear_btn"), loc("playlist_clear_tip"))
        action_row.addWidget(self._clear_btn)

        layout.addLayout(action_row)

    def _connect_signals(self) -> None:
        self._new_btn.clicked.connect(self._on_new)
        self._open_btn.clicked.connect(self._on_open)
        self._save_btn.clicked.connect(self._on_save)
        self._add_files_btn.clicked.connect(self._on_add_files)
        self._remove_btn.clicked.connect(self._on_remove)
        self._up_btn.clicked.connect(self._on_move_up)
        self._down_btn.clicked.connect(self._on_move_down)
        self._clear_btn.clicked.connect(self._on_clear)
        self._list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._list_widget.model().rowsMoved.connect(self._on_rows_moved)

    # ── Public API ──────────────────────────────────────────────────────

    def retranslate_ui(self) -> None:
        """Update labels and tooltips when application language changes."""
        self._title_label.setText(loc("playlist_title"))
        if self._using_default_name:
            self._manager.name = loc("playlist_default_name")
            self._name_label.setText(self._manager.name)
        self._new_btn.setText(loc("playlist_new_btn"))
        self._new_btn.setToolTip(loc("playlist_new_tip"))
        self._open_btn.setText(loc("playlist_open_btn"))
        self._open_btn.setToolTip(loc("playlist_open_tip"))
        self._save_btn.setText(loc("playlist_save_btn"))
        self._save_btn.setToolTip(loc("playlist_save_tip"))
        self._add_current_btn.setText(loc("playlist_add_current_btn"))
        self._add_current_btn.setToolTip(loc("playlist_add_current_tip"))
        self._add_files_btn.setText(loc("playlist_add_files_btn"))
        self._add_files_btn.setToolTip(loc("playlist_add_files_tip"))
        self._remove_btn.setToolTip(loc("playlist_remove_tip"))
        self._up_btn.setToolTip(loc("playlist_move_up_tip"))
        self._down_btn.setToolTip(loc("playlist_move_down_tip"))
        self._clear_btn.setText(loc("playlist_clear_btn"))
        self._clear_btn.setToolTip(loc("playlist_clear_tip"))
        self._update_count_label()

    def add_current_file(self, path: Path) -> None:
        """Add a file to the playlist (called by MainWindow)."""
        self._manager.add_file(path)
        self._refresh_list()

    def add_current_stream(self, url: str, title: str = "") -> None:
        """Add a network stream URL to the playlist (called by MainWindow)."""
        self._manager.add_entry(url, title=title)
        self._refresh_list()

    def remove_file(self, path: Path | str) -> bool:
        """Remove entries matching the deleted path from the playlist and refresh."""
        if self._manager.remove_matching(path):
            self._refresh_list()
            return True
        return False

    def highlight_current(self, index: int) -> None:
        """Highlight the currently playing item."""
        if 0 <= index < self._list_widget.count():
            self._list_widget.setCurrentRow(index)

    def next_file(self) -> Optional[str]:
        path = self._manager.next_file()
        if path:
            self.highlight_current(self._manager.current_index)
            return str(path)
        return None

    def previous_file(self) -> Optional[str]:
        path = self._manager.previous_file()
        if path:
            self.highlight_current(self._manager.current_index)
            return str(path)
        return None

    # ── Private Slots ───────────────────────────────────────────────────

    def _on_new(self) -> None:
        self._manager.new()
        self._using_default_name = True
        self._refresh_list()
        self._name_label.setText(self._manager.name)

    def _on_open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, loc("playlist_open_dialog"), "", get_playlist_filter()
        )
        if path:
            if self._manager.load(Path(path)):
                self._using_default_name = False
                self._name_label.setText(self._manager.name)
                self._refresh_list()
                # Auto-play first file
                first = self._manager.go_to(0)
                if first:
                    self.highlight_current(0)
                    self.file_selected.emit(str(first))
            else:
                QMessageBox.warning(
                    self,
                    loc("error_title"),
                    loc("playlist_load_failed").format(path),
                )

    def _on_save(self) -> None:
        if self._manager.save_path:
            try:
                self._manager.save(self._manager.save_path)
            except OSError as e:
                QMessageBox.warning(
                    self,
                    loc("error_title"),
                    loc("playlist_save_failed").format(e),
                )
        else:
            self._on_save_as()

    def _on_save_as(self) -> None:
        desktop = Path.home() / "Desktop"
        base_dir = desktop if desktop.is_dir() else Path.home()
        path, _ = QFileDialog.getSaveFileName(
            self,
            loc("playlist_save_dialog"),
            str(base_dir / f"{self._manager.name}.m3u8"),
            get_playlist_filter(),
        )
        if path:
            try:
                self._manager.name = Path(path).stem
                self._using_default_name = False
                self._name_label.setText(self._manager.name)
                self._manager.save(Path(path))
            except OSError as e:
                QMessageBox.warning(
                    self,
                    loc("error_title"),
                    loc("playlist_save_failed").format(e),
                )

    def _on_add_files(self) -> None:
        file_filter = FileManager.get_file_filter()
        paths, _ = QFileDialog.getOpenFileNames(
            self, loc("playlist_add_files_dialog"), "", file_filter
        )
        if paths:
            self._manager.add_files([Path(p) for p in paths])
            self._refresh_list()

    def _on_rows_moved(self, *_args) -> None:
        """Sync PlaylistManager order whenever items are reordered via drag-and-drop."""
        reordered: list[Path | str] = []
        for i in range(self._list_widget.count()):
            item = self._list_widget.item(i)
            if item is not None:
                data = item.data(Qt.ItemDataRole.UserRole)
                if data is not None:
                    reordered.append(data)
        if len(reordered) == self._manager.count:
            self._manager.reorder(reordered)

    def _on_remove(self) -> None:
        row = self._list_widget.currentRow()
        if row >= 0:
            self._manager.remove_at(row)
            self._refresh_list()

    def _on_move_up(self) -> None:
        row = self._list_widget.currentRow()
        if self._manager.move_up(row):
            self._refresh_list()
            self._list_widget.setCurrentRow(row - 1)

    def _on_move_down(self) -> None:
        row = self._list_widget.currentRow()
        if self._manager.move_down(row):
            self._refresh_list()
            self._list_widget.setCurrentRow(row + 1)

    def _on_clear(self) -> None:
        self._manager.clear()
        self._refresh_list()

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        row = self._list_widget.row(item)
        path = self._manager.go_to(row)
        if path:
            self.file_selected.emit(str(path))

    # ── Refresh & M3U ───────────────────────────────────────────────────

    def load_m3u(self, entries: list[tuple[str, str]], name: str = "M3U") -> None:
        """Load parsed M3U items (title, url_or_path) and refresh list."""
        self._manager.new(name)
        self._using_default_name = False
        for title, target in entries:
            self._manager.add_entry(target, title=title)
        self._name_label.setText(name)
        self._refresh_list()

    def _update_count_label(self) -> None:
        count = self._manager.count
        self._count_label.setText(
            loc("playlist_count_one") if count == 1 else loc("playlist_count").format(count)
        )

    def _refresh_list(self) -> None:
        """Rebuild the QListWidget from the manager's file list."""
        self._list_widget.clear()
        for f in self._manager.files:
            icon = _file_icon(f)
            title = self._manager.get_title(f)
            item = QListWidgetItem(f"{icon}  {title}")
            item.setData(Qt.ItemDataRole.UserRole, f)
            item.setToolTip(str(f))
            self._list_widget.addItem(item)

        self._update_count_label()

        if self._manager.current_index >= 0:
            self._list_widget.setCurrentRow(self._manager.current_index)

        self.playlist_changed.emit(not self._manager.is_empty)
