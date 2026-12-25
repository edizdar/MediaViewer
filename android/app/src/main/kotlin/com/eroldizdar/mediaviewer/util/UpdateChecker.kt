package com.eroldizdar.mediaviewer.util

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.atomic.AtomicBoolean

data class AppUpdateInfo(
    val tagName: String,
    val releaseName: String,
    val changelog: String,
    val downloadUrl: String,
    val isNewer: Boolean,
    val currentVersion: String
)

object UpdateChecker {
    private const val RAW_VERSION_URL = "https://raw.githubusercontent.com/edizdar/MediaViewer/main/version.json"
    private const val REPO_API = "https://api.github.com/repos/edizdar/MediaViewer/releases/latest"
    private const val FALLBACK_RELEASE_PAGE = "https://github.com/edizdar/MediaViewer/releases"

    suspend fun checkForUpdates(currentVersion: String): AppUpdateInfo? = withContext(Dispatchers.IO) {
        // 1. First attempt: Direct Raw version.json (Zero API rate limiting, instant response)
        try {
            val rawInfo = checkFromRaw(currentVersion)
            if (rawInfo != null) {
                return@withContext rawInfo
            }
        } catch (e: Exception) {
            e.printStackTrace()
        }

        // 2. Fallback: GitHub Official Releases API
        try {
            val apiInfo = checkFromApi(currentVersion)
            if (apiInfo != null) {
                return@withContext apiInfo
            }
        } catch (e: Exception) {
            e.printStackTrace()
        }

        null
    }

