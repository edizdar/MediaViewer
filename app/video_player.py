"""Video player widget with zoom, keyboard pan, and playback controls."""

import os
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal, QUrl, Slot, QSizeF, QPoint, QEvent, QTimer, QRectF, QThread
from PySide6.QtGui import QMouseEvent, QWheelEvent, QPainter, QColor, QDesktopServices, QImage, QCursor, QPixmap
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoFrame, QMediaDevices, QMediaMetaData
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSizePolicy,
    QGraphicsView,
    QGraphicsScene,
    QGraphicsItem,
    QMenu,
    QFileDialog,
    QMessageBox,
)

from app.file_manager import FileManager
from app.image_loader import save_qimage
from app.localization import loc, get_localization
from app.video_trim import TrimSlider, VideoTrimPanel, get_ffmpeg_executable
from app.image_crop import CropOverlayItem
from app.stream_recorder import StreamRecorder, ALLOWED_STREAM_SCHEMES


_ACTIVE_FALLBACK_WORKERS: set[QThread] = set()


def _open_in_file_manager(folder: Path) -> None:
    """Open a folder in the native file manager on Windows, Linux, or macOS."""
    try:
        resolved = str(folder.resolve())
        if sys.platform == "win32":
            os.startfile(resolved)
        elif sys.platform == "darwin":
            subprocess.Popen(
                ["open", "--", resolved],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        else:
            subprocess.Popen(
                ["xdg-open", resolved],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    except Exception:
        pass


class _FFmpegFallbackWorker(QThread):
    """Transcode an incompatible media file to a temp WAV/MP4 for playback."""

    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, src: Path, is_audio: bool, out_path: Path, parent=None) -> None:
        super().__init__(parent)
        self._src = src
        self._is_audio = is_audio
        self._out_path = out_path
        self._lock = threading.Lock()
        self._cancelled = False
        self._proc: Optional[subprocess.Popen] = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass

    def run(self) -> None:
        with self._lock:
            if self._cancelled:
                return
        ffmpeg = get_ffmpeg_executable()
        if not ffmpeg:
            self.failed.emit("FFmpeg not found")
            return
        if self._is_audio:
            cmd = [
                ffmpeg, "-y", "-nostats", "-loglevel", "error",
                "-i", str(self._src),
                "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
                str(self._out_path),
            ]
        else:
            cmd = [
                ffmpeg, "-y", "-nostats", "-loglevel", "error",
                "-i", str(self._src),
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
                str(self._out_path),
            ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        try:
            with self._lock:
                if self._cancelled:
                    return
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    creationflags=creationflags,
                )
                self._proc = proc
            try:
                _, stderr_bytes = proc.communicate()
            finally:
                with self._lock:
                    if self._proc is proc:
                        self._proc = None
            with self._lock:
                if self._cancelled:
                    return
            if proc.returncode == 0 and self._out_path.is_file() and self._out_path.stat().st_size > 0:
                self.finished_ok.emit(str(self._out_path))
            else:
                err_txt = (stderr_bytes or b"").decode("utf-8", errors="replace").strip()
                last_lines = "\n".join(err_txt.splitlines()[-3:]) if err_txt else "FFmpeg error"
                self.failed.emit(last_lines)
        except Exception as exc:
            with self._lock:
                cancelled = self._cancelled
            if not cancelled:
                self.failed.emit(str(exc))


class _AudioOverlay(QWidget):
    """Dark gradient card displayed over the video view when playing audio-only files."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("audioOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            "QWidget#audioOverlay {"
            "  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #11111b, stop:0.5 #1e1e2e, stop:1 #181825);"
            "}"
        )
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 24, 24, 80)

        self._art_label = QLabel("🎵")
        self._art_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._art_label.setFixedSize(200, 200)
        self._art_label.setStyleSheet(
            "background-color: rgba(137, 180, 250, 0.12);"
            "border: 1.5px solid rgba(137, 180, 250, 0.35);"
            "border-radius: 20px;"
            "font-size: 76px;"
            "color: #89b4fa;"
        )
        layout.addWidget(self._art_label, alignment=Qt.AlignmentFlag.AlignCenter)

        self._title_label = QLabel("")
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet("color: #cdd6f4; font-size: 20px; font-weight: bold;")
        layout.addWidget(self._title_label)

        self._artist_label = QLabel("")
        self._artist_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._artist_label.setStyleSheet("color: #a6adc8; font-size: 13px;")
        layout.addWidget(self._artist_label)

        self._badge_label = QLabel("")
        self._badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge_label.setStyleSheet(
            "background-color: rgba(137, 180, 250, 0.18);"
            "color: #89b4fa;"
            "border: 1px solid rgba(137, 180, 250, 0.45);"
            "border-radius: 10px;"
            "padding: 3px 12px;"
            "font-size: 11px;"
            "font-weight: bold;"
        )
        layout.addWidget(self._badge_label, alignment=Qt.AlignmentFlag.AlignCenter)

        self._raw_filename = ""
        self._raw_ext = ""
        self._has_custom_artist = False

    def set_track(self, filename: str, ext: str) -> None:
        self._raw_filename = filename
        self._raw_ext = ext.lstrip(".").upper() or "AUDIO"
        self._has_custom_artist = False
        self._title_label.setText(filename)
        self._artist_label.setText(loc("audio_format_label"))
        self._badge_label.setText(self._raw_ext)
        self._art_label.setPixmap(QPixmap())
        self._art_label.setText("🎵")

    def update_metadata(self, meta: QMediaMetaData) -> None:
        title = meta.value(QMediaMetaData.Key.Title)
        if title:
            self._title_label.setText(str(title))
        artists = meta.value(QMediaMetaData.Key.ContributingArtist) or meta.value(QMediaMetaData.Key.AlbumArtist)
        album = meta.value(QMediaMetaData.Key.AlbumTitle)
        parts = []
        if artists:
            parts.append(", ".join(artists) if isinstance(artists, (list, tuple)) else str(artists))
        if album:
            parts.append(str(album))
        if parts:
            self._has_custom_artist = True
            self._artist_label.setText("  •  ".join(parts))

        cover = meta.value(QMediaMetaData.Key.CoverArtImage) or meta.value(QMediaMetaData.Key.ThumbnailImage)
        if isinstance(cover, QImage) and not cover.isNull():
            pm = QPixmap.fromImage(cover).scaled(
                200, 200, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
            )
            self._art_label.setText("")
            self._art_label.setPixmap(pm)

    def set_status_message(self, text: str) -> None:
        self._artist_label.setText(text)

    def retranslate_ui(self) -> None:
        if not self._has_custom_artist and self._raw_filename:
            self._artist_label.setText(loc("audio_format_label"))


class VideoAdjustmentOverlay(QGraphicsItem):
    """Overlay item that renders real-time brightness, contrast, and gamma adjustments
    over the video in ZoomableVideoView, with smart quality enhancement support.
    """

    def __init__(self, target_item: QGraphicsVideoItem, parent=None) -> None:
        super().__init__(parent)
        self._target = target_item
        self.setZValue(50)  # Render on top of video item
        self._brightness: int = 0
        self._contrast: int = 0
        self._gamma: float = 1.0
        self._smart_enhance: bool = False
        self._adaptive_gamma_boost: float = 0.0
        self._adaptive_brightness_boost: int = 0

    def boundingRect(self) -> QRectF:
        return self._target.boundingRect()

    def set_adjustments(self, brightness: int, contrast: int, gamma: float) -> None:
        if (
            self._brightness == brightness
            and self._contrast == contrast
            and abs(self._gamma - gamma) < 0.005
        ):
            return
        self.prepareGeometryChange()
        self._brightness = brightness
        self._contrast = contrast
        self._gamma = gamma
        self.update()

    def set_smart_enhance(
        self, enabled: bool, adaptive_gamma: float = 0.0, adaptive_brightness: int = 0
    ) -> None:
        if (
            self._smart_enhance == enabled
            and abs(self._adaptive_gamma_boost - adaptive_gamma) < 0.01
            and self._adaptive_brightness_boost == adaptive_brightness
        ):
            return
        self.prepareGeometryChange()
        self._smart_enhance = enabled
        self._adaptive_gamma_boost = adaptive_gamma
        self._adaptive_brightness_boost = adaptive_brightness
        self.update()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        rect = self.boundingRect()
        if rect.isEmpty():
            return

        has_manual = (
            self._brightness != 0
            or self._contrast != 0
            or abs(self._gamma - 1.0) >= 0.01
        )

        if not self._smart_enhance and not has_manual:
            return

        painter.save()

        # ── 1. Smart Quality Enhancement (Vivid, Punchy & Clear) ──
        if self._smart_enhance:
            # 1a. Dehaze & Deep Contrast (ColorBurn)
            # Clears milky fog and deepens washed-out blacks without crushing detail
            burn_val = 242
            if self._adaptive_brightness_boost < 0:  # Bright scene
                burn_val = 238
            elif self._adaptive_brightness_boost > 0:  # Dark scene
                burn_val = 246
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorBurn)
            painter.fillRect(rect, QColor(burn_val, burn_val, burn_val))

            # 1b. Dynamic Midtone Clarity & Shadow Lift (SoftLight)
            # Lifts shadow details so dark areas become clearly visible
            soft_alpha = 110 + int(self._adaptive_gamma_boost * 150)
            soft_alpha = max(60, min(170, soft_alpha))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
            painter.fillRect(rect, QColor(255, 255, 255, soft_alpha))

            # 1c. Vivid Vibrancy & Saturation Pop (Overlay with warm radiant tint)
            # Turns flat, muted video colors into vibrant, healthy, and vivid colors
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Overlay)
            painter.fillRect(rect, QColor(255, 185, 95, 52))

            # 1d. Specular Highlight Brilliance (ColorDodge)
            # Brings out crisp sheen and reflections
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)
            painter.fillRect(rect, QColor(22, 22, 22))

        # ── 2. Manual Adjustments (from Ctrl+J panel or sliders) ──
        if has_manual:
            # Brightness (Exposure Gain / Attenuation)
            if self._brightness > 0:
                val = int((self._brightness / 100.0) * 125)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)
                painter.fillRect(rect, QColor(val, val, val))
            elif self._brightness < 0:
                factor = 1.0 - (-self._brightness / 100.0) * 0.85
                val = max(10, min(255, int(255 * factor)))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
                painter.fillRect(rect, QColor(val, val, val))

            # Contrast (True S-Curve via ColorBurn & ColorDodge)
            if self._contrast > 0:
                burn = 255 - int((self._contrast / 100.0) * 60)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorBurn)
                painter.fillRect(rect, QColor(burn, burn, burn))
                dodge = int((self._contrast / 100.0) * 55)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)
                painter.fillRect(rect, QColor(dodge, dodge, dodge))
            elif self._contrast < 0:
                alpha = int((-self._contrast / 100.0) * 160)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                painter.fillRect(rect, QColor(128, 128, 128, alpha))

            # Gamma (Midtone Curve)
            if self._gamma > 1.01:
                alpha = int(min((self._gamma - 1.0) / 1.5, 1.0) * 200)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
                painter.fillRect(rect, QColor(255, 255, 255, alpha))
            elif self._gamma < 0.99:
                alpha = int(min((1.0 - self._gamma) / 0.9, 1.0) * 200)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
                painter.fillRect(rect, QColor(0, 0, 0, alpha))

        painter.restore()


class VideoOSDToast(QLabel):
    """Temporary on-screen display toast (e.g. '✨ Akıllı İyileştirme: AÇIK')."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("videoOSDToast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(1200)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, is_active: bool = True) -> None:
        self.setText(text)
        color = "#89b4fa" if is_active else "#a6adc8"
        border_col = "#89b4fa" if is_active else "#45475a"
        self.setStyleSheet(
            f"""
            QLabel#videoOSDToast {{
                background-color: rgba(24, 24, 37, 0.92);
                color: {color};
                font-size: 13px;
                font-weight: bold;
                border: 1.5px solid {border_col};
                border-radius: 16px;
                padding: 6px 18px;
            }}
            """
        )
        self.adjustSize()
        if self.parent():
            p = self.parent()
            x = (p.width() - self.width()) // 2
            y = 26
            self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start()


