"""Centralized multi-format image, animation, and multi-page TIFF loader.

Decoder priority chain:
  1. SVG / SVGZ -> Qt QImageReader (crisp vector rasterization)
  2. Camera RAW -> rawpy (with Pillow/Qt fallback)
  3. Pillow     -> JXL, HEIC/HEIF, AVIF, GIF, WebP, APNG, TIFF (8/16/32-bit, CMYK, multi-page),
                   JPEG (EXIF auto-orientation), PNG, BMP, JP2, TGA, PSD, ICO, QOI, ...
  4. Qt QImageReader fallback (autoTransform enabled)
  5. OpenCV fallback (BGR/BGRA/Grayscale/16-bit)
"""

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Optional

import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QImageReader

try:
    from PIL import Image, ImageOps, ImageSequence
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

try:
    import pillow_jxl  # noqa: F401
except Exception:
    pass

try:
    import rawpy
    _HAS_RAWPY = True
except Exception:
    _HAS_RAWPY = False


SVG_EXTENSIONS = {".svg", ".svgz"}
RAW_EXTENSIONS = {
    ".raw", ".cr2", ".nef", ".arw", ".dng",
    ".orf", ".rw2", ".pef", ".srw", ".raf",
}
MULTIPAGE_FORMATS = {"TIFF", "ICO", "MPO"}
MAX_TOTAL_BYTES = 256 * 1024 * 1024  # 256 MB decoded ARGB32 frame budget
NON_ALPHA_SAVE_EXTS = {".jpg", ".jpeg", ".jfif", ".pjpeg", ".pjp", ".bmp"}
DIRECT_WRITABLE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


@dataclass
class LoadedImage:
    """Result returned by load_media_image()."""

    frames: list[QImage]
    durations_ms: list[int]
    is_animated: bool
    is_multipage: bool
    format_name: str
    loop_count: int = 0


def _normalize_duration(raw_duration) -> int:
    """Normalize frame duration in milliseconds."""
    try:
        dur = int(raw_duration)
    except (TypeError, ValueError, OverflowError):
        return 100
    if dur <= 0:
        return 100
    return max(16, dur)


def _normalize_loop_count(raw_loop) -> int:
    """Normalize animation loop count (0 = infinite)."""
    if isinstance(raw_loop, (int, float)) and math.isfinite(raw_loop):
        return max(0, int(raw_loop))
    return 0


def _pil_frame_to_qimage(frame: "Image.Image") -> Optional[QImage]:
    """Convert any Pillow Image mode (including 16-bit/32-bit/float/CMYK) to QImage(ARGB32)."""
    w, h = frame.size
    if w <= 0 or h <= 0:
        return None

    mode = frame.mode
    if mode.startswith("I;16"):
        if mode.endswith("S"):
            arr = np.array(frame, dtype=np.int16).astype(np.float32)
            arr8 = ((arr + 32768.0) / 256.0).clip(0, 255).astype(np.uint8)
        else:
            arr = np.array(frame, dtype=np.uint16)
            arr8 = (arr >> 8).astype(np.uint8)
        rgba_img = Image.fromarray(arr8).convert("RGBA")
    elif mode in ("I", "F"):
        arr = np.array(frame, dtype=np.float32)
        if arr.size == 0:
            return None
        arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
        mn = float(arr.min())
        mx = float(arr.max())
        if mx > mn:
            arr8 = ((arr - mn) / (mx - mn) * 255.0).clip(0, 255).astype(np.uint8)
        else:
            arr8 = np.zeros_like(arr, dtype=np.uint8)
        rgba_img = Image.fromarray(arr8).convert("RGBA")
    elif mode == "RGBA":
        rgba_img = frame
    else:
        rgba_img = frame.convert("RGBA")

    w, h = rgba_img.size
    if w <= 0 or h <= 0:
        return None

    data = rgba_img.tobytes("raw", "RGBA")
    qimg = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888)
    if qimg.isNull():
        return None
    # convertToFormat allocates a fresh Qt-owned ARGB32 buffer while `data` is alive
    argb = qimg.convertToFormat(QImage.Format.Format_ARGB32)
    return None if argb.isNull() else argb


def _load_svg(path: Path) -> Optional[LoadedImage]:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    sz = reader.size()
    if sz.isValid() and sz.width() > 0 and sz.height() > 0:
        max_dim = max(sz.width(), sz.height())
        if max_dim < 1024:
            scale = 1024.0 / max_dim
            reader.setScaledSize(
                QSize(max(1, int(round(sz.width() * scale))), max(1, int(round(sz.height() * scale))))
            )
        elif max_dim > 8192:
            scale = 8192.0 / max_dim
            reader.setScaledSize(
                QSize(max(1, int(round(sz.width() * scale))), max(1, int(round(sz.height() * scale))))
            )
    qimg = reader.read()
    if qimg.isNull():
        return None
    return LoadedImage(
        frames=[qimg.convertToFormat(QImage.Format.Format_ARGB32)],
        durations_ms=[100],
        is_animated=False,
        is_multipage=False,
        format_name=path.suffix.lstrip(".").upper(),
    )


