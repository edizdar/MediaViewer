"""Dialog and worker for smart HD photo upscaling (Lanczos-4 + edge sharpening)."""

import cv2
import numpy as np
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QButtonGroup,
    QCheckBox,
    QPushButton,
    QProgressBar,
    QFileDialog,
    QMessageBox,
    QFrame,
)

from app.image_loader import DIRECT_WRITABLE_EXTS, save_qimage
from app.localization import get_localization


_ACTIVE_UPSCALE_WORKERS: set[QThread] = set()


def perform_smart_hd_upscale(
    image: QImage,
    scale_factor: int = 2,
    sharpen: bool = True,
    denoise: bool = False,
) -> QImage:
    """Upscale QImage using Lanczos-4 interpolation, edge sharpening, and optional denoising."""
    if image is None or image.isNull() or image.width() <= 0 or image.height() <= 0:
        raise ValueError("Invalid source image")

    if image.format() != QImage.Format.Format_ARGB32:
        image = image.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = image.width(), image.height()
    bpl = image.bytesPerLine()
    raw = image.bits()
    arr = np.frombuffer(raw, dtype=np.uint8).reshape((h, bpl))
    bgra = arr[:, : w * 4].reshape((h, w, 4))
    bgr = np.ascontiguousarray(bgra[:, :, :3])
    alpha = np.ascontiguousarray(bgra[:, :, 3])
    has_alpha = bool(np.any(alpha < 255))

    if denoise:
        bgr = cv2.bilateralFilter(bgr, 7, 40, 40)

    # 1. Lanczos-4 high-resolution sinc resampling
    new_w, new_h = w * scale_factor, h * scale_factor
    up = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

    # 2. Edge sharpening to retain crispness and micro-contrast
    if sharpen:
        sigma = 1.1 + (scale_factor * 0.1)
        blurred = cv2.GaussianBlur(up, (0, 0), sigma)
        up = cv2.addWeighted(up, 1.45, blurred, -0.45, 0)
        up = np.clip(up, 0, 255).astype(np.uint8)

    # 3. Preserve transparency without ringing artifacts
    out_bgra = np.empty((new_h, new_w, 4), dtype=np.uint8)
    out_bgra[:, :, :3] = up
    if has_alpha:
        out_bgra[:, :, 3] = cv2.resize(alpha, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    else:
        out_bgra[:, :, 3] = 255

    return QImage(
        out_bgra.data, new_w, new_h, new_w * 4, QImage.Format.Format_ARGB32
    ).copy()


class UpscaleWorker(QThread):
    upscale_finished = Signal(bool, str, object)  # success, message, QImage

    def __init__(
        self,
        image: QImage,
        scale_factor: int,
        sharpen: bool,
        denoise: bool,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._image = image.copy()
        self._scale = scale_factor
        self._sharpen = sharpen
        self._denoise = denoise
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        if self._cancelled:
            return
        try:
            res = perform_smart_hd_upscale(
                self._image,
                self._scale,
                self._sharpen,
                self._denoise,
            )
            if not self._cancelled:
                self.upscale_finished.emit(True, "OK", res)
        except Exception as e:
            if not self._cancelled:
                self.upscale_finished.emit(False, str(e), None)


class UpscaleDialog(QDialog):
    """Dialog allowing user to choose 2x / 4x HD upscale with sharpening options."""

    upscaled_image_ready = Signal(str)  # emitted with path of saved upscaled image

    def __init__(self, current_image: QImage, current_path: Optional[Path], parent=None) -> None:
        super().__init__(parent)
        self._is_tr = get_localization().current_language == "tr"
        self._source_image = current_image
        self._source_path = current_path
        self._worker: Optional[UpscaleWorker] = None
        self._result_image: Optional[QImage] = None
        self._save_target_path: Optional[Path] = None

        self.setWindowTitle(
            self._tr("Resmi HD Yap & Büyüt (Smart Upscaling)", "Smart HD Photo Upscaling")
        )
        self.setFixedWidth(460)

        self.setStyleSheet(
            """
            QDialog {
                background-color: #1e1e2e;
                color: #cdd6f4;
            }
            QLabel {
                color: #cdd6f4;
                font-size: 13px;
            }
            QRadioButton {
                color: #cdd6f4;
                font-size: 13px;
                padding: 4px;
            }
            QRadioButton:hover {
                color: #89b4fa;
            }
            QCheckBox {
                color: #a6adc8;
                font-size: 12px;
                padding: 2px;
            }
            QCheckBox:hover {
                color: #cdd6f4;
            }
            QPushButton#accentBtn {
                background-color: #0078d4;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 9px 18px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton#accentBtn:hover {
                background-color: #106ebe;
            }
            QPushButton#cancelBtn {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton#cancelBtn:hover {
                background-color: #45475a;
            }
            QProgressBar {
                background-color: #313244;
                border: none;
                border-radius: 4px;
                height: 8px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #89b4fa;
                border-radius: 4px;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(14)

        # Title & Description
        title = QLabel(
            self._tr("🖼️  Resmi HD / 4K Çözünürlüğe Yükselt", "🖼️  Upscale Photo to HD / 4K")
        )
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #89b4fa;")
        layout.addWidget(title)

        desc = QLabel(
            self._tr(
                "Lanczos-4 algoritması ve kenar keskinleştirme filtreleri kullanarak "
                "fotoğrafın piksellerini bozmadan detaylı ve net şekilde büyütür.",
                "Upscales photos crisply using Lanczos-4 resampling and edge sharpening "
                "filters while preserving fine details.",
            )
        )
        desc.setStyleSheet("color: #a6adc8; font-size: 12px; line-height: 1.4;")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # Info Box (Current Size)
        w, h = self._source_image.width(), self._source_image.height()
        mp = (w * h) / 1_000_000.0
        info_frame = QFrame()
        info_frame.setStyleSheet(
            "background-color: #181825; border: 1px solid #313244; border-radius: 6px; padding: 10px;"
        )
        info_layout = QVBoxLayout(info_frame)
        info_layout.setContentsMargins(8, 6, 8, 6)

        cur_lbl = QLabel(
            self._tr(
                f"<b>Mevcut Boyut:</b> {w} × {h} px  <span style='color: #89b4fa;'>({mp:.2f} Megapiksel)</span>",
                f"<b>Current Size:</b> {w} × {h} px  <span style='color: #89b4fa;'>({mp:.2f} Megapixels)</span>",
            )
        )
        info_layout.addWidget(cur_lbl)
        layout.addWidget(info_frame)

        # Scale options
        scale_title = QLabel(self._tr("<b>Büyütme Oranı:</b>", "<b>Scale Factor:</b>"))
        layout.addWidget(scale_title)

        self._btn_group = QButtonGroup(self)
        self._radio_2x = QRadioButton(
            self._tr(
                f"2x HD Büyütme  →  {w * 2} × {h * 2} px  (Tavsiye Edilen)",
                f"2x HD Upscale  →  {w * 2} × {h * 2} px  (Recommended)",
            )
        )
        self._radio_2x.setChecked(True)
        self._btn_group.addButton(self._radio_2x, 2)
        layout.addWidget(self._radio_2x)

        self._radio_4x = QRadioButton(
            self._tr(
                f"4x Ultra HD Büyütme  →  {w * 4} × {h * 4} px  (Büyük Ekranlar/Baskı)",
                f"4x Ultra HD Upscale  →  {w * 4} × {h * 4} px  (Large Displays / Print)",
            )
        )
        self._btn_group.addButton(self._radio_4x, 4)
        layout.addWidget(self._radio_4x)

        # Options checkboxes
        opt_title = QLabel(self._tr("<b>İyileştirme Seçenekleri:</b>", "<b>Enhancement Options:</b>"))
        layout.addWidget(opt_title)

        self._chk_sharpen = QCheckBox(
            self._tr(
                "Akıllı Kenar Keskinleştirme (Unsharp Mask) Uygula",
                "Apply Smart Edge Sharpening (Unsharp Mask)",
            )
        )
        self._chk_sharpen.setChecked(True)
        layout.addWidget(self._chk_sharpen)

        self._chk_denoise = QCheckBox(
            self._tr(
                "Parazit ve Kumlanmayı Gider (Denoise)",
                "Reduce Noise & Grain (Denoise)",
            )
        )
        self._chk_denoise.setChecked(True)
        layout.addWidget(self._chk_denoise)

        # Progress bar (indeterminate)
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setVisible(False)
        layout.addWidget(self._progress)

        # Buttons
        layout.addSpacing(6)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton(self._tr("İptal", "Cancel"))
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        self._start_btn = QPushButton(self._tr("💾  HD Olarak Kaydet...", "💾  Save as HD..."))
        self._start_btn.setObjectName("accentBtn")
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_btn.clicked.connect(self._start_upscaling)
        btn_layout.addWidget(self._start_btn)

        layout.addLayout(btn_layout)

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._is_tr else en_text

    def _start_upscaling(self) -> None:
        scale = 2 if self._radio_2x.isChecked() else 4
        sharpen = self._chk_sharpen.isChecked()
        denoise = self._chk_denoise.isChecked()

        # Ask save file path first
        default_name = f"image_{scale}x_HD.png" if not self._is_tr else f"resim_{scale}x_HD.png"
        default_dir = default_name
        if self._source_path:
            ext = self._source_path.suffix.lower()
            target_ext = self._source_path.suffix if ext in DIRECT_WRITABLE_EXTS else ".png"
            default_name = f"{self._source_path.stem}_{scale}x_HD{target_ext}"
            default_dir = str(self._source_path.parent / default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            self._tr("HD Fotoğrafı Kaydet", "Save HD Photo"),
            default_dir,
            self._tr(
                "PNG Dosyası (*.png);;JPEG Dosyası (*.jpg *.jpeg);;WebP Dosyası (*.webp);;Tüm Dosyalar (*)",
                "PNG File (*.png);;JPEG File (*.jpg *.jpeg);;WebP File (*.webp);;All Files (*)",
            ),
        )
        if not save_path:
            return

        target = Path(save_path)
        if not target.suffix:
            target = target.with_suffix(".png")
        self._save_target_path = target
        self._start_btn.setEnabled(False)
        self._start_btn.setText(self._tr("İşleniyor...", "Processing..."))
        self._progress.setVisible(True)

        worker = UpscaleWorker(
            self._source_image,
            scale,
            sharpen,
            denoise,
            parent=None,
        )
        _ACTIVE_UPSCALE_WORKERS.add(worker)
        worker.upscale_finished.connect(self._on_upscale_finished)

        def _cleanup_worker(w=worker) -> None:
            _ACTIVE_UPSCALE_WORKERS.discard(w)
            try:
                if self._worker is w:
                    self._worker = None
            except RuntimeError:
                pass
            w.deleteLater()

        worker.finished.connect(_cleanup_worker)
        self._worker = worker
        worker.start()

    def _on_upscale_finished(self, success: bool, msg: str, result_image: Optional[QImage]) -> None:
        self._progress.setVisible(False)
        self._start_btn.setEnabled(True)
        self._start_btn.setText(self._tr("💾  HD Olarak Kaydet...", "💾  Save as HD..."))

        if success and result_image is not None and self._save_target_path is not None:
            saved = save_qimage(result_image, self._save_target_path, quality=92)
            if saved:
                reply = QMessageBox.question(
                    self,
                    self._tr("HD İyileştirme Tamamlandı", "HD Upscaling Complete"),
                    self._tr(
                        f"Fotoğraf başarıyla HD olarak büyütüldü ve kaydedildi:\n{self._save_target_path.name}\n\n"
                        "Yeni HD fotoğrafı şimdi görüntüleyicide açmak ister misiniz?",
                        f"Photo was successfully upscaled and saved:\n{self._save_target_path.name}\n\n"
                        "Do you want to open the new HD photo now?",
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                self.accept()
                if reply == QMessageBox.StandardButton.Yes:
                    self.upscaled_image_ready.emit(str(self._save_target_path))
            else:
                QMessageBox.critical(
                    self,
                    self._tr("Hata", "Error"),
                    self._tr("Dosya diske kaydedilemedi.", "Failed to save file to disk."),
                )
        else:
            QMessageBox.critical(
                self,
                self._tr("Hata", "Error"),
                self._tr(
                    f"HD büyütme işlemi başarısız oldu:\n{msg}",
                    f"HD upscaling failed:\n{msg}",
                ),
            )

    def _detach_worker(self) -> None:
        if self._worker is not None:
            try:
                self._worker.cancel()
                self._worker.upscale_finished.disconnect(self._on_upscale_finished)
            except Exception:
                pass
            self._worker = None

    def done(self, r: int) -> None:
        self._detach_worker()
        super().done(r)

    def closeEvent(self, event) -> None:
        self._detach_worker()
        super().closeEvent(event)