class ZoomableVideoView(QGraphicsView):
    """A QGraphicsView that displays video via QGraphicsVideoItem with
    mouse-wheel zoom and drag-to-pan support.
    """

    double_clicked = Signal()
    zoom_changed = Signal(float)
    crop_rect_changed = Signal(QRectF)
    native_size_ready = Signal(QSizeF)
    mouse_moved = Signal()

    ZOOM_MIN = 0.5
    ZOOM_MAX = 10.0
    ZOOM_STEP = 1.15

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        self._video_item = QGraphicsVideoItem()
        self._scene.addItem(self._video_item)

        self._overlay = VideoAdjustmentOverlay(self._video_item)
        self._scene.addItem(self._overlay)

        self._crop_item: Optional[CropOverlayItem] = None
        self._zoom: float = 1.0
        self._is_panning: bool = False
        self._pan_start = None
        self._size_initialized: bool = False

        # View configuration
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setBackgroundBrush(Qt.GlobalColor.black)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

        # Fit video when its native size becomes known or when first frame arrives
        self._video_item.nativeSizeChanged.connect(self._on_native_size_changed)
        self._video_item.videoSink().videoFrameChanged.connect(self._on_video_frame_changed)

        # OSD Toast for mode toggles
        self._osd_toast = VideoOSDToast(self.viewport())

    @property
    def video_item(self) -> QGraphicsVideoItem:
        return self._video_item

    @property
    def is_zoomed(self) -> bool:
        return self._zoom > 1.01

    @property
    def current_zoom(self) -> float:
        return self._zoom

    def apply_adjustments(self, brightness: int, contrast: int, gamma: float) -> None:
        """Apply real-time color adjustments to the video overlay."""
        self._overlay.set_adjustments(brightness, contrast, gamma)
        self.viewport().update()

    def reset_video_size(self) -> None:
        """Reset initialized size flag when loading a new media source."""
        self._size_initialized = False
        self._zoom = 1.0
        self.resetTransform()
        self._scene.setSceneRect(QRectF())

    def fit_video(self) -> None:
        """Reset zoom and fit the video to the view."""
        self.resetTransform()
        self._zoom = 1.0
        size = self._video_item.nativeSize()
        if not (size.isValid() and size.width() > 0 and size.height() > 0):
            if self._size_initialized:
                size = self._video_item.size()
            else:
                size = QSizeF()
        if size.isValid() and size.width() > 0 and size.height() > 0:
            self._size_initialized = True
            self._video_item.setSize(size)
            self._scene.setSceneRect(0, 0, size.width(), size.height())
            if self.viewport().width() > 10 and self.viewport().height() > 10:
                self.fitInView(self._video_item, Qt.AspectRatioMode.KeepAspectRatio)
                self.centerOn(self._video_item)
            self._overlay.prepareGeometryChange()
            self._overlay.update()
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()
        self.zoom_changed.emit(self._zoom)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if abs(self._zoom - 1.0) < 0.02:
            QTimer.singleShot(50, self.fit_video)

    # ── Pan with keyboard ───────────────────────────────────────────────

    def pan_up(self, step: int = 60) -> None:
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() - step)

    def pan_down(self, step: int = 60) -> None:
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + step)

    def pan_left(self, step: int = 60) -> None:
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - step)

    def pan_right(self, step: int = 60) -> None:
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + step)

    # ── Events ──────────────────────────────────────────────────────────

    def _on_native_size_changed(self, size: QSizeF) -> None:
        if size.isValid() and size.width() > 0 and size.height() > 0:
            self._size_initialized = True
            self._video_item.setSize(size)
            self._scene.setSceneRect(0, 0, size.width(), size.height())
            self._overlay.prepareGeometryChange()
            self._overlay.update()
            if not self.is_zoomed and self.viewport().width() > 10 and self.viewport().height() > 10:
                self.fitInView(self._video_item, Qt.AspectRatioMode.KeepAspectRatio)
                self.centerOn(self._video_item)
            self.native_size_ready.emit(size)

    def _on_video_frame_changed(self, frame: QVideoFrame) -> None:
        if frame.isValid():
            size = frame.size()
            if size.width() > 0 and size.height() > 0:
                if not self._size_initialized or self._scene.sceneRect().isEmpty():
                    fsize = QSizeF(size.width(), size.height())
                    self._size_initialized = True
                    self._video_item.setSize(fsize)
                    self._scene.setSceneRect(0, 0, fsize.width(), fsize.height())
                    self._overlay.prepareGeometryChange()
                    self._overlay.update()
                    if not self.is_zoomed and self.viewport().width() > 10 and self.viewport().height() > 10:
                        self.fitInView(self._video_item, Qt.AspectRatioMode.KeepAspectRatio)
                        self.centerOn(self._video_item)

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.mouse_moved.emit()
        delta = event.angleDelta().y()
        if delta == 0 or self._zoom <= 0:
            return

        factor = self.ZOOM_STEP if delta > 0 else 1.0 / self.ZOOM_STEP
        new_zoom = max(self.ZOOM_MIN, min(self._zoom * factor, self.ZOOM_MAX))
        if abs(new_zoom - self._zoom) < 1e-6:
            return

        step = new_zoom / self._zoom
        self.scale(step, step)
        self._zoom = new_zoom
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()

        # Center video when shrinking or if fits
        if self._zoom <= 1.01 or factor < 1.0:
            self.centerOn(self._video_item)

        self.zoom_changed.emit(self._zoom)

    # ── Video Spatial Crop API ──────────────────────────────────────────

    @property
    def is_cropping(self) -> bool:
        return self._crop_item is not None

    def start_crop(self) -> bool:
        """Start interactive rectangular crop mode over video. Returns True if started."""
        if self._crop_item is not None:
            return True
        size = self._video_item.nativeSize()
        if not (size.isValid() and size.width() > 0 and size.height() > 0):
            if self._size_initialized:
                size = self._video_item.size()
            else:
                size = QSizeF()
        if not size.isValid() or size.width() <= 0 or size.height() <= 0:
            return False

        w = int(size.width())
        h = int(size.height())
        self._crop_item = CropOverlayItem(w, h)
        self._crop_item.rect_changed.connect(self.crop_rect_changed)
        self._scene.addItem(self._crop_item)
        self.crop_rect_changed.emit(self._crop_item.crop_rect)
        return True

    def cancel_crop(self) -> None:
        """Exit crop mode."""
        if self._crop_item is not None:
            if self._crop_item.scene() == self._scene:
                self._scene.removeItem(self._crop_item)
            self._crop_item.deleteLater()
            self._crop_item = None
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def set_crop_aspect_ratio(self, ratio: Optional[float]) -> None:
        if self._crop_item is not None:
            self._crop_item.set_aspect_ratio(ratio)

    def get_crop_box(self) -> Optional[tuple[int, int, int, int]]:
        if self._crop_item is not None:
            r = self._crop_item.crop_rect.toRect()
            return (r.x(), r.y(), r.width(), r.height())
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.mouse_moved.emit()
        if self.is_cropping:
            if event.button() == Qt.MouseButton.MiddleButton:
                self._is_panning = True
                self._pan_start = event.position()
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            super().mousePressEvent(event)
            return

        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._is_panning = True
            self._pan_start = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.mouse_moved.emit()
        if self._is_panning and self._pan_start is not None:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y())
            )
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._is_panning and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._is_panning = False
            self._pan_start = None
            if not self.is_cropping:
                self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if not self.is_cropping and event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)

    def set_smart_enhance(
        self, enabled: bool, adaptive_gamma: float = 0.0, adaptive_brightness: int = 0
    ) -> None:
        self._overlay.set_smart_enhance(enabled, adaptive_gamma, adaptive_brightness)
        self.viewport().update()

    def show_osd(self, text: str, is_active: bool = True) -> None:
        if hasattr(self, "_osd_toast"):
            self._osd_toast.show_message(text, is_active)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_osd_toast") and self._osd_toast.isVisible():
            x = (self.viewport().width() - self._osd_toast.width()) // 2
            self._osd_toast.move(x, 26)
        if abs(self._zoom - 1.0) < 0.02:
            self.fit_video()


