"""File manager for navigating media files in a directory."""

from pathlib import Path
from typing import Optional


class FileManager:
    """Manages a list of media files in a directory and provides navigation."""

    IMAGE_EXTENSIONS = {
        ".jpg", ".jpeg", ".jfif", ".pjpeg", ".pjp",
        ".png", ".apng", ".bmp", ".gif", ".webp",
        ".tiff", ".tif", ".ico", ".svg", ".svgz",
        ".jxl", ".heic", ".heif", ".avif",
        ".jp2", ".j2k", ".tga", ".psd", ".qoi", ".dds",
        ".ppm", ".pgm", ".pbm", ".pnm", ".xbm", ".xpm",
        ".raw", ".cr2", ".nef", ".arw", ".dng",
        ".orf", ".rw2", ".pef", ".srw", ".raf",
    }

    VIDEO_EXTENSIONS = {
        ".mp4", ".m4v", ".mkv", ".avi", ".mov", ".wmv", ".flv",
        ".webm", ".mpg", ".mpeg", ".mpe", ".m2v", ".mpv",
        ".3gp", ".3g2", ".3gpp", ".3gpp2",
        ".mts", ".m2ts", ".m2t", ".ts", ".vob", ".ogv", ".ogm",
        ".asf", ".f4v", ".rm", ".rmvb", ".divx", ".xvid",
        ".wm", ".wmp", ".amv", ".yuv", ".mxf", ".wtv",
    }

    PLAYLIST_EXTENSIONS = {
        ".m3u", ".m3u8",
    }

    AUDIO_EXTENSIONS = {
        ".wma", ".mp3", ".mp2", ".wav", ".m4a", ".m4b", ".m4r",
        ".aac", ".flac", ".ogg", ".oga", ".opus", ".spx",
        ".alac", ".aiff", ".aif", ".caf", ".wv", ".mpc",
        ".dsf", ".tta", ".dts", ".eac3", ".mid", ".midi",
        ".amr", ".ac3", ".ape", ".mka", ".3ga",
    }

    MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS
    ALL_EXTENSIONS = MEDIA_EXTENSIONS | PLAYLIST_EXTENSIONS

    def __init__(self) -> None:
        self._files: list[Path] = []
        self._current_index: int = -1
        self._directory: Optional[Path] = None

    def clear(self) -> None:
        """Reset directory file list and current selection (e.g. when playing a network stream)."""
        self._files.clear()
        self._current_index = -1
        self._directory = None

    def load_from_file(self, file_path: str | Path) -> None:
        """Load all supported media files from the directory of the given file."""
        try:
            path = Path(file_path).resolve()
            if not path.is_file():
                return
        except OSError:
            return

        self._directory = path.parent
        self._scan_directory()

        # If directory listing failed or omitted the explicitly opened file, keep it accessible
        if path not in self._files and path.suffix.lower() in self.MEDIA_EXTENSIONS:
            self._files.append(path)
            self._files.sort(key=lambda f: f.name.lower())

        # Set current index to the opened file
        try:
            self._current_index = self._files.index(path)
        except ValueError:
            self._current_index = 0 if self._files else -1

    def _scan_directory(self) -> None:
        """Scan the current directory for supported media files."""
        if self._directory is None:
            return

        found: list[Path] = []
        try:
            for f in self._directory.iterdir():
                try:
                    if f.is_file() and f.suffix.lower() in self.MEDIA_EXTENSIONS:
                        found.append(f)
                except OSError:
                    continue
        except OSError:
            pass

        found.sort(key=lambda f: f.name.lower())
        self._files = found

    @property
    def current_file(self) -> Optional[Path]:
        """Return the current file path, or None if no files are loaded."""
        if 0 <= self._current_index < len(self._files):
            return self._files[self._current_index]
        return None

    @property
    def current_index(self) -> int:
        """Return the current file index (0-based)."""
        return self._current_index

    @property
    def file_count(self) -> int:
        """Return total number of media files in the directory."""
        return len(self._files)

    @property
    def has_files(self) -> bool:
        """Return True if there are any files loaded."""
        return len(self._files) > 0

    def next_file(self) -> Optional[Path]:
        """Move to the next file and return its path. Wraps around."""
        if not self._files:
            return None
        self._current_index = (self._current_index + 1) % len(self._files)
        return self.current_file

    def previous_file(self) -> Optional[Path]:
        """Move to the previous file and return its path. Wraps around."""
        if not self._files:
            return None
        self._current_index = (self._current_index - 1) % len(self._files)
        return self.current_file

    def is_image(self, path: Optional[Path] = None) -> bool:
        """Check if the given path (or current file) is an image."""
        p = path or self.current_file
        if p is None:
            return False
        return p.suffix.lower() in self.IMAGE_EXTENSIONS

    def is_video(self, path: Optional[Path] = None) -> bool:
        """Check if the given path (or current file) is a video."""
        p = path or self.current_file
        if p is None:
            return False
        return p.suffix.lower() in self.VIDEO_EXTENSIONS

    def is_audio(self, path: Optional[Path] = None) -> bool:
        """Check if the given path (or current file) is an audio file."""
        p = path or self.current_file
        if p is None:
            return False
        return p.suffix.lower() in self.AUDIO_EXTENSIONS

    def is_playlist(self, path: Optional[Path] = None) -> bool:
        """Check if the given path (or current file) is an M3U/M3U8 playlist."""
        p = path or self.current_file
        if p is None:
            return False
        return p.suffix.lower() in self.PLAYLIST_EXTENSIONS

    def is_playable_media(self, path: Optional[Path] = None) -> bool:
        """Check if the given path is a playable video or audio file."""
        return self.is_video(path) or self.is_audio(path)

    def delete_current(self) -> Optional[Path]:
        """Remove the current file from the list and return the next file to show.

        Note: This only removes from the internal list, not from disk.
        """
        if not (0 <= self._current_index < len(self._files)):
            return None

        self._files.pop(self._current_index)

        if not self._files:
            self._current_index = -1
            return None

        # Adjust index
        if self._current_index >= len(self._files):
            self._current_index = len(self._files) - 1

        return self.current_file

    @staticmethod
    def get_file_filter() -> str:
        """Return a localized file dialog filter string for supported formats."""
        from app.localization import loc

        img_exts = " ".join(f"*{ext}" for ext in sorted(FileManager.IMAGE_EXTENSIONS))
        vid_exts = " ".join(f"*{ext}" for ext in sorted(FileManager.VIDEO_EXTENSIONS))
        aud_exts = " ".join(f"*{ext}" for ext in sorted(FileManager.AUDIO_EXTENSIONS))
        pls_exts = " ".join(f"*{ext}" for ext in sorted(FileManager.PLAYLIST_EXTENSIONS))
        all_exts = f"{img_exts} {vid_exts} {aud_exts} {pls_exts}"

        return (
            f"{loc('filter_all_media')} ({all_exts});;"
            f"{loc('filter_images')} ({img_exts});;"
            f"{loc('filter_videos')} ({vid_exts});;"
            f"{loc('filter_audio')} ({aud_exts});;"
            f"{loc('filter_playlists')} ({pls_exts});;"
            f"{loc('filter_all_files')} (*)"
        )

    def get_file_size_str(self, path: Optional[Path] = None) -> str:
        """Return human-readable file size."""
        p = path or self.current_file
        if p is None:
            return ""
        try:
            size = p.stat().st_size
        except OSError:
            return ""
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != "B" else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
