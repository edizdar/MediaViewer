"""Video trimming components and FFmpeg background worker for Media Viewer."""

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal, QThread, QRect, QPoint
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QComboBox,
    QStyle,
    QStyleOptionSlider,
)

from app.localization import get_localization


def _is_usable_executable(path: Path) -> bool:
    import sys
    try:
        return path.is_file() and (sys.platform == "win32" or os.access(path, os.X_OK))
    except OSError:
        return False


def get_ffmpeg_executable() -> Optional[str]:
    """Find a usable ffmpeg executable, checking PyInstaller bundled path, next to exe, imageio_ffmpeg, and PATH."""
    import sys

    is_win = sys.platform == "win32"

    # 1. PyInstaller bundled unpacked directory (_MEIPASS)
    if hasattr(sys, "_MEIPASS"):
        meipass = Path(sys._MEIPASS)
        cands = (
            (
                meipass / "ffmpeg.exe",
                meipass / "ffmpeg-win-x86_64-v7.1.exe",
                meipass / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v7.1.exe",
            )
            if is_win
            else (meipass / "ffmpeg", meipass / "bin" / "ffmpeg")
        )
        for cand in cands:
            if _is_usable_executable(cand):
                return str(cand)
        patterns = ("**/ffmpeg*.exe",) if is_win else ("**/ffmpeg-linux*", "**/ffmpeg-osx*", "**/ffmpeg")
        for pat in patterns:
            for match in meipass.glob(pat):
                if _is_usable_executable(match):
                    return str(match)

    # 2. Next to running executable or script (non-recursive to avoid freezing on large folders)
    base_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    cands2 = (
        (
            base_dir / "ffmpeg.exe",
            base_dir / "ffmpeg-win-x86_64-v7.1.exe",
            base_dir / "bin" / "ffmpeg.exe",
            base_dir / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v7.1.exe",
        )
        if is_win
        else (base_dir / "ffmpeg", base_dir / "bin" / "ffmpeg")
    )
    for cand in cands2:
        if _is_usable_executable(cand):
            return str(cand)

    # 3. imageio_ffmpeg library
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and _is_usable_executable(Path(exe)):
            return exe
    except Exception:
        pass

    # 4. System PATH
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    return None


def _codec_args_for_output(output_path: Path, crf: str = "20", preset: str = "veryfast") -> list[str]:
    """Return container-compatible video/audio codec flags for FFmpeg re-encoding."""
    ext = output_path.suffix.lower()
    if ext == ".webm":
        return [
            "-c:v", "libvpx",
            "-b:v", "2M",
            "-crf", crf,
            "-pix_fmt", "yuv420p",
            "-c:a", "libopus",
            "-b:a", "128k",
        ]
    if ext in (".ogv", ".ogg"):
        return [
            "-c:v", "libtheora",
            "-q:v", "7",
            "-pix_fmt", "yuv420p",
            "-c:a", "libvorbis",
            "-q:a", "5",
        ]
    args = [
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", crf,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
    ]
    if ext in (".mp4", ".m4v", ".mov"):
        args.extend(["-movflags", "+faststart"])
    return args


def _cleanup_partial_output(input_path: Path, output_path: Path) -> None:
    """Remove partial or empty output file after failed or cancelled FFmpeg execution."""
    try:
        if output_path.is_file() and output_path.resolve() != input_path.resolve():
            output_path.unlink()
    except OSError:
        pass


