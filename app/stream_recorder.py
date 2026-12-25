"""High-performance background stream recorder for live network streams (RTSP, HLS, M3U, HTTP)."""

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from app.localization import get_localization


ALLOWED_STREAM_SCHEMES = (
    "http://",
    "https://",
    "rtsp://",
    "rtsps://",
    "rtmp://",
    "rtmps://",
    "udp://",
    "mms://",
    "mmsh://",
)
MAX_STDERR_BYTES = 4096


class StreamRecorder(QObject):
    """Records live network streams to MP4 or TS video files using bundled FFmpeg."""

    recording_started = Signal(str)  # output_path
    recording_tick = Signal(int, int)  # elapsed_seconds, bytes_written
    recording_finished = Signal(str, int, int)  # output_path, elapsed_seconds, bytes_written
    recording_error = Signal(str)  # error_message

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._process: Optional[QProcess] = None
        self._output_path: str = ""
        self._elapsed_seconds: int = 0
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)
        self._stopping: bool = False
        self._error_emitted: bool = False
        self._stderr_tail = bytearray()

    @staticmethod
    def _tr(tr_text: str, en_text: str) -> str:
        return tr_text if get_localization().current_language == "tr" else en_text

    @property
    def is_recording(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning

    @property
    def output_path(self) -> str:
        return self._output_path

    @property
    def elapsed_seconds(self) -> int:
        return self._elapsed_seconds

    def _drain_output(self) -> None:
        proc = self._process
        if proc is None:
            return
        chunk = bytes(proc.readAllStandardOutput())
        if not chunk:
            return
        self._stderr_tail.extend(chunk)
        if len(self._stderr_tail) > MAX_STDERR_BYTES:
            del self._stderr_tail[:-MAX_STDERR_BYTES]

    def start_recording(self, stream_url: str, output_path: str) -> bool:
        """Start recording a live stream to output_path."""
        if self.is_recording:
            return False

        url_clean = (stream_url or "").strip()
        if (
            not url_clean
            or not output_path
            or any(ch in url_clean for ch in ("\r", "\n", "\x00"))
            or not url_clean.lower().startswith(ALLOWED_STREAM_SCHEMES)
        ):
            self.recording_error.emit(
                self._tr(
                    "Geçersiz akış adresi veya kayıt dosyası yolu.",
                    "Invalid stream URL or output file path.",
                )
            )
            return False

        try:
            from app.video_trim import get_ffmpeg_executable
            ffmpeg_exe = get_ffmpeg_executable()
            if not ffmpeg_exe:
                import imageio_ffmpeg
                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as e:
            self.recording_error.emit(self._tr(f"FFmpeg bulunamadı: {e}", f"FFmpeg not found: {e}"))
            return False

        if not ffmpeg_exe:
            self.recording_error.emit(self._tr("FFmpeg bulunamadı.", "FFmpeg not found."))
            return False

        try:
            out_path = Path(output_path).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.recording_error.emit(
                self._tr(f"Kayıt klasörü oluşturulamadı: {e}", f"Could not create output directory: {e}")
            )
            return False

        self._output_path = str(out_path)
        self._elapsed_seconds = 0
        self._stopping = False
        self._error_emitted = False
        self._stderr_tail.clear()

        args = ["-y", "-nostats", "-loglevel", "warning"]

        # If RTSP, use TCP transport to eliminate UDP packet dropping
        if url_clean.lower().startswith(("rtsp://", "rtsps://")):
            args.extend(["-rtsp_transport", "tcp"])

        args.extend([
            "-i", url_clean,
            "-c", "copy",
        ])

        # If MP4 container, write faststart header
        if str(out_path).lower().endswith((".mp4", ".m4v")):
            args.extend(["-movflags", "+faststart"])

        args.append(str(out_path))

        proc = QProcess(self)
        self._process = proc
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        # Drain stdout/stderr continuously to prevent OS pipe buffer deadlocks during long recordings
        proc.readyReadStandardOutput.connect(self._drain_output)
        proc.finished.connect(self._on_process_finished)
        proc.errorOccurred.connect(self._on_process_error)

        proc.start(ffmpeg_exe, args)
        if not proc.waitForStarted(3000):
            try:
                proc.finished.disconnect(self._on_process_finished)
            except (TypeError, RuntimeError):
                pass
            try:
                proc.errorOccurred.disconnect(self._on_process_error)
            except (TypeError, RuntimeError):
                pass
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.kill()
                proc.waitForFinished(1000)
            proc.deleteLater()
            if self._process is proc:
                self._process = None
            if not self._error_emitted:
                self._error_emitted = True
                self.recording_error.emit(
                    self._tr(
                        "Kayıt başlatılamadı (FFmpeg çalıştırılamadı).",
                        "Could not start recording (FFmpeg failed to launch).",
                    )
                )
            return False

        self._timer.start()
        self.recording_started.emit(self._output_path)
        return True

    def stop_recording(self) -> None:
        """Gracefully stop recording by sending 'q' to FFmpeg."""
        proc = self._process
        if proc is None or proc.state() == QProcess.ProcessState.NotRunning or self._stopping:
            return

        self._stopping = True
        self._timer.stop()

        try:
            # Send 'q\n' and flush/close stdin to request graceful moov atom finalization
            proc.write(b"q\n")
            proc.waitForBytesWritten(500)
            proc.closeWriteChannel()
            if not proc.waitForFinished(3500):
                proc.terminate()
                if not proc.waitForFinished(2000):
                    proc.kill()
                    proc.waitForFinished(1000)
        except Exception:
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.kill()
                proc.waitForFinished(1000)

    def _on_tick(self) -> None:
        self._elapsed_seconds += 1
        file_size = 0
        try:
            if os.path.exists(self._output_path):
                file_size = os.path.getsize(self._output_path)
        except Exception:
            pass
        self.recording_tick.emit(self._elapsed_seconds, file_size)

    def _on_process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._timer.stop()
        self._drain_output()

        final_size = 0
        file_exists = False
        try:
            if os.path.exists(self._output_path):
                final_size = os.path.getsize(self._output_path)
                file_exists = final_size > 0
        except Exception:
            pass

        output_path = self._output_path
        elapsed = self._elapsed_seconds
        was_stopping = self._stopping
        proc = self._process
        self._process = None
        self._stopping = False
        if proc is not None:
            proc.deleteLater()

        # Treat as success if cleanly stopped/exited with data, or stream disconnected after writing real media
        if file_exists and (exit_code == 0 or was_stopping or final_size >= 4096):
            self.recording_finished.emit(output_path, elapsed, final_size)
        else:
            # Clean up empty or tiny corrupt header file left by immediate connection error
            try:
                if output_path and os.path.exists(output_path) and final_size < 4096:
                    os.remove(output_path)
            except OSError:
                pass
            if not self._error_emitted:
                self._error_emitted = True
                tail = self._stderr_tail.decode("utf-8", errors="replace").strip()
                last_lines = "\n".join(tail.splitlines()[-3:]) if tail else ""
                base_msg = self._tr(
                    "Kayıt tamamlanamadı veya dosya oluşturulamadı.",
                    "Recording failed or no media data was written.",
                )
                self.recording_error.emit(f"{base_msg}\n{last_lines}" if last_lines else base_msg)

    def _on_process_error(self, error: QProcess.ProcessError) -> None:
        if self._stopping:
            return
        self._timer.stop()
        if not self._error_emitted:
            self._error_emitted = True
            self.recording_error.emit(
                self._tr(
                    f"Kayıt işlemi sırasında hata oluştu: {error.name}",
                    f"An error occurred during recording: {error.name}",
                )
            )