    private fun checkFromRaw(currentVersion: String): AppUpdateInfo? {
        val url = URL(RAW_VERSION_URL)
        val conn = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 6000
            readTimeout = 6000
            useCaches = false
            setRequestProperty("User-Agent", "MediaViewer-Android-App")
        }
        return try {
            if (conn.responseCode != 200) return null

            val jsonStr = conn.inputStream.bufferedReader().use { it.readText() }
            val json = JSONObject(jsonStr)

            val versionFallback = json.optString("version", "").trim()
            val tagName = json.optString("tag_name", "").trim()
                .ifBlank { if (versionFallback.isNotEmpty()) "v$versionFallback" else "" }
            if (tagName.isBlank()) return null
            val releaseName = json.optString("release_name", "").ifBlank { "Media Viewer $tagName" }
            val changelog = json.optString("changelog", "")
            val downloadUrl = json.optString("download_apk_url", "")
                .ifBlank { json.optString("release_page_url", FALLBACK_RELEASE_PAGE) }
            val isNewer = compareVersions(tagName, currentVersion) > 0

            AppUpdateInfo(
                tagName = tagName,
                releaseName = releaseName,
                changelog = changelog,
                downloadUrl = downloadUrl,
                isNewer = isNewer,
                currentVersion = currentVersion
            )
        } finally {
            try { conn.disconnect() } catch (_: Exception) {}
        }
    }

    private fun checkFromApi(currentVersion: String): AppUpdateInfo? {
        val url = URL(REPO_API)
        val conn = (url.openConnection() as HttpURLConnection).apply {
            connectTimeout = 6000
            readTimeout = 6000
            useCaches = false
            setRequestProperty("User-Agent", "MediaViewer-Android-App")
            setRequestProperty("Accept", "application/vnd.github.v3+json")
        }

        return try {
            if (conn.responseCode != 200) return null

            val jsonStr = conn.inputStream.bufferedReader().use { it.readText() }
            val json = JSONObject(jsonStr)

            val tagName = json.optString("tag_name", "").trim()
            if (tagName.isBlank()) return null
            val name = json.optString("name", "").ifBlank { tagName }
            val body = json.optString("body", "")
            val htmlUrl = json.optString("html_url", FALLBACK_RELEASE_PAGE)

            var downloadUrl = htmlUrl
            val assets = json.optJSONArray("assets")
            if (assets != null) {
                for (i in 0 until assets.length()) {
                    val asset = assets.getJSONObject(i)
                    val assetName = asset.optString("name", "")
                    if (assetName.endsWith(".apk", ignoreCase = true)) {
                        downloadUrl = asset.optString("browser_download_url", htmlUrl)
                        break
                    }
                }
            }

            val isNewer = compareVersions(tagName, currentVersion) > 0

            AppUpdateInfo(
                tagName = tagName,
                releaseName = name,
                changelog = body,
                downloadUrl = downloadUrl,
                isNewer = isNewer,
                currentVersion = currentVersion
            )
        } finally {
            try { conn.disconnect() } catch (_: Exception) {}
        }
    }

    private val isDownloadingApk = AtomicBoolean(false)

    /**
     * Downloads the APK exactly once (guarded against double-clicks and browser 302 double-downloads)
     * into app cache and launches the Android package installer via FileProvider.
     */
    suspend fun downloadAndInstallApk(
        context: Context,
        url: String,
        onProgress: (Int) -> Unit
    ): Boolean {
        if (!isDownloadingApk.compareAndSet(false, true)) {
            return true // Already downloading, ignore duplicate triggers
        }

        return try {
            val apkFile = withContext(Dispatchers.IO) {
                val updatesDir = File(context.cacheDir, "updates").apply { mkdirs() }
                val targetFile = File(updatesDir, "MediaViewer_update.apk")
                if (targetFile.exists()) targetFile.delete()

                var currentUrl = url.trim()
                if (!currentUrl.startsWith("https://", ignoreCase = true)) {
                    return@withContext null
                }
                var redirects = 0
                var conn: HttpURLConnection? = null
                try {
                    while (redirects < 6) {
                        val parsedUrl = URL(currentUrl)
                        if (!parsedUrl.protocol.equals("https", ignoreCase = true)) {
                            return@withContext null
                        }
                        conn = (parsedUrl.openConnection() as HttpURLConnection).apply {
                            connectTimeout = 15_000
                            readTimeout = 30_000
                            instanceFollowRedirects = false
                            setRequestProperty("User-Agent", "MediaViewer-Android-App")
                        }
                        val code = conn.responseCode
                        if (code == HttpURLConnection.HTTP_MOVED_PERM ||
                            code == HttpURLConnection.HTTP_MOVED_TEMP ||
                            code == 303 || code == 307 || code == 308
                        ) {
                            val nextLocation = conn.getHeaderField("Location")
                            conn.disconnect()
                            conn = null
                            if (nextLocation.isNullOrBlank()) return@withContext null
                            currentUrl = URL(parsedUrl, nextLocation).toString()
                            redirects++
                            continue
                        }
                        break
                    }

                    val activeConn = conn ?: return@withContext null
                    if (activeConn.responseCode != HttpURLConnection.HTTP_OK) {
                        activeConn.disconnect()
                        return@withContext null
                    }
                    val contentType = activeConn.contentType?.lowercase() ?: ""
                    if (contentType.startsWith("text/html") || contentType.startsWith("text/plain")) {
                        activeConn.disconnect()
                        return@withContext null
                    }

                    val totalBytes = activeConn.contentLengthLong
                    var downloadedBytes = 0L
                    var lastPercent = -1

                    activeConn.inputStream.use { input ->
                        FileOutputStream(targetFile).use { output ->
                            val buffer = ByteArray(16 * 1024)
                            while (true) {
                                val read = input.read(buffer)
                                if (read == -1) break
                                if (read == 0) continue
                                output.write(buffer, 0, read)
                                downloadedBytes += read
                                if (totalBytes > 0L) {
                                    val pct = ((downloadedBytes * 100L) / totalBytes).toInt().coerceIn(0, 100)
                                    if (pct != lastPercent) {
                                        lastPercent = pct
                                        withContext(Dispatchers.Main) { onProgress(pct) }
                                    }
                                }
                            }
                            output.flush()
                        }
                    }
                    activeConn.disconnect()
                    val isValidApk = targetFile.exists() && targetFile.length() > 100_000L && hasApkZipMagic(targetFile)
                    if (isValidApk) {
                        targetFile
                    } else {
                        if (targetFile.exists()) targetFile.delete()
                        null
                    }
                } catch (e: Exception) {
                    e.printStackTrace()
                    try { conn?.disconnect() } catch (_: Exception) {}
                    if (targetFile.exists()) targetFile.delete()
                    null
                }
            }

            if (apkFile != null) {
                withContext(Dispatchers.Main) {
                    val apkUri = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                        FileProvider.getUriForFile(
                            context,
                            "${context.packageName}.fileprovider",
                            apkFile
                        )
                    } else {
                        Uri.fromFile(apkFile)
                    }
                    val installIntent = Intent(Intent.ACTION_VIEW).apply {
                        setDataAndType(apkUri, "application/vnd.android.package-archive")
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    context.startActivity(installIntent)
                }
                true
            } else {
                false
            }
        } catch (e: Exception) {
            e.printStackTrace()
            false
        } finally {
            isDownloadingApk.set(false)
        }
    }

    fun openDownloadUrl(context: Context, url: String) {
        try {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        } catch (_: Exception) {}
    }

    internal fun hasApkZipMagic(file: File): Boolean {
        return try {
            val header = ByteArray(4)
            val read = file.inputStream().use { it.read(header) }
            read == 4 &&
                header[0] == 0x50.toByte() &&
                header[1] == 0x4B.toByte() &&
                header[2] == 0x03.toByte() &&
                header[3] == 0x04.toByte()
        } catch (_: Exception) {
            false
        }
    }

    fun compareVersions(v1: String, v2: String): Int {
        val clean1 = v1.trim().removePrefix("v").removePrefix("V")
        val clean2 = v2.trim().removePrefix("v").removePrefix("V")
        val core1 = clean1.substringBefore('-').substringBefore('+')
        val core2 = clean2.substringBefore('-').substringBefore('+')
        val pre1 = clean1.substringBefore('+').substringAfter('-', "")
        val pre2 = clean2.substringBefore('+').substringAfter('-', "")

        val parts1 = core1.split(".").mapNotNull { it.trim().toIntOrNull() }
        val parts2 = core2.split(".").mapNotNull { it.trim().toIntOrNull() }
        val maxLen = maxOf(parts1.size, parts2.size)
        for (i in 0 until maxLen) {
            val p1 = parts1.getOrElse(i) { 0 }
            val p2 = parts2.getOrElse(i) { 0 }
            if (p1 != p2) return p1.compareTo(p2)
        }
        // Release (no pre-release suffix) is newer than pre-release of the same core version
        return when {
            pre1.isEmpty() && pre2.isNotEmpty() -> 1
            pre1.isNotEmpty() && pre2.isEmpty() -> -1
            else -> pre1.compareTo(pre2, ignoreCase = true)
        }
    }
}