def _load_raw(path: Path) -> Optional[LoadedImage]:
    if not _HAS_RAWPY:
        return None
    try:
        with open(path, "rb") as f:
            with rawpy.imread(f) as raw:
                rgb = raw.postprocess(use_camera_wb=True, output_bps=8)
        rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
        if rgb.ndim != 3:
            return None
        h, w, ch = rgb.shape
        if ch != 3 or w <= 0 or h <= 0:
            return None
        qimg = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888)
        if qimg.isNull():
            return None
        argb = qimg.convertToFormat(QImage.Format.Format_ARGB32)
        if argb.isNull():
            return None
        return LoadedImage(
            frames=[argb],
            durations_ms=[100],
            is_animated=False,
            is_multipage=False,
            format_name=path.suffix.lstrip(".").upper(),
        )
    except Exception:
        return None


def _load_pillow(path: Path, max_frames: int) -> Optional[LoadedImage]:
    if not _HAS_PIL:
        return None
    try:
        with Image.open(str(path)) as img:
            fmt = (img.format or path.suffix.lstrip(".")).upper()
            n_frames = int(getattr(img, "n_frames", 1) or 1)
            loop_count = _normalize_loop_count(img.info.get("loop", 0))

            if n_frames > 1:
                frames: list[QImage] = []
                durations: list[int] = []
                is_multipage = (
                    fmt in MULTIPAGE_FORMATS
                    or (not bool(getattr(img, "is_animated", True)) and "duration" not in img.info)
                )
                is_animated = not is_multipage
                total_bytes = 0

                try:
                    for idx, raw_frame in enumerate(ImageSequence.Iterator(img)):
                        if idx >= max_frames:
                            break
                        try:
                            if is_multipage:
                                # Run exif_transpose BEFORE copy() so TIFF/MPO EXIF tags are preserved
                                try:
                                    frame = ImageOps.exif_transpose(raw_frame)
                                except Exception:
                                    frame = raw_frame.copy()
                            else:
                                # Copy frame so iterator reuse doesn't overwrite pixel buffers
                                frame = raw_frame.copy()
                            qimg = _pil_frame_to_qimage(frame)
                        except Exception:
                            if frames:
                                break
                            continue
                        if qimg is not None:
                            frame_bytes = qimg.sizeInBytes()
                            if frames and total_bytes + frame_bytes > MAX_TOTAL_BYTES:
                                break
                            total_bytes += frame_bytes
                            frames.append(qimg)
                            dur = raw_frame.info.get("duration", img.info.get("duration", 100))
                            durations.append(_normalize_duration(dur))
                except Exception:
                    if not frames:
                        return None

                if not frames:
                    return None
                if len(frames) == 1:
                    is_animated = False
                    is_multipage = False

                return LoadedImage(
                    frames=frames,
                    durations_ms=durations,
                    is_animated=is_animated,
                    is_multipage=is_multipage,
                    format_name=fmt,
                    loop_count=loop_count,
                )

            # Single-frame image with EXIF auto-orientation
            try:
                transposed = ImageOps.exif_transpose(img)
            except Exception:
                transposed = img
            qimg = _pil_frame_to_qimage(transposed)
            if qimg is None:
                return None
            return LoadedImage(
                frames=[qimg],
                durations_ms=[100],
                is_animated=False,
                is_multipage=False,
                format_name=fmt,
                loop_count=0,
            )
    except Exception:
        return None


def _load_qt(path: Path, max_frames: int = 600) -> Optional[LoadedImage]:
    try:
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        fmt = path.suffix.lstrip(".").upper()
        img_count = reader.imageCount()
        if img_count > 1:
            is_multipage = fmt in MULTIPAGE_FORMATS or not reader.supportsAnimation()
            frames: list[QImage] = []
            durations: list[int] = []
            total_bytes = 0
            count = min(img_count, max_frames)
            for _ in range(count):
                qimg = reader.read()
                if qimg.isNull():
                    break
                argb = qimg.convertToFormat(QImage.Format.Format_ARGB32)
                frame_bytes = argb.sizeInBytes()
                if frames and total_bytes + frame_bytes > MAX_TOTAL_BYTES:
                    break
                total_bytes += frame_bytes
                frames.append(argb)
                durations.append(_normalize_duration(reader.nextImageDelay()))
            if frames:
                return LoadedImage(
                    frames=frames,
                    durations_ms=durations,
                    is_animated=(not is_multipage) and len(frames) > 1,
                    is_multipage=is_multipage and len(frames) > 1,
                    format_name=fmt,
                    loop_count=max(0, reader.loopCount()),
                )

        qimg = reader.read()
        if qimg.isNull():
            return None
        return LoadedImage(
            frames=[qimg.convertToFormat(QImage.Format.Format_ARGB32)],
            durations_ms=[100],
            is_animated=False,
            is_multipage=False,
            format_name=fmt,
        )
    except Exception:
        return None


