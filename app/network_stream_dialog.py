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

DEFAULT_SAMPLE_STREAMS = [
    {
        "name": "🎥 Wowza Demo (RTSP Canlı / Test Akışı)",
        "url": "rtsp://wowzaec2demo.streamlock.net/vod/mp4:BigBuckBunny_115k.mp4",
        "buffer_mode": "low_latency",
    },
    {
        "name": "🎥 Test Pattern (RTSP Demo)",
        "url": "rtsp://rtsp.stream/pattern",
        "buffer_mode": "low_latency",
    },
    {
        "name": "🎬 Big Buck Bunny (HLS Canlı/VOD)",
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


class NetworkStreamDialog(QDialog):
    """Dialog allowing users to enter a network stream URL, pick from saved streams, or open auto-discovered M3U files."""

    stream_selected = Signal(str, str, str)  # url, name, buffer_mode
    m3u_file_selected = Signal(str)          # local .m3u / .m3u8 file path

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ağ Akışı Aç (RTSP / HLS / M3U)")
        self.resize(520, 420)
        self.setModal(True)

        self._streams_file = Path.home() / ".mediaviewer" / "saved_streams.json"
        self._saved_streams: list[dict] = []
        self._load_saved_streams()

        self._init_ui()

    def _load_saved_streams(self) -> None:
        if self._streams_file.exists():
            try:
                with open(self._streams_file, "r", encoding="utf-8") as f:
                    self._saved_streams = json.load(f)
            except Exception:
                self._saved_streams = list(DEFAULT_SAMPLE_STREAMS)
        else:
            self._saved_streams = list(DEFAULT_SAMPLE_STREAMS)
            self._save_streams_to_disk()

        # Ensure RTSP sample is available for testing if not already present
        has_rtsp = any("rtsp://" in (s.get("url") or "").lower() for s in self._saved_streams)
        if not has_rtsp:
            for sample in reversed(DEFAULT_SAMPLE_STREAMS):
                if "rtsp://" in sample.get("url", "").lower():
                    self._saved_streams.insert(0, dict(sample))
            self._save_streams_to_disk()

    def _save_streams_to_disk(self) -> None:
        try:
            self._streams_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._streams_file, "w", encoding="utf-8") as f:
                json.dump(self._saved_streams, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(12)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._create_new_stream_tab(), "Yeni Akış Aç")
        self._tabs.addTab(self._create_saved_streams_tab(), "Kayıtlı Akışlar")
        self._tabs.addTab(self._create_local_m3u_tab(), "📂 M3U Listeleri")
        main_layout.addWidget(self._tabs)

        # Dialog Buttons
        btn_layout = QHBoxLayout()

        self._save_only_btn = QPushButton("💾 Listeye Kaydet")
        self._save_only_btn.setToolTip("Bu akışı listeye ekle/güncelle (oynatmadan kaydet)")
        self._save_only_btn.clicked.connect(self._on_save_only_clicked)
        btn_layout.addWidget(self._save_only_btn)

        btn_layout.addStretch()

        self._cancel_btn = QPushButton("İptal")
        self._cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self._cancel_btn)

        self._play_btn = QPushButton("▶ Oynat")
        self._play_btn.setStyleSheet("font-weight: bold; background-color: #007acc; color: white;")
        self._play_btn.clicked.connect(self._on_play_clicked)
        btn_layout.addWidget(self._play_btn)

        main_layout.addLayout(btn_layout)

    def _create_new_stream_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        # URL Input
        layout.addWidget(QLabel("Akış URL Adresi (RTSP, HLS .m3u8, HTTP, M3U):"))
        self._url_input = QLineEdit()
        self._url_input.setPlaceholderText("rtsp://, https://.../stream.m3u8 veya http://...")
        self._url_input.textChanged.connect(self._on_url_changed)
        layout.addWidget(self._url_input)

        hint_label = QLabel("💡 <i>İpucu: Test etmek için 'Kayıtlı Akışlar' sekmesindeki hazır RTSP veya HLS örneklerine çift tıklayabilirsiniz.</i>")
        hint_label.setStyleSheet("color: #a6adc8; font-size: 11px;")
        layout.addWidget(hint_label)

        # Name Input
        layout.addWidget(QLabel("Akış / Kanal Adı (İsteğe bağlı):"))
        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("Örn: Salon Güvenlik Kamerası, Spor TV")
        layout.addWidget(self._name_input)

        # Buffer Latency Options
        layout.addWidget(QLabel("Ağ & Tampon Bellek Modu:"))
        buf_layout = QHBoxLayout()
        self._btn_group = QButtonGroup(self)

        self._radio_low_latency = QRadioButton("⚡ Düşük Gecikme (IP Kamera / RTSP)")
        self._radio_balanced = QRadioButton("⚖️ Dengeli (IPTV / HLS / Canlı Yayın)")
        self._radio_balanced.setChecked(True)

        self._btn_group.addButton(self._radio_low_latency, 1)
        self._btn_group.addButton(self._radio_balanced, 2)
        buf_layout.addWidget(self._radio_low_latency)
        buf_layout.addWidget(self._radio_balanced)
        layout.addLayout(buf_layout)

        # Save Stream Checkbox
        self._save_check = QCheckBox("Bu akışı kayıtlılara ekle")
        self._save_check.setChecked(True)
        layout.addWidget(self._save_check)

        layout.addStretch()
        return widget

    def _create_saved_streams_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Kayıtlı ve Örnek Akışlar:"))
        self._stream_list = QListWidget()
        self._stream_list.itemDoubleClicked.connect(self._on_saved_item_double_clicked)
        self._populate_saved_list()
        layout.addWidget(self._stream_list)

        actions_layout = QHBoxLayout()
        self._del_stream_btn = QPushButton("🗑️ Seçileni Sil")
        self._del_stream_btn.clicked.connect(self._on_delete_saved_stream)
        actions_layout.addWidget(self._del_stream_btn)

        self._edit_stream_btn = QPushButton("✏️ Düzenle")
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
        header_row.addWidget(QLabel("Bilgisayarda Otomatik Bulunan M3U / M3U8 Dosyaları:"))
        header_row.addStretch()
        pick_btn = QPushButton("📂 M3U Dosyası Seç...")
        pick_btn.clicked.connect(self._on_pick_local_m3u)
        header_row.addWidget(pick_btn)
        layout.addLayout(header_row)

        self._local_m3u_list = QListWidget()
        self._local_m3u_list.itemDoubleClicked.connect(self._on_local_m3u_double_clicked)
        self._populate_local_m3u_list()
        layout.addWidget(self._local_m3u_list)

        hint = QLabel("💡 <i>İndirilenler, Masaüstü, Belgeler ve Videolar klasörleri otomatik taranır. Açılan listeler otomatik kaydedilir.</i>")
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
                    if p.is_file() and p.suffix.lower() in (".m3u", ".m3u8"):
                        key = str(p.resolve()).lower()
                        if key not in seen:
                            seen.add(key)
                            found.append(p)
            except OSError:
                continue
        found.sort(key=lambda x: x.stat().st_mtime if x.exists() else 0, reverse=True)
        return found

    def _populate_local_m3u_list(self) -> None:
        self._local_m3u_list.clear()
        files = self._scan_local_m3u_files()
        if not files:
            empty = QListWidgetItem("Otomatik bulunan .m3u / .m3u8 dosyası yok — yukarıdan 'M3U Dosyası Seç...' ile ekleyebilirsiniz.")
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
            "M3U / M3U8 Oynatma Listesi Seç",
            "",
            "M3U Oynatma Listeleri (*.m3u *.m3u8);;Tüm Dosyalar (*)",
        )
        if file_path:
            self._open_and_remember_local_m3u(file_path)

    def _on_local_m3u_double_clicked(self, item: QListWidgetItem) -> None:
        path_str = item.data(Qt.ItemDataRole.UserRole)
        if path_str:
            self._open_and_remember_local_m3u(path_str)

    def _open_and_remember_local_m3u(self, path_str: str) -> None:
        p = Path(path_str)
        if p.is_file():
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
            mode_badge = "⚡ Düşük Gecikme" if s.get("buffer_mode") == "low_latency" else "⚖️ Dengeli"
            item_text = f"{s.get('name', 'Akış')}  [{mode_badge}]\n  {s.get('url', '')}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, s)
            self._stream_list.addItem(item)

    def _on_url_changed(self, text: str) -> None:
        t = text.strip().lower()
        if t.startswith("rtsp://"):
            self._radio_low_latency.setChecked(True)
        elif t.endswith(".m3u8") or t.endswith(".m3u") or "hls" in t:
            self._radio_balanced.setChecked(True)

    def _on_play_clicked(self) -> None:
        if self._tabs.currentIndex() == 0:
            # From New Stream Tab
            url = self._url_input.text().strip()
            if not url:
                QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir akış adresi girin.")
                return

            name = self._name_input.text().strip()
            if not name:
                name = url.split("/")[-1].split("?")[0] or "Ağ Akışı"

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

            self.stream_selected.emit(url, name, buffer_mode)
            self.accept()
        elif self._tabs.currentIndex() == 1:
            # From Saved Streams Tab
            cur_item = self._stream_list.currentItem()
            if not cur_item:
                QMessageBox.warning(self, "Uyarı", "Lütfen listeden bir akış seçin.")
                return
            data = cur_item.data(Qt.ItemDataRole.UserRole)
            if data:
                url_val = data.get("url", "")
                if Path(url_val).is_file() and url_val.lower().endswith((".m3u", ".m3u8")):
                    self.m3u_file_selected.emit(url_val)
                else:
                    self.stream_selected.emit(
                        url_val,
                        data.get("name", "Akış"),
                        data.get("buffer_mode", "balanced")
                    )
                self.accept()
        else:
            # From Local M3U Tab
            cur_item = self._local_m3u_list.currentItem()
            path_str = cur_item.data(Qt.ItemDataRole.UserRole) if cur_item else None
            if not path_str:
                QMessageBox.warning(self, "Uyarı", "Lütfen listeden bir M3U dosyası seçin.")
                return
            self._open_and_remember_local_m3u(path_str)

    def _on_saved_item_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            url_val = data.get("url", "")
            if Path(url_val).is_file() and url_val.lower().endswith((".m3u", ".m3u8")):
                self.m3u_file_selected.emit(url_val)
            else:
                self.stream_selected.emit(
                    url_val,
                    data.get("name", "Akış"),
                    data.get("buffer_mode", "balanced")
                )
            self.accept()

    def _on_save_only_clicked(self) -> None:
        url = self._url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir akış adresi girin.")
            return

        name = self._name_input.text().strip()
        if not name:
            name = url.split("/")[-1].split("?")[0] or "Ağ Akışı"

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
        QMessageBox.information(self, "Kaydedildi", f"'{name}' başarıyla kayıtlı akışlar listesine eklendi.")

    def _on_edit_saved_stream(self) -> None:
        cur_row = self._stream_list.currentRow()
        if cur_row < 0 or cur_row >= len(self._saved_streams):
            QMessageBox.warning(self, "Uyarı", "Lütfen düzenlemek için listeden bir akış seçin.")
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
        if cur_row >= 0 and cur_row < len(self._saved_streams):
            del self._saved_streams[cur_row]
            self._save_streams_to_disk()
            self._populate_saved_list()
