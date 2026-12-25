"""Dialog for opening and managing network streams (RTSP, HLS, M3U, HTTP)."""

import json
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QWidget,
    QListWidget,
    QListWidgetItem,
    QRadioButton,
    QButtonGroup,
    QCheckBox,
    QMessageBox,
    QFileDialog,
)

from app.localization import loc
from app.playlist import is_stream_url

STREAMS_FILE = Path.home() / ".mediaviewer" / "saved_streams.json"

DEFAULT_SAMPLE_STREAMS = [
    {
        "name": "🎥 Wowza Demo (RTSP Live / Test Stream)",
        "url": "rtsp://wowzaec2demo.streamlock.net/vod/mp4:BigBuckBunny_115k.mp4",
        "buffer_mode": "low_latency",
    },
    {
        "name": "🎥 Test Pattern (RTSP Demo)",
        "url": "rtsp://rtsp.stream/pattern",
        "buffer_mode": "low_latency",
    },
    {
        "name": "🎬 Big Buck Bunny (HLS Live / VOD)",
        "url": "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8",
        "buffer_mode": "balanced",
    },
    {
        "name": "🎬 Sintel (HLS Multi-Quality)",
        "url": "https://bitdash-a.akamaihd.net/content/sintel/hls/playlist.m3u8",
        "buffer_mode": "balanced",
    },
    {
        "name": "🎬 Tears of Steel (HLS Demo)",
        "url": "https://demo.unified-streaming.com/k8s/features/stable/video/tears-of-steel/tears-of-steel.ism/.m3u8",
        "buffer_mode": "balanced",
    },
]


def _default_stream_name(url: str) -> str:
    return url.split("?")[0].rstrip("/").split("/")[-1] or loc("stream_default_name")


def _is_local_m3u_file(value: str) -> bool:
    if not value or is_stream_url(value):
        return False
    if not value.lower().endswith((".m3u", ".m3u8")):
        return False
    try:
        return Path(value).is_file()
    except OSError:
        return False


