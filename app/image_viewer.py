"""Image viewer widget with zoom, pan, and rotation support."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal, QRectF, QTimer
from PySide6.QtGui import (
    QPixmap, QWheelEvent, QMouseEvent, QTransform, QImage, QPainter,
)
from PySide6.QtWidgets import (
    QGraphicsView,
    QGraphicsScene,
    QGraphicsPixmapItem,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QLabel,
)

from app.image_crop import CropOverlayItem, CropHUD
from app.image_loader import load_media_image
from app.localization import loc


class ImageViewer(QGraphicsView):
    """A graphics view widget for displaying and interacting with images.

    Supports:
    - Mouse wheel zoom with smooth scaling
    - Click-and-drag panning
    - Fit to window / original size
    - 90-degree rotation
    """

    zoom_changed = Signal(float)  # Emitted when zoom level changes (1.0 = 100%)
    double_clicked = Signal()  # Emitted on double-click (for fullscreen toggle)
    image_loaded = Signal(int, int)  # Emitted with (width, height) when image loads
    crop_save_requested = Signal(QImage)  # Emitted when crop save is clicked
    crop_applied = Signal()  # Emitted when crop is applied to current view

    ZOOM_MIN = 0.05  # 5%
    ZOOM_MAX = 50.0  # 5000%
    ZOOM_STEP = 1.15  # 15% per wheel step
    ANIM_SPEEDS = (0.25, 0.5, 1.0, 1.5, 2.0, 4.0)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        self._pixmap_item: Optional[QGraphicsPixmapItem] = None
        self._original_image: Optional[QImage] = None  # Kept for color adjustments
        self._zoom_factor: float = 1.0
        self._rotation: int = 0  # Degrees (0, 90, 180, 270)
        self._is_panning: bool = False
        self._pan_start = None
        self._fit_mode: bool = True  # Start in fit-to-window mode
        self._crop_item: Optional[CropOverlayItem] = None
        self._crop_hud: Optional[CropHUD] = None

        # Animation / multi-page state
        self._frames: list[QImage] = []
        self._durations_ms: list[int] = []
        self._frame_index: int = 0
        self._is_animated: bool = False
        self._is_multipage: bool = False
        self._anim_playing: bool = False
        self._anim_speed: float = 1.0
        self._adj_params: tuple[int, int, float, int] = (0, 0, 1.0, 0)
        self._anim_timer = QTimer(self)
        self._anim_timer.setSingleShot(True)
        self._anim_timer.timeout.connect(self._advance_frame)

        # Floating animation / multi-page pill control bar
        self._anim_bar = QFrame(self)
        self._anim_bar.setObjectName("animControlBar")
        self._anim_bar.setStyleSheet(
            "QFrame#animControlBar {"
            "  background-color: rgba(24, 24, 37, 0.88);"
            "  border: 1px solid rgba(137, 180, 250, 0.35);"
            "  border-radius: 16px;"
            "}"
            "QPushButton {"
            "  background: transparent; color: #cdd6f4; border: none;"
            "  font-size: 13px; padding: 4px 8px; border-radius: 8px;"
            "}"
            "QPushButton:hover { background-color: rgba(137, 180, 250, 0.22); }"
            "QLabel { color: #cdd6f4; font-size: 12px; font-weight: bold; padding: 0 6px; }"
        )
        bar_layout = QHBoxLayout(self._anim_bar)
        bar_layout.setContentsMargins(8, 3, 8, 3)
        bar_layout.setSpacing(2)

        self._anim_prev_btn = QPushButton("⏮")
        self._anim_prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim_prev_btn.clicked.connect(lambda: self.step_frame(-1))
        bar_layout.addWidget(self._anim_prev_btn)

        self._anim_play_btn = QPushButton("⏸")
        self._anim_play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim_play_btn.clicked.connect(self.toggle_animation)
        bar_layout.addWidget(self._anim_play_btn)

        self._anim_next_btn = QPushButton("⏭")
        self._anim_next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim_next_btn.clicked.connect(lambda: self.step_frame(1))
        bar_layout.addWidget(self._anim_next_btn)

        self._anim_counter = QLabel("1 / 1")
        bar_layout.addWidget(self._anim_counter)

        self._anim_speed_btn = QPushButton("1.0x")
        self._anim_speed_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim_speed_btn.clicked.connect(self._cycle_animation_speed)
        bar_layout.addWidget(self._anim_speed_btn)

        self._anim_bar.hide()
        self.retranslate_ui()

        # View configuration
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(Qt.GlobalColor.transparent)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

    def load_image(self, path: str | Path) -> bool:
        """Load and display a static, animated, or multi-page image. Returns True on success."""
        path = Path(path)
        loaded = load_media_image(path)
        if loaded is None or not loaded.frames:
            return False

        self.cancel_crop()
        self._anim_timer.stop()
        self._frames = loaded.frames
        self._durations_ms = loaded.durations_ms
        self._frame_index = 0
        self._is_animated = loaded.is_animated and len(self._frames) > 1
        self._is_multipage = loaded.is_multipage and len(self._frames) > 1
        self._anim_playing = False
        self._anim_speed = 1.0
        self._adj_params = (0, 0, 1.0, 0)
        self._anim_bar.hide()

        # Store first frame for color adjustments
        self._original_image = self._frames[0]
        pixmap = QPixmap.fromImage(self._original_image)

        # Clear previous content
        self._scene.clear()
        self._rotation = 0

        # Add pixmap to scene
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._pixmap_item.setTransformationMode(
            Qt.TransformationMode.SmoothTransformation
        )

        # Set scene rect to image size
        self._scene.setSceneRect(QRectF(pixmap.rect()))

        # Fit to window by default
        self._fit_mode = True
        self.fit_to_window()

        # Configure floating bar for animated or multi-page images
        if self._is_animated or self._is_multipage:
            self._anim_play_btn.setVisible(self._is_animated)
            self._anim_speed_btn.setVisible(self._is_animated)
            self._anim_prev_btn.setText("⏮" if self._is_animated else "◀")
            self._anim_next_btn.setText("⏭" if self._is_animated else "▶")
            self._anim_speed_btn.setText(self._format_anim_speed(self._anim_speed))
            self._update_anim_counter()
            self._update_anim_bar_pos()
            self._anim_bar.show()
            self._anim_bar.raise_()

            if self._is_animated:
                self._anim_playing = True
                self._anim_play_btn.setText("⏸")
                self._anim_play_btn.setToolTip(loc("anim_pause_tip"))
                self._schedule_next_frame()
        else:
            self._anim_bar.hide()

        self.image_loaded.emit(pixmap.width(), pixmap.height())
        return True

    def clear(self) -> None:
        """Clear the current image and stop any animation."""
        self.cancel_crop()
        self._anim_timer.stop()
        self._frames = []
        self._durations_ms = []
        self._frame_index = 0
        self._is_animated = False
        self._is_multipage = False
        self._anim_playing = False
        self._adj_params = (0, 0, 1.0, 0)
        self._anim_bar.hide()
        self._scene.clear()
        self._pixmap_item = None
        self._original_image = None
        self._zoom_factor = 1.0
        self._rotation = 0

    # ── Animation & Multi-Page API ──────────────────────────────────────

    @property
    def is_animated(self) -> bool:
        """Return True if the currently displayed image is animated."""
        return self._is_animated and len(self._frames) > 1

    @property
    def is_multipage(self) -> bool:
        """Return True if the currently displayed image is multi-page (e.g. TIFF)."""
        return self._is_multipage and len(self._frames) > 1

    @property
    def frame_count(self) -> int:
        """Return total loaded frames or pages."""
        return len(self._frames)

    @property
    def current_frame_index(self) -> int:
        """Return current 0-based frame or page index."""
        return self._frame_index

    @property
    def is_animation_playing(self) -> bool:
        """Return True if animation timer is actively playing."""
        return self._is_animated and self._anim_playing

    @staticmethod
    def _format_anim_speed(speed: float) -> str:
        if speed == int(speed):
            return f"{speed:.1f}x"
        return f"{speed:g}x"

    def _schedule_next_frame(self) -> None:
        if not self._is_animated or not self._anim_playing or len(self._frames) <= 1:
            return
        dur = self._durations_ms[self._frame_index] if self._frame_index < len(self._durations_ms) else 100
        interval = max(16, int(dur / max(0.1, self._anim_speed)))
        self._anim_timer.start(interval)

    def _advance_frame(self) -> None:
        if not self._is_animated or not self._anim_playing or len(self._frames) <= 1:
            return
        next_idx = (self._frame_index + 1) % len(self._frames)
        self._show_frame(next_idx)
        self._schedule_next_frame()

    def _show_frame(self, index: int) -> None:
        if not self._frames or self._pixmap_item is None:
            return
        prev_rect = self._scene.sceneRect()
        index = index % len(self._frames)
        self._frame_index = index
        self._original_image = self._frames[index]
        new_rect = QRectF(self._original_image.rect())
        b, c, g, s = self._adj_params
        if b != 0 or c != 0 or abs(g - 1.0) >= 0.01 or s != 0:
            self.apply_adjustments(b, c, g, s)
            self._scene.setSceneRect(new_rect)
        else:
            self._pixmap_item.setPixmap(QPixmap.fromImage(self._original_image))
            self._scene.setSceneRect(new_rect)
        if self._fit_mode and new_rect.size() != prev_rect.size():
            self.fit_to_window()
        if new_rect.size() != prev_rect.size():
            self.image_loaded.emit(self._original_image.width(), self._original_image.height())
        self._update_anim_counter()

    def _update_anim_counter(self) -> None:
        total = len(self._frames)
        if self._is_multipage:
            self._anim_counter.setText(loc("page_label").format(self._frame_index + 1, total))
        else:
            self._anim_counter.setText(f"{self._frame_index + 1} / {total}")
        self._update_anim_bar_pos()

    def _update_anim_bar_pos(self) -> None:
        if self._anim_bar is not None:
            self._anim_bar.adjustSize()
            w = self._anim_bar.width()
            h = self._anim_bar.height()
            x = max(10, (self.width() - w) // 2)
            y = max(10, self.height() - h - 18)
            self._anim_bar.move(x, y)

    def toggle_animation(self) -> None:
        """Play or pause animated image playback."""
        if self.is_cropping or not self._is_animated or len(self._frames) <= 1:
            return
        self._anim_playing = not self._anim_playing
        if self._anim_playing:
            self._anim_play_btn.setText("⏸")
            self._anim_play_btn.setToolTip(loc("anim_pause_tip"))
            self._schedule_next_frame()
        else:
            self._anim_timer.stop()
            self._anim_play_btn.setText("▶")
            self._anim_play_btn.setToolTip(loc("anim_play_tip"))

    def step_frame(self, delta: int) -> None:
        """Step forward or backward by delta frames/pages (pauses animation)."""
        if self.is_cropping or len(self._frames) <= 1:
            return
        if self._is_animated and self._anim_playing:
            self._anim_playing = False
            self._anim_timer.stop()
            self._anim_play_btn.setText("▶")
            self._anim_play_btn.setToolTip(loc("anim_play_tip"))
        self._show_frame(self._frame_index + delta)

    def set_animation_speed(self, speed: float) -> None:
        """Set animation playback speed multiplier."""
        self._anim_speed = max(0.25, min(4.0, float(speed)))
        self._anim_speed_btn.setText(self._format_anim_speed(self._anim_speed))
        if self._is_animated and self._anim_playing:
            self._schedule_next_frame()

    def _cycle_animation_speed(self) -> None:
        cur = self._anim_speed
        for s in self.ANIM_SPEEDS:
            if s > cur + 0.01:
                self.set_animation_speed(s)
                return
        self.set_animation_speed(self.ANIM_SPEEDS[0])

    def retranslate_ui(self) -> None:
        """Refresh animation/multi-page control tooltips and labels for active language."""
        self._anim_prev_btn.setToolTip(loc("anim_prev_frame_tip"))
        self._anim_next_btn.setToolTip(loc("anim_next_frame_tip"))
        self._anim_speed_btn.setToolTip(loc("anim_speed_tip"))
        self._anim_play_btn.setToolTip(loc("anim_pause_tip") if self._anim_playing else loc("anim_play_tip"))
        if self._crop_hud is not None:
            self._crop_hud.retranslate_ui()
            self._update_crop_hud_pos()
        if self._frames:
            self._update_anim_counter()

    def fit_to_window(self) -> None:
        """Scale the image to fit within the viewport while maintaining aspect ratio."""
        if self._pixmap_item is None:
            return

        self._fit_mode = True
        viewport_rect = self.viewport().rect()
        scene_rect = self._scene.sceneRect()

        if (
            scene_rect.width() <= 0
            or scene_rect.height() <= 0
            or viewport_rect.width() <= 0
            or viewport_rect.height() <= 0
        ):
            return

        self.resetTransform()

        # Apply rotation
        if self._rotation != 0:
            self.rotate(self._rotation)

        # Account for rotation when calculating dimensions
        if self._rotation in (90, 270):
            scale_x = viewport_rect.width() / scene_rect.height()
            scale_y = viewport_rect.height() / scene_rect.width()
        else:
            scale_x = viewport_rect.width() / scene_rect.width()
            scale_y = viewport_rect.height() / scene_rect.height()

        scale = max(1e-4, min(scale_x, scale_y, 1.0))  # Don't upscale beyond 100%

        self.scale(scale, scale)
        self._zoom_factor = scale
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()
        self.centerOn(self._pixmap_item)
        self.zoom_changed.emit(self._zoom_factor)

    def original_size(self) -> None:
        """Show the image at its original size (100%)."""
        if self._pixmap_item is None:
            return

        self._fit_mode = False
        self.resetTransform()

        if self._rotation != 0:
            self.rotate(self._rotation)

        self._zoom_factor = 1.0
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()
        self.zoom_changed.emit(self._zoom_factor)
        self.centerOn(self._pixmap_item)

    def zoom_in(self) -> None:
        """Zoom in by one step."""
        self._apply_zoom(self.ZOOM_STEP)

    def zoom_out(self) -> None:
        """Zoom out by one step."""
        self._apply_zoom(1.0 / self.ZOOM_STEP)

    def zoom_to(self, factor: float) -> None:
        """Zoom to a specific factor (1.0 = 100%)."""
        if self._pixmap_item is None:
            return

        self._fit_mode = False
        clamped = max(self.ZOOM_MIN, min(float(factor), self.ZOOM_MAX))
        self.resetTransform()
        if self._rotation != 0:
            self.rotate(self._rotation)
        self.scale(clamped, clamped)
        self._zoom_factor = clamped
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()
        self.zoom_changed.emit(self._zoom_factor)

    def rotate_cw(self) -> None:
        """Rotate 90 degrees clockwise."""
        self._rotation = (self._rotation + 90) % 360
        self._apply_rotation()

    def rotate_ccw(self) -> None:
        """Rotate 90 degrees counter-clockwise."""
        self._rotation = (self._rotation - 90) % 360
        self._apply_rotation()

    def _apply_rotation(self) -> None:
        """Apply the current rotation and re-fit if in fit mode."""
        if self._fit_mode:
            self.fit_to_window()
        else:
            self.resetTransform()
            if self._rotation != 0:
                self.rotate(self._rotation)
            self.scale(self._zoom_factor, self._zoom_factor)
            self.zoom_changed.emit(self._zoom_factor)

    def _apply_zoom(self, factor: float) -> None:
        """Apply a relative zoom factor."""
        if self._pixmap_item is None or self._zoom_factor <= 0:
            return

        self._fit_mode = False
        if factor > 1.0:
            new_zoom = min(self._zoom_factor * factor, self.ZOOM_MAX)
        else:
            min_zoom = min(self.ZOOM_MIN, self._zoom_factor)
            new_zoom = max(self._zoom_factor * factor, min_zoom)

        if abs(new_zoom - self._zoom_factor) < 1e-6:
            return

        step = new_zoom / self._zoom_factor
        self.scale(step, step)
        self._zoom_factor = new_zoom
        if self._crop_item is not None:
            self._crop_item.prepareGeometryChange()

        # Keep centered when image fits within viewport or when zooming out
        rect = self.mapFromScene(self._scene.sceneRect()).boundingRect()
        if (
            rect.width() <= self.viewport().width()
            or rect.height() <= self.viewport().height()
            or factor < 1.0
        ):
            self.centerOn(self._pixmap_item)

        self.zoom_changed.emit(self._zoom_factor)

    # ── Event Handlers ──────────────────────────────────────────────────

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Handle mouse wheel for zooming."""
        if self._pixmap_item is None:
            return

        delta = event.angleDelta().y()
        if delta > 0:
            factor = self.ZOOM_STEP
        elif delta < 0:
            factor = 1.0 / self.ZOOM_STEP
        else:
            return

        self._apply_zoom(factor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Start panning on middle or left button (unless cropping)."""
        if self.is_cropping:
            if event.button() == Qt.MouseButton.MiddleButton:
                self._is_panning = True
                self._pan_start = event.position()
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            super().mousePressEvent(event)
            return

        if event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._is_panning = True
            self._pan_start = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Handle panning while dragging."""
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
        """Stop panning on button release."""
        if self._is_panning and event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._is_panning = False
            self._pan_start = None
            if not self.is_cropping:
                self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Emit double_clicked signal for fullscreen toggle (disabled while cropping)."""
        if not self.is_cropping and event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)

    def showEvent(self, event) -> None:
        """Fit image when view becomes visible if still in fit mode."""
        super().showEvent(event)
        if self._fit_mode and self._pixmap_item is not None and not self.is_cropping:
            self.fit_to_window()
        self._update_anim_bar_pos()

    def resizeEvent(self, event) -> None:
        """Re-fit image when the widget is resized (if in fit mode) and reposition HUD."""
        super().resizeEvent(event)
        if self._fit_mode and self._pixmap_item is not None and not self.is_cropping:
            self.fit_to_window()
        self._update_crop_hud_pos()
        self._update_anim_bar_pos()

    # ── Crop API ────────────────────────────────────────────────────────

    @property
    def is_cropping(self) -> bool:
        """Return True if crop mode is currently active."""
        return self._crop_item is not None

    def start_crop(self) -> None:
        """Enter interactive crop mode."""
        if self._original_image is None or self._pixmap_item is None:
            return

        if self.is_cropping:
            return

        # Pause animation and hide anim/page bar while cropping so active frame stays fixed
        if self._is_animated and self._anim_playing:
            self._anim_playing = False
            self._anim_timer.stop()
            self._anim_play_btn.setText("▶")
            self._anim_play_btn.setToolTip(loc("anim_play_tip"))
        self._anim_bar.hide()

        # If rotated, bake the rotation into original_image (and all frames) so coordinates match 1:1
        if self._rotation != 0:
            t = QTransform()
            t.rotate(self._rotation)
            if self._frames:
                self._frames = [
                    f.transformed(t).convertToFormat(QImage.Format.Format_ARGB32)
                    for f in self._frames
                ]
                self._original_image = self._frames[self._frame_index]
            else:
                self._original_image = self._original_image.transformed(t).convertToFormat(
                    QImage.Format.Format_ARGB32
                )
            self._rotation = 0
            b, c, g, s = self._adj_params
            if b != 0 or c != 0 or abs(g - 1.0) >= 0.01 or s != 0:
                self.apply_adjustments(b, c, g, s)
            else:
                self._pixmap_item.setPixmap(QPixmap.fromImage(self._original_image))
            self._scene.setSceneRect(QRectF(self._original_image.rect()))
            self.fit_to_window()

        img_w = self._original_image.width()
        img_h = self._original_image.height()

        self._crop_item = CropOverlayItem(img_w, img_h)
        self._crop_item.rect_changed.connect(self._on_crop_rect_changed)
        self._scene.addItem(self._crop_item)

        # Create and display floating HUD
        self._crop_hud = CropHUD(self)
        self._crop_hud.apply_clicked.connect(self.apply_crop)
        self._crop_hud.save_clicked.connect(self.save_crop)
        self._crop_hud.cancel_clicked.connect(self.cancel_crop)
        self._crop_hud.ratio_changed.connect(self._crop_item.set_aspect_ratio)

        r = self._crop_item.crop_rect
        self._crop_hud.set_crop_dimensions(int(r.width()), int(r.height()))
        self._update_crop_hud_pos()
        self._crop_hud.show()
        self._crop_hud.raise_()

    def cancel_crop(self) -> None:
        """Exit crop mode without applying changes."""
        if self._crop_item is not None:
            if self._crop_item.scene() == self._scene:
                self._scene.removeItem(self._crop_item)
            self._crop_item.deleteLater()
            self._crop_item = None

        if self._crop_hud is not None:
            self._crop_hud.hide()
            self._crop_hud.deleteLater()
            self._crop_hud = None

        if self._frames and (self._is_animated or self._is_multipage):
            self._update_anim_bar_pos()
            self._anim_bar.show()
            self._anim_bar.raise_()

        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def apply_crop(self) -> None:
        """Apply current crop selection to displayed image in viewer."""
        if not self.is_cropping or self._original_image is None:
            return

        r = self._crop_item.crop_rect.toRect()
        r = r.intersected(self._original_image.rect())
        if r.width() >= 10 and r.height() >= 10:
            orig_rect = self._original_image.rect()
            cropped = self._original_image.copy(r)
            self.cancel_crop()

            if len(self._frames) > 1:
                if all(f.rect() == orig_rect for f in self._frames):
                    self._frames = [f.copy(r) for f in self._frames]
                else:
                    # Mixed-size multi-page document: collapse to cropped page
                    self._frames = [cropped]
                    self._durations_ms = [100]
                    self._frame_index = 0
                    self._is_animated = False
                    self._is_multipage = False
                    self._anim_playing = False
                    self._anim_bar.hide()
            elif self._frames:
                self._frames = [cropped]

            self._original_image = cropped
            b, c, g, s = self._adj_params
            if b != 0 or c != 0 or abs(g - 1.0) >= 0.01 or s != 0:
                self.apply_adjustments(b, c, g, s)
            else:
                self._pixmap_item.setPixmap(QPixmap.fromImage(self._original_image))
            self._scene.setSceneRect(QRectF(self._original_image.rect()))
            self.fit_to_window()
            if self._frames and (self._is_animated or self._is_multipage):
                self._update_anim_counter()
                self._anim_bar.show()
                self._anim_bar.raise_()
            self.image_loaded.emit(cropped.width(), cropped.height())
            self.crop_applied.emit()
        else:
            self.cancel_crop()

    def save_crop(self) -> None:
        """Request saving the current crop selection as a file."""
        if not self.is_cropping or self._original_image is None:
            return

        r = self._crop_item.crop_rect.toRect()
        r = r.intersected(self._original_image.rect())
        if r.width() >= 10 and r.height() >= 10:
            cropped = self._original_image.copy(r)
            self.crop_save_requested.emit(cropped)

    def _update_crop_hud_pos(self) -> None:
        if self._crop_hud is not None:
            self._crop_hud.adjustSize()
            hud_w = self._crop_hud.width()
            x = max(10, (self.viewport().width() - hud_w) // 2)
            self._crop_hud.move(x, 16)

    def _on_crop_rect_changed(self, rect: QRectF) -> None:
        if self._crop_hud is not None:
            self._crop_hud.set_crop_dimensions(int(rect.width()), int(rect.height()))

    @property
    def current_zoom(self) -> float:
        """Return the current zoom factor."""
        return self._zoom_factor

    def get_current_image(self) -> Optional[QImage]:
        """Return the current displayed QImage (including applied adjustments and rotation)."""
        if self._pixmap_item is not None:
            img = self._pixmap_item.pixmap().toImage()
            if self._rotation != 0 and not img.isNull():
                img = img.transformed(QTransform().rotate(self._rotation))
            return img
        return None

    def get_original_image(self) -> Optional[QImage]:
        """Return the unadjusted QImage (respecting active rotation)."""
        if self._original_image is not None and not self._original_image.isNull():
            img = self._original_image
            if self._rotation != 0:
                img = img.transformed(QTransform().rotate(self._rotation))
            return img
        return None

    def apply_adjustments(
        self, brightness: int, contrast: int, gamma: float, sharpness: int = 0
    ) -> None:
        """Apply brightness/contrast/gamma and unsharp mask sharpness adjustments.

        Args:
            brightness: -100 to +100
            contrast:   -100 to +100
            gamma:      0.1 to 3.0  (1.0 = no change)
            sharpness:  0 to 100%   (0 = no sharpening)
        """
        if self._original_image is None or self._pixmap_item is None:
            return

        self._adj_params = (brightness, contrast, gamma, sharpness)

        # Fast path — no adjustments
        if (
            brightness == 0
            and contrast == 0
            and abs(gamma - 1.0) < 0.01
            and sharpness == 0
        ):
            self._pixmap_item.setPixmap(QPixmap.fromImage(self._original_image))
            self._pixmap_item.update()
            self.viewport().update()
            return

        # ── Build 256-entry LUT via NumPy ──
        import numpy as np

        contrast_factor = (100.0 + contrast) / 100.0
        inv_gamma = 1.0 / max(gamma, 0.01)

        indices = np.arange(256, dtype=np.float32)
        val = indices + (brightness * 2.55)
        val = (val - 128.0) * contrast_factor + 128.0
        np.clip(val, 0.0, 255.0, out=val)
        if abs(inv_gamma - 1.0) > 0.001:
            val = 255.0 * np.power(val / 255.0, inv_gamma)
        lut = np.clip(val + 0.5, 0, 255).astype(np.uint8)

        # ── Apply LUT to pixel data via NumPy vectorized indexing ──
        img = self._original_image
        if img.format() != QImage.Format.Format_ARGB32:
            img = img.convertToFormat(QImage.Format.Format_ARGB32)
        w, h = img.width(), img.height()
        if w <= 0 or h <= 0:
            return
        bpl = img.bytesPerLine()

        raw = img.bits()
        arr = np.frombuffer(raw, dtype=np.uint8).reshape((h, bpl))
        pixel_bytes = arr[:, : w * 4].reshape((h, w, 4))

        out_pixels = pixel_bytes.copy()
        out_pixels[:, :, 0] = lut[pixel_bytes[:, :, 0]]  # B
        out_pixels[:, :, 1] = lut[pixel_bytes[:, :, 1]]  # G
        out_pixels[:, :, 2] = lut[pixel_bytes[:, :, 2]]  # R
        # out_pixels[:, :, 3] is Alpha — left untouched

        # ── Edge Sharpening (Unsharp Mask via Gaussian blur high-pass) ──
        if sharpness > 0:
            import cv2
            sigma = 1.0 + (sharpness / 100.0) * 1.5
            amount = (sharpness / 100.0) * 1.8
            bgr = np.ascontiguousarray(out_pixels[:, :, :3])
            blurred = cv2.GaussianBlur(bgr, (0, 0), sigma)
            sharpened = cv2.addWeighted(bgr, 1.0 + amount, blurred, -amount, 0)
            out_pixels[:, :, :3] = np.clip(sharpened, 0, 255).astype(np.uint8)

        adjusted = QImage(
            out_pixels.data,
            w,
            h,
            w * 4,
            QImage.Format.Format_ARGB32,
        ).copy()

        self._pixmap_item.setPixmap(QPixmap.fromImage(adjusted))
        self._pixmap_item.update()
        self.viewport().update()

