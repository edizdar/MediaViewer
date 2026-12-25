package com.eroldizdar.mediaviewer.util

import android.content.Context
import android.net.Uri
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.BufferedReader
import java.io.File
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

object M3uParser {

    private const val MAX_PLAYLIST_BYTES = 10 * 1024 * 1024 // 10 MB cap against OOM
    private const val MAX_PLAYLIST_LINES = 50_000
    private val GROUP_REGEX = "group-title=\"([^\"]+)\"".toRegex(RegexOption.IGNORE_CASE)
    private val LOGO_REGEX = "tvg-logo=\"([^\"]+)\"".toRegex(RegexOption.IGNORE_CASE)
    private val AUDIO_EXTENSIONS = setOf(".mp3", ".aac", ".ogg", ".oga", ".opus", ".flac", ".m4a", ".wav")

    data class M3uEntry(
        val title: String,
        val url: String,
        val group: String? = null,
        val logo: String? = null
    ) {
        fun toMediaItem(index: Int): MediaItem {
            val cleanPath = url.substringBefore('?').substringBefore('#').lowercase()
            val isAudio = AUDIO_EXTENSIONS.any { cleanPath.endsWith(it) }
            return MediaItem(
                id = (url.hashCode() + index).toLong(),
                uriString = url,
                name = title.ifBlank { "Kanal ${index + 1}" },
                mimeType = when {
                    url.startsWith("rtsp://", ignoreCase = true) -> "video/rtsp"
                    cleanPath.endsWith(".m3u8") -> "application/x-mpegurl"
                    cleanPath.endsWith(".mpd") -> "application/dash+xml"
                    isAudio -> when {
                        cleanPath.endsWith(".ogg") || cleanPath.endsWith(".oga") -> "audio/ogg"
                        cleanPath.endsWith(".opus") -> "audio/opus"
                        cleanPath.endsWith(".flac") -> "audio/flac"
                        cleanPath.endsWith(".m4a") -> "audio/mp4"
                        cleanPath.endsWith(".wav") -> "audio/wav"
                        cleanPath.endsWith(".aac") -> "audio/aac"
                        else -> "audio/mpeg"
                    }
                    else -> "video/mp4"
                },
                mediaType = if (isAudio) MediaType.AUDIO else MediaType.VIDEO,
                path = url
            )
        }
    }

    private fun isHlsManifestDirective(line: String): Boolean {
        return line.startsWith("#EXT-X-STREAM-INF", ignoreCase = true) ||
            line.startsWith("#EXT-X-TARGETDURATION", ignoreCase = true) ||
            line.startsWith("#EXT-X-MEDIA-SEQUENCE", ignoreCase = true) ||
            line.startsWith("#EXT-X-BYTERANGE", ignoreCase = true) ||
            line.startsWith("#EXT-X-MAP", ignoreCase = true) ||
            line.startsWith("#EXT-X-PLAYLIST-TYPE", ignoreCase = true)
    }

    /**
     * Determines whether the given text or file is an IPTV multi-channel playlist
     * or a direct HLS segment/master manifest.
     */
    fun isChannelPlaylist(content: String): Boolean {
        val cleaned = content.removePrefix("\uFEFF")
        val lines = cleaned.lines()
        if (lines.any { isHlsManifestDirective(it.trim()) }) {
            return false
        }
        val extInfCount = lines.count { it.trim().startsWith("#EXTINF", ignoreCase = true) }
        return extInfCount >= 1
    }

    suspend fun parseFromUri(context: Context, uri: Uri): List<MediaItem> = withContext(Dispatchers.IO) {
        val lines = mutableListOf<String>()
        try {
            val scheme = uri.scheme?.lowercase()
            if (scheme == "http" || scheme == "https") {
                var currentUrl = uri.toString()
                var redirects = 0
                var conn: HttpURLConnection? = null
                try {
                    while (redirects < 5) {
                        val parsedUrl = URL(currentUrl)
                        val proto = parsedUrl.protocol.lowercase()
                        if (proto != "http" && proto != "https") break
                        conn = (parsedUrl.openConnection() as HttpURLConnection).apply {
                            connectTimeout = 12000
                            readTimeout = 12000
                            setRequestProperty(
                                "User-Agent",
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 MediaViewer/${com.eroldizdar.mediaviewer.BuildConfig.VERSION_NAME}"
                            )
                            instanceFollowRedirects = false
                        }
                        val code = conn.responseCode
                        if (code == HttpURLConnection.HTTP_MOVED_PERM ||
                            code == HttpURLConnection.HTTP_MOVED_TEMP ||
                            code == HttpURLConnection.HTTP_SEE_OTHER ||
                            code == 307 || code == 308
                        ) {
                            val newUrl = conn.getHeaderField("Location")
                            conn.disconnect()
                            conn = null
                            if (!newUrl.isNullOrBlank()) {
                                currentUrl = URL(parsedUrl, newUrl).toString()
                                redirects++
                                continue
                            }
                            break
                        }
                        if (code in 200..299) {
                            conn.inputStream.use { s ->
                                readBoundedLines(s, lines)
                            }
                        }
                        break
                    }
                } finally {
                    try { conn?.disconnect() } catch (_: Exception) {}
                }
            } else {
                val inputStream = try {
                    context.contentResolver.openInputStream(uri)
                } catch (_: Exception) {
                    null
                } ?: if (scheme == "file" && !uri.path.isNullOrEmpty()) {
                    File(uri.path!!).takeIf { it.exists() }?.inputStream()
                } else {
                    null
                }
                inputStream?.use { stream ->
                    readBoundedLines(stream, lines)
                }
            }
        } catch (e: Exception) {
            e.printStackTrace()
        }

        parseLines(lines)
    }

