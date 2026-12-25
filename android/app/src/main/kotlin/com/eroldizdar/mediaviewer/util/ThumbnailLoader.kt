package com.eroldizdar.mediaviewer.util

import android.content.Context
import android.graphics.Bitmap
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.util.LruCache
import android.util.Size
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext

object ThumbnailLoader {
    private const val TARGET_SIZE = 360
    private val decodeSemaphore = Semaphore(4)

    // In-memory bitmap cache for video thumbnails
    private val memoryCache: LruCache<String, Bitmap> by lazy {
        val maxMemory = (Runtime.getRuntime().maxMemory() / 1024).toInt()
        val cacheSize = (maxMemory / 8).coerceAtLeast(4 * 1024) // 1/8th of memory
        object : LruCache<String, Bitmap>(cacheSize) {
            override fun sizeOf(key: String, bitmap: Bitmap): Int {
                return (bitmap.allocationByteCount / 1024).coerceAtLeast(1)
            }
        }
    }

    suspend fun loadVideoThumbnail(context: Context, uri: Uri): Bitmap? = withContext(Dispatchers.IO) {
        val scheme = uri.scheme?.lowercase()
        if (scheme == "http" || scheme == "https" || scheme == "rtsp" || scheme == "rtmp" || scheme == "udp") {
            return@withContext null
        }

        val cacheKey = uri.toString()
        memoryCache.get(cacheKey)?.takeIf { !it.isRecycled }?.let { return@withContext it }

        val appContext = context.applicationContext
        decodeSemaphore.withPermit {
            currentCoroutineContext().ensureActive()
            memoryCache.get(cacheKey)?.takeIf { !it.isRecycled }?.let { return@withPermit it }

            var bitmap: Bitmap? = null

            // 1. First priority: Hardware-accelerated OS thumbnail (Android 10+)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                try {
                    bitmap = appContext.contentResolver.loadThumbnail(uri, Size(TARGET_SIZE, TARGET_SIZE), null)
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                }
            }

            // 2. Second priority: MediaMetadataRetriever at 1 second offset (skips black 0ms frame)
            if (bitmap == null) {
                currentCoroutineContext().ensureActive()
                val retriever = MediaMetadataRetriever()
                try {
                    retriever.setDataSource(appContext, uri)
                    val durationStr = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
                    val durationMs = durationStr?.toLongOrNull() ?: 0L
                    val targetTimeUs = if (durationMs > 2000L) 1_000_000L else (durationMs * 500L).coerceAtLeast(0L)
                    bitmap = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
                        retriever.getScaledFrameAtTime(
                            targetTimeUs,
                            MediaMetadataRetriever.OPTION_CLOSEST_SYNC,
                            TARGET_SIZE,
                            TARGET_SIZE
                        ) ?: retriever.getScaledFrameAtTime(
                            0L,
                            MediaMetadataRetriever.OPTION_CLOSEST_SYNC,
                            TARGET_SIZE,
                            TARGET_SIZE
                        )
                    } else {
                        val raw = retriever.getFrameAtTime(targetTimeUs, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                            ?: retriever.getFrameAtTime(0L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                        if (raw != null && (raw.width > TARGET_SIZE || raw.height > TARGET_SIZE)) {
                            val scale = minOf(
                                TARGET_SIZE.toFloat() / raw.width.toFloat(),
                                TARGET_SIZE.toFloat() / raw.height.toFloat()
                            )
                            val scaled = Bitmap.createScaledBitmap(
                                raw,
                                maxOf(1, (raw.width * scale).toInt()),
                                maxOf(1, (raw.height * scale).toInt()),
                                true
                            )
                            if (scaled !== raw) raw.recycle()
                            scaled
                        } else {
                            raw
                        }
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                } catch (_: OutOfMemoryError) {
                } finally {
                    try {
                        retriever.release()
                    } catch (_: Exception) {}
                }
            }

            if (bitmap != null && !bitmap.isRecycled) {
                memoryCache.put(cacheKey, bitmap)
            }
            bitmap
        }
    }
}