class VideoPlayer(QWidget):
    """A video player widget with integrated playback controls.

    Uses QGraphicsVideoItem inside a zoomable QGraphicsView so the user
    can wheel-zoom into the video and pan with mouse drag or keyboard arrows.
    """

    double_clicked = Signal()  # For fullscreen toggle
    playback_started = Signal()
    playback_stopped = Signal()
    playback_error = Signal(str)  # Emitted when a codec/playback error occurs
    speed_changed = Signal(float)  # Emitted when playback speed changes
    trim_save_requested = Signal(Path, float, float, object)  # (path, start_sec, end_sec, crop_box)
    transcode_requested = Signal(Path)  # Emitted to convert video to compatible H.264 MP4
    enhance_save_requested = Signal(Path)  # Emitted to enhance and sharpen video via FFmpeg

    SPEED_PRESETS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)

        self._current_path: Optional[Path] = None
        self._is_previewing_trim: bool = False
        self._preview_end_ms: int = 0
        self._has_video_frame: bool = False
        self._menu_open: bool = False
        self._controls_hidden: bool = False
        self._last_global_mouse_pos: Optional[QPoint] = None

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.setInterval(2500)
        self._auto_hide_timer.timeout.connect(self._on_auto_hide_timeout)

        # Smart enhance state
        self._smart_enhance_active: bool = False
        self._adaptive_gamma_boost: float = 0.0
        self._adaptive_brightness_boost: int = 0
        self._luminance_analyzed: bool = False

        # ── Media components ──
        self._media_devices = QMediaDevices(self)
        self._media_devices.audioOutputsChanged.connect(self._on_audio_devices_changed)
        self._user_selected_audio_device_id: Optional[bytes] = None
        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(QMediaDevices.defaultAudioOutput(), self)
        self._player.setAudioOutput(self._audio_output)
        self._audio_output.setVolume(0.7)
        self._audio_attached: bool = True

        # Zoomable video display
        self._video_view = ZoomableVideoView()
        self._video_view.double_clicked.connect(self.double_clicked)
        self._player.setVideoOutput(self._video_view.video_item)

        self._is_seeking = False
        self._playback_rate: float = 1.0
        self._is_network_stream: bool = False
        self._is_audio_only: bool = False
        self._stream_raw_url: str = ""
        self._stream_display_name: str = ""
        self._stream_recorder = StreamRecorder(self)
        self._suppress_record_dialog: bool = False
        self._temp_files: list[Path] = []
        self._fallback_attempted: bool = False
        self._fallback_worker: Optional[_FFmpegFallbackWorker] = None
        self._pending_error_msg: str = ""

        # Audio-only overlay card (shown over video view for .m4a, .ogg, .mp3, etc.)
        self._audio_overlay = _AudioOverlay(self)
        self._audio_overlay.hide()

        self._setup_ui()
        self._connect_signals()

    # ── Zoom / Pan API (delegated to the view) ──────────────────────────

    @property
    def is_zoomed(self) -> bool:
        return self._video_view.is_zoomed

    def pan_up(self) -> None:
        self._video_view.pan_up()

    def pan_down(self) -> None:
        self._video_view.pan_down()

    def pan_left(self) -> None:
        self._video_view.pan_left()

    def pan_right(self) -> None:
        self._video_view.pan_right()

    def reset_zoom(self) -> None:
        self._video_view.fit_video()

    # ── UI Setup ────────────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Video display area (zoomable)
        layout.addWidget(self._video_view, stretch=1)

        # ── Controls bar (floating bottom overlay) ──
        self._controls = QWidget(self)
        self._controls.setObjectName("videoControls")
        self._controls.setMouseTracking(True)
        self._controls.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._controls.setStyleSheet(
            """
            QWidget#videoControls {
                background-color: rgba(24, 24, 37, 232);
                border-top: 1px solid #313244;
                padding: 6px;
            }
            """
        )
        controls_layout = QVBoxLayout(self._controls)
        controls_layout.setContentsMargins(12, 6, 12, 8)
        controls_layout.setSpacing(6)

        # Progress slider (with trim visualization)
        self._progress_slider = TrimSlider(Qt.Orientation.Horizontal)
        self._progress_slider.setRange(0, 0)
        self._progress_slider.setToolTip("İlerleme")
        controls_layout.addWidget(self._progress_slider)

        # Video trim panel (collapsible)
        self._trim_panel = VideoTrimPanel()
        self._trim_panel.setVisible(False)
        controls_layout.addWidget(self._trim_panel)

        # Bottom row: play + time + volume
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        # Play/Pause
        self._play_btn = QPushButton("▶")
        self._play_btn.setObjectName("iconButton")
        self._play_btn.setToolTip("Oynat / Duraklat (Space)")
        self._play_btn.setFixedSize(36, 36)
        bottom_row.addWidget(self._play_btn)

        # Stop
        self._stop_btn = QPushButton("⏹")
        self._stop_btn.setObjectName("iconButton")
        self._stop_btn.setToolTip("Durdur")
        self._stop_btn.setFixedSize(36, 36)
        bottom_row.addWidget(self._stop_btn)

        # Time
        self._time_label = QLabel("00:00 / 00:00")
        self._time_label.setObjectName("infoLabel")
        self._time_label.setMinimumWidth(120)
        bottom_row.addWidget(self._time_label)

        bottom_row.addStretch()

        # Stream Record button (visible only for live network streams)
        self._record_btn = QPushButton("🔴 Yayını Kaydet")
        self._record_btn.setObjectName("speedBtn")
        self._record_btn.setToolTip("Canlı Ağ Akışını (RTSP / M3U / HLS) Video Olarak Kaydet (Ctrl+R)")
        self._record_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._record_btn.setFixedHeight(30)
        self._record_btn.setStyleSheet("QPushButton { font-weight: bold; color: #f38ba8; }")
        self._record_btn.clicked.connect(self.toggle_stream_recording)
        self._record_btn.setVisible(False)
        bottom_row.addWidget(self._record_btn)

        # Trim button
        self._trim_btn = QPushButton("✂ Kırp")
        self._trim_btn.setObjectName("speedBtn")
        self._trim_btn.setToolTip("Video Süre Kesme / Kırpma (T)")
        self._trim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._trim_btn.setFixedHeight(30)
        self._trim_btn.clicked.connect(self.toggle_trim)
        bottom_row.addWidget(self._trim_btn)

        # Smart Enhance button
        self._smart_enhance_btn = QPushButton("✨ İyileştir")
        self._smart_enhance_btn.setObjectName("speedBtn")
        self._smart_enhance_btn.setToolTip("Akıllı Kalite İyileştirme (E)")
        self._smart_enhance_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._smart_enhance_btn.setFixedHeight(30)
        self._smart_enhance_btn.clicked.connect(self.toggle_smart_enhance)
        bottom_row.addWidget(self._smart_enhance_btn)

        # Snapshot button
        self._snapshot_btn = QPushButton("📸 Kare Yakala")
        self._snapshot_btn.setObjectName("speedBtn")
        self._snapshot_btn.setToolTip("Videodan Orijinal Çözünürlükte Kare Yakala (S)")
        self._snapshot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._snapshot_btn.setFixedHeight(30)
        self._snapshot_btn.clicked.connect(self.capture_frame_and_save)
        bottom_row.addWidget(self._snapshot_btn)

        # Playback speed button
        self._speed_btn = QPushButton("1.0x")
        self._speed_btn.setObjectName("speedBtn")
        self._speed_btn.setToolTip("Oynatma Hızı: 1.0x ([ / ] kısayolları veya tekerlek ile değiştir)")
        self._speed_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._speed_btn.setFixedSize(54, 30)
        self._speed_btn.clicked.connect(self._show_speed_menu)
        self._speed_btn.installEventFilter(self)
        bottom_row.addWidget(self._speed_btn)

        # Reset zoom button (visible when zoomed)
        self._reset_zoom_btn = QPushButton("1:1")
        self._reset_zoom_btn.setObjectName("iconButton")
        self._reset_zoom_btn.setToolTip("Yakınlaştırmayı Sıfırla")
        self._reset_zoom_btn.setFixedSize(36, 36)
        self._reset_zoom_btn.clicked.connect(self.reset_zoom)
        bottom_row.addWidget(self._reset_zoom_btn)

        # Mute
        self._mute_btn = QPushButton("🔊")
        self._mute_btn.setObjectName("iconButton")
        self._mute_btn.setToolTip("Sesi Kapat / Aç")
        self._mute_btn.setFixedSize(36, 36)
        bottom_row.addWidget(self._mute_btn)

        # Volume slider
        self._volume_slider = QSlider(Qt.Orientation.Horizontal)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(70)
        self._volume_slider.setFixedWidth(100)
        self._volume_slider.setToolTip("Ses Seviyesi")
        bottom_row.addWidget(self._volume_slider)

        controls_layout.addLayout(bottom_row)
        self._controls.installEventFilter(self)
        self._video_view.viewport().installEventFilter(self)
        self._controls.raise_()

    def _connect_signals(self) -> None:
        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_state_changed)

        self._play_btn.clicked.connect(self.play_pause)
        self._stop_btn.clicked.connect(self.stop)
        self._mute_btn.clicked.connect(self._toggle_mute)

        self._progress_slider.sliderPressed.connect(self._on_seek_start)
        self._progress_slider.sliderReleased.connect(self._on_seek_end)
        self._progress_slider.sliderMoved.connect(self._on_seek_moved)
        self._volume_slider.valueChanged.connect(self._on_volume_changed)

        # Trim panel signals
        self._trim_panel.range_changed.connect(self._on_trim_range_changed)
        self._trim_panel.preview_requested.connect(self._on_trim_preview_requested)
        self._trim_panel.save_requested.connect(self._on_trim_save_requested)
        self._trim_panel.close_requested.connect(self.toggle_trim)
        self._trim_panel.crop_area_toggled.connect(self._on_crop_area_toggled)
        self._trim_panel.crop_ratio_changed.connect(self._video_view.set_crop_aspect_ratio)

        # Video view signals
        self._video_view.crop_rect_changed.connect(self._on_video_crop_rect_changed)
        self._video_view.native_size_ready.connect(self._on_native_size_ready)
        self._video_view.mouse_moved.connect(self._on_mouse_moved)

        # Stream recorder signals
        self._stream_recorder.recording_started.connect(self._on_recording_started)
        self._stream_recorder.recording_tick.connect(self._on_recording_tick)
        self._stream_recorder.recording_finished.connect(self._on_recording_finished)
        self._stream_recorder.recording_error.connect(self._on_recording_error)

        self._player.errorOccurred.connect(self._on_player_error)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.metaDataChanged.connect(self._on_metadata_changed)

        self._video_view.video_item.videoSink().videoFrameChanged.connect(
            self._on_first_video_frame
        )

        # Context menu
        self._video_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._video_view.customContextMenuRequested.connect(self._show_video_context_menu)

    def _sync_audio_device(self) -> None:
        """Keep QAudioOutput synced with Windows default audio output unless user picked one."""
        outputs = QMediaDevices.audioOutputs()
        if self._user_selected_audio_device_id is not None:
            for dev in outputs:
                if bytes(dev.id()) == self._user_selected_audio_device_id:
                    if bytes(self._audio_output.device().id()) != self._user_selected_audio_device_id:
                        self._audio_output.setDevice(dev)
                    return
            # Previously selected device disconnected; fall back to system default
            self._user_selected_audio_device_id = None

        default_dev = QMediaDevices.defaultAudioOutput()
        if not default_dev.isNull() and bytes(self._audio_output.device().id()) != bytes(default_dev.id()):
            self._audio_output.setDevice(default_dev)

    def _on_audio_devices_changed(self) -> None:
        self._sync_audio_device()

    def _attach_audio(self) -> None:
        """Ensure audio output is attached and synced with an active audio device."""
        self._sync_audio_device()
        if not self._audio_attached or self._player.audioOutput() is None:
            self._audio_attached = True
            self._player.setAudioOutput(self._audio_output)

    def _on_native_size_ready(self, size: QSizeF) -> None:
        if size.isValid() and size.width() > 0:
            self._has_video_frame = True

    def _on_first_video_frame(self, frame: QVideoFrame) -> None:
        if frame.isValid() and frame.size().width() > 0:
            was_first = not self._has_video_frame
            self._current_frame = frame
            self._has_video_frame = True
            if was_first:
                self._attach_audio()
            self._analyze_video_luminance(frame)

    def capture_frame(self) -> Optional[QImage]:
        """Capture the current video frame as an original-resolution QImage."""
        if hasattr(self, "_current_frame") and self._current_frame and self._current_frame.isValid():
            qimg = self._current_frame.toImage()
            if not qimg.isNull():
                return qimg
        return None

    def capture_frame_and_save(self) -> None:
        """Capture current video frame at full native resolution and save to disk."""
        if self._is_audio_only:
            return
        qimg = self.capture_frame()
        if qimg is None:
            self._video_view.show_osd("⚠️ Kare Yakalanamadı", False)
            return

        default_name = "video_kare.png"
        pictures_dir = Path.home() / "Pictures"
        default_dir = str((pictures_dir if pictures_dir.is_dir() else Path.home()) / default_name)
        if self._current_path:
            sec = int(self._player.position() / 1000)
            default_name = f"{self._current_path.stem}_kare_{sec:03d}.png"
            default_dir = str(self._current_path.parent / default_name)

        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Video Karesini Kaydet (Snapshot)",
            default_dir,
            "PNG Dosyası (*.png);;JPEG Dosyası (*.jpg *.jpeg);;Tüm Dosyalar (*)",
        )
        if save_path:
            target = Path(save_path)
            if not target.suffix:
                target = target.with_suffix(".png")
            saved = save_qimage(qimg, target, quality=92)
            if saved:
                self._video_view.show_osd(f"📸 Kare Kaydedildi: {target.name}", True)
            else:
                QMessageBox.critical(self, "Hata", "Dosya diske kaydedilemedi.")

    def _analyze_video_luminance(self, frame: QVideoFrame) -> None:
        if self._luminance_analyzed:
            return
        if not frame.isValid():
            return
        try:
            qimg = frame.toImage()
            if qimg.isNull():
                return
            thumb = qimg.scaled(
                32, 32, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation
            )
            total_lum = 0.0
            for y in range(0, 32, 2):
                for x in range(0, 32, 2):
                    c = thumb.pixelColor(x, y)
                    lum = 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
                    total_lum += lum
            avg_lum = total_lum / 256.0
            self._luminance_analyzed = True

            # Dark video (< 75): extra shadow lifting
            if avg_lum < 75:
                self._adaptive_gamma_boost = 0.15
                self._adaptive_brightness_boost = 6
            elif avg_lum > 170:
                self._adaptive_gamma_boost = -0.08
                self._adaptive_brightness_boost = -3
            else:
                self._adaptive_gamma_boost = 0.0
                self._adaptive_brightness_boost = 0

            if self._smart_enhance_active:
                self._video_view.set_smart_enhance(
                    True, self._adaptive_gamma_boost, self._adaptive_brightness_boost
                )
        except Exception:
            pass

    def _on_enhance_save_requested(self) -> None:
        if self._current_path and not self._is_audio_only and not self._is_network_stream:
            self.enhance_save_requested.emit(self._current_path)

    def _on_transcode_requested(self) -> None:
        if self._current_path and not self._is_audio_only and not self._is_network_stream:
            self.transcode_requested.emit(self._current_path)

    def _show_video_context_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        is_tr = get_localization().current_language == "tr"
        is_local_video = (
            self._current_path is not None
            and not self._is_audio_only
            and not self._is_network_stream
        )

        is_playing = self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        play_act = menu.addAction(
            ("⏸ Duraklat" if is_playing else "▶ Oynat")
            if is_tr
            else ("⏸ Pause" if is_playing else "▶ Play")
        )
        play_act.triggered.connect(self.play_pause)

        is_muted = self._audio_output.isMuted()
        mute_act = menu.addAction(
            ("🔊 Sesi Aç" if is_muted else "🔇 Sesi Kapat")
            if is_tr
            else ("🔊 Unmute" if is_muted else "🔇 Mute")
        )
        mute_act.triggered.connect(self._toggle_mute)

        if is_local_video:
            trim_act = menu.addAction("✂ Videoyu Kırp (T)" if is_tr else "✂ Trim Video (T)")
            trim_act.triggered.connect(self.toggle_trim)

        if not self._is_audio_only:
            snap_act = menu.addAction(
                "📸 Orijinal Çözünürlükte Kare Yakala (S)"
                if is_tr
                else "📸 Capture Full-Res Frame (S)"
            )
            snap_act.triggered.connect(self.capture_frame_and_save)

            menu.addSeparator()

            # Smart enhance live toggle
            smart_act = menu.addAction(
                "✨ Akıllı Kalite İyileştirme (E)" if is_tr else "✨ Smart Quality Enhance (E)"
            )
            smart_act.setCheckable(True)
            smart_act.setChecked(self._smart_enhance_active)
            smart_act.triggered.connect(self.toggle_smart_enhance)

        if is_local_video:
            # Enhance export with FFmpeg
            enhance_save_act = menu.addAction(
                "🎬 Videoyu İyileştirerek Kaydet (Netleştirme + Parazit Giderme)..."
                if is_tr
                else "🎬 Save Enhanced Video (Sharpen + Denoise)..."
            )
            enhance_save_act.triggered.connect(self._on_enhance_save_requested)

            transcode_act = menu.addAction(
                "🔄 Uyumlu MP4 Formatına Dönüştür (H.264/AAC)..."
                if is_tr
                else "🔄 Convert to Compatible MP4 (H.264/AAC)..."
            )
            transcode_act.triggered.connect(self._on_transcode_requested)

        menu.addSeparator()

        # Audio output device selector (helpful when multiple outputs exist: Speakers / HDMI TV / Headset)
        audio_dev_menu = menu.addMenu("🔊 Ses Çıkış Cihazı")
        auto_dev_act = audio_dev_menu.addAction("Otomatik (Sistem Varsayılanı)")
        auto_dev_act.setCheckable(True)
        auto_dev_act.setChecked(self._user_selected_audio_device_id is None)
        auto_dev_act.triggered.connect(lambda: self._select_audio_device(None))
        audio_dev_menu.addSeparator()
        cur_dev_id = bytes(self._audio_output.device().id()) if not self._audio_output.device().isNull() else b""
        for dev in QMediaDevices.audioOutputs():
            dev_id = bytes(dev.id())
            act = audio_dev_menu.addAction(dev.description())
            act.setCheckable(True)
            act.setChecked(self._user_selected_audio_device_id == dev_id or (self._user_selected_audio_device_id is None and cur_dev_id == dev_id))
            act.triggered.connect(lambda checked=False, d=dev: self._select_audio_device(d))

        speed_menu = menu.addMenu(f"Oynatma Hızı ({self._format_speed(self._playback_rate)})")
        for s in self.SPEED_PRESETS:
            label = self._format_speed(s)
            if abs(s - 1.0) < 0.01:
                label += " (Normal)"
            act = speed_menu.addAction(label)
            act.setCheckable(True)
            if abs(s - self._playback_rate) < 0.01:
                act.setChecked(True)
            act.triggered.connect(lambda checked=False, rate=s: self.set_playback_rate(rate))

        self._menu_open = True
        self._auto_hide_timer.stop()
        try:
            menu.exec(self._video_view.mapToGlobal(pos))
        finally:
            self._menu_open = False
            if self._can_auto_hide():
                self._auto_hide_timer.start()

    # ── Playback Speed API ──────────────────────────────────────────────

    @property
    def playback_rate(self) -> float:
        return self._playback_rate

    @staticmethod
    def _format_speed(rate: float) -> str:
        if rate == int(rate):
            return f"{rate:.1f}x"
        s = f"{rate:.2f}".rstrip("0").rstrip(".")
        if "." not in s:
            return f"{s}.0x"
        return f"{s}x"

    def set_playback_rate(self, rate: float) -> None:
        rate = round(max(0.25, min(rate, 2.0)), 2)
        self._playback_rate = rate
        self._player.setPlaybackRate(rate)
        formatted = self._format_speed(rate)
        self._speed_btn.setText(formatted)
        self._speed_btn.setToolTip(f"Oynatma Hızı: {formatted} ([ / ] kısayolları veya tekerlek ile değiştir)")
        is_custom = abs(rate - 1.0) > 0.01
        self._speed_btn.setProperty("active", "true" if is_custom else "false")
        self._speed_btn.style().unpolish(self._speed_btn)
        self._speed_btn.style().polish(self._speed_btn)
        self.speed_changed.emit(rate)

    def increase_speed(self) -> None:
        current = self._playback_rate
        for s in self.SPEED_PRESETS:
            if s > current + 0.01:
                self.set_playback_rate(s)
                return

    def decrease_speed(self) -> None:
        current = self._playback_rate
        for s in reversed(self.SPEED_PRESETS):
            if s < current - 0.01:
                self.set_playback_rate(s)
                return

    def reset_speed(self) -> None:
        self.set_playback_rate(1.0)

    # ── Smart Quality Enhancement API ───────────────────────────────────

    @property
    def is_smart_enhanced(self) -> bool:
        return self._smart_enhance_active

    def toggle_smart_enhance(self) -> None:
        """Toggle real-time smart video quality enhancement."""
        if self._is_audio_only:
            return
        self._smart_enhance_active = not self._smart_enhance_active
        self._update_smart_enhance()

    def set_smart_enhance(self, enabled: bool) -> None:
        self._smart_enhance_active = enabled
        self._update_smart_enhance()

    def _update_smart_enhance(self) -> None:
        self._smart_enhance_btn.setProperty("active", "true" if self._smart_enhance_active else "false")
        self._smart_enhance_btn.style().unpolish(self._smart_enhance_btn)
        self._smart_enhance_btn.style().polish(self._smart_enhance_btn)
        self._video_view.set_smart_enhance(
            self._smart_enhance_active,
            self._adaptive_gamma_boost,
            self._adaptive_brightness_boost,
        )
        msg = (
            "✨ Akıllı İyileştirme: AÇIK (Canlı & Net)"
            if self._smart_enhance_active
            else "⚪ Akıllı İyileştirme: KAPALI"
        )
        self._video_view.show_osd(msg, self._smart_enhance_active)

    def _show_speed_menu(self) -> None:
        menu = QMenu(self)
        for s in self.SPEED_PRESETS:
            label = self._format_speed(s)
            if abs(s - 1.0) < 0.01:
                label += " (Normal)"
            action = menu.addAction(label)
            action.setCheckable(True)
            if abs(s - self._playback_rate) < 0.01:
                action.setChecked(True)
            action.triggered.connect(lambda checked=False, rate=s: self.set_playback_rate(rate))

        btn_pos = self._speed_btn.mapToGlobal(QPoint(0, 0))
        menu_height = menu.sizeHint().height()
        self._menu_open = True
        self._auto_hide_timer.stop()
        try:
            menu.exec(QPoint(btn_pos.x(), btn_pos.y() - menu_height - 4))
        finally:
            self._menu_open = False
            if self._can_auto_hide():
                self._auto_hide_timer.start()

    def _position_controls(self) -> None:
        """Position the floating controls bar along the bottom edge of the player."""
        if not hasattr(self, "_controls") or self.width() <= 0:
            return
        if hasattr(self, "_audio_overlay") and self._audio_overlay.isVisible():
            self._audio_overlay.setGeometry(0, 0, self.width(), self.height())
            self._audio_overlay.raise_()
        w = self.width()
        self._controls.setFixedWidth(w)
        self._controls.adjustSize()
        h = self._controls.sizeHint().height()
        self._controls.setGeometry(0, max(0, self.height() - h), w, h)
        if self._controls.isVisible():
            self._controls.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_controls()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._position_controls()

    def _can_auto_hide(self) -> bool:
        """Return True when playback controls are allowed to auto-hide."""
        if self._is_audio_only:
            return False
        return (
            self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
            and not self._is_seeking
            and not self.is_trimming
            and not self._menu_open
        )

    def _is_cursor_over_controls(self) -> bool:
        """Return True if the mouse cursor is currently inside the visible controls bar."""
        if not self._controls.isVisible():
            return False
        return self._controls.rect().contains(self._controls.mapFromGlobal(QCursor.pos()))

    def _show_controls(self, restart_timer: bool = True) -> None:
        """Show the floating controls bar and restore the cursor."""
        if self._controls_hidden:
            self._controls_hidden = False
            if not self._video_view._is_panning and not self._video_view.is_cropping:
                self._video_view.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self._position_controls()
        if not self._controls.isVisible():
            self._controls.show()
        self._controls.raise_()
        if restart_timer and self._can_auto_hide():
            self._auto_hide_timer.start()
        else:
            self._auto_hide_timer.stop()

    def _on_auto_hide_timeout(self) -> None:
        """Hide controls and cursor after mouse inactivity during playback."""
        if not self._can_auto_hide():
            return
        if self._is_cursor_over_controls():
            self._auto_hide_timer.start()
            return
        self._last_global_mouse_pos = QCursor.pos()
        self._controls_hidden = True
        self._controls.hide()
        if not self._video_view._is_panning and not self._video_view.is_cropping:
            self._video_view.viewport().setCursor(Qt.CursorShape.BlankCursor)

    def _on_mouse_moved(self) -> None:
        """Reveal controls when the user moves the mouse."""
        cur_pos = QCursor.pos()
        if self._controls_hidden and self._last_global_mouse_pos is not None:
            if (cur_pos - self._last_global_mouse_pos).manhattanLength() < 3:
                return
        self._last_global_mouse_pos = cur_pos
        self._show_controls(restart_timer=True)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._on_mouse_moved()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self._can_auto_hide():
            self._auto_hide_timer.start()
        super().leaveEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched == self._speed_btn and event.type() == QEvent.Type.Wheel:
            delta = event.angleDelta().y()
            if delta > 0:
                self.increase_speed()
                return True
            elif delta < 0:
                self.decrease_speed()
                return True
        elif watched in (self._controls, self._video_view.viewport()):
            etype = event.type()
            if etype == QEvent.Type.MouseMove:
                self._on_mouse_moved()
            elif etype in (QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
                self._show_controls(restart_timer=True)
            elif etype == QEvent.Type.Enter and watched == self._controls:
                self._show_controls(restart_timer=False)
            elif etype == QEvent.Type.Leave and watched == self._controls:
                if self._can_auto_hide():
                    self._auto_hide_timer.start()
        return super().eventFilter(watched, event)

    # ── Video Trim API ──────────────────────────────────────────────────

    @property
    def is_trimming(self) -> bool:
        return not self._trim_panel.isHidden()

    def toggle_trim(self) -> None:
        """Toggle video trim mode on or off."""
        is_visible = self._trim_panel.isHidden()
        if is_visible and (self._is_network_stream or self._is_audio_only or self._current_path is None):
            return
        self._trim_panel.setVisible(is_visible)

        # Style button to show active state
        self._trim_btn.setProperty("active", "true" if is_visible else "false")
        self._trim_btn.style().unpolish(self._trim_btn)
        self._trim_btn.style().polish(self._trim_btn)

        if is_visible:
            self._trim_panel.reset_for_video(self._player.duration())
            self._progress_slider.set_trim_range(
                True, self._trim_panel.start_ms, self._trim_panel.end_ms
            )
            self._position_controls()
            self._show_controls(restart_timer=False)
        else:
            self._is_previewing_trim = False
            self._progress_slider.set_trim_range(False, 0, 0)
            self._video_view.cancel_crop()
            self._position_controls()
            if self._can_auto_hide():
                self._auto_hide_timer.start()

    def set_trim_in_point(self) -> None:
        """Set In-point (start) to current playback position."""
        if self._trim_panel.isVisible():
            self._trim_panel._set_start_to_current()

    def set_trim_out_point(self) -> None:
        """Set Out-point (end) to current playback position."""
        if self._trim_panel.isVisible():
            self._trim_panel._set_end_to_current()

    def _on_trim_range_changed(self, start_ms: int, end_ms: int) -> None:
        self._progress_slider.set_trim_range(True, start_ms, end_ms)

    def _on_trim_preview_requested(self, start_ms: int, end_ms: int) -> None:
        self._is_previewing_trim = True
        self._preview_end_ms = end_ms
        self._attach_audio()
        self._player.setPosition(start_ms)
        self._player.play()

    def _on_crop_area_toggled(self, active: bool) -> None:
        if active:
            if not self._video_view.start_crop():
                self._trim_panel.set_crop_area_active(False)
        else:
            self._video_view.cancel_crop()

    def _on_video_crop_rect_changed(self, rect: QRectF) -> None:
        r = rect.toRect()
        self._trim_panel.set_crop_box(r.x(), r.y(), r.width(), r.height())

    def _on_trim_save_requested(
        self, start_sec: float, end_sec: float, crop_box: Optional[tuple[int, int, int, int]]
    ) -> None:
        if self._current_path:
            self.trim_save_requested.emit(self._current_path, start_sec, end_sec, crop_box)

    # ── Playback API ────────────────────────────────────────────────────

    def set_stream_name(self, name: str) -> None:
        """Set friendly display name for current network stream."""
        self._stream_display_name = name

    @property
    def display_file_name(self) -> str:
        return getattr(self, "_display_file_name", "") or (self._current_path.name if self._current_path else "")

    def show_osd(self, text: str, is_active: bool = True) -> None:
        """Display an on-screen toast notification over the video view."""
        self._video_view.show_osd(text, is_active)

    def _stop_recording_silently(self) -> None:
        """Stop active stream recording without launching interactive confirmation dialogs."""
        if hasattr(self, "_stream_recorder") and self._stream_recorder.is_recording:
            self._suppress_record_dialog = True
            try:
                self._stream_recorder.stop_recording()
            finally:
                self._suppress_record_dialog = False

    def load_video(self, path: str | Path, display_name: Optional[str] = None) -> None:
        self._stop_fallback_worker()
        self._stop_recording_silently()

        # Reset any active trim/crop/frame state from previous media
        self._is_previewing_trim = False
        self._current_frame = None
        self._video_view.cancel_crop()
        if self.is_trimming:
            self._trim_panel.setVisible(False)
            self._trim_btn.setProperty("active", "false")
            self._trim_btn.style().unpolish(self._trim_btn)
            self._trim_btn.style().polish(self._trim_btn)
            self._progress_slider.set_trim_range(False, 0, 0)

        path_str = str(path).strip()
        is_stream = path_str.lower().startswith(ALLOWED_STREAM_SCHEMES)

        self._is_network_stream = is_stream
        self._stream_raw_url = path_str if is_stream else ""

        if is_stream:
            self._current_path = None
            self._is_audio_only = False
            fallback_name = path_str.split("?")[0].rstrip("/").split("/")[-1] or "Canlı Akış"
            self._display_file_name = display_name or self._stream_display_name or fallback_name
            url = QUrl(path_str)
            self._record_btn.setVisible(True)
            self._record_btn.setText("🔴 Yayını Kaydet")
            self._record_btn.setStyleSheet("QPushButton { font-weight: bold; color: #f38ba8; }")
            self._trim_btn.setVisible(False)
            self._audio_overlay.hide()
        else:
            self._stream_display_name = ""
            self._current_path = Path(path).resolve()
            self._is_audio_only = self._current_path.suffix.lower() in FileManager.AUDIO_EXTENSIONS
            self._display_file_name = display_name or self._current_path.name
            url = QUrl.fromLocalFile(str(self._current_path))
            self._record_btn.setVisible(False)
            self._trim_btn.setVisible(not self._is_audio_only)
            if self._is_audio_only:
                self._audio_overlay.set_track(self._display_file_name, self._current_path.suffix)
                self._audio_overlay.setGeometry(0, 0, self.width(), self.height())
                self._audio_overlay.show()
                self._audio_overlay.raise_()
            else:
                self._audio_overlay.hide()

        self._fallback_attempted = False
        self._pending_error_msg = ""
        self._has_video_frame = False
        self._luminance_analyzed = False
        self._adaptive_gamma_boost = 0.0
        self._adaptive_brightness_boost = 0

        if self._smart_enhance_active:
            self._video_view.set_smart_enhance(not self._is_audio_only)
        self._show_controls(restart_timer=False)

        self._player.stop()
        self._player.setSource(QUrl())
        self._cleanup_temp_files()
        self._video_view.reset_video_size()
        self._sync_audio_device()
        self._player.setAudioOutput(self._audio_output)
        self._audio_attached = True

        self._player.setSource(url)
        self._play_btn.setText("▶")
        self._time_label.setText("00:00 / 00:00")
        if abs(self._playback_rate - 1.0) > 0.01:
            self.set_playback_rate(1.0)
        self._trim_panel.reset_for_video(0)
        self._show_controls(restart_timer=False)
        self._player.play()

    def load_media(self, path: str | Path) -> None:
        """Alias for load_video to support generic media playback."""
        self.load_video(path)

    def play_pause(self) -> None:
        self._attach_audio()
        state = self._player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def play(self) -> None:
        self._attach_audio()
        self._player.play()

    def pause(self) -> None:
        self._player.pause()

    def stop(self) -> None:
        self._is_previewing_trim = False
        self._player.stop()
        self._progress_slider.setValue(0)
        self._time_label.setText("00:00 / 00:00")
        self.playback_stopped.emit()

    def apply_adjustments(self, brightness: int, contrast: int, gamma: float) -> None:
        """Apply brightness/contrast/gamma color adjustments to video."""
        self._video_view.apply_adjustments(brightness, contrast, gamma)

    def _cleanup_temp_files(self) -> None:
        remaining: list[Path] = []
        for f in list(self._temp_files):
            try:
                if f.exists():
                    f.unlink()
            except OSError:
                remaining.append(f)
        self._temp_files = remaining

    def _stop_fallback_worker(self) -> None:
        worker = self._fallback_worker
        self._fallback_worker = None
        if worker is not None:
            try:
                worker.finished_ok.disconnect(self._on_fallback_ready)
            except (TypeError, RuntimeError):
                pass
            try:
                worker.failed.disconnect(self._on_fallback_failed)
            except (TypeError, RuntimeError):
                pass
            try:
                worker.cancel()
                worker.wait(2000)
            except Exception:
                pass

    def cleanup(self) -> None:
        self._stop_fallback_worker()
        self._stop_recording_silently()
        self._is_network_stream = False
        self._is_audio_only = False
        self._fallback_attempted = False
        self._pending_error_msg = ""
        self._audio_overlay.hide()
        self._stream_raw_url = ""
        self._stream_display_name = ""
        self._record_btn.setVisible(False)
        self._has_video_frame = False
        self._luminance_analyzed = False
        self._player.stop()
        self._player.setSource(QUrl())
        self._current_path = None
        if hasattr(self, "_current_frame"):
            self._current_frame = None
        self._cleanup_temp_files()
        self._is_previewing_trim = False
        self._video_view.cancel_crop()
        self._video_view.reset_video_size()
        if self.is_trimming:
            self.toggle_trim()
        self.apply_adjustments(0, 0, 1.0)
        if self._smart_enhance_active:
            self._video_view.set_smart_enhance(True)
        self._show_controls(restart_timer=False)

    def toggle_stream_recording(self) -> None:
        """Toggle recording of the currently playing live network stream."""
        if not self._is_network_stream or not self._stream_raw_url:
            QMessageBox.information(
                self,
                "Bilgi",
                "Kayıt özelliği yalnızca canlı ağ akışları (RTSP, M3U, HLS) oynatılırken kullanılabilir."
            )
            return

        if self._stream_recorder.is_recording:
            self._record_btn.setText("⏳ Kayıt Tamamlanıyor...")
            self._stream_recorder.stop_recording()
        else:
            default_dir = Path.home() / "Videos" / "MediaViewer_Kayitlar"
            default_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            stream_name = self._stream_display_name or "Yayin"
            safe_name = (
                "".join(c for c in stream_name if c.isalnum() or c in (" ", "_", "-")).strip()[:80].strip()
                or "Yayin"
            )
            default_file = default_dir / f"{safe_name}_{timestamp}.mp4"

            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Canlı Ağ Yayınını Kaydet (MP4 / TS / MKV)",
                str(default_file),
                "MP4 Videosu (*.mp4);;MPEG-TS Yayını (*.ts);;MKV Videosu (*.mkv)",
            )
            if file_path and self._is_network_stream and self._stream_raw_url:
                target = Path(file_path)
                if not target.suffix:
                    target = target.with_suffix(".mp4")
                self._stream_recorder.start_recording(self._stream_raw_url, str(target))

    def _on_recording_started(self, output_path: str) -> None:
        self._record_btn.setText("⏹️ Kaydı Durdur (00:00) 🔴")
        self._record_btn.setStyleSheet(
            "background-color: #f38ba8; color: #11111b; font-weight: bold; padding: 2px 8px; border-radius: 4px;"
        )

    def _on_recording_tick(self, elapsed: int, bytes_written: int) -> None:
        min_sec = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        self._record_btn.setText(f"⏹️ Kaydı Durdur ({min_sec}) 🔴")

    def _on_recording_finished(self, output_path: str, elapsed: int, final_size: int) -> None:
        self._record_btn.setText("🔴 Yayını Kaydet")
        self._record_btn.setStyleSheet("QPushButton { font-weight: bold; color: #f38ba8; }")
        if self._suppress_record_dialog:
            return
        size_mb = final_size / (1024 * 1024)
        duration_str = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        msg = QMessageBox(self)
        msg.setWindowTitle("Canlı Yayın Kaydedildi")
        msg.setText(
            f"Canlı yayın başarıyla kaydedildi:\n\n{output_path}\n\nSüre: {duration_str}  |  Boyut: {size_mb:.2f} MB"
        )
        play_btn = msg.addButton("▶ Şimdi Oynat", QMessageBox.ButtonRole.ActionRole)
        folder_btn = msg.addButton("📂 Klasörü Aç", QMessageBox.ButtonRole.ActionRole)
        msg.addButton("Kapat", QMessageBox.ButtonRole.RejectRole)
        msg.exec()
        if msg.clickedButton() == play_btn:
            self.load_video(output_path)
        elif msg.clickedButton() == folder_btn:
            _open_in_file_manager(Path(output_path).parent)

    def _on_recording_error(self, err_msg: str) -> None:
        self._record_btn.setText("🔴 Yayını Kaydet")
        self._record_btn.setStyleSheet("QPushButton { font-weight: bold; color: #f38ba8; }")
        if self._suppress_record_dialog:
            return
        QMessageBox.warning(self, "Kayıt Hatası", err_msg)

    def skip_forward(self, ms: int = 5000) -> None:
        dur = self._player.duration()
        if dur <= 0:
            return
        new_pos = min(self._player.position() + ms, dur)
        self._player.setPosition(new_pos)

    def skip_backward(self, ms: int = 5000) -> None:
        if self._player.duration() <= 0:
            return
        new_pos = max(self._player.position() - ms, 0)
        self._player.setPosition(new_pos)

    # ── Private Slots ───────────────────────────────────────────────────

    @Slot(int)
    def _on_position_changed(self, position: int) -> None:
        if not self._is_seeking:
            self._progress_slider.setValue(position)
        duration = self._player.duration()
        self._time_label.setText(
            f"{self._format_time(position)} / {self._format_time(duration)}"
        )

        if self._is_previewing_trim and position >= self._preview_end_ms:
            self._player.pause()
            self._is_previewing_trim = False

        self._trim_panel.update_state(position, duration)

        # Ensure video is sized to native resolution and centered if not yet done (without resetting user zoom)
        native_size = self._video_view.video_item.nativeSize()
        if (
            not self._video_view.is_zoomed
            and native_size.isValid()
            and native_size.width() > 0
            and self._video_view.video_item.size() != native_size
        ):
            self._video_view.fit_video()

    @Slot(int)
    def _on_duration_changed(self, duration: int) -> None:
        self._progress_slider.setRange(0, duration)
        self._trim_panel.update_state(self._player.position(), duration)
        if self._trim_panel.isVisible():
            self._progress_slider.set_trim_range(
                True, self._trim_panel.start_ms, self._trim_panel.end_ms
            )

    @Slot(QMediaPlayer.PlaybackState)
    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._play_btn.setText("⏸")
            self._play_btn.setToolTip("Duraklat (Space)")
            if not self._video_view.is_zoomed:
                self._video_view.fit_video()
            self.playback_started.emit()
            if self._can_auto_hide():
                self._auto_hide_timer.start()
        else:
            self._play_btn.setText("▶")
            self._play_btn.setToolTip("Oynat (Space)")
            self._show_controls(restart_timer=False)
            if state == QMediaPlayer.PlaybackState.StoppedState:
                self.playback_stopped.emit()

    @Slot(QMediaPlayer.MediaStatus)
    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (
            QMediaPlayer.MediaStatus.LoadedMedia,
            QMediaPlayer.MediaStatus.BufferedMedia,
        ):
            if not self._video_view.is_zoomed:
                self._video_view.fit_video()
            self._attach_audio()
            # Ensure an audio track is selected when media has audio streams
            audio_tracks = self._player.audioTracks()
            if audio_tracks and self._player.activeAudioTrack() < 0:
                self._player.setActiveAudioTrack(0)

    def _select_audio_device(self, device) -> None:
        if device is None:
            self._user_selected_audio_device_id = None
            self._sync_audio_device()
            self._video_view.show_osd("🔊 Ses: Sistem Varsayılanı", True)
        else:
            self._user_selected_audio_device_id = bytes(device.id())
            self._audio_output.setDevice(device)
            self._video_view.show_osd(f"🔊 Ses: {device.description()}", True)

    def _on_seek_start(self) -> None:
        self._is_seeking = True
        self._is_previewing_trim = False
        self._auto_hide_timer.stop()

    def _on_seek_end(self) -> None:
        self._is_seeking = False
        self._player.setPosition(self._progress_slider.value())
        if self._can_auto_hide():
            self._auto_hide_timer.start()

    def _on_seek_moved(self, position: int) -> None:
        duration = self._player.duration()
        self._time_label.setText(
            f"{self._format_time(position)} / {self._format_time(duration)}"
        )

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        self._update_volume_icon(value)

    def _toggle_mute(self) -> None:
        muted = not self._audio_output.isMuted()
        self._audio_output.setMuted(muted)
        if muted:
            self._mute_btn.setText("🔇")
        else:
            self._update_volume_icon(self._volume_slider.value())

    def _update_volume_icon(self, volume: int) -> None:
        if volume == 0:
            self._mute_btn.setText("🔇")
        elif volume < 33:
            self._mute_btn.setText("🔈")
        elif volume < 66:
            self._mute_btn.setText("🔉")
        else:
            self._mute_btn.setText("🔊")

    @staticmethod
    def _format_time(ms: int) -> str:
        if ms < 0:
            ms = 0
        total_seconds = ms // 1000
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _on_metadata_changed(self) -> None:
        if self._is_audio_only and hasattr(self, "_audio_overlay"):
            self._audio_overlay.update_metadata(self._player.metaData())

    def retranslate_ui(self) -> None:
        if hasattr(self, "_audio_overlay"):
            self._audio_overlay.retranslate_ui()
        if hasattr(self, "_trim_panel"):
            self._trim_panel.retranslate_ui()

    @Slot(QMediaPlayer.Error, str)
    def _on_player_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        if error == QMediaPlayer.Error.NoError:
            return
        err_msg = f"{error_string} (Hata Kodu: {error.name})"
        # Try automatic FFmpeg fallback transcode for incompatible local files
        if (
            not self._is_network_stream
            and self._current_path is not None
            and self._current_path.is_file()
            and not self._fallback_attempted
            and get_ffmpeg_executable() is not None
        ):
            self._stop_fallback_worker()
            self._fallback_attempted = True
            self._pending_error_msg = err_msg
            suffix = ".wav" if self._is_audio_only else ".mp4"
            try:
                fd, tmp_name = tempfile.mkstemp(prefix="mediaviewer_fb_", suffix=suffix)
                os.close(fd)
            except OSError as exc:
                self.playback_error.emit(f"{err_msg}\n{exc}")
                return
            tmp_path = Path(tmp_name)
            self._temp_files.append(tmp_path)
            if self._is_audio_only and self._audio_overlay.isVisible():
                self._audio_overlay.set_status_message(loc("converting_fallback"))
            else:
                self._video_view.show_osd(loc("converting_fallback"), True)
            worker = _FFmpegFallbackWorker(self._current_path, self._is_audio_only, tmp_path, parent=None)
            _ACTIVE_FALLBACK_WORKERS.add(worker)
            worker.finished_ok.connect(self._on_fallback_ready)
            worker.failed.connect(self._on_fallback_failed)

            def _cleanup_fb_worker(w=worker) -> None:
                _ACTIVE_FALLBACK_WORKERS.discard(w)
                try:
                    if self._fallback_worker is w:
                        self._fallback_worker = None
                except RuntimeError:
                    pass
                w.deleteLater()

            worker.finished.connect(_cleanup_fb_worker)
            self._fallback_worker = worker
            worker.start()
            return
        self.playback_error.emit(err_msg)

    def _on_fallback_ready(self, out_path_str: str) -> None:
        if self.sender() is not self._fallback_worker:
            return
        self._fallback_worker = None
        if self._current_path is None:
            return
        if self._is_audio_only and self._audio_overlay.isVisible():
            self._audio_overlay.retranslate_ui()
        self._player.setSource(QUrl.fromLocalFile(out_path_str))
        self._attach_audio()
        self._player.play()

    def _on_fallback_failed(self, err_detail: str) -> None:
        if self.sender() is not self._fallback_worker:
            return
        self._fallback_worker = None
        self._cleanup_temp_files()
        msg = self._pending_error_msg or loc("fallback_failed").format(err_detail)
        self.playback_error.emit(f"{msg}\n{err_detail}")
