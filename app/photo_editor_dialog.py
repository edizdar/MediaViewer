"""Photo Studio Editor — Filters, Advanced Light/Color, Markup, Straighten/Resize, and Local Background Tools."""

from copy import deepcopy
from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal, QThread, QTimer, QPointF, QRectF
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.image_loader import DIRECT_WRITABLE_EXTS, NON_ALPHA_SAVE_EXTS, RAW_EXTENSIONS, SVG_EXTENSIONS, save_qimage
from app.localization import get_localization


@dataclass
class EditorParams:
    """Non-destructive photo editing parameters."""

    preset: str = "none"
    filter_intensity: int = 100
    exposure: int = 0
    brightness: int = 0
    contrast: int = 0
    highlights: int = 0
    shadows: int = 0
    saturation: int = 0
    warmth: int = 0
    sharpness: int = 0
    vignette: int = 0
    angle_deg: float = 0.0
    rotate_90_steps: int = 0
    flip_h: bool = False
    flip_v: bool = False
    bg_mode: str = "none"  # none | blur | remove | solid_white | solid_black
    bg_blur_radius: int = 21
    resize_w: int = 0
    resize_h: int = 0
    resize_modified: bool = False
    export_quality: int = 92


@dataclass
class MarkupItem:
    """Single vector annotation drawn on the photo canvas."""

    tool: str  # pen | highlighter | arrow | rect | text
    color_hex: str
    width: int
    points: list[tuple[float, float]] = field(default_factory=list)  # normalized 0..1
    text: str = ""


def qimage_to_bgra(img: QImage) -> np.ndarray:
    """Convert QImage to contiguous uint8 BGRA array (H, W, 4)."""
    if img.format() != QImage.Format.Format_ARGB32:
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    bpl = img.bytesPerLine()
    arr = np.frombuffer(img.bits(), dtype=np.uint8).reshape((h, bpl))
    return arr[:, : w * 4].reshape((h, w, 4)).copy()


def bgra_to_qimage(bgra: np.ndarray) -> QImage:
    """Convert contiguous uint8 BGRA array (H, W, 4) to QImage(ARGB32)."""
    h, w, _ = bgra.shape
    c = np.ascontiguousarray(bgra, dtype=np.uint8)
    return QImage(c.data, w, h, w * 4, QImage.Format.Format_ARGB32).copy()


def _largest_inscribed_rect(w: int, h: int, angle_rad: float) -> tuple[int, int]:
    """Return (crop_w, crop_h) of largest axis-aligned rectangle inside rotated image."""
    if w <= 0 or h <= 0:
        return w, h
    angle = abs(angle_rad) % math.pi
    if angle > math.pi / 2:
        angle = math.pi - angle
    if angle < 1e-4:
        return w, h

    sin_a = math.sin(angle)
    cos_a = math.cos(angle)
    width_is_longer = w >= h
    side_long, side_short = (w, h) if width_is_longer else (h, w)

    if side_short <= 2.0 * sin_a * cos_a * side_long or abs(sin_a - cos_a) < 1e-6:
        x = 0.5 * side_short
        wr, hr = (x / sin_a, x / cos_a) if width_is_longer else (x / cos_a, x / sin_a)
    else:
        cos_2a = cos_a * cos_a - sin_a * sin_a
        wr = (w * cos_a - h * sin_a) / cos_2a
        hr = (h * cos_a - w * sin_a) / cos_2a

    return min(w, max(1, int(round(wr)))), min(h, max(1, int(round(hr))))


