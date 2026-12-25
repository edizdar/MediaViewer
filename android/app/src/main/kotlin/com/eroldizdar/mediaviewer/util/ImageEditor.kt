package com.eroldizdar.mediaviewer.util

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Matrix
import android.graphics.Paint
import android.media.ExifInterface
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream

object ImageEditor {

    private const val MAX_UPSCALE_DIMENSION = 4096
    private const val MAX_UPSCALE_PIXELS = 16_777_216L // 16 MP (~64 MB ARGB_8888)
    private const val MAX_FALLBACK_READ_BYTES = 64 * 1024 * 1024

    private fun openStream(context: Context, uri: Uri): InputStream? {
        return try {
            context.contentResolver.openInputStream(uri)
        } catch (_: Exception) {
            null
        } ?: if (uri.scheme == "file" && !uri.path.isNullOrEmpty()) {
            try {
                File(uri.path!!).takeIf { it.exists() }?.inputStream()
            } catch (_: Exception) {
                null
            }
        } else {
            null
        }
    }

    private fun readBoundedBytes(stream: InputStream, maxBytes: Int): ByteArray? {
        val out = ByteArrayOutputStream()
        val buf = ByteArray(16 * 1024)
        var total = 0
        while (true) {
            val read = stream.read(buf)
            if (read == -1) break
            total += read
            if (total > maxBytes) return null
            out.write(buf, 0, read)
        }
        return out.toByteArray()
    }