def _load_opencv(path: Path) -> Optional[LoadedImage]:
    try:
        import cv2

        buf = np.fromfile(str(path), dtype=np.uint8)
        if buf.size == 0:
            return None
        mat = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
        if mat is None or mat.size == 0:
            return None

        # Convert 16-bit/float to 8-bit
        if mat.dtype == np.uint16:
            mat = (mat >> 8).astype(np.uint8)
        elif mat.dtype != np.uint8:
            arr = np.nan_to_num(mat.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
            mn, mx = float(arr.min()), float(arr.max())
            if mx > mn:
                mat = ((arr - mn) / (mx - mn) * 255.0).clip(0, 255).astype(np.uint8)
            else:
                mat = np.zeros_like(arr, dtype=np.uint8)

        if mat.ndim == 2:
            bgra = cv2.cvtColor(mat, cv2.COLOR_GRAY2BGRA)
        elif mat.shape[2] == 3:
            bgra = cv2.cvtColor(mat, cv2.COLOR_BGR2BGRA)
        elif mat.shape[2] == 4:
            bgra = mat
        else:
            return None

        bgra = np.ascontiguousarray(bgra)
        h, w = bgra.shape[:2]
        qimg = QImage(bgra.data, w, h, w * 4, QImage.Format.Format_ARGB32).copy()
        if qimg.isNull():
            return None
        return LoadedImage(
            frames=[qimg],
            durations_ms=[100],
            is_animated=False,
            is_multipage=False,
            format_name=path.suffix.lstrip(".").upper(),
        )
    except Exception:
        return None


def load_media_image(path: str | Path, max_frames: int = 600) -> Optional[LoadedImage]:
    """Load a static, animated, or multi-page image from disk into QImage ARGB32 frames."""
    p = Path(path)
    try:
        if not p.is_file() or p.stat().st_size == 0:
            return None
    except OSError:
        return None

    ext = p.suffix.lower()

    # 1. Vector SVG / SVGZ
    if ext in SVG_EXTENSIONS:
        res = _load_svg(p)
        if res is not None:
            return res

    # 2. Camera RAW formats
    if ext in RAW_EXTENSIONS:
        res = _load_raw(p)
        if res is not None:
            return res

    # 3. Pillow (covers JXL, HEIC/HEIF, AVIF, GIF, WebP, APNG, TIFF 8/16/32/CMYK/multipage, EXIF)
    res = _load_pillow(p, max_frames=max_frames)
    if res is not None:
        return res

    # 4. Qt QImageReader fallback
    res = _load_qt(p, max_frames=max_frames)
    if res is not None:
        return res

    # 5. OpenCV fallback
    return _load_opencv(p)


def load_qimage(path: str | Path) -> Optional[QImage]:
    """Convenience helper returning the first frame as QImage(ARGB32), or None."""
    loaded = load_media_image(path, max_frames=1)
    if loaded and loaded.frames:
        return loaded.frames[0]
    return None


def _flatten_alpha_over_white(image: QImage) -> QImage:
    """Composite a QImage with alpha onto an opaque white RGB888 canvas."""
    from PySide6.QtGui import QColor, QPainter

    opaque = QImage(image.size(), QImage.Format.Format_RGB888)
    opaque.fill(QColor(255, 255, 255))
    painter = QPainter(opaque)
    painter.drawImage(0, 0, image)
    painter.end()
    return opaque


def save_qimage(image: QImage, path: str | Path, quality: int = -1) -> bool:
    """Save QImage safely across formats (handling alpha flattening and Pillow fallback)."""
    if image is None or image.isNull():
        return False

    target = Path(path)
    ext = target.suffix.lower()
    if not ext:
        target = target.with_suffix(".png")
        ext = ".png"

    to_save = _flatten_alpha_over_white(image) if (ext in NON_ALPHA_SAVE_EXTS and image.hasAlphaChannel()) else image
    q_param = -1 if ext in (".png", ".bmp", ".tif", ".tiff") else quality

    if to_save.save(str(target), None, q_param):
        return True

    # Fallback to Pillow for formats Qt cannot write (HEIC, AVIF, JXL, GIF, TGA, etc.)
    if not _HAS_PIL:
        return False
    try:
        rgba = to_save.convertToFormat(QImage.Format.Format_RGBA8888)
        w, h = rgba.width(), rgba.height()
        bpl = rgba.bytesPerLine()
        arr = np.frombuffer(rgba.bits(), dtype=np.uint8).reshape((h, bpl))
        pix = np.ascontiguousarray(arr[:, : w * 4].reshape((h, w, 4)))
        pil_img = Image.fromarray(pix, mode="RGBA")
        if ext in NON_ALPHA_SAVE_EXTS:
            pil_img = pil_img.convert("RGB")
        save_kwargs = {}
        if quality > 0 and ext in (".jpg", ".jpeg", ".jfif", ".webp", ".heic", ".heif", ".avif", ".jxl"):
            save_kwargs["quality"] = max(1, min(100, int(quality)))
        pil_img.save(target, **save_kwargs)
        return target.is_file() and target.stat().st_size > 0
    except Exception:
        return False
