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
        if (conn.responseCode != 200) return null

        val jsonStr = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(jsonStr)

        val tagName = json.optString("tag_name", "v" + json.optString("version", ""))
        val releaseName = json.optString("release_name", "Media Viewer $tagName")
        val changelog = json.optString("changelog", "")
        val downloadUrl = json.optString("download_apk_url", json.optString("release_page_url", FALLBACK_RELEASE_PAGE))
        val isNewer = compareVersions(tagName, currentVersion) > 0

        return AppUpdateInfo(
            tagName = tagName,
            releaseName = releaseName,
            changelog = changelog,
            downloadUrl = downloadUrl,
            isNewer = isNewer,
            currentVersion = currentVersion
        )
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

        if (conn.responseCode != 200) return null

        val jsonStr = conn.inputStream.bufferedReader().use { it.readText() }
        val json = JSONObject(jsonStr)

        val tagName = json.optString("tag_name", "")
        val name = json.optString("name", tagName)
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

        return AppUpdateInfo(
            tagName = tagName,
            releaseName = name,
            changelog = body,
            downloadUrl = downloadUrl,
            isNewer = isNewer,
            currentVersion = currentVersion
        )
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

                var currentUrl = url
                var redirects = 0
                var conn: HttpURLConnection? = null
                try {
                    while (redirects < 6) {
                        conn = (URL(currentUrl).openConnection() as HttpURLConnection).apply {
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
                            if (nextLocation.isNullOrBlank()) return@withContext null
                            currentUrl = nextLocation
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

                    val totalBytes = activeConn.contentLengthLong
                    var downloadedBytes = 0L
                    var lastPercent = -1

                    activeConn.inputStream.use { input ->
                        FileOutputStream(targetFile).use { output ->
                            val buffer = ByteArray(16 * 1024)
                            while (true) {
                                val read = input.read(buffer)
                                if (read <= 0) break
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
                    if (targetFile.exists() && targetFile.length() > 100_000L) targetFile else null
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

    fun compareVersions(v1: String, v2: String): Int {
        val parts1 = v1.removePrefix("v").removePrefix("V").split(".").mapNotNull { it.filter { c -> c.isDigit() }.toIntOrNull() }
        val parts2 = v2.removePrefix("v").removePrefix("V").split(".").mapNotNull { it.filter { c -> c.isDigit() }.toIntOrNull() }
        val maxLen = maxOf(parts1.size, parts2.size)
        for (i in 0 until maxLen) {
            val p1 = parts1.getOrElse(i) { 0 }
            val p2 = parts2.getOrElse(i) { 0 }
            if (p1 != p2) return p1.compareTo(p2)
        }
        return 0
    }
}