    private fun applyExifOrientation(bitmap: Bitmap, orientation: Int): Bitmap {
        val matrix = Matrix()
        when (orientation) {
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> matrix.setScale(-1f, 1f)
            ExifInterface.ORIENTATION_ROTATE_180 -> matrix.setRotate(180f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> {
                matrix.setRotate(180f)
                matrix.postScale(-1f, 1f)
            }
            ExifInterface.ORIENTATION_TRANSPOSE -> {
                matrix.setRotate(90f)
                matrix.postScale(-1f, 1f)
            }
            ExifInterface.ORIENTATION_ROTATE_90 -> matrix.setRotate(90f)
            ExifInterface.ORIENTATION_TRANSVERSE -> {
                matrix.setRotate(-90f)
                matrix.postScale(-1f, 1f)
            }
            ExifInterface.ORIENTATION_ROTATE_270 -> matrix.setRotate(270f)
            else -> return bitmap
        }
        return try {
            val oriented = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
            if (oriented !== bitmap) bitmap.recycle()
            oriented
        } catch (_: Exception) {
            bitmap
        } catch (_: OutOfMemoryError) {
            bitmap
        }
    }

    suspend fun loadBitmapFromUri(context: Context, uri: Uri, maxDimension: Int = 2048): Bitmap? = withContext(Dispatchers.IO) {
        val appContext = context.applicationContext
        val safeMaxDim = maxDimension.coerceAtLeast(1)
        try {
            val boundsOptions = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            openStream(appContext, uri)?.use { stream ->
                BitmapFactory.decodeStream(stream, null, boundsOptions)
            }

            if (boundsOptions.outWidth > 0 && boundsOptions.outHeight > 0) {
                var sampleSize = 1
                while (boundsOptions.outWidth / sampleSize > safeMaxDim || boundsOptions.outHeight / sampleSize > safeMaxDim) {
                    sampleSize *= 2
                }

                val decodeOptions = BitmapFactory.Options().apply {
                    inSampleSize = sampleSize
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                }
                val decoded = openStream(appContext, uri)?.use { stream ->
                    BitmapFactory.decodeStream(stream, null, decodeOptions)
                } ?: return@withContext null

                val orientation = try {
                    openStream(appContext, uri)?.use { stream ->
                        ExifInterface(stream).getAttributeInt(
                            ExifInterface.TAG_ORIENTATION,
                            ExifInterface.ORIENTATION_NORMAL
                        )
                    } ?: ExifInterface.ORIENTATION_NORMAL
                } catch (_: Exception) {
                    ExifInterface.ORIENTATION_NORMAL
                }

                return@withContext applyExifOrientation(decoded, orientation)
            }

            // Fallback for formats BitmapFactory doesn't decode natively (e.g., baseline TIFF)
            val bytes = openStream(appContext, uri)?.use { stream ->
                readBoundedBytes(stream, MAX_FALLBACK_READ_BYTES)
            } ?: return@withContext null
            if (bytes.isEmpty()) return@withContext null

            val tiffBmp = TiffDecoder.decodeTiff(bytes) ?: return@withContext null
            if (tiffBmp.width > safeMaxDim || tiffBmp.height > safeMaxDim) {
                val scale = minOf(
                    safeMaxDim.toFloat() / tiffBmp.width.toFloat(),
                    safeMaxDim.toFloat() / tiffBmp.height.toFloat()
                )
                val scaled = Bitmap.createScaledBitmap(
                    tiffBmp,
                    maxOf(1, (tiffBmp.width * scale).toInt()),
                    maxOf(1, (tiffBmp.height * scale).toInt()),
                    true
                )
                if (scaled !== tiffBmp) tiffBmp.recycle()
                return@withContext scaled
            }
            return@withContext tiffBmp
        } catch (e: Exception) {
            e.printStackTrace()
        } catch (_: OutOfMemoryError) {
        }
        null
    }

    suspend fun rotateBitmap(bitmap: Bitmap, degrees: Float): Bitmap = withContext(Dispatchers.Default) {
        val matrix = Matrix().apply { postRotate(degrees) }
        Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    suspend fun flipBitmap(bitmap: Bitmap, horizontal: Boolean): Bitmap = withContext(Dispatchers.Default) {
        val matrix = Matrix().apply {
            if (horizontal) postScale(-1f, 1f) else postScale(1f, -1f)
        }
        Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    suspend fun cropBitmap(bitmap: Bitmap, x: Int, y: Int, width: Int, height: Int): Bitmap = withContext(Dispatchers.Default) {
        if (bitmap.width <= 0 || bitmap.height <= 0) return@withContext bitmap
        val safeX = x.coerceIn(0, bitmap.width - 1)
        val safeY = y.coerceIn(0, bitmap.height - 1)
        val safeW = width.coerceIn(1, bitmap.width - safeX)
        val safeH = height.coerceIn(1, bitmap.height - safeY)
        Bitmap.createBitmap(bitmap, safeX, safeY, safeW, safeH)
    }

    suspend fun adjustBitmap(
        source: Bitmap,
        brightness: Float, // -100 to 100
        contrast: Float,   // 0.5 to 2.0 (1.0 = normal)
        saturation: Float  // 0.0 to 2.0 (1.0 = normal)
    ): Bitmap = withContext(Dispatchers.Default) {
        val result = Bitmap.createBitmap(source.width, source.height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(result)
        val paint = Paint()

        // Saturation matrix
        val satMatrix = ColorMatrix().apply { setSaturation(saturation) }

        // Contrast and brightness matrix
        val t = (1.0f - contrast) / 2.0f * 255.0f
        val scale = contrast
        val cbMatrix = ColorMatrix(
            floatArrayOf(
                scale, 0f, 0f, 0f, t + brightness,
                0f, scale, 0f, 0f, t + brightness,
                0f, 0f, scale, 0f, t + brightness,
                0f, 0f, 0f, 1f, 0f
            )
        )

        // Combine
        val finalMatrix = ColorMatrix().apply {
            postConcat(satMatrix)
            postConcat(cbMatrix)
        }

        paint.colorFilter = ColorMatrixColorFilter(finalMatrix)
        canvas.drawBitmap(source, 0f, 0f, paint)
        result
    }

    // Smart HD Upscale (Lanczos / Bicubic + Edge Sharpening matching Desktop algorithm)
    suspend fun smartHdUpscale(source: Bitmap, scaleFactor: Int = 2): Bitmap = withContext(Dispatchers.Default) {
        val factor = scaleFactor.coerceIn(1, 4)
        var newW = source.width.toLong() * factor
        var newH = source.height.toLong() * factor

        // Cap output dimensions & total pixels to prevent OutOfMemoryError on high-res sources
        if (newW > MAX_UPSCALE_DIMENSION || newH > MAX_UPSCALE_DIMENSION) {
            val dimScale = minOf(
                MAX_UPSCALE_DIMENSION.toDouble() / newW.toDouble(),
                MAX_UPSCALE_DIMENSION.toDouble() / newH.toDouble()
            )
            newW = maxOf(1L, (newW * dimScale).toLong())
            newH = maxOf(1L, (newH * dimScale).toLong())
        }
        val pixels = newW * newH
        if (pixels > MAX_UPSCALE_PIXELS) {
            val pxScale = kotlin.math.sqrt(MAX_UPSCALE_PIXELS.toDouble() / pixels.toDouble())
            newW = maxOf(1L, (newW * pxScale).toLong())
            newH = maxOf(1L, (newH * pxScale).toLong())
        }

        val targetW = newW.toInt()
        val targetH = newH.toInt()

        // 1. High quality bicubic scaling
        val scaled = Bitmap.createScaledBitmap(source, targetW, targetH, true)

        // 2. Unsharp Mask Edge Sharpening
        val result = try {
            val out = Bitmap.createBitmap(targetW, targetH, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(out)
            val paint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)

            // Subtle sharpen matrix
            val sharpenMatrix = ColorMatrix(
                floatArrayOf(
                    1.35f, -0.1f, -0.1f, 0f, 0f,
                    -0.1f, 1.35f, -0.1f, 0f, 0f,
                    -0.1f, -0.1f, 1.35f, 0f, 0f,
                    0f, 0f, 0f, 1f, 0f
                )
            )
            paint.colorFilter = ColorMatrixColorFilter(sharpenMatrix)
            canvas.drawBitmap(scaled, 0f, 0f, paint)
            out
        } finally {
            if (scaled !== source) {
                scaled.recycle()
            }
        }
        result
    }

    private fun sanitizeBaseName(originalName: String): String {
        val lastSeg = originalName.substringAfterLast('/').substringAfterLast('\\')
        val withoutExt = lastSeg.substringBeforeLast('.')
        return withoutExt
            .replace("..", "")
            .replace(Regex("[:*?\"<>|\\u0000]"), "_")
            .trim()
            .ifBlank { "image" }
    }

    suspend fun saveBitmap(
        context: Context,
        bitmap: Bitmap,
        originalName: String,
        suffix: String = "_edited"
    ): Uri? = withContext(Dispatchers.IO) {
        val appContext = context.applicationContext
        val baseName = sanitizeBaseName(originalName)
        val safeSuffix = suffix.replace(Regex("[/\\\\:*?\"<>|\\u0000]"), "_")
        val fileName = "${baseName}${safeSuffix}_${System.currentTimeMillis()}.jpg"

        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val contentValues = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                    put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg")
                    put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/MediaViewer")
                    put(MediaStore.MediaColumns.IS_PENDING, 1)
                }

                val uri = appContext.contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, contentValues)
                if (uri != null) {
                    try {
                        val compressed = appContext.contentResolver.openOutputStream(uri)?.use { stream ->
                            bitmap.compress(Bitmap.CompressFormat.JPEG, 95, stream)
                        } ?: false
                        if (!compressed) {
                            throw IllegalStateException("Failed to compress bitmap to MediaStore stream")
                        }
                        val doneValues = ContentValues().apply {
                            put(MediaStore.MediaColumns.IS_PENDING, 0)
                        }
                        appContext.contentResolver.update(uri, doneValues, null, null)
                        return@withContext uri
                    } catch (e: Exception) {
                        try {
                            appContext.contentResolver.delete(uri, null, null)
                        } catch (_: Exception) {}
                        throw e
                    }
                }
            } else {
                @Suppress("DEPRECATION")
                val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES), "MediaViewer")
                if (!dir.exists()) dir.mkdirs()
                val file = File(dir, fileName)
                try {
                    val compressed = FileOutputStream(file).use { stream ->
                        bitmap.compress(Bitmap.CompressFormat.JPEG, 95, stream)
                    }
                    if (!compressed) {
                        if (file.exists()) file.delete()
                        return@withContext null
                    }
                    MediaScannerConnection.scanFile(
                        appContext,
                        arrayOf(file.absolutePath),
                        arrayOf("image/jpeg"),
                        null
                    )
                    return@withContext Uri.fromFile(file)
                } catch (e: Exception) {
                    if (file.exists()) file.delete()
                    throw e
                }
            }
        } catch (e: Exception) {
            e.printStackTrace()
        }
        null
    }
}