class _FFmpegSubprocessWorker(QThread):
    """Base QThread managing a cancellable FFmpeg child process without zombie leaks."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._proc_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._cancelled: bool = False

    def cancel(self) -> None:
        """Terminate (and kill if unresponsive) the active FFmpeg child process."""
        with self._proc_lock:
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

    def _run_ffmpeg(self, cmd: list[str]) -> tuple[int, str]:
        startupinfo = None
        creationflags = 0
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        with self._proc_lock:
            if self._cancelled:
                return -1, "Cancelled"
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                startupinfo=startupinfo,
                creationflags=creationflags,
            )
            self._proc = proc
        try:
            _, stderr_bytes = proc.communicate()
            err_text = (stderr_bytes or b"").decode("utf-8", errors="replace")
            return proc.returncode, err_text
        finally:
            with self._proc_lock:
                if self._proc is proc:
                    self._proc = None


class VideoTrimWorker(_FFmpegSubprocessWorker):
    """Background worker thread that runs FFmpeg to trim and/or crop a video segment."""

    finished = Signal(bool, str, str)  # (success, message, output_path)

    def __init__(
        self,
        ffmpeg_exe: str,
        input_path: Path,
        output_path: Path,
        start_sec: float,
        end_sec: float,
        crop_box: Optional[tuple[int, int, int, int]] = None,  # (x, y, w, h)
        parent=None,
    ):
        super().__init__(parent)
        self._ffmpeg = ffmpeg_exe
        self._input = input_path
        self._output = output_path
        self._start = max(0.0, start_sec)
        self._end = max(self._start + 0.1, end_sec)
        self._crop_box = crop_box

    def run(self) -> None:
        start_str = f"{self._start:.3f}"
        dur_str = f"{max(0.1, self._end - self._start):.3f}"
        is_tr = get_localization().current_language == "tr"

        # ── Case A: Spatial Rectangular Crop requested ──
        if self._crop_box is not None:
            raw_x, raw_y, raw_w, raw_h = self._crop_box
            # Ensure dimensions are positive even numbers (required by libx264 YUV420p)
            w = max(2, int(raw_w) - (int(raw_w) % 2))
            h = max(2, int(raw_h) - (int(raw_h) % 2))
            x = max(0, int(raw_x) - (int(raw_x) % 2))
            y = max(0, int(raw_y) - (int(raw_y) % 2))

            cw_expr = f"max(2\\,trunc(min({w}\\,iw)/2)*2)"
            ch_expr = f"max(2\\,trunc(min({h}\\,ih)/2)*2)"
            cx_expr = f"min({x}\\,max(0\\,iw-{cw_expr}))"
            cy_expr = f"min({y}\\,max(0\\,ih-{ch_expr}))"
            vf_crop = f"pad=ceil(iw/2)*2:ceil(ih/2)*2,crop={cw_expr}:{ch_expr}:{cx_expr}:{cy_expr}"

            cmd_crop = [
                self._ffmpeg,
                "-y",
                "-nostats",
                "-loglevel", "error",
                "-ss", start_str,
                "-i", str(self._input),
                "-t", dur_str,
                "-vf", vf_crop,
                *_codec_args_for_output(self._output, crf="20", preset="veryfast"),
                "-avoid_negative_ts", "make_zero",
                str(self._output),
            ]

            try:
                rc, err = self._run_ffmpeg(cmd_crop)
                if self._cancelled:
                    _cleanup_partial_output(self._input, self._output)
                    return
                if rc == 0 and self._output.is_file() and self._output.stat().st_size > 0:
                    msg = (
                        "Video alanı ve süresi başarıyla kırpıldı."
                        if is_tr
                        else "Video area and duration cropped successfully."
                    )
                    self.finished.emit(True, msg, str(self._output))
                    return
                _cleanup_partial_output(self._input, self._output)
                err_msg = err[-400:].strip() if err else ("Bilinmeyen FFmpeg kırpma hatası." if is_tr else "Unknown FFmpeg crop error.")
                prefix = "Video kırpma başarısız oldu" if is_tr else "Video crop failed"
                self.finished.emit(False, f"{prefix}:\n{err_msg}", "")
                return
            except Exception as e:
                _cleanup_partial_output(self._input, self._output)
                if not self._cancelled:
                    prefix = "FFmpeg çalıştırma hatası" if is_tr else "FFmpeg execution error"
                    self.finished.emit(False, f"{prefix}: {e}", "")
                return

        # ── Case B: Pure Time Trim (Lossless stream copy) ──
        cmd_copy = [
            self._ffmpeg,
            "-y",
            "-nostats",
            "-loglevel", "error",
            "-ss", start_str,
            "-i", str(self._input),
            "-t", dur_str,
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            str(self._output),
        ]

        try:
            rc, _ = self._run_ffmpeg(cmd_copy)
            if self._cancelled:
                _cleanup_partial_output(self._input, self._output)
                return
            if rc == 0 and self._output.is_file() and self._output.stat().st_size > 0:
                msg = (
                    "Kayıpsız kesme başarıyla tamamlandı."
                    if is_tr
                    else "Lossless trim completed successfully."
                )
                self.finished.emit(True, msg, str(self._output))
                return
            _cleanup_partial_output(self._input, self._output)
        except Exception:
            _cleanup_partial_output(self._input, self._output)
            if self._cancelled:
                return

        # 2. Fallback to fast re-encode if stream copy fails
        cmd_reencode = [
            self._ffmpeg,
            "-y",
            "-nostats",
            "-loglevel", "error",
            "-ss", start_str,
            "-i", str(self._input),
            "-t", dur_str,
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            *_codec_args_for_output(self._output, crf="22", preset="veryfast"),
            "-avoid_negative_ts", "make_zero",
            str(self._output),
        ]

        try:
            rc2, err2 = self._run_ffmpeg(cmd_reencode)
            if self._cancelled:
                _cleanup_partial_output(self._input, self._output)
                return
            if rc2 == 0 and self._output.is_file() and self._output.stat().st_size > 0:
                msg = (
                    "Yeniden kodlama ile video başarıyla kesildi."
                    if is_tr
                    else "Video trimmed successfully with re-encoding."
                )
                self.finished.emit(True, msg, str(self._output))
            else:
                _cleanup_partial_output(self._input, self._output)
                err_msg = err2[-400:].strip() if err2 else ("Bilinmeyen FFmpeg hatası." if is_tr else "Unknown FFmpeg error.")
                prefix = "Kesme başarısız oldu" if is_tr else "Trim failed"
                self.finished.emit(False, f"{prefix}:\n{err_msg}", "")
        except Exception as e:
            _cleanup_partial_output(self._input, self._output)
            if not self._cancelled:
                prefix = "FFmpeg çalıştırma hatası" if is_tr else "FFmpeg execution error"
                self.finished.emit(False, f"{prefix}: {e}", "")


class VideoTranscodeWorker(_FFmpegSubprocessWorker):
    """Background worker thread that transcodes an incompatible or black-screen video
    into standard, universally compatible H.264 MP4 with AAC audio (YUV420p).
    """

    finished = Signal(bool, str, str)  # (success, message, output_path)

    def __init__(
        self,
        ffmpeg_exe: str,
        input_path: Path,
        output_path: Path,
        preset: str = "veryfast",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._ffmpeg = ffmpeg_exe
        self._input = input_path
        self._output = output_path
        self._preset = preset

    def run(self) -> None:
        is_tr = get_localization().current_language == "tr"

        # Transcode video to standard H.264 with universal YUV420p pixel format (even dims padded)
        # and standard AAC audio, ensuring compatibility across desktop and mobile players.
        cmd = [
            self._ffmpeg,
            "-y",
            "-nostats",
            "-loglevel", "error",
            "-threads", "0",
            "-i", str(self._input),
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            *_codec_args_for_output(self._output, crf="22", preset=self._preset),
            str(self._output),
        ]

        try:
            rc, err = self._run_ffmpeg(cmd)
            if self._cancelled:
                _cleanup_partial_output(self._input, self._output)
                return
            if rc == 0 and self._output.is_file() and self._output.stat().st_size > 0:
                msg = (
                    "Video başarıyla uyumlu MP4 formatına dönüştürüldü."
                    if is_tr
                    else "Video transcoded to compatible MP4 successfully."
                )
                self.finished.emit(True, msg, str(self._output))
            else:
                _cleanup_partial_output(self._input, self._output)
                err_msg = err[-400:].strip() if err else ("Bilinmeyen FFmpeg dönüştürme hatası." if is_tr else "Unknown FFmpeg transcode error.")
                prefix = "Dönüştürme başarısız oldu" if is_tr else "Transcoding failed"
                self.finished.emit(False, f"{prefix}:\n{err_msg}", "")
        except Exception as e:
            _cleanup_partial_output(self._input, self._output)
            if not self._cancelled:
                prefix = "FFmpeg çalıştırma hatası" if is_tr else "FFmpeg execution error"
                self.finished.emit(False, f"{prefix}: {e}", "")


class VideoEnhanceWorker(_FFmpegSubprocessWorker):
    """Background worker thread that enhances video quality using FFmpeg:
    - hqdn3d (3D spatial/temporal denoise to remove compression grain)
    - unsharp (intelligent edge sharpening)
    - eq (dynamic range, color vibrancy, and shadow lift)
    """

    finished = Signal(bool, str, str)  # (success, message, output_path)

    def __init__(
        self,
        ffmpeg_exe: str,
        input_path: Path,
        output_path: Path,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._ffmpeg = ffmpeg_exe
        self._input = input_path
        self._output = output_path

    def run(self) -> None:
        is_tr = get_localization().current_language == "tr"

        vf_filters = (
            "pad=ceil(iw/2)*2:ceil(ih/2)*2,"
            "hqdn3d=1.5:1.5:4:4,"
            "unsharp=5:5:0.8:5:5:0.0,"
            "eq=contrast=1.12:brightness=0.03:saturation=1.16:gamma=1.10"
        )

        cmd = [
            self._ffmpeg,
            "-y",
            "-nostats",
            "-loglevel", "error",
            "-i", str(self._input),
            "-vf", vf_filters,
            *_codec_args_for_output(self._output, crf="20", preset="fast"),
            str(self._output),
        ]

        try:
            rc, err = self._run_ffmpeg(cmd)
            if self._cancelled:
                _cleanup_partial_output(self._input, self._output)
                return
            if rc == 0 and self._output.is_file() and self._output.stat().st_size > 0:
                msg = (
                    "Video kalitesi başarıyla artırıldı ve netleştirildi."
                    if is_tr
                    else "Video enhanced and sharpened successfully."
                )
                self.finished.emit(True, msg, str(self._output))
            else:
                _cleanup_partial_output(self._input, self._output)
                err_msg = err[-400:].strip() if err else ("Bilinmeyen FFmpeg iyileştirme hatası." if is_tr else "Unknown FFmpeg enhancement error.")
                prefix = "İyileştirme başarısız oldu" if is_tr else "Enhancement failed"
                self.finished.emit(False, f"{prefix}:\n{err_msg}", "")
        except Exception as e:
            _cleanup_partial_output(self._input, self._output)
            if not self._cancelled:
                prefix = "FFmpeg çalıştırma hatası" if is_tr else "FFmpeg execution error"
                self.finished.emit(False, f"{prefix}: {e}", "")


class TrimSlider(QSlider):
    """QSlider that visually renders the trim range and markers on its track."""

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._trim_active = False
        self._start_ms = 0
        self._end_ms = 0

    def set_trim_range(self, active: bool, start_ms: int, end_ms: int) -> None:
        self._trim_active = active
        self._start_ms = start_ms
        self._end_ms = end_ms
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)

        if not self._trim_active or self.maximum() <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove_rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            opt,
            QStyle.SubControl.SC_SliderGroove,
            self,
        )

        max_val = max(1, self.maximum())
        clamped_start = max(0, min(self._start_ms, max_val))
        clamped_end = max(clamped_start, min(self._end_ms, max_val))

        track_left = groove_rect.left() + 6
        track_width = max(1, groove_rect.width() - 12)

        x_start = track_left + int((clamped_start / max_val) * track_width)
        x_end = track_left + int((clamped_end / max_val) * track_width)

        # Highlight band
        band_rect = QRect(
            x_start,
            groove_rect.top() - 1,
            max(2, x_end - x_start),
            groove_rect.height() + 2,
        )
        painter.fillRect(band_rect, QColor(137, 180, 250, 110))

        # Start and end tick markers
        pen_marker = QPen(QColor(166, 227, 161), 2.5)  # Light green for start
        painter.setPen(pen_marker)
        painter.drawLine(x_start, groove_rect.top() - 4, x_start, groove_rect.bottom() + 4)

        pen_marker.setColor(QColor(243, 139, 168))  # Red/pink for end
        painter.setPen(pen_marker)
        painter.drawLine(x_end, groove_rect.top() - 4, x_end, groove_rect.bottom() + 4)

        painter.end()


class VideoTrimPanel(QWidget):
    """Control panel for selecting video trim start/end points and spatial crop rectangle."""

    preview_requested = Signal(int, int)  # (start_ms, end_ms)
    save_requested = Signal(float, float, object)  # (start_sec, end_sec, crop_box or None)
    close_requested = Signal()
    range_changed = Signal(int, int)  # (start_ms, end_ms)
    crop_area_toggled = Signal(bool)
    crop_ratio_changed = Signal(object)  # float or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("videoTrimPanel")
        self.setStyleSheet(
            """
            QWidget#videoTrimPanel {
                background-color: #11111b;
                border-top: 1px solid #313244;
                border-bottom: 1px solid #313244;
                padding: 6px;
            }
            QLabel {
                color: #cdd6f4;
                font-size: 12px;
            }
            QLabel#badge {
                background-color: #313244;
                color: #89b4fa;
                font-weight: bold;
                border-radius: 4px;
                padding: 2px 8px;
            }
            QComboBox {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 4px;
                padding: 2px 6px;
                font-size: 11px;
            }
            QComboBox:hover {
                border-color: #89b4fa;
            }
            QComboBox QAbstractItemView {
                background-color: #1e1e2e;
                color: #cdd6f4;
                selection-background-color: #45475a;
                border: 1px solid #45475a;
            }
            QPushButton {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 5px;
                padding: 3px 8px;
                font-size: 12px;
                min-height: 22px;
            }
            QPushButton:hover {
                background-color: #45475a;
                border-color: #89b4fa;
            }
            QPushButton#setStartBtn {
                border-color: #a6e3a1;
                color: #a6e3a1;
                font-weight: bold;
            }
            QPushButton#setStartBtn:hover {
                background-color: rgba(166, 227, 161, 0.2);
            }
            QPushButton#setEndBtn {
                border-color: #f38ba8;
                color: #f38ba8;
                font-weight: bold;
            }
            QPushButton#setEndBtn:hover {
                background-color: rgba(243, 139, 168, 0.2);
            }
            QPushButton#cropAreaBtn[active="true"] {
                background-color: #89b4fa;
                color: #11111b;
                border: none;
                font-weight: bold;
            }
            QPushButton#cropAreaBtn[active="true"]:hover {
                background-color: #b4befe;
            }
            QPushButton#actionSave {
                background-color: #a6e3a1;
                color: #11111b;
                border: none;
                font-weight: bold;
                padding: 4px 12px;
            }
            QPushButton#actionSave:hover {
                background-color: #94e2d5;
            }
            QPushButton#actionPreview {
                background-color: #89b4fa;
                color: #11111b;
                border: none;
                font-weight: bold;
                padding: 4px 10px;
            }
            QPushButton#actionPreview:hover {
                background-color: #b4befe;
            }
            """
        )

        self._start_ms: int = 0
        self._end_ms: int = 0
        self._duration_ms: int = 0
        self._current_pos_ms: int = 0
        self._crop_area_active: bool = False
        self._current_crop_box: Optional[tuple[int, int, int, int]] = None

        self._setup_ui()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 4, 10, 4)
        main_layout.setSpacing(6)

        # ── Row 1: Time Range / Trimming ──
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        # Header
        self._title_label = QLabel()
        self._title_label.setStyleSheet("font-weight: bold; color: #fab387;")
        row1.addWidget(self._title_label)

        # In-point (Start)
        self._set_start_btn = QPushButton()
        self._set_start_btn.setObjectName("setStartBtn")
        self._set_start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_start_btn.clicked.connect(self._set_start_to_current)
        row1.addWidget(self._set_start_btn)

        self._start_label = QLabel("00:00.0")
        self._start_label.setObjectName("badge")
        row1.addWidget(self._start_label)

        self._btn_start_dec = QPushButton("◀")
        self._btn_start_dec.setFixedWidth(24)
        self._btn_start_dec.clicked.connect(lambda: self.adjust_start(-500))
        row1.addWidget(self._btn_start_dec)

        self._btn_start_inc = QPushButton("▶")
        self._btn_start_inc.setFixedWidth(24)
        self._btn_start_inc.clicked.connect(lambda: self.adjust_start(500))
        row1.addWidget(self._btn_start_inc)

        row1.addSpacing(12)

        # Out-point (End)
        self._set_end_btn = QPushButton()
        self._set_end_btn.setObjectName("setEndBtn")
        self._set_end_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_end_btn.clicked.connect(self._set_end_to_current)
        row1.addWidget(self._set_end_btn)

        self._end_label = QLabel("00:00.0")
        self._end_label.setObjectName("badge")
        row1.addWidget(self._end_label)

        self._btn_end_dec = QPushButton("◀")
        self._btn_end_dec.setFixedWidth(24)
        self._btn_end_dec.clicked.connect(lambda: self.adjust_end(-500))
        row1.addWidget(self._btn_end_dec)

        self._btn_end_inc = QPushButton("▶")
        self._btn_end_inc.setFixedWidth(24)
        self._btn_end_inc.clicked.connect(lambda: self.adjust_end(500))
        row1.addWidget(self._btn_end_inc)

        row1.addSpacing(12)

        # Selected Duration badge
        self._duration_badge = QLabel()
        self._duration_badge.setObjectName("badge")
        self._duration_badge.setStyleSheet("color: #a6e3a1; font-weight: bold;")
        row1.addWidget(self._duration_badge)

        row1.addStretch()

        # Close
        self._close_btn = QPushButton("✕")
        self._close_btn.setFixedSize(26, 26)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_requested)
        row1.addWidget(self._close_btn)

        main_layout.addLayout(row1)

        # ── Row 2: Spatial Area Crop & Export Actions ──
        row2 = QHBoxLayout()
        row2.setSpacing(8)

        # Area Crop Toggle Button
        self._crop_area_btn = QPushButton()
        self._crop_area_btn.setObjectName("cropAreaBtn")
        self._crop_area_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._crop_area_btn.clicked.connect(self._toggle_crop_area)
        row2.addWidget(self._crop_area_btn)

        # Dimension display for crop box
        self._crop_size_label = QLabel("📐 0 × 0 px")
        self._crop_size_label.setObjectName("badge")
        self._crop_size_label.setStyleSheet("color: #89b4fa; font-weight: bold;")
        self._crop_size_label.setVisible(False)
        row2.addWidget(self._crop_size_label)

        # Aspect ratio selector
        self._crop_ratio_combo = QComboBox()
        for data in (None, 16.0 / 9.0, 9.0 / 16.0, 1.0, 4.0 / 3.0):
            self._crop_ratio_combo.addItem("", data)
        self._crop_ratio_combo.currentIndexChanged.connect(self._on_ratio_changed)
        self._crop_ratio_combo.setVisible(False)
        row2.addWidget(self._crop_ratio_combo)

        row2.addStretch()

        # Preview Selection
        self._preview_btn = QPushButton()
        self._preview_btn.setObjectName("actionPreview")
        self._preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_btn.clicked.connect(self._on_preview_clicked)
        row2.addWidget(self._preview_btn)

        # Save Trim / Crop
        self._save_btn = QPushButton()
        self._save_btn.setObjectName("actionSave")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(self._on_save_clicked)
        row2.addWidget(self._save_btn)

        main_layout.addLayout(row2)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        is_tr = get_localization().current_language == "tr"
        self._title_label.setText("✂ Video Kırp:" if is_tr else "✂ Trim Video:")
        self._set_start_btn.setText("[ Başlangıç Belirle (I)" if is_tr else "[ Set Start (I)")
        self._set_start_btn.setToolTip(
            "Mevcut oynatma konumunu başlangıç olarak ayarlar (Kısayol: I)"
            if is_tr else "Set current playback position as start point (Shortcut: I)"
        )
        self._btn_start_dec.setToolTip("Başlangıcı 0.5 sn geri al" if is_tr else "Move start 0.5s back")
        self._btn_start_inc.setToolTip("Başlangıcı 0.5 sn ileri al" if is_tr else "Move start 0.5s forward")
        self._set_end_btn.setText("Bitiş Belirle ] (O)" if is_tr else "Set End ] (O)")
        self._set_end_btn.setToolTip(
            "Mevcut oynatma konumunu bitiş olarak ayarlar (Kısayol: O)"
            if is_tr else "Set current playback position as end point (Shortcut: O)"
        )
        self._btn_end_dec.setToolTip("Bitişi 0.5 sn geri al" if is_tr else "Move end 0.5s back")
        self._btn_end_inc.setToolTip("Bitişi 0.5 sn ileri al" if is_tr else "Move end 0.5s forward")
        self._close_btn.setToolTip("Kırpma panelini kapat" if is_tr else "Close trim panel")
        self._crop_area_btn.setText(
            "📐 Alan Kırp (Genişlik × Yükseklik)" if is_tr else "📐 Crop Area (Width × Height)"
        )
        self._crop_area_btn.setToolTip(
            "Videoda ekrandan genişlik ve yükseklik seçerek kırpma yapmayı sağlar"
            if is_tr else "Select a rectangular area on screen to crop the video"
        )
        ratio_labels = (
            ("Serbest", "16:9 (Yatay)", "9:16 (Dikey / Reels)", "1:1 (Kare)", "4:3 (Standart)")
            if is_tr
            else ("Free", "16:9 (Landscape)", "9:16 (Vertical / Reels)", "1:1 (Square)", "4:3 (Standard)")
        )
        for i, text in enumerate(ratio_labels):
            self._crop_ratio_combo.setItemText(i, text)
        self._preview_btn.setText("▶ Seçimi Oynat" if is_tr else "▶ Preview")
        self._preview_btn.setToolTip(
            "Yalnızca seçilen zaman aralığını oynatır" if is_tr else "Play only the selected time range"
        )
        self._save_btn.setText("💾 Kes ve Kaydet" if is_tr else "💾 Trim & Save")
        self._save_btn.setToolTip(
            "Seçilen video kesitini (ve varsa kırpılan alanı) yeni bir dosyaya kaydeder"
            if is_tr else "Save selected video clip (and optional crop area) as a new file"
        )
        duration = max(0, self._end_ms - self._start_ms)
        dur_prefix = "Süre" if is_tr else "Duration"
        self._duration_badge.setText(f"{dur_prefix}: {self._format_time(duration)}")

    def set_crop_area_active(self, active: bool) -> None:
        """Programmatically sync crop area toggle state (e.g. if video size isn't ready)."""
        self._crop_area_active = active
        self._crop_area_btn.setProperty("active", "true" if active else "false")
        self._crop_area_btn.style().unpolish(self._crop_area_btn)
        self._crop_area_btn.style().polish(self._crop_area_btn)
        self._crop_size_label.setVisible(active)
        self._crop_ratio_combo.setVisible(active)
        if not active:
            self._current_crop_box = None

    def _toggle_crop_area(self) -> None:
        self.set_crop_area_active(not self._crop_area_active)
        self.crop_area_toggled.emit(self._crop_area_active)

    def _on_ratio_changed(self, index: int) -> None:
        ratio = self._crop_ratio_combo.currentData()
        self.crop_ratio_changed.emit(ratio)

    def set_crop_box(self, x: int, y: int, w: int, h: int) -> None:
        self._current_crop_box = (x, y, w, h)
        self._crop_size_label.setText(f"📐 {w} × {h} px")

    @property
    def is_crop_area_active(self) -> bool:
        return self._crop_area_active

    @staticmethod
    def _format_time(ms: int) -> str:
        s, msec = divmod(max(0, ms), 1000)
        m, s = divmod(s, 60)
        h, m = divmod(m, 60)
        tenths = msec // 100
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}.{tenths}"
        return f"{m:02d}:{s:02d}.{tenths}"

    def update_state(self, current_pos_ms: int, total_duration_ms: int) -> None:
        """Called as video plays to keep tracking position and total duration."""
        self._current_pos_ms = current_pos_ms
        if total_duration_ms != self._duration_ms and total_duration_ms > 0:
            self._duration_ms = total_duration_ms
            if self._end_ms == 0 or self._end_ms > total_duration_ms:
                self._end_ms = total_duration_ms
                self._update_display()

    def reset_for_video(self, duration_ms: int) -> None:
        """Reset markers for newly loaded video."""
        self._duration_ms = max(0, duration_ms)
        self._start_ms = 0
        self._end_ms = self._duration_ms
        self._crop_ratio_combo.blockSignals(True)
        self._crop_ratio_combo.setCurrentIndex(0)
        self._crop_ratio_combo.blockSignals(False)
        self.set_crop_area_active(False)
        self._update_display()

    def _set_start_to_current(self) -> None:
        pos = min(self._current_pos_ms, max(0, self._end_ms - 200))
        self._start_ms = pos
        self._update_display()

    def _set_end_to_current(self) -> None:
        pos = max(self._current_pos_ms, self._start_ms + 200)
        if self._duration_ms > 0:
            pos = min(pos, self._duration_ms)
        self._end_ms = pos
        self._update_display()

    def adjust_start(self, delta_ms: int) -> None:
        new_start = max(0, min(self._start_ms + delta_ms, self._end_ms - 200))
        self._start_ms = new_start
        self._update_display()

    def adjust_end(self, delta_ms: int) -> None:
        max_dur = self._duration_ms if self._duration_ms > 0 else 999999999
        new_end = max(self._start_ms + 200, min(self._end_ms + delta_ms, max_dur))
        self._end_ms = new_end
        self._update_display()

    def _update_display(self) -> None:
        self._start_label.setText(self._format_time(self._start_ms))
        self._end_label.setText(self._format_time(self._end_ms))
        duration = max(0, self._end_ms - self._start_ms)
        dur_prefix = "Süre" if get_localization().current_language == "tr" else "Duration"
        self._duration_badge.setText(f"{dur_prefix}: {self._format_time(duration)}")
        self.range_changed.emit(self._start_ms, self._end_ms)

    def _on_preview_clicked(self) -> None:
        if self._end_ms <= self._start_ms:
            return
        self.preview_requested.emit(self._start_ms, self._end_ms)

    def _on_save_clicked(self) -> None:
        if self._end_ms <= self._start_ms:
            return
        start_sec = self._start_ms / 1000.0
        end_sec = self._end_ms / 1000.0
        crop_box = None
        if self._crop_area_active and self._current_crop_box is not None:
            _, _, cw, ch = self._current_crop_box
            if cw >= 2 and ch >= 2:
                crop_box = self._current_crop_box
        self.save_requested.emit(start_sec, end_sec, crop_box)

    @property
    def start_ms(self) -> int:
        return self._start_ms

    @property
    def end_ms(self) -> int:
        return self._end_ms
