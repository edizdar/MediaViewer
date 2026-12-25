package com.eroldizdar.mediaviewer.util

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.drawable.BitmapDrawable
import coil.ImageLoader
import coil.decode.DecodeResult
import coil.decode.Decoder
import coil.fetch.SourceResult
import coil.request.Options
import coil.size.pxOrElse
import java.io.ByteArrayOutputStream

/**
 * Pure-Kotlin Coil Decoder for baseline TIFF (.tif / .tiff) images.
 * Supports Little-Endian (II) and Big-Endian (MM), 8/16-bit Grayscale / RGB / RGBA / CMYK,
 * uncompressed (1), PackBits (32773), and LZW (5) strip compression with PlanarConfiguration=1
 * and Predictor=1 or Predictor=2 (horizontal differencing). Rejects unsupported variants cleanly by returning null.
 */
class TiffDecoder(
    private val source: SourceResult,
    private val options: Options
) : Decoder {

    override suspend fun decode(): DecodeResult? {
        return try {
            val buffered = source.source.source()
            if (!buffered.request(8)) return null
            val bytes = readBoundedPeek(buffered, MAX_INPUT_BYTES) ?: return null
            val fullBitmap = decodeTiff(bytes) ?: return null

            val targetW = options.size.width.pxOrElse { fullBitmap.width }
            val targetH = options.size.height.pxOrElse { fullBitmap.height }
            val isSampled: Boolean
            val outBitmap: Bitmap
            if (targetW > 0 && targetH > 0 && (fullBitmap.width > targetW || fullBitmap.height > targetH)) {
                val scale = minOf(
                    targetW.toFloat() / fullBitmap.width.toFloat(),
                    targetH.toFloat() / fullBitmap.height.toFloat()
                )
                val sw = maxOf(1, (fullBitmap.width * scale).toInt())
                val sh = maxOf(1, (fullBitmap.height * scale).toInt())
                outBitmap = Bitmap.createScaledBitmap(fullBitmap, sw, sh, true)
                if (outBitmap !== fullBitmap) fullBitmap.recycle()
                isSampled = true
            } else {
                outBitmap = fullBitmap
                isSampled = false
            }

            DecodeResult(
                drawable = BitmapDrawable(options.context.resources, outBitmap),
                isSampled = isSampled
            )
        } catch (_: OutOfMemoryError) {
            null
        } catch (_: Exception) {
            null
        }
    }

    private fun readBoundedPeek(buffered: okio.BufferedSource, maxBytes: Long): ByteArray? {
        val peek = buffered.peek()
        val out = ByteArrayOutputStream()
        val chunk = ByteArray(16 * 1024)
        var total = 0L
        while (true) {
            val read = peek.read(chunk)
            if (read == -1) break
            total += read
            if (total > maxBytes) return null
            out.write(chunk, 0, read)
        }
        return out.toByteArray()
    }

    class Factory : Decoder.Factory {
        override fun create(
            result: SourceResult,
            options: Options,
            imageLoader: ImageLoader
        ): Decoder? {
            val mime = result.mimeType?.lowercase()
            if (mime == "image/tiff" || mime == "image/tif") {
                return TiffDecoder(result, options)
            }
            try {
                val buf = result.source.source()
                if (buf.request(4)) {
                    val peek = buf.peek()
                    val b0 = peek.readByte().toInt() and 0xFF
                    val b1 = peek.readByte().toInt() and 0xFF
                    val b2 = peek.readByte().toInt() and 0xFF
                    val b3 = peek.readByte().toInt() and 0xFF
                    val isLe = b0 == 0x49 && b1 == 0x49 && b2 == 0x2A && b3 == 0x00
                    val isBe = b0 == 0x4D && b1 == 0x4D && b2 == 0x00 && b3 == 0x2A
                    if (isLe || isBe) {
                        return TiffDecoder(result, options)
                    }
                }
            } catch (_: Exception) {
                return null
            }
            return null
        }
    }

    companion object {
        private const val TAG_IMAGE_WIDTH = 256
        private const val TAG_IMAGE_LENGTH = 257
        private const val TAG_BITS_PER_SAMPLE = 258
        private const val TAG_COMPRESSION = 259
        private const val TAG_PHOTOMETRIC = 262
        private const val TAG_STRIP_OFFSETS = 273
        private const val TAG_SAMPLES_PER_PIXEL = 277
        private const val TAG_ROWS_PER_STRIP = 278
        private const val TAG_STRIP_BYTE_COUNTS = 279
        private const val TAG_PLANAR_CONFIG = 284
        private const val TAG_PREDICTOR = 317

        private const val MAX_DIMENSION = 8192
        private const val MAX_PIXELS = 16_777_216L // 16 MP cap (~64 MB ARGB_8888 bitmap)
        private const val MAX_INPUT_BYTES = 64L * 1024L * 1024L
        private const val MAX_DECODED_BYTES = 64L * 1024L * 1024L // 64 MB cap against bombs/OOM

        fun decodeTiff(data: ByteArray): Bitmap? {
            if (data.size < 8) return null
            val le = when {
                data[0] == 0x49.toByte() && data[1] == 0x49.toByte() -> true
                data[0] == 0x4D.toByte() && data[1] == 0x4D.toByte() -> false
                else -> return null
            }
            val magic = readU16(data, 2, le)
            if (magic != 42) return null
            val ifdOffsetLong = readU32(data, 4, le)
            if (ifdOffsetLong <= 0L || ifdOffsetLong + 2L > data.size.toLong()) return null
            val ifdOffset = ifdOffsetLong.toInt()

            val entryCount = readU16(data, ifdOffset, le)
            var width = 0
            var height = 0
            var compression = 1
            var photometric = 2
            var samplesPerPixel = 1
            var rowsPerStrip = 0
            var planarConfig = 1
            var predictor = 1
            var bitsPerSample = intArrayOf(8)
            var stripOffsets = IntArray(0)
            var stripByteCounts = IntArray(0)

            for (i in 0 until entryCount) {
                val pos = ifdOffset + 2 + i * 12
                if (pos + 12 > data.size) break
                val tag = readU16(data, pos, le)
                val type = readU16(data, pos + 2, le)
                val countLong = readU32(data, pos + 4, le)
                if (countLong > Int.MAX_VALUE.toLong()) continue
                val count = countLong.toInt()
                when (tag) {
                    TAG_IMAGE_WIDTH -> width = readSingleInt(data, pos + 8, type, le)
                    TAG_IMAGE_LENGTH -> height = readSingleInt(data, pos + 8, type, le)
                    TAG_BITS_PER_SAMPLE -> bitsPerSample = readIntArray(data, pos + 8, type, count, le)
                    TAG_COMPRESSION -> compression = readSingleInt(data, pos + 8, type, le)
                    TAG_PHOTOMETRIC -> photometric = readSingleInt(data, pos + 8, type, le)
                    TAG_SAMPLES_PER_PIXEL -> samplesPerPixel = readSingleInt(data, pos + 8, type, le)
                    TAG_ROWS_PER_STRIP -> rowsPerStrip = readSingleInt(data, pos + 8, type, le)
                    TAG_STRIP_OFFSETS -> stripOffsets = readIntArray(data, pos + 8, type, count, le)
                    TAG_STRIP_BYTE_COUNTS -> stripByteCounts = readIntArray(data, pos + 8, type, count, le)
                    TAG_PLANAR_CONFIG -> planarConfig = readSingleInt(data, pos + 8, type, le)
                    TAG_PREDICTOR -> predictor = readSingleInt(data, pos + 8, type, le)
                }
            }

            if (width <= 0 || height <= 0 || stripOffsets.isEmpty()) return null
            if (width > MAX_DIMENSION || height > MAX_DIMENSION) return null
            val totalPixelsLong = width.toLong() * height.toLong()
            if (totalPixelsLong <= 0L || totalPixelsLong > MAX_PIXELS) return null
            if (samplesPerPixel !in 1..4) return null
            if (planarConfig != 1) return null
            if (predictor != 1 && predictor != 2) return null
            val validPhoto = when (photometric) {
                0, 1 -> samplesPerPixel in 1..2
                2 -> samplesPerPixel in 3..4
                5 -> samplesPerPixel == 4
                else -> false
            }
            if (!validPhoto) return null
            if (bitsPerSample.isEmpty()) return null
            val bps = bitsPerSample[0]
            if (bps != 8 && bps != 16) return null
            if (bitsPerSample.any { it != bps }) return null

            val bytesPerSample = bps / 8
            val bytesPerPixel = samplesPerPixel * bytesPerSample
            val rowStride = width * bytesPerPixel
            val expectedMinLong = totalPixelsLong * bytesPerPixel.toLong()
            if (expectedMinLong <= 0L || expectedMinLong > MAX_DECODED_BYTES) return null
            val expectedMin = expectedMinLong.toInt()
            val effectiveRowsPerStrip = if (rowsPerStrip > 0) minOf(rowsPerStrip, height) else height
            val maxOutput = expectedMin + (1024 * 1024) // small slack for strip padding

            val out = ByteArrayOutputStream(expectedMin)
            var totalDecoded = 0L
            var rowsDecoded = 0
            for (s in stripOffsets.indices) {
                if (rowsDecoded >= height) break
                val off = stripOffsets[s]
                val count = if (s < stripByteCounts.size) stripByteCounts[s] else (data.size - off)
                if (off < 0 || off >= data.size || count <= 0) return null
                val safeCount = minOf(count, data.size - off)
                val slice = data.copyOfRange(off, off + safeCount)
                val stripRows = minOf(effectiveRowsPerStrip, height - rowsDecoded)
                val expectedStripBytes = stripRows * rowStride
                val remaining = (maxOutput - totalDecoded).coerceAtLeast(0L).toInt()
                if (remaining == 0) return null
                val decoded = when (compression) {
                    1 -> if (slice.size > remaining) slice.copyOf(remaining) else slice
                    32773 -> decodePackBits(slice, remaining) ?: return null
                    5 -> decodeLzw(slice, remaining) ?: return null
                    else -> return null
                }
                val bytesToWrite = if (stripOffsets.size > 1 && decoded.size > expectedStripBytes) {
                    expectedStripBytes
                } else {
                    decoded.size
                }
                totalDecoded += bytesToWrite
                if (totalDecoded > maxOutput) return null
                out.write(decoded, 0, bytesToWrite)
                rowsDecoded += bytesToWrite / rowStride
            }

            val raw = out.toByteArray()
            if (raw.size < expectedMin) return null

            if (predictor == 2) {
                applyHorizontalPredictor(raw, width, height, samplesPerPixel, bps, le)
            }

            val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
            val rowPixels = IntArray(width)
            for (y in 0 until height) {
                val rowBase = y * rowStride
                for (x in 0 until width) {
                    val base = rowBase + x * bytesPerPixel
                    rowPixels[x] = when {
                        photometric == 5 && samplesPerPixel == 4 -> {
                            val c = readSample(raw, base, bps, le)
                            val m = readSample(raw, base + bytesPerSample, bps, le)
                            val yVal = readSample(raw, base + bytesPerSample * 2, bps, le)
                            val k = readSample(raw, base + bytesPerSample * 3, bps, le)
                            val r = ((255 - c) * (255 - k)) / 255
                            val g = ((255 - m) * (255 - k)) / 255
                            val b = ((255 - yVal) * (255 - k)) / 255
                            Color.argb(255, r, g, b)
                        }
                        samplesPerPixel == 1 -> {
                            val g0 = readSample(raw, base, bps, le)
                            val g = if (photometric == 0) 255 - g0 else g0
                            Color.argb(255, g, g, g)
                        }
                        samplesPerPixel == 2 -> {
                            val g0 = readSample(raw, base, bps, le)
                            val g = if (photometric == 0) 255 - g0 else g0
                            val a = readSample(raw, base + bytesPerSample, bps, le)
                            Color.argb(a, g, g, g)
                        }
                        samplesPerPixel == 3 -> {
                            val r = readSample(raw, base, bps, le)
                            val g = readSample(raw, base + bytesPerSample, bps, le)
                            val b = readSample(raw, base + bytesPerSample * 2, bps, le)
                            Color.argb(255, r, g, b)
                        }
                        else -> {
                            val r = readSample(raw, base, bps, le)
                            val g = readSample(raw, base + bytesPerSample, bps, le)
                            val b = readSample(raw, base + bytesPerSample * 2, bps, le)
                            val a = readSample(raw, base + bytesPerSample * 3, bps, le)
                            Color.argb(a, r, g, b)
                        }
                    }
                }
                bitmap.setPixels(rowPixels, 0, width, 0, y, width, 1)
            }

            return bitmap
        }

        internal fun applyHorizontalPredictor(
            raw: ByteArray,
            width: Int,
            height: Int,
            samplesPerPixel: Int,
            bps: Int,
            le: Boolean
        ) {
            val bytesPerSample = bps / 8
            val bytesPerPixel = samplesPerPixel * bytesPerSample
            val rowStride = width * bytesPerPixel
            for (y in 0 until height) {
                val rowBase = y * rowStride
                if (bps == 8) {
                    for (x in 1 until width) {
                        val cur = rowBase + x * bytesPerPixel
                        val prev = cur - bytesPerPixel
                        for (c in 0 until samplesPerPixel) {
                            raw[cur + c] = ((raw[cur + c].toInt() + raw[prev + c].toInt()) and 0xFF).toByte()
                        }
                    }
                } else if (bps == 16) {
                    for (x in 1 until width) {
                        val cur = rowBase + x * bytesPerPixel
                        val prev = cur - bytesPerPixel
                        for (c in 0 until samplesPerPixel) {
                            val curPos = cur + c * 2
                            val prevPos = prev + c * 2
                            val sum = (readU16(raw, curPos, le) + readU16(raw, prevPos, le)) and 0xFFFF
                            if (le) {
                                raw[curPos] = (sum and 0xFF).toByte()
                                raw[curPos + 1] = ((sum ushr 8) and 0xFF).toByte()
                            } else {
                                raw[curPos] = ((sum ushr 8) and 0xFF).toByte()
                                raw[curPos + 1] = (sum and 0xFF).toByte()
                            }
                        }
                    }
                }
            }
        }

        private fun readSample(raw: ByteArray, pos: Int, bps: Int, le: Boolean): Int {
            return if (bps == 16) {
                val v = readU16(raw, pos, le)
                (v ushr 8) and 0xFF
            } else {
                raw[pos].toInt() and 0xFF
            }
        }

        private fun readU16(b: ByteArray, o: Int, le: Boolean): Int {
            return if (le) {
                (b[o].toInt() and 0xFF) or ((b[o + 1].toInt() and 0xFF) shl 8)
            } else {
                ((b[o].toInt() and 0xFF) shl 8) or (b[o + 1].toInt() and 0xFF)
            }
        }

        private fun readU32(b: ByteArray, o: Int, le: Boolean): Long {
            return if (le) {
                (b[o].toLong() and 0xFF) or
                    ((b[o + 1].toLong() and 0xFF) shl 8) or
                    ((b[o + 2].toLong() and 0xFF) shl 16) or
                    ((b[o + 3].toLong() and 0xFF) shl 24)
            } else {
                ((b[o].toLong() and 0xFF) shl 24) or
                    ((b[o + 1].toLong() and 0xFF) shl 16) or
                    ((b[o + 2].toLong() and 0xFF) shl 8) or
                    (b[o + 3].toLong() and 0xFF)
            }
        }

        private fun readSingleInt(data: ByteArray, valPos: Int, type: Int, le: Boolean): Int {
            return when (type) {
                3 -> readU16(data, valPos, le)
                4 -> readU32(data, valPos, le).toInt()
                else -> data[valPos].toInt() and 0xFF
            }
        }

        private fun readIntArray(data: ByteArray, valPos: Int, type: Int, count: Int, le: Boolean): IntArray {
            if (count <= 0) return IntArray(0)
            val elemSize = when (type) {
                3 -> 2L
                4 -> 4L
                else -> 1L
            }
            val totalBytesLong = count.toLong() * elemSize
            if (totalBytesLong <= 0L || totalBytesLong > data.size.toLong()) return IntArray(0)
            val startLong = if (totalBytesLong <= 4L) valPos.toLong() else readU32(data, valPos, le)
            if (startLong < 0L || startLong + totalBytesLong > data.size.toLong()) return IntArray(0)
            val start = startLong.toInt()
            val step = elemSize.toInt()
            return IntArray(count) { i ->
                val p = start + i * step
                when (type) {
                    3 -> readU16(data, p, le)
                    4 -> readU32(data, p, le).toInt()
                    else -> data[p].toInt() and 0xFF
                }
            }
        }

        internal fun decodePackBits(src: ByteArray, maxOutput: Int): ByteArray? {
            if (maxOutput < 0) return null
            val initCap = (src.size.toLong() * 2L).coerceIn(256L, maxOf(256L, maxOutput.toLong())).toInt()
            val out = ByteArrayOutputStream(initCap)
            var i = 0
            while (i < src.size) {
                val n = src[i++].toInt()
                when {
                    n in 0..127 -> {
                        val len = n + 1
                        if (i + len > src.size) break
                        if (out.size() + len > maxOutput) return null
                        out.write(src, i, len)
                        i += len
                    }
                    n in -127..-1 -> {
                        if (i >= src.size) break
                        val v = src[i++]
                        val repeat = 1 - n
                        if (out.size() + repeat > maxOutput) return null
                        repeat(repeat) { out.write(v.toInt()) }
                    }
                    else -> { /* -128 is no-op */ }
                }
            }
            return out.toByteArray()
        }

        internal fun decodeLzw(src: ByteArray, maxOutput: Int): ByteArray? {
            if (maxOutput < 0) return null
            val clearCode = 256
            val eoiCode = 257
            var bitPos = 0L
            val totalBits = src.size.toLong() * 8L
            var codeSize = 9
            val table = ArrayList<ByteArray>(4096)

            fun resetTable() {
                table.clear()
                for (i in 0..255) table.add(byteArrayOf(i.toByte()))
                table.add(ByteArray(0)) // clearCode
                table.add(ByteArray(0)) // eoiCode
                codeSize = 9
            }

            fun nextCode(): Int {
                if (bitPos + codeSize > totalBits) return eoiCode
                var code = 0
                for (k in 0 until codeSize) {
                    val bPos = bitPos + k
                    val byteIdx = (bPos ushr 3).toInt()
                    val bitIdx = 7 - (bPos and 7L).toInt()
                    val bit = (src[byteIdx].toInt() ushr bitIdx) and 1
                    code = (code shl 1) or bit
                }
                bitPos += codeSize
                return code
            }

            resetTable()
            val initCap = (src.size.toLong() * 2L).coerceIn(256L, maxOf(256L, maxOutput.toLong())).toInt()
            val out = ByteArrayOutputStream(initCap)
            var oldCode = -1

            while (true) {
                val code = nextCode()
                if (code == eoiCode) break
                if (code == clearCode) {
                    resetTable()
                    var next = nextCode()
                    while (next == clearCode) next = nextCode()
                    if (next == eoiCode || next < 0 || next >= table.size) break
                    oldCode = next
                    val firstEntry = table[oldCode]
                    if (out.size() + firstEntry.size > maxOutput) return null
                    out.write(firstEntry)
                    continue
                }
                val entry: ByteArray = if (code < table.size) {
                    table[code]
                } else if (code == table.size && oldCode >= 0 && oldCode < table.size) {
                    val prev = table[oldCode]
                    if (prev.isEmpty()) return null
                    prev + prev[0]
                } else {
                    return null
                }
                if (entry.isEmpty()) continue
                if (out.size() + entry.size > maxOutput) return null
                out.write(entry)
                if (oldCode >= 0 && oldCode < table.size && table.size < 4096) {
                    val prev = table[oldCode]
                    if (prev.isNotEmpty()) {
                        table.add(prev + entry[0])
                        codeSize = when {
                            table.size >= 2047 -> 12
                            table.size >= 1023 -> 11
                            table.size >= 511 -> 10
                            else -> 9
                        }
                    }
                }
                oldCode = code
            }
            return out.toByteArray()
        }
    }
}