def _apply_geometry(arr: np.ndarray, params: EditorParams) -> np.ndarray:
    """Apply 90-degree rotations, flips, and free-angle straighten with auto-crop."""
    out = arr
    steps = params.rotate_90_steps % 4
    if steps == 1:
        out = cv2.rotate(out, cv2.ROTATE_90_CLOCKWISE)
    elif steps == 2:
        out = cv2.rotate(out, cv2.ROTATE_180)
    elif steps == 3:
        out = cv2.rotate(out, cv2.ROTATE_90_COUNTERCLOCKWISE)

    if params.flip_h:
        out = cv2.flip(out, 1)
    if params.flip_v:
        out = cv2.flip(out, 0)

    if abs(params.angle_deg) > 0.05:
        h, w = out.shape[:2]
        center = (w / 2.0, h / 2.0)
        mat = cv2.getRotationMatrix2D(center, -params.angle_deg, 1.0)
        rotated = cv2.warpAffine(
            out, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
        )
        cw, ch = _largest_inscribed_rect(w, h, math.radians(params.angle_deg))
        x0 = max(0, (w - cw) // 2)
        y0 = max(0, (h - ch) // 2)
        out = rotated[y0 : y0 + ch, x0 : x0 + cw].copy()

    return out


def compute_foreground_mask(bgra: np.ndarray) -> np.ndarray:
    """Compute a soft foreground alpha mask (0..255, uint8) using OpenCV GrabCut."""
    h, w = bgra.shape[:2]
    max_dim = 560
    scale = min(1.0, max_dim / max(w, h))
    sw = max(32, int(round(w * scale)))
    sh = max(32, int(round(h * scale)))

    bgr_small = cv2.resize(bgra[:, :, :3], (sw, sh), interpolation=cv2.INTER_AREA)
    mask = np.zeros((sh, sw), np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)

    margin_x = max(4, int(sw * 0.08))
    margin_y = max(4, int(sh * 0.08))
    rect = (margin_x, margin_y, max(8, sw - 2 * margin_x), max(8, sh - 2 * margin_y))

    cv2.grabCut(bgr_small, mask, rect, bgd_model, fgd_model, 4, cv2.GC_INIT_WITH_RECT)
    fg_small = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fg_small = cv2.morphologyEx(fg_small, cv2.MORPH_CLOSE, kernel)
    fg_small = cv2.GaussianBlur(fg_small, (9, 9), 2.5)

    if sw != w or sh != h:
        return cv2.resize(fg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    return fg_small


def compute_auto_enhance_params(bgra: np.ndarray) -> dict[str, int]:
    """Analyze image histogram over visible pixels and return balanced auto-enhance slider values."""
    bgr = bgra[:, :, :3]
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan = lab[:, :, 0].astype(np.float32)
    visible = bgra[:, :, 3] > 10
    if np.any(visible):
        l_vals = l_chan[visible]
    else:
        l_vals = l_chan.ravel()
    mean_l = float(np.mean(l_vals))
    std_l = float(np.std(l_vals))

    brightness = int(np.clip((128.0 - mean_l) * 0.45, -30, 35))
    contrast = int(np.clip((52.0 - std_l) * 0.65, 8, 36))
    shadows = 24 if mean_l < 115.0 else 10
    highlights = -12 if mean_l > 145.0 else 0
    saturation = 18
    sharpness = 25
    return {
        "brightness": brightness,
        "contrast": contrast,
        "shadows": shadows,
        "highlights": highlights,
        "saturation": saturation,
        "sharpness": sharpness,
    }


def _apply_preset_filter(bgr_f: np.ndarray, preset: str, intensity: float) -> np.ndarray:
    """Apply preset color grading to float32 BGR (0..255) blended by intensity (0..1)."""
    if preset == "none" or intensity <= 0.0:
        return bgr_f

    out = bgr_f.copy()
    if preset == "bw":
        gray = 0.114 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.299 * out[:, :, 2]
        gray = np.clip((gray - 128.0) * 1.12 + 128.0, 0.0, 255.0)
        out[:, :, 0] = gray
        out[:, :, 1] = gray
        out[:, :, 2] = gray
    elif preset == "sepia":
        b, g, r = out[:, :, 0], out[:, :, 1], out[:, :, 2]
        nb = 0.131 * b + 0.534 * g + 0.272 * r
        ng = 0.168 * b + 0.686 * g + 0.349 * r
        nr = 0.189 * b + 0.769 * g + 0.393 * r
        out[:, :, 0], out[:, :, 1], out[:, :, 2] = nb, ng, nr
    elif preset == "vivid":
        hsv = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.38, 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
        out = (out - 128.0) * 1.12 + 128.0
    elif preset == "warm":
        out[:, :, 2] += 18.0
        out[:, :, 1] += 6.0
        out[:, :, 0] -= 14.0
    elif preset == "cool":
        out[:, :, 0] += 20.0
        out[:, :, 1] += 4.0
        out[:, :, 2] -= 12.0
    elif preset == "dramatic":
        hsv = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 0.72, 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
        out = (out - 128.0) * 1.32 + 122.0
    elif preset == "vintage":
        out[:, :, 0] = out[:, :, 0] * 0.85 + 18.0
        out[:, :, 1] = out[:, :, 1] * 0.96 + 10.0
        out[:, :, 2] = out[:, :, 2] * 1.05 + 12.0
        out = (out - 128.0) * 0.88 + 132.0

    out = np.clip(out, 0.0, 255.0)
    if intensity < 0.999:
        out = bgr_f * (1.0 - intensity) + out * intensity
    return out


def process_photo(
    base_bgra: np.ndarray,
    params: EditorParams,
    bg_mask: Optional[np.ndarray] = None,
    apply_resize: bool = False,
) -> np.ndarray:
    """Run the full non-destructive editing pipeline on a BGRA uint8 image."""
    arr = _apply_geometry(base_bgra, params)
    h, w = arr.shape[:2]

    bgr = arr[:, :, :3].astype(np.float32)
    alpha = arr[:, :, 3].copy()

    # 1. Background processing (if mask computed and mode active)
    if bg_mask is not None and params.bg_mode != "none":
        mask_geo = _apply_geometry(bg_mask, params)
        if mask_geo.shape[:2] != (h, w):
            mask_geo = cv2.resize(mask_geo, (w, h), interpolation=cv2.INTER_LINEAR)
        fg_f = (mask_geo.astype(np.float32) / 255.0)[:, :, None]

        if params.bg_mode == "blur":
            rad = max(3, int(params.bg_blur_radius) | 1)
            blurred_bg = cv2.GaussianBlur(bgr, (rad, rad), 0)
            bgr = bgr * fg_f + blurred_bg * (1.0 - fg_f)
        elif params.bg_mode == "remove":
            alpha = np.clip(alpha.astype(np.float32) * fg_f[:, :, 0], 0, 255).astype(np.uint8)
        elif params.bg_mode == "solid_white":
            white_bg = np.full_like(bgr, 255.0)
            bgr = bgr * fg_f + white_bg * (1.0 - fg_f)
            alpha[:, :] = 255
        elif params.bg_mode == "solid_black":
            black_bg = np.zeros_like(bgr)
            bgr = bgr * fg_f + black_bg * (1.0 - fg_f)
            alpha[:, :] = 255

    # 2. Exposure, Brightness & Contrast
    if params.exposure != 0:
        ev = math.pow(2.0, params.exposure / 50.0)
        bgr = bgr * ev
    if params.brightness != 0:
        bgr = bgr + (params.brightness * 1.4)
    if params.contrast != 0:
        c_factor = (100.0 + params.contrast) / 100.0
        bgr = (bgr - 128.0) * c_factor + 128.0

    # 3. Highlights & Shadows (tone-curve weighting by luminance)
    if params.highlights != 0 or params.shadows != 0:
        lum = (0.114 * bgr[:, :, 0] + 0.587 * bgr[:, :, 1] + 0.299 * bgr[:, :, 2]) / 255.0
        lum = np.clip(lum, 0.0, 1.0)
        delta = np.zeros_like(lum)
        if params.shadows != 0:
            shadow_w = np.power(1.0 - lum, 2.0)
            delta += shadow_w * (params.shadows * 0.9)
        if params.highlights != 0:
            hi_w = np.power(lum, 2.0)
            delta += hi_w * (params.highlights * 0.9)
        bgr = bgr + delta[:, :, None]

    # 4. Warmth (Color Temperature)
    if params.warmth != 0:
        shift = params.warmth * 0.45
        bgr[:, :, 2] += shift
        bgr[:, :, 0] -= shift

    # 5. Saturation
    bgr = np.clip(bgr, 0.0, 255.0)
    if params.saturation != 0:
        sat_scale = max(0.0, 1.0 + (params.saturation / 100.0))
        hsv = cv2.cvtColor(bgr.astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_scale, 0.0, 255.0)
        bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)

    # 6. Preset filter
    bgr = _apply_preset_filter(bgr, params.preset, params.filter_intensity / 100.0)

    # 7. Sharpness
    if params.sharpness > 0:
        u8 = np.clip(bgr, 0.0, 255.0).astype(np.uint8)
        sigma = 1.0 + (params.sharpness / 100.0) * 1.4
        amount = (params.sharpness / 100.0) * 1.6
        blur = cv2.GaussianBlur(u8, (0, 0), sigma)
        bgr = cv2.addWeighted(u8, 1.0 + amount, blur, -amount, 0).astype(np.float32)

    # 8. Vignette
    if params.vignette > 0:
        yy, xx = np.ogrid[:h, :w]
        cx, cy = w / 2.0, h / 2.0
        dist_sq = ((xx - cx) / max(cx, 1.0)) ** 2 + ((yy - cy) / max(cy, 1.0)) ** 2
        strength = (params.vignette / 100.0) * 0.75
        vig = np.clip(1.0 - strength * np.clip(dist_sq - 0.2, 0.0, 2.0), 0.12, 1.0)
        bgr = bgr * vig[:, :, None]

    out = np.empty((h, w, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(bgr, 0.0, 255.0).astype(np.uint8)
    out[:, :, 3] = alpha

    if apply_resize and params.resize_modified and params.resize_w > 0 and params.resize_h > 0:
        if params.resize_w != w or params.resize_h != h:
            interp = cv2.INTER_AREA if (params.resize_w * params.resize_h < w * h) else cv2.INTER_LANCZOS4
            out = cv2.resize(out, (params.resize_w, params.resize_h), interpolation=interp)

    return out


def render_markup_onto_qimage(img: QImage, items: list[MarkupItem]) -> QImage:
    """Render vector markup items onto a full-resolution QImage."""
    if not items:
        return img
    out = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = out.width(), out.height()
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    scale = max(w, h) / 1000.0

    for item in items:
        if not item.points:
            continue
        color = QColor(item.color_hex)
        stroke_w = max(2.0, item.width * scale)

        if item.tool == "highlighter":
            color.setAlpha(110)
            pen = QPen(color, stroke_w * 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        else:
            pen = QPen(color, stroke_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        pts = [QPointF(px * w, py * h) for px, py in item.points]
        if item.tool in ("pen", "highlighter"):
            if len(pts) == 1:
                painter.drawPoint(pts[0])
            else:
                path = QPainterPath(pts[0])
                for p in pts[1:]:
                    path.lineTo(p)
                painter.drawPath(path)
        elif item.tool == "rect" and len(pts) >= 2:
            rect = QRectF(pts[0], pts[-1]).normalized()
            painter.drawRect(rect)
        elif item.tool == "arrow" and len(pts) >= 2:
            p1, p2 = pts[0], pts[-1]
            painter.drawLine(p1, p2)
            angle = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
            head_len = max(12.0, stroke_w * 3.0)
            a1 = QPointF(p2.x() - head_len * math.cos(angle - math.pi / 6), p2.y() - head_len * math.sin(angle - math.pi / 6))
            a2 = QPointF(p2.x() - head_len * math.cos(angle + math.pi / 6), p2.y() - head_len * math.sin(angle + math.pi / 6))
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([p2, a1, a2]))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif item.tool == "text" and item.text:
            font = QFont("Segoe UI")
            font.setWeight(QFont.Weight.Bold)
            font.setPixelSize(max(12, int(item.width * 3.0 * scale)))
            painter.setFont(font)
            painter.drawText(pts[0], item.text)

    painter.end()
    return out


_ACTIVE_MASK_WORKERS: set[QThread] = set()


class BackgroundMaskWorker(QThread):
    """Runs local OpenCV GrabCut segmentation off the UI thread."""

    finished_mask = Signal(object)  # np.ndarray or None

    def __init__(self, bgra: np.ndarray, parent=None) -> None:
        super().__init__(parent)
        self._bgra = bgra

    def run(self) -> None:
        try:
            mask = compute_foreground_mask(self._bgra)
            self.finished_mask.emit(mask)
        except Exception:
            self.finished_mask.emit(None)


class EditorCanvas(QWidget):
    """Interactive preview & markup canvas with transparency checkerboard."""

    markup_committed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(460, 380)
        self._pixmap: Optional[QPixmap] = None
        self._compare_pixmap: Optional[QPixmap] = None
        self._show_compare: bool = False
        self._markup_items: list[MarkupItem] = []
        self._active_item: Optional[MarkupItem] = None
        self._active_tool: str = "none"
        self._active_color: str = "#ef4444"
        self._active_width: int = 6

        # Pre-render 24x24 transparency checkerboard brush once
        tile_pm = QPixmap(24, 24)
        tp = QPainter(tile_pm)
        tp.fillRect(0, 0, 12, 12, QColor("#2a2b3d"))
        tp.fillRect(12, 0, 12, 12, QColor("#1f2030"))
        tp.fillRect(0, 12, 12, 12, QColor("#1f2030"))
        tp.fillRect(12, 12, 12, 12, QColor("#2a2b3d"))
        tp.end()
        self._checker_brush = QBrush(tile_pm)

    def set_pixmap(self, pm: QPixmap) -> None:
        self._pixmap = pm
        self.update()

    def set_compare_pixmap(self, pm: QPixmap) -> None:
        self._compare_pixmap = pm

    def set_compare_mode(self, active: bool) -> None:
        self._show_compare = active
        self.update()

    def set_markup_tool(self, tool: str, color_hex: str, width: int) -> None:
        self._active_tool = tool
        self._active_color = color_hex
        self._active_width = width
        self.setCursor(Qt.CursorShape.CrossCursor if tool != "none" else Qt.CursorShape.ArrowCursor)

    def set_markup_items(self, items: list[MarkupItem]) -> None:
        self._markup_items = items
        self.update()

    def get_markup_items(self) -> list[MarkupItem]:
        return deepcopy(self._markup_items)

    def _target_rect(self) -> QRectF:
        pm = self._compare_pixmap if (self._show_compare and self._compare_pixmap) else self._pixmap
        if pm is None or pm.isNull():
            return QRectF()
        pw, ph = pm.width(), pm.height()
        ww, wh = max(1, self.width() - 16), max(1, self.height() - 16)
        scale = min(ww / pw, wh / ph)
        dw, dh = pw * scale, ph * scale
        return QRectF((self.width() - dw) / 2.0, (self.height() - dh) / 2.0, dw, dh)

    def _to_norm(self, pos: QPointF, rect: QRectF) -> tuple[float, float]:
        nx = max(0.0, min(1.0, (pos.x() - rect.left()) / max(1.0, rect.width())))
        ny = max(0.0, min(1.0, (pos.y() - rect.top()) / max(1.0, rect.height())))
        return (nx, ny)

    def mousePressEvent(self, event) -> None:
        if self._active_tool == "none" or event.button() != Qt.MouseButton.LeftButton:
            return
        rect = self._target_rect()
        if rect.isEmpty() or not rect.contains(event.position()):
            return
        pt = self._to_norm(event.position(), rect)
        if self._active_tool == "text":
            is_tr = get_localization().current_language == "tr"
            txt, ok = QInputDialog.getText(
                self,
                "Metin Ekle" if is_tr else "Add Text",
                "Yazı:" if is_tr else "Text:",
            )
            if ok and txt.strip():
                self._markup_items.append(
                    MarkupItem(
                        tool="text",
                        color_hex=self._active_color,
                        width=self._active_width,
                        points=[pt],
                        text=txt.strip(),
                    )
                )
                self.markup_committed.emit()
                self.update()
            return

        self._active_item = MarkupItem(
            tool=self._active_tool,
            color_hex=self._active_color,
            width=self._active_width,
            points=[pt],
        )
        self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._active_item is None:
            return
        rect = self._target_rect()
        if rect.isEmpty():
            return
        pt = self._to_norm(event.position(), rect)
        if self._active_item.tool in ("pen", "highlighter"):
            self._active_item.points.append(pt)
        else:
            if len(self._active_item.points) == 1:
                self._active_item.points.append(pt)
            else:
                self._active_item.points[-1] = pt
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._active_item is not None:
            valid = True
            if self._active_item.tool in ("rect", "arrow"):
                pts = self._active_item.points
                valid = len(pts) >= 2 and math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) > 0.003
            if valid and len(self._active_item.points) >= 1:
                self._markup_items.append(self._active_item)
                self.markup_committed.emit()
            self._active_item = None
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#11111b"))
        pm = self._compare_pixmap if (self._show_compare and self._compare_pixmap) else self._pixmap
        if pm is None or pm.isNull():
            painter.end()
            return

        rect = self._target_rect()
        painter.fillRect(rect, self._checker_brush)

        painter.drawPixmap(rect, pm, QRectF(0, 0, pm.width(), pm.height()))

        if not self._show_compare:
            items = self._markup_items + ([self._active_item] if self._active_item else [])
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            scale = max(rect.width(), rect.height()) / 1000.0
            for item in items:
                if not item.points:
                    continue
                color = QColor(item.color_hex)
                sw = max(2.0, item.width * scale)
                if item.tool == "highlighter":
                    color.setAlpha(110)
                    pen = QPen(color, sw * 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                else:
                    pen = QPen(color, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                pts = [QPointF(rect.left() + px * rect.width(), rect.top() + py * rect.height()) for px, py in item.points]
                if item.tool in ("pen", "highlighter"):
                    if len(pts) == 1:
                        painter.drawPoint(pts[0])
                    else:
                        path = QPainterPath(pts[0])
                        for p in pts[1:]:
                            path.lineTo(p)
                        painter.drawPath(path)
                elif item.tool == "rect" and len(pts) >= 2:
                    painter.drawRect(QRectF(pts[0], pts[-1]).normalized())
                elif item.tool == "arrow" and len(pts) >= 2:
                    p1, p2 = pts[0], pts[-1]
                    painter.drawLine(p1, p2)
                    angle = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
                    hl = max(12.0, sw * 3.0)
                    a1 = QPointF(p2.x() - hl * math.cos(angle - math.pi / 6), p2.y() - hl * math.sin(angle - math.pi / 6))
                    a2 = QPointF(p2.x() - hl * math.cos(angle + math.pi / 6), p2.y() - hl * math.sin(angle + math.pi / 6))
                    painter.setBrush(color)
                    painter.drawPolygon(QPolygonF([p2, a1, a2]))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                elif item.tool == "text" and item.text:
                    font = QFont("Segoe UI")
                    font.setWeight(QFont.Weight.Bold)
                    font.setPixelSize(max(12, int(item.width * 3.0 * scale)))
                    painter.setFont(font)
                    painter.drawText(pts[0], item.text)

        painter.end()


class PhotoEditorDialog(QDialog):
    """Comprehensive Photo Studio dialog with filters, light/color, markup, transform, and background tools."""

    image_saved = Signal(Path)

    def __init__(self, image: QImage, source_path: Optional[Path] = None, parent=None) -> None:
        super().__init__(parent)
        self._is_tr = get_localization().current_language == "tr"
        self._source_path = source_path
        self._full_bgra = qimage_to_bgra(image)
        fh, fw = self._full_bgra.shape[:2]

        # Downscaled preview (max 1100px) for instant real-time slider response
        preview_scale = min(1.0, 1100.0 / max(fw, fh))
        pw = max(1, int(round(fw * preview_scale)))
        ph = max(1, int(round(fh * preview_scale)))
        self._preview_bgra = (
            cv2.resize(self._full_bgra, (pw, ph), interpolation=cv2.INTER_AREA)
            if preview_scale < 1.0
            else self._full_bgra.copy()
        )

        self._params = EditorParams(resize_w=fw, resize_h=fh)
        self._bg_mask_full: Optional[np.ndarray] = None
        self._bg_mask_preview: Optional[np.ndarray] = None
        self._mask_worker: Optional[BackgroundMaskWorker] = None

        self._history: list[tuple[EditorParams, list[MarkupItem]]] = []
        self._history_idx: int = -1
        self._syncing_ui: bool = False

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(20)
        self._render_timer.timeout.connect(self._render_preview)

        self.setWindowTitle("✨ Fotoğraf Stüdyosu" if self._is_tr else "✨ Photo Studio Editor")
        self.resize(1120, 740)
        self.setStyleSheet(
            """
            QDialog { background-color: #1e1e2e; color: #cdd6f4; }
            QTabWidget::pane { border: 1px solid #313244; background: #181825; border-radius: 6px; }
            QTabBar::tab { background: #1e1e2e; color: #a6adc8; padding: 8px 10px; border-top-left-radius: 6px; border-top-right-radius: 6px; font-size: 12px; }
            QTabBar::tab:selected { background: #313244; color: #89b4fa; font-weight: bold; }
            QPushButton { background-color: #313244; color: #cdd6f4; border: 1px solid #45475a; border-radius: 6px; padding: 6px 10px; font-size: 12px; }
            QPushButton:hover { background-color: #45475a; border-color: #89b4fa; }
            QPushButton:checked { background-color: #1e3a8a; border-color: #38bdf8; color: white; font-weight: bold; }
            QPushButton#primaryBtn { background-color: #3b82f6; color: white; border: none; font-weight: bold; }
            QPushButton#primaryBtn:hover { background-color: #2563eb; }
            QLabel { color: #cdd6f4; font-size: 12px; }
            QSpinBox { background: #11111b; color: #cdd6f4; border: 1px solid #45475a; border-radius: 4px; padding: 4px; }
            """
        )

        self._init_ui()
        self._canvas.set_compare_pixmap(QPixmap.fromImage(bgra_to_qimage(self._preview_bgra)))
        self._push_history()
        self._render_preview()

        QShortcut(QKeySequence("Ctrl+Z"), self).activated.connect(self._undo)
        QShortcut(QKeySequence("Ctrl+Y"), self).activated.connect(self._redo)

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._is_tr else en_text

    def _init_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        # Left: Preview canvas + top action bar
        left_col = QVBoxLayout()
        top_bar = QHBoxLayout()

        self._undo_btn = QPushButton("↶ " + self._tr("Geri Al (Ctrl+Z)", "Undo (Ctrl+Z)"))
        self._undo_btn.clicked.connect(self._undo)
        top_bar.addWidget(self._undo_btn)

        self._redo_btn = QPushButton("↷ " + self._tr("Yinele (Ctrl+Y)", "Redo (Ctrl+Y)"))
        self._redo_btn.clicked.connect(self._redo)
        top_bar.addWidget(self._redo_btn)

        self._compare_btn = QPushButton("👁 " + self._tr("Önce / Sonra (Basılı Tut)", "Before / After (Hold)"))
        self._compare_btn.pressed.connect(lambda: self._canvas.set_compare_mode(True))
        self._compare_btn.released.connect(lambda: self._canvas.set_compare_mode(False))
        top_bar.addWidget(self._compare_btn)

        top_bar.addStretch()

        self._reset_btn = QPushButton("↺ " + self._tr("Tümünü Sıfırla", "Reset All"))
        self._reset_btn.clicked.connect(self._reset_all)
        top_bar.addWidget(self._reset_btn)

        left_col.addLayout(top_bar)

        self._canvas = EditorCanvas()
        self._canvas.markup_committed.connect(self._push_history)
        left_col.addWidget(self._canvas, 1)

        # Bottom Save bar
        bottom_bar = QHBoxLayout()
        self._size_info = QLabel("")
        self._size_info.setStyleSheet("color: #a6adc8;")
        bottom_bar.addWidget(self._size_info)
        bottom_bar.addStretch()

        cancel_btn = QPushButton(self._tr("Kapat", "Close"))
        cancel_btn.clicked.connect(self.reject)
        bottom_bar.addWidget(cancel_btn)

        save_as_btn = QPushButton("💾 " + self._tr("Farklı Kaydet...", "Save As..."))
        save_as_btn.clicked.connect(lambda: self._export_image(overwrite=False))
        bottom_bar.addWidget(save_as_btn)

        if self._source_path and self._source_path.is_file():
            save_btn = QPushButton("✔ " + self._tr("Üzerine Kaydet", "Save Over Original"))
            save_btn.setObjectName("primaryBtn")
            save_btn.clicked.connect(lambda: self._export_image(overwrite=True))
            bottom_bar.addWidget(save_btn)

        left_col.addLayout(bottom_bar)
        root.addLayout(left_col, 1)

        # Right: Tabbed tools panel
        self._tabs = QTabWidget()
        self._tabs.setFixedWidth(330)
        self._tabs.addTab(self._build_filters_tab(), self._tr("🎨 Filtre", "🎨 Filters"))
        self._tabs.addTab(self._build_light_tab(), self._tr("☀ Işık", "☀ Light"))
        self._tabs.addTab(self._build_markup_tab(), self._tr("✏ Çizim", "✏ Markup"))
        self._tabs.addTab(self._build_transform_tab(), self._tr("📐 Boyut", "📐 Crop/Size"))
        self._tabs.addTab(self._build_bg_tab(), self._tr("🪄 Arka Plan", "🪄 Background"))
        self._tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self._tabs)

    def _make_slider_row(
        self,
        parent_layout: QVBoxLayout,
        label: str,
        min_v: int,
        max_v: int,
        default_v: int,
        on_change,
        divisor: float = 1.0,
        suffix: str = "",
    ) -> QSlider:
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addStretch()
        val_lbl = QLabel(f"{default_v / divisor:.1f}{suffix}" if divisor != 1.0 else f"{default_v}{suffix}")
        val_lbl.setStyleSheet("color: #89b4fa; font-weight: bold;")
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(min_v, max_v)
        slider.setValue(default_v)

        def _changed(v: int) -> None:
            val_lbl.setText(f"{v / divisor:.1f}{suffix}" if divisor != 1.0 else f"{v}{suffix}")
            if not self._syncing_ui:
                on_change(v)
                self._render_timer.start()

        slider.valueChanged.connect(_changed)
        slider.sliderReleased.connect(self._push_history)
        parent_layout.addWidget(slider)
        return slider

    def _build_filters_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        auto_btn = QPushButton("✨ " + self._tr("Tek Tık Otomatik İyileştirme", "One-Click Auto Enhance"))
        auto_btn.setObjectName("primaryBtn")
        auto_btn.clicked.connect(self._apply_auto_enhance)
        layout.addWidget(auto_btn)

        layout.addWidget(QLabel(self._tr("Hazır Filtreler:", "Preset Filters:")))
        presets = [
            ("none", self._tr("Orijinal", "Original")),
            ("vivid", self._tr("Canlı", "Vivid")),
            ("bw", self._tr("Siyah-Beyaz", "B&W")),
            ("sepia", self._tr("Sepya", "Sepia")),
            ("warm", self._tr("Sıcak", "Warm")),
            ("cool", self._tr("Soğuk", "Cool")),
            ("dramatic", self._tr("Dramatik", "Dramatic")),
            ("vintage", self._tr("Vintage", "Vintage")),
        ]
        self._preset_btns: dict[str, QPushButton] = {}
        grid_row = None
        for idx, (pid, pname) in enumerate(presets):
            if idx % 2 == 0:
                grid_row = QHBoxLayout()
                layout.addLayout(grid_row)
            btn = QPushButton(pname)
            btn.setCheckable(True)
            btn.setChecked(pid == "none")
            btn.clicked.connect(lambda checked=False, p=pid: self._select_preset(p))
            grid_row.addWidget(btn)
            self._preset_btns[pid] = btn

        self._s_intensity = self._make_slider_row(
            layout, self._tr("Filtre Yoğunluğu", "Filter Intensity"), 0, 100, 100,
            lambda v: setattr(self._params, "filter_intensity", v), suffix="%"
        )
        layout.addStretch()
        return w

    def _build_light_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setSpacing(6)

        self._s_exposure = self._make_slider_row(layout, self._tr("Pozlama", "Exposure"), -100, 100, 0, lambda v: setattr(self._params, "exposure", v))
        self._s_brightness = self._make_slider_row(layout, self._tr("Parlaklık", "Brightness"), -100, 100, 0, lambda v: setattr(self._params, "brightness", v))
        self._s_contrast = self._make_slider_row(layout, self._tr("Kontrast", "Contrast"), -100, 100, 0, lambda v: setattr(self._params, "contrast", v))
        self._s_highlights = self._make_slider_row(layout, self._tr("Parlak Alanlar", "Highlights"), -100, 100, 0, lambda v: setattr(self._params, "highlights", v))
        self._s_shadows = self._make_slider_row(layout, self._tr("Gölgeler", "Shadows"), -100, 100, 0, lambda v: setattr(self._params, "shadows", v))
        self._s_saturation = self._make_slider_row(layout, self._tr("Doygunluk", "Saturation"), -100, 100, 0, lambda v: setattr(self._params, "saturation", v))
        self._s_warmth = self._make_slider_row(layout, self._tr("Sıcaklık", "Warmth"), -100, 100, 0, lambda v: setattr(self._params, "warmth", v))
        self._s_sharpness = self._make_slider_row(layout, self._tr("Keskinlik", "Sharpness"), 0, 100, 0, lambda v: setattr(self._params, "sharpness", v), suffix="%")
        self._s_vignette = self._make_slider_row(layout, self._tr("Vinyet", "Vignette"), 0, 100, 0, lambda v: setattr(self._params, "vignette", v), suffix="%")
        layout.addStretch()
        scroll.setWidget(inner)
        return scroll

    def _build_markup_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)
        layout.addWidget(QLabel(self._tr("Çizim & İşaretleme Araçları:", "Drawing & Markup Tools:")))

        tools = [
            ("none", self._tr("🖱 Seç / Gez", "🖱 View")),
            ("pen", self._tr("✏ Kalem", "✏ Pen")),
            ("highlighter", self._tr("🖍 Fosforlu", "🖍 Highlighter")),
            ("arrow", self._tr("↗ Ok", "↗ Arrow")),
            ("rect", self._tr("▭ Kutu", "▭ Box")),
            ("text", self._tr("T Metin", "T Text")),
        ]
        self._tool_btns: dict[str, QPushButton] = {}
        self._markup_tool = "none"
        self._markup_color = "#ef4444"
        self._markup_width = 6

        row = None
        for idx, (tid, tname) in enumerate(tools):
            if idx % 2 == 0:
                row = QHBoxLayout()
                layout.addLayout(row)
            btn = QPushButton(tname)
            btn.setCheckable(True)
            btn.setChecked(tid == "none")
            btn.clicked.connect(lambda checked=False, t=tid: self._select_markup_tool(t))
            row.addWidget(btn)
            self._tool_btns[tid] = btn

        layout.addWidget(QLabel(self._tr("Renk:", "Color:")))
        color_row = QHBoxLayout()
        self._color_btns: dict[str, QPushButton] = {}
        for hex_c in ("#ef4444", "#facc15", "#22c55e", "#3b82f6", "#ffffff", "#000000"):
            cb = QPushButton()
            cb.setFixedSize(32, 28)
            cb.setCheckable(True)
            cb.setChecked(hex_c == "#ef4444")
            cb.setStyleSheet(f"QPushButton {{ background-color: {hex_c}; border: 2px solid #45475a; border-radius: 6px; }} QPushButton:checked {{ border: 3px solid #89b4fa; }}")
            cb.clicked.connect(lambda checked=False, c=hex_c: self._select_markup_color(c))
            color_row.addWidget(cb)
            self._color_btns[hex_c] = cb
        layout.addLayout(color_row)

        self._s_stroke = self._make_non_render_slider_row(
            layout, self._tr("Kalınlık", "Stroke Width"), 2, 24, 6,
            self._set_markup_width, suffix=" px"
        )

        clear_btn = QPushButton("🗑 " + self._tr("Çizimleri Temizle", "Clear Markup"))
        clear_btn.clicked.connect(self._clear_markup)
        layout.addWidget(clear_btn)
        layout.addStretch()
        return w

    def _build_transform_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        self._s_angle = self._make_slider_row(
            layout, self._tr("Ufuk / Açı Düzeltme", "Straighten Angle"), -450, 450, 0,
            lambda v: setattr(self._params, "angle_deg", v / 10.0), divisor=10.0, suffix="°"
        )

        rot_row = QHBoxLayout()
        r_ccw = QPushButton("↺ 90°")
        r_ccw.clicked.connect(lambda: self._apply_transform_step(rot=-1))
        r_cw = QPushButton("↻ 90°")
        r_cw.clicked.connect(lambda: self._apply_transform_step(rot=1))
        fh = QPushButton("⇄ " + self._tr("Yatay", "Flip H"))
        fh.clicked.connect(lambda: self._apply_transform_step(fh=True))
        fv = QPushButton("⇅ " + self._tr("Dikey", "Flip V"))
        fv.clicked.connect(lambda: self._apply_transform_step(fv=True))
        for b in (r_ccw, r_cw, fh, fv):
            rot_row.addWidget(b)
        layout.addLayout(rot_row)

        layout.addWidget(QLabel(self._tr("Yeniden Boyutlandırma (px):", "Resize (px):")))
        dim_row = QHBoxLayout()
        self._spin_w = QSpinBox()
        self._spin_w.setRange(1, 32768)
        self._spin_w.setValue(self._params.resize_w)
        self._spin_h = QSpinBox()
        self._spin_h.setRange(1, 32768)
        self._spin_h.setValue(self._params.resize_h)
        self._lock_ratio = QCheckBox(self._tr("Oranı Koru", "Lock Ratio"))
        self._lock_ratio.setChecked(True)
        self._spin_w.valueChanged.connect(self._on_w_changed)
        self._spin_h.valueChanged.connect(self._on_h_changed)
        self._spin_w.editingFinished.connect(self._push_history)
        self._spin_h.editingFinished.connect(self._push_history)
        dim_row.addWidget(self._spin_w)
        dim_row.addWidget(QLabel("×"))
        dim_row.addWidget(self._spin_h)
        layout.addLayout(dim_row)
        layout.addWidget(self._lock_ratio)

        pct_row = QHBoxLayout()
        for pct in (25, 50, 75, 100):
            pb = QPushButton(f"{pct}%")
            pb.clicked.connect(lambda checked=False, p=pct: self._apply_scale_percent(p))
            pct_row.addWidget(pb)
        layout.addLayout(pct_row)

        self._s_quality = self._make_non_render_slider_row(
            layout, self._tr("Kayıt Kalitesi (JPG/WebP)", "Export Quality"), 50, 100, 92,
            lambda v: setattr(self._params, "export_quality", v), suffix="%"
        )
        layout.addStretch()
        return w

    def _build_bg_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)
        info = QLabel(self._tr(
            "Lokal OpenCV segmentasyonu ile ön plandaki nesne/kişi algılanır ve arka plan bulanıklaştırılır veya silinir.",
            "Local OpenCV segmentation detects the foreground subject to blur, remove, or replace the background."
        ))
        info.setWordWrap(True)
        info.setStyleSheet("color: #a6adc8;")
        layout.addWidget(info)

        modes = [
            ("none", self._tr("Orijinal Arka Plan", "Original Background")),
            ("blur", self._tr("💧 Arka Planı Bulanıklaştır", "💧 Blur Background")),
            ("remove", self._tr("✂ Arka Planı Sil (Şeffaf PNG)", "✂ Remove Background (PNG)")),
            ("solid_white", self._tr("⬜ Beyaz Arka Plan", "⬜ White Background")),
            ("solid_black", self._tr("⬛ Siyah Arka Plan", "⬛ Black Background")),
        ]
        self._bg_btns: dict[str, QPushButton] = {}
        for mid, mname in modes:
            btn = QPushButton(mname)
            btn.setCheckable(True)
            btn.setChecked(mid == "none")
            btn.clicked.connect(lambda checked=False, m=mid: self._select_bg_mode(m))
            layout.addWidget(btn)
            self._bg_btns[mid] = btn

        self._s_bg_blur = self._make_slider_row(
            layout, self._tr("Bulanıklık Şiddeti", "Blur Strength"), 5, 45, 21,
            lambda v: setattr(self._params, "bg_blur_radius", v)
        )
        self._bg_status = QLabel("")
        self._bg_status.setStyleSheet("color: #38bdf8;")
        layout.addWidget(self._bg_status)
        layout.addStretch()
        return w

    def _on_tab_changed(self, idx: int) -> None:
        if idx != 2 and self._markup_tool != "none":
            self._select_markup_tool("none")

    def _select_preset(self, preset_id: str) -> None:
        self._params.preset = preset_id
        for pid, b in self._preset_btns.items():
            b.setChecked(pid == preset_id)
        self._render_preview()
        self._push_history()

    def _apply_auto_enhance(self) -> None:
        vals = compute_auto_enhance_params(self._preview_bgra)
        self._syncing_ui = True
        self._params.brightness = vals["brightness"]
        self._params.contrast = vals["contrast"]
        self._params.shadows = vals["shadows"]
        self._params.highlights = vals["highlights"]
        self._params.saturation = vals["saturation"]
        self._params.sharpness = vals["sharpness"]
        self._s_brightness.setValue(vals["brightness"])
        self._s_contrast.setValue(vals["contrast"])
        self._s_shadows.setValue(vals["shadows"])
        self._s_highlights.setValue(vals["highlights"])
        self._s_saturation.setValue(vals["saturation"])
        self._s_sharpness.setValue(vals["sharpness"])
        self._syncing_ui = False
        self._render_preview()
        self._push_history()

    def _select_markup_tool(self, tool: str) -> None:
        self._markup_tool = tool
        for tid, b in self._tool_btns.items():
            b.setChecked(tid == tool)
        self._canvas.set_markup_tool(tool, self._markup_color, self._markup_width)

    def _select_markup_color(self, hex_c: str) -> None:
        self._markup_color = hex_c
        for c, b in self._color_btns.items():
            b.setChecked(c == hex_c)
        self._canvas.set_markup_tool(self._markup_tool, self._markup_color, self._markup_width)

    def _set_markup_width(self, w: int) -> None:
        self._markup_width = w
        self._canvas.set_markup_tool(self._markup_tool, self._markup_color, self._markup_width)

    def _clear_markup(self) -> None:
        if self._canvas.get_markup_items():
            self._canvas.set_markup_items([])
            self._push_history()

    def _apply_transform_step(self, rot: int = 0, fh: bool = False, fv: bool = False) -> None:
        if rot:
            self._params.rotate_90_steps = (self._params.rotate_90_steps + rot) % 4
            w, h = self._params.resize_w, self._params.resize_h
            self._syncing_ui = True
            self._params.resize_w, self._params.resize_h = h, w
            self._spin_w.setValue(h)
            self._spin_h.setValue(w)
            self._syncing_ui = False
        if fh:
            self._params.flip_h = not self._params.flip_h
        if fv:
            self._params.flip_v = not self._params.flip_v
        self._render_preview()
        self._push_history()

    def _make_non_render_slider_row(
        self,
        parent_layout: QVBoxLayout,
        label: str,
        min_v: int,
        max_v: int,
        default_v: int,
        on_change,
        suffix: str = "",
    ) -> QSlider:
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        row.addStretch()
        val_lbl = QLabel(f"{default_v}{suffix}")
        val_lbl.setStyleSheet("color: #89b4fa; font-weight: bold;")
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(min_v, max_v)
        slider.setValue(default_v)

        def _changed(v: int) -> None:
            val_lbl.setText(f"{v}{suffix}")
            if not self._syncing_ui:
                on_change(v)

        slider.valueChanged.connect(_changed)
        parent_layout.addWidget(slider)
        return slider

    def _effective_geometry_size(self) -> tuple[int, int]:
        """Return (width, height) after 90-degree rotation and straighten auto-crop."""
        fh, fw = self._full_bgra.shape[:2]
        if self._params.rotate_90_steps % 2 == 1:
            fw, fh = fh, fw
        if abs(self._params.angle_deg) > 0.05:
            fw, fh = _largest_inscribed_rect(fw, fh, math.radians(self._params.angle_deg))
        return fw, fh

    def _on_w_changed(self, new_w: int) -> None:
        if self._syncing_ui:
            return
        self._params.resize_w = new_w
        self._params.resize_modified = True
        if self._lock_ratio.isChecked():
            fw, fh = self._effective_geometry_size()
            self._syncing_ui = True
            new_h = max(1, int(round(new_w * (fh / max(1, fw)))))
            self._params.resize_h = new_h
            self._spin_h.setValue(new_h)
            self._syncing_ui = False
        self._update_size_label()

    def _on_h_changed(self, new_h: int) -> None:
        if self._syncing_ui:
            return
        self._params.resize_h = new_h
        self._params.resize_modified = True
        if self._lock_ratio.isChecked():
            fw, fh = self._effective_geometry_size()
            self._syncing_ui = True
            new_w = max(1, int(round(new_h * (fw / max(1, fh)))))
            self._params.resize_w = new_w
            self._spin_w.setValue(new_w)
            self._syncing_ui = False
        self._update_size_label()

    def _apply_scale_percent(self, pct: int) -> None:
        fw, fh = self._effective_geometry_size()
        nw = max(1, int(round(fw * (pct / 100.0))))
        nh = max(1, int(round(fh * (pct / 100.0))))
        self._syncing_ui = True
        self._params.resize_w = nw
        self._params.resize_h = nh
        self._params.resize_modified = (pct != 100)
        self._spin_w.setValue(nw)
        self._spin_h.setValue(nh)
        self._syncing_ui = False
        self._update_size_label()
        self._push_history()

    def _select_bg_mode(self, mode: str) -> None:
        self._params.bg_mode = mode
        for mid, b in self._bg_btns.items():
            b.setChecked(mid == mode)
        if mode != "none" and self._bg_mask_full is None:
            self._bg_status.setText(self._tr("Arka plan analiz ediliyor...", "Analyzing background..."))
            running = False
            if self._mask_worker is not None:
                try:
                    running = self._mask_worker.isRunning()
                except RuntimeError:
                    self._mask_worker = None
            if not running:
                worker = BackgroundMaskWorker(self._full_bgra, parent=None)
                _ACTIVE_MASK_WORKERS.add(worker)
                worker.finished_mask.connect(self._on_mask_ready)

                def _cleanup_worker(w=worker) -> None:
                    _ACTIVE_MASK_WORKERS.discard(w)
                    try:
                        if self._mask_worker is w:
                            self._mask_worker = None
                    except RuntimeError:
                        pass
                    w.deleteLater()

                worker.finished.connect(_cleanup_worker)
                self._mask_worker = worker
                worker.start()
        else:
            self._render_preview()
            self._push_history()

    def _on_mask_ready(self, mask: Optional[np.ndarray]) -> None:
        self._mask_worker = None
        if mask is None:
            self._params.bg_mode = "none"
            for mid, b in self._bg_btns.items():
                b.setChecked(mid == "none")
            self._bg_status.setText(self._tr("Segmentasyon başarısız.", "Segmentation failed."))
            self._render_preview()
            return
        self._bg_mask_full = mask
        ph, pw = self._preview_bgra.shape[:2]
        self._bg_mask_preview = cv2.resize(mask, (pw, ph), interpolation=cv2.INTER_LINEAR)
        self._bg_status.setText(self._tr("Arka plan algılandı ✓", "Background detected ✓"))
        self._render_preview()
        if self._params.bg_mode != "none":
            self._push_history()

    def _render_preview(self) -> None:
        processed = process_photo(self._preview_bgra, self._params, self._bg_mask_preview, apply_resize=False)
        self._canvas.set_pixmap(QPixmap.fromImage(bgra_to_qimage(processed)))
        self._update_size_label()

    def _update_size_label(self) -> None:
        if self._params.resize_modified:
            out_w, out_h = self._params.resize_w, self._params.resize_h
        else:
            out_w, out_h = self._effective_geometry_size()
        self._size_info.setText(
            f"{self._tr('Çıktı Boyutu', 'Output Size')}: {out_w} × {out_h} px"
        )

    def _push_history(self) -> None:
        snap = (deepcopy(self._params), self._canvas.get_markup_items())
        if self._history_idx >= 0 and self._history[self._history_idx] == snap:
            return
        if self._history_idx < len(self._history) - 1:
            self._history = self._history[: self._history_idx + 1]
        self._history.append(snap)
        self._history_idx = len(self._history) - 1
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        self._undo_btn.setEnabled(self._history_idx > 0)
        self._redo_btn.setEnabled(self._history_idx < len(self._history) - 1)

    def _restore_snapshot(self, snap: tuple[EditorParams, list[MarkupItem]]) -> None:
        params, items = snap
        self._params = deepcopy(params)
        self._syncing_ui = True
        for pid, b in self._preset_btns.items():
            b.setChecked(pid == self._params.preset)
        for mid, b in self._bg_btns.items():
            b.setChecked(mid == self._params.bg_mode)
        self._s_intensity.setValue(self._params.filter_intensity)
        self._s_exposure.setValue(self._params.exposure)
        self._s_brightness.setValue(self._params.brightness)
        self._s_contrast.setValue(self._params.contrast)
        self._s_highlights.setValue(self._params.highlights)
        self._s_shadows.setValue(self._params.shadows)
        self._s_saturation.setValue(self._params.saturation)
        self._s_warmth.setValue(self._params.warmth)
        self._s_sharpness.setValue(self._params.sharpness)
        self._s_vignette.setValue(self._params.vignette)
        self._s_angle.setValue(int(round(self._params.angle_deg * 10)))
        self._spin_w.setValue(self._params.resize_w)
        self._spin_h.setValue(self._params.resize_h)
        self._s_quality.setValue(self._params.export_quality)
        self._s_bg_blur.setValue(self._params.bg_blur_radius)
        self._syncing_ui = False
        self._canvas.set_markup_items(deepcopy(items))
        self._render_preview()
        self._update_history_buttons()

    def _undo(self) -> None:
        if self._history_idx > 0:
            self._history_idx -= 1
            self._restore_snapshot(self._history[self._history_idx])

    def _redo(self) -> None:
        if self._history_idx < len(self._history) - 1:
            self._history_idx += 1
            self._restore_snapshot(self._history[self._history_idx])

    def _reset_all(self) -> None:
        fh, fw = self._full_bgra.shape[:2]
        self._restore_snapshot((EditorParams(resize_w=fw, resize_h=fh), []))
        self._push_history()

    def _export_image(self, overwrite: bool) -> None:
        if self._params.bg_mode != "none" and self._bg_mask_full is None:
            QMessageBox.information(
                self,
                self._tr("Lütfen Bekleyin", "Please Wait"),
                self._tr(
                    "Arka plan analizi henüz devam ediyor. Tamamlandıktan sonra tekrar kaydedin.",
                    "Background analysis is still running. Please save once it finishes.",
                ),
            )
            return

        out_bgra = process_photo(self._full_bgra, self._params, self._bg_mask_full, apply_resize=True)
        out_qimg = bgra_to_qimage(out_bgra)
        out_qimg = render_markup_onto_qimage(out_qimg, self._canvas.get_markup_items())

        readonly_exts = RAW_EXTENSIONS | SVG_EXTENSIONS | {".psd", ".dds", ".qoi"}
        if overwrite and self._source_path:
            target = self._source_path
            src_ext = target.suffix.lower()
            if self._params.bg_mode == "remove" and src_ext in NON_ALPHA_SAVE_EXTS:
                target = target.with_name(f"{target.stem}_nobg.png")
            elif src_ext in readonly_exts:
                target = target.with_name(f"{target.stem}_edited.png")
        else:
            src_ext = self._source_path.suffix.lower() if self._source_path else ".png"
            if self._params.bg_mode == "remove" or src_ext not in DIRECT_WRITABLE_EXTS:
                default_ext = ".png"
            else:
                default_ext = self._source_path.suffix
            default_name = f"{self._source_path.stem}_edited{default_ext}" if self._source_path else f"edited{default_ext}"
            default_dir = str(self._source_path.parent / default_name) if self._source_path else default_name
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                self._tr("Fotoğrafı Kaydet", "Save Photo"),
                default_dir,
                "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;BMP (*.bmp)",
            )
            if not chosen:
                return
            target = Path(chosen)
            if not target.suffix:
                target = target.with_suffix(".png")

        q_param = -1 if target.suffix.lower() in (".png", ".bmp") else self._params.export_quality
        ok = save_qimage(out_qimg, target, q_param)
        if not ok:
            QMessageBox.warning(self, self._tr("Hata", "Error"), self._tr("Fotoğraf kaydedilemedi.", "Failed to save photo."))
            return

        self.image_saved.emit(target)
        self.accept()

    def _detach_mask_worker(self) -> None:
        if self._mask_worker is not None:
            try:
                self._mask_worker.finished_mask.disconnect(self._on_mask_ready)
            except Exception:
                pass
            self._mask_worker = None

    def done(self, r: int) -> None:
        self._detach_mask_worker()
        super().done(r)

    def closeEvent(self, event) -> None:
        self._detach_mask_worker()
        super().closeEvent(event)