    private fun readBoundedLines(stream: java.io.InputStream, target: MutableList<String>) {
        var totalChars = 0
        BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { reader ->
            while (target.size < MAX_PLAYLIST_LINES && totalChars < MAX_PLAYLIST_BYTES) {
                val line = reader.readLine() ?: break
                totalChars += line.length + 1
                target.add(line)
            }
        }
    }

    internal fun parseExtInfTitle(line: String, fallbackIndex: Int): String {
        var inQuotes = false
        var commaIndex = -1
        for (i in line.indices) {
            val ch = line[i]
            if (ch == '"') {
                inQuotes = !inQuotes
            } else if (ch == ',' && !inQuotes) {
                commaIndex = i
                break
            }
        }
        if (commaIndex == -1) {
            commaIndex = line.lastIndexOf(',')
        }
        return if (commaIndex != -1 && commaIndex < line.length - 1) {
            line.substring(commaIndex + 1).trim().ifBlank { "Kanal $fallbackIndex" }
        } else {
            "Kanal $fallbackIndex"
        }
    }

    fun parseLines(lines: List<String>): List<MediaItem> {
        // Reject HLS master/media segment manifests so ExoPlayer plays the .m3u8 URL directly
        for (idx in lines.indices) {
            val trimmed = (if (idx == 0) lines[idx].removePrefix("\uFEFF") else lines[idx]).trim()
            if (isHlsManifestDirective(trimmed)) {
                return emptyList()
            }
        }

        val entries = mutableListOf<M3uEntry>()
        var pendingTitle: String? = null
        var pendingGroup: String? = null
        var pendingLogo: String? = null

        for (idx in lines.indices) {
            val rawLine = if (idx == 0) lines[idx].removePrefix("\uFEFF") else lines[idx]
            val line = rawLine.trim()
            if (line.isEmpty()) continue

            if (line.startsWith("#EXTINF:", ignoreCase = true)) {
                // Parse #EXTINF:-1 tvg-logo="url" group-title="Group",Channel Name
                pendingTitle = parseExtInfTitle(line, entries.size + 1)

                // Extract group-title if present
                pendingGroup = GROUP_REGEX.find(line)?.groupValues?.get(1)

                // Extract tvg-logo if present
                pendingLogo = LOGO_REGEX.find(line)?.groupValues?.get(1)
            } else if (!line.startsWith("#")) {
                // Stream URL or file path line
                val isNetworkStream = line.startsWith("http://", ignoreCase = true) ||
                    line.startsWith("https://", ignoreCase = true) ||
                    line.startsWith("rtsp://", ignoreCase = true) ||
                    line.startsWith("rtmp://", ignoreCase = true) ||
                    line.startsWith("udp://", ignoreCase = true)

                val finalUrl = if (isNetworkStream || line.startsWith("content://") || line.startsWith("file://")) {
                    line
                } else if (line.startsWith("/")) {
                    "file://$line"
                } else {
                    line
                }

                val title = pendingTitle ?: (if (isNetworkStream) "Kanal ${entries.size + 1}" else line.substringAfterLast('/').substringAfterLast('\\'))
                entries.add(
                    M3uEntry(
                        title = title,
                        url = finalUrl,
                        group = pendingGroup,
                        logo = pendingLogo
                    )
                )
                pendingTitle = null
                pendingGroup = null
                pendingLogo = null
            }
        }

        return entries.mapIndexed { idx, entry -> entry.toMediaItem(idx) }
    }
}
