package com.eroldizdar.mediaviewer.util

import android.content.ContentValues
import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileInputStream
import java.nio.ByteBuffer

object VideoTrimmer {

    private const val MIN_BUFFER_SIZE = 2 * 1024 * 1024
    private const val MAX_BUFFER_SIZE = 16 * 1024 * 1024

    private fun sanitizeBaseName(originalName: String): String {
        val lastSeg = originalName.substringAfterLast('/').substringAfterLast('\\')
        val withoutExt = lastSeg.substringBeforeLast('.')
        return withoutExt
            .replace("..", "")
            .replace(Regex("[:*?\"<>|\\u0000]"), "_")
            .trim()
            .ifBlank { "video" }
    }

    suspend fun trimVideo(
        context: Context,
        inputUri: Uri,
        startMs: Long,
        endMs: Long,
        originalName: String
    ): Uri? = withContext(Dispatchers.IO) {
        if (startMs < 0L || endMs <= startMs) return@withContext null

        val appContext = context.applicationContext
        val baseName = sanitizeBaseName(originalName)
        val outputName = "${baseName}_trim_${System.currentTimeMillis()}.mp4"
        val tempFile = File(appContext.cacheDir, outputName)

        val extractor = MediaExtractor()
        var muxer: MediaMuxer? = null
        var muxerStarted = false

        try {
            extractor.setDataSource(appContext, inputUri, null)
            val trackCount = extractor.trackCount
            muxer = MediaMuxer(tempFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)

            val trackMap = mutableMapOf<Int, Int>()
            var maxInputSize = MIN_BUFFER_SIZE
            for (i in 0 until trackCount) {
                val format = extractor.getTrackFormat(i)
                val mime = format.getString(MediaFormat.KEY_MIME) ?: ""
                if (mime.startsWith("video/") || mime.startsWith("audio/")) {
                    try {
                        val muxerTrack = muxer.addTrack(format)
                        if (mime.startsWith("video/") && format.containsKey(MediaFormat.KEY_ROTATION)) {
                            try {
                                muxer.setOrientationHint(format.getInteger(MediaFormat.KEY_ROTATION))
                            } catch (_: Exception) {}
                        }
                        if (format.containsKey(MediaFormat.KEY_MAX_INPUT_SIZE)) {
                            try {
                                val trackMax = format.getInteger(MediaFormat.KEY_MAX_INPUT_SIZE)
                                if (trackMax > maxInputSize) maxInputSize = trackMax
                            } catch (_: Exception) {}
                        }
                        extractor.selectTrack(i)
                        trackMap[i] = muxerTrack
                    } catch (_: Exception) {
                        // Skip tracks whose codec is unsupported by MP4 MediaMuxer (e.g. AC3/DTS)
                    }
                }
            }

            if (trackMap.isEmpty()) {
                return@withContext null
            }

            muxer.start()
            muxerStarted = true

            val startUs = startMs * 1000L
            val endUs = endMs * 1000L

            extractor.seekTo(startUs, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)

            val bufferSize = maxInputSize.coerceIn(MIN_BUFFER_SIZE, MAX_BUFFER_SIZE)
            val buffer = ByteBuffer.allocate(bufferSize)
            val bufferInfo = MediaCodec.BufferInfo()
            var firstSampleTimeUs = -1L
            var samplesWritten = 0

            while (true) {
                val trackIndex = extractor.sampleTrackIndex
                if (trackIndex < 0) break

                val sampleTime = extractor.sampleTime
                if (sampleTime < 0L || sampleTime > endUs) break

                bufferInfo.offset = 0
                bufferInfo.size = extractor.readSampleData(buffer, 0)
                if (bufferInfo.size < 0) break

                val muxerTrack = trackMap[trackIndex]
                if (muxerTrack != null) {
                    if (firstSampleTimeUs < 0L) {
                        firstSampleTimeUs = sampleTime
                    }
                    bufferInfo.presentationTimeUs = (sampleTime - firstSampleTimeUs).coerceAtLeast(0L)
                    bufferInfo.flags = if ((extractor.sampleFlags and MediaExtractor.SAMPLE_FLAG_SYNC) != 0) {
                        MediaCodec.BUFFER_FLAG_KEY_FRAME
                    } else {
                        0
                    }
                    muxer.writeSampleData(muxerTrack, buffer, bufferInfo)
                    samplesWritten++
                }

                if (!extractor.advance()) break
            }

            if (samplesWritten == 0) {
                return@withContext null
            }

            muxer.stop()
            muxerStarted = false
            muxer.release()
            muxer = null
            extractor.release()

            // Save to Public Movies/MediaViewer folder
            return@withContext saveVideoToPublicStorage(appContext, tempFile, outputName)
        } catch (e: Exception) {
            e.printStackTrace()
            null
        } finally {
            try {
                if (muxerStarted) {
                    muxer?.stop()
                }
            } catch (_: Exception) {}
            try {
                muxer?.release()
            } catch (_: Exception) {}
            try {
                extractor.release()
            } catch (_: Exception) {}
            if (tempFile.exists()) {
                tempFile.delete()
            }
        }
    }

    private fun saveVideoToPublicStorage(context: Context, tempFile: File, fileName: String): Uri? {
        if (!tempFile.exists() || tempFile.length() <= 0L) return null

        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val contentValues = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                    put(MediaStore.MediaColumns.MIME_TYPE, "video/mp4")
                    put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_MOVIES}/MediaViewer")
                    put(MediaStore.MediaColumns.IS_PENDING, 1)
                }

                val uri = context.contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, contentValues)
                if (uri != null) {
                    try {
                        context.contentResolver.openOutputStream(uri)?.use { out ->
                            FileInputStream(tempFile).use { input ->
                                input.copyTo(out)
                            }
                            out.flush()
                        } ?: throw IllegalStateException("Cannot open MediaStore output stream")

                        val doneValues = ContentValues().apply {
                            put(MediaStore.MediaColumns.IS_PENDING, 0)
                        }
                        context.contentResolver.update(uri, doneValues, null, null)
                        return uri
                    } catch (e: Exception) {
                        try {
                            context.contentResolver.delete(uri, null, null)
                        } catch (_: Exception) {}
                        throw e
                    }
                }
                null
            } else {
                @Suppress("DEPRECATION")
                val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), "MediaViewer")
                if (!dir.exists()) dir.mkdirs()
                val dest = File(dir, fileName)
                try {
                    tempFile.copyTo(dest, overwrite = true)
                    MediaScannerConnection.scanFile(
                        context,
                        arrayOf(dest.absolutePath),
                        arrayOf("video/mp4"),
                        null
                    )
                    Uri.fromFile(dest)
                } catch (e: Exception) {
                    if (dest.exists()) dest.delete()
                    throw e
                }
            }
        } catch (e: Exception) {
            e.printStackTrace()
            null
        }
    }
}