def _save_streams_list(streams: list[dict], streams_file: Path = STREAMS_FILE) -> None:
    try:
        streams_file.parent.mkdir(parents=True, exist_ok=True)
        with open(streams_file, "w", encoding="utf-8") as f:
            json.dump(streams, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_saved_streams(streams_file: Path = STREAMS_FILE) -> list[dict]:
    """Load and validate saved network stream bookmarks from disk."""
    streams: list[dict] = []
    if streams_file.exists():
        try:
            with open(streams_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, list):
                streams = [
                    {
                        "name": str(s.get("name") or _default_stream_name(s["url"])),
                        "url": str(s["url"]).strip(),
                        "buffer_mode": (
                            "low_latency"
                            if s.get("buffer_mode") == "low_latency"
                            else "balanced"
                        ),
                    }
                    for s in loaded
                    if isinstance(s, dict) and isinstance(s.get("url"), str) and s["url"].strip()
                ]
            else:
                streams = [dict(s) for s in DEFAULT_SAMPLE_STREAMS]
        except Exception:
            streams = [dict(s) for s in DEFAULT_SAMPLE_STREAMS]
    else:
        streams = [dict(s) for s in DEFAULT_SAMPLE_STREAMS]
        _save_streams_list(streams, streams_file)

    has_rtsp = any("rtsp://" in s["url"].lower() for s in streams)
    if not has_rtsp:
        for sample in reversed(DEFAULT_SAMPLE_STREAMS):
            if "rtsp://" in sample["url"].lower():
                streams.insert(0, dict(sample))
        _save_streams_list(streams, streams_file)

    return streams


def save_stream_bookmark(
    url: str,
    name: str,
    buffer_mode: str = "balanced",
    streams_file: Path = STREAMS_FILE,
) -> list[dict]:
    """Add or update a stream bookmark on disk without instantiating any UI widgets."""
    streams = load_saved_streams(streams_file)
    streams = [s for s in streams if s.get("url") != url]
    streams.insert(0, {
        "name": name,
        "url": url,
        "buffer_mode": "low_latency" if buffer_mode == "low_latency" else "balanced",
    })
    _save_streams_list(streams, streams_file)
    return streams


class NetworkStreamDialog(QDialog):
    """Dialog allowing users to enter a network stream URL, pick from saved streams, or open auto-discovered M3U files."""

    stream_selected = Signal(str, str, str)  # url, name, buffer_mode
    m3u_file_selected = Signal(str)          # local .m3u / .m3u8 file path

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(loc("stream_dialog_title"))
        self.resize(520, 420)
        self.setModal(True)

        self._streams_file = STREAMS_FILE
        self._saved_streams: list[dict] = []
        self._load_saved_streams()

        self._init_ui()

    def _load_saved_streams(self) -> None:
        self._saved_streams = load_saved_streams(self._streams_file)

    def _save_streams_to_disk(self) -> None:
        _save_streams_list(self._saved_streams, self._streams_file)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(12)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._create_new_stream_tab(), loc("stream_tab_new"))
        self._tabs.addTab(self._create_saved_streams_tab(), loc("stream_tab_saved"))
        self._tabs.addTab(self._create_local_m3u_tab(), loc("stream_tab_m3u"))
        self._tabs.currentChanged.connect(self._on_tab_changed)
        main_layout.addWidget(self._tabs)

        # Dialog Buttons
        btn_layout = QHBoxLayout()

        self._save_only_btn = QPushButton(loc("stream_save_only_btn"))
        self._save_only_btn.setToolTip(loc("stream_save_only_tip"))
        self._save_only_btn.clicked.connect(self._on_save_only_clicked)
        btn_layout.addWidget(self._save_only_btn)

        btn_layout.addStretch()

        self._cancel_btn = QPushButton(loc("stream_cancel_btn"))
        self._cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self._cancel_btn)

        self._play_btn = QPushButton(loc("stream_play_btn"))
        self._play_btn.setStyleSheet("font-weight: bold; background-color: #007acc; color: white;")
        self._play_btn.clicked.connect(self._on_play_clicked)
        btn_layout.addWidget(self._play_btn)

        main_layout.addLayout(btn_layout)

    def _on_tab_changed(self, index: int) -> None:
        self._save_only_btn.setVisible(index == 0)

    def _create_new_stream_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        # URL Input
        layout.addWidget(QLabel(loc("stream_url_label")))
        self._url_input = QLineEdit()
        self._url_input.setPlaceholderText(loc("stream_url_placeholder"))
        self._url_input.textChanged.connect(self._on_url_changed)
        layout.addWidget(self._url_input)

        hint_label = QLabel(loc("stream_url_hint"))
        hint_label.setWordWrap(True)
        hint_label.setStyleSheet("color: #a6adc8; font-size: 11px;")
        layout.addWidget(hint_label)

        # Name Input
        layout.addWidget(QLabel(loc("stream_name_label")))
        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText(loc("stream_name_placeholder"))
        layout.addWidget(self._name_input)

        # Buffer Latency Options
        layout.addWidget(QLabel(loc("stream_buffer_label")))
        buf_layout = QHBoxLayout()
        self._btn_group = QButtonGroup(self)

        self._radio_low_latency = QRadioButton(loc("stream_mode_low_latency"))
        self._radio_balanced = QRadioButton(loc("stream_mode_balanced"))
        self._radio_balanced.setChecked(True)

        self._btn_group.addButton(self._radio_low_latency, 1)
        self._btn_group.addButton(self._radio_balanced, 2)
        buf_layout.addWidget(self._radio_low_latency)
        buf_layout.addWidget(self._radio_balanced)
        layout.addLayout(buf_layout)

        # Save Stream Checkbox
        self._save_check = QCheckBox(loc("stream_save_checkbox"))
        self._save_check.setChecked(True)
        layout.addWidget(self._save_check)

        layout.addStretch()
        return widget

    def _create_saved_streams_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(8)

        layout.addWidget(QLabel(loc("stream_saved_label")))
        self._stream_list = QListWidget()
        self._stream_list.itemDoubleClicked.connect(self._on_saved_item_double_clicked)
        self._populate_saved_list()
        layout.addWidget(self._stream_list)

        actions_layout = QHBoxLayout()
        self._del_stream_btn = QPushButton(loc("stream_delete_btn"))
        self._del_stream_btn.clicked.connect(self._on_delete_saved_stream)
        actions_layout.addWidget(self._del_stream_btn)

        self._edit_stream_btn = QPushButton(loc("stream_edit_btn"))
        self._edit_stream_btn.clicked.connect(self._on_edit_saved_stream)
        actions_layout.addWidget(self._edit_stream_btn)

        actions_layout.addStretch()
        layout.addLayout(actions_layout)

        return widget

    def _create_local_m3u_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.addWidget(QLabel(loc("stream_local_m3u_label")))
        header_row.addStretch()
        pick_btn = QPushButton(loc("stream_pick_m3u_btn"))
        pick_btn.clicked.connect(self._on_pick_local_m3u)
        header_row.addWidget(pick_btn)
        layout.addLayout(header_row)

        self._local_m3u_list = QListWidget()
        self._local_m3u_list.itemDoubleClicked.connect(self._on_local_m3u_double_clicked)
        self._populate_local_m3u_list()
        layout.addWidget(self._local_m3u_list)

        hint = QLabel(loc("stream_local_m3u_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #a6adc8; font-size: 11px;")
        layout.addWidget(hint)
        return widget

    def _scan_local_m3u_files(self) -> list[Path]:
        found: list[Path] = []
        seen: set[str] = set()
        home = Path.home()
        search_dirs = [
            home / "Downloads",
            home / "Desktop",
            home / "Documents",
            home / "Videos",
        ]
        for d in search_dirs:
            if not d.is_dir():
                continue
            try:
                for p in d.iterdir():
                    try:
                        if p.is_file() and p.suffix.lower() in (".m3u", ".m3u8"):
                            key = str(p.resolve()).lower()
                            if key not in seen:
                                seen.add(key)
                                found.append(p)
                    except OSError:
                        continue
            except OSError:
                continue

        def _safe_mtime(path: Path) -> float:
            try:
                return path.stat().st_mtime
            except OSError:
                return 0.0

        found.sort(key=_safe_mtime, reverse=True)
        return found

    def _populate_local_m3u_list(self) -> None:
        self._local_m3u_list.clear()
        files = self._scan_local_m3u_files()
        if not files:
            empty = QListWidgetItem(loc("stream_local_m3u_empty"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self._local_m3u_list.addItem(empty)
            return
        for p in files:
            item = QListWidgetItem(f"📋 {p.name}\n  {p}")
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            self._local_m3u_list.addItem(item)

    def _on_pick_local_m3u(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            loc("stream_pick_m3u_title"),
            "",
            loc("stream_pick_m3u_filter"),
        )
        if file_path:
            self._open_and_remember_local_m3u(file_path)

    def _on_local_m3u_double_clicked(self, item: QListWidgetItem) -> None:
        path_str = item.data(Qt.ItemDataRole.UserRole)
        if path_str:
            self._open_and_remember_local_m3u(path_str)

    def _open_and_remember_local_m3u(self, path_str: str) -> None:
        p = Path(path_str)
        if not p.is_file():
            QMessageBox.warning(self, loc("error_title"), loc("file_not_found").format(p))
            self._populate_local_m3u_list()
            return
        self._saved_streams = [s for s in self._saved_streams if s.get("url") != str(p)]
        self._saved_streams.insert(0, {
            "name": f"📋 {p.name}",
            "url": str(p),
            "buffer_mode": "balanced",
        })
        self._save_streams_to_disk()
        self._populate_saved_list()
        self.m3u_file_selected.emit(str(p))
        self.accept()

    def _populate_saved_list(self) -> None:
        self._stream_list.clear()
        for s in self._saved_streams:
            mode_badge = (
                loc("stream_mode_low_badge")
                if s.get("buffer_mode") == "low_latency"
                else loc("stream_mode_balanced_badge")
            )
            item_text = f"{s.get('name', loc('stream_default_name'))}  [{mode_badge}]\n  {s.get('url', '')}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, s)
            self._stream_list.addItem(item)

    def _on_url_changed(self, text: str) -> None:
        t = text.strip().lower()
        if t.startswith(("rtsp://", "rtsps://")):
            self._radio_low_latency.setChecked(True)
        elif t.endswith((".m3u8", ".m3u")) or "hls" in t:
            self._radio_balanced.setChecked(True)

    def _on_play_clicked(self) -> None:
        if self._tabs.currentIndex() == 0:
            # From New Stream Tab
            url = self._url_input.text().strip()
            if not url or (not is_stream_url(url) and not _is_local_m3u_file(url)):
                QMessageBox.warning(self, loc("warning_title"), loc("stream_invalid_url"))
                return

            name = self._name_input.text().strip() or _default_stream_name(url)
            buffer_mode = "low_latency" if self._radio_low_latency.isChecked() else "balanced"

            if self._save_check.isChecked():
                # Add or update in saved list
                self._saved_streams = [s for s in self._saved_streams if s.get("url") != url]
                self._saved_streams.insert(0, {
                    "name": name,
                    "url": url,
                    "buffer_mode": buffer_mode,
                })
                self._save_streams_to_disk()
                self._populate_saved_list()

            if _is_local_m3u_file(url):
                self.m3u_file_selected.emit(url)
            else:
                self.stream_selected.emit(url, name, buffer_mode)
            self.accept()
        elif self._tabs.currentIndex() == 1:
            # From Saved Streams Tab
            cur_item = self._stream_list.currentItem()
            if not cur_item:
                QMessageBox.warning(self, loc("warning_title"), loc("stream_select_from_list"))
                return
            data = cur_item.data(Qt.ItemDataRole.UserRole)
            if data:
                url_val = str(data.get("url", "")).strip()
                if _is_local_m3u_file(url_val):
                    self.m3u_file_selected.emit(url_val)
                else:
                    self.stream_selected.emit(
                        url_val,
                        data.get("name", loc("stream_default_name")),
                        data.get("buffer_mode", "balanced"),
                    )
                self.accept()
        else:
            # From Local M3U Tab
            cur_item = self._local_m3u_list.currentItem()
            path_str = cur_item.data(Qt.ItemDataRole.UserRole) if cur_item else None
            if not path_str:
                QMessageBox.warning(self, loc("warning_title"), loc("stream_select_m3u"))
                return
            self._open_and_remember_local_m3u(path_str)

    def _on_saved_item_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            url_val = str(data.get("url", "")).strip()
            if _is_local_m3u_file(url_val):
                self.m3u_file_selected.emit(url_val)
            else:
                self.stream_selected.emit(
                    url_val,
                    data.get("name", loc("stream_default_name")),
                    data.get("buffer_mode", "balanced"),
                )
            self.accept()

    def _on_save_only_clicked(self) -> None:
        url = self._url_input.text().strip()
        if not url or (not is_stream_url(url) and not _is_local_m3u_file(url)):
            QMessageBox.warning(self, loc("warning_title"), loc("stream_invalid_url"))
            return

        name = self._name_input.text().strip() or _default_stream_name(url)
        buffer_mode = "low_latency" if self._radio_low_latency.isChecked() else "balanced"

        self._saved_streams = [s for s in self._saved_streams if s.get("url") != url]
        self._saved_streams.insert(0, {
            "name": name,
            "url": url,
            "buffer_mode": buffer_mode,
        })
        self._save_streams_to_disk()
        self._populate_saved_list()
        self._tabs.setCurrentIndex(1)
        QMessageBox.information(self, loc("saved_title"), loc("stream_saved_msg").format(name))

    def _on_edit_saved_stream(self) -> None:
        cur_row = self._stream_list.currentRow()
        if cur_row < 0 or cur_row >= len(self._saved_streams):
            QMessageBox.warning(self, loc("warning_title"), loc("stream_select_to_edit"))
            return

        item = self._saved_streams[cur_row]
        self._url_input.setText(item.get("url", ""))
        self._name_input.setText(item.get("name", ""))
        if item.get("buffer_mode") == "low_latency":
            self._radio_low_latency.setChecked(True)
        else:
            self._radio_balanced.setChecked(True)
        self._tabs.setCurrentIndex(0)

    def _on_delete_saved_stream(self) -> None:
        cur_row = self._stream_list.currentRow()
        if 0 <= cur_row < len(self._saved_streams):
            del self._saved_streams[cur_row]
            self._save_streams_to_disk()
            self._populate_saved_list()
