package com.eroldizdar.mediaviewer

import com.eroldizdar.mediaviewer.data.MediaRepository
import com.eroldizdar.mediaviewer.data.StreamManager
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import com.eroldizdar.mediaviewer.util.M3uParser
import com.eroldizdar.mediaviewer.util.TiffDecoder
import com.eroldizdar.mediaviewer.util.UpdateChecker
import junit.framework.TestCase.assertEquals
import junit.framework.TestCase.assertFalse
import junit.framework.TestCase.assertNotNull
import junit.framework.TestCase.assertNull
import junit.framework.TestCase.assertTrue
import org.junit.Test
import java.util.Locale

class MediaItemTest {

    @Test
    fun testFormattedSize() {
        val itemBytes = MediaItem(1, "file://test.jpg", "test.jpg", "image/jpeg", MediaType.IMAGE, size = 500)
        assertEquals("500 B", itemBytes.formattedSize)

        val itemKb = MediaItem(2, "file://test.jpg", "test.jpg", "image/jpeg", MediaType.IMAGE, size = 2048)
        assertEquals("2.0 KB", itemKb.formattedSize)

        val itemMb = MediaItem(3, "file://test.mp4", "test.mp4", "video/mp4", MediaType.VIDEO, size = 15 * 1024 * 1024)
        assertEquals("15.0 MB", itemMb.formattedSize)
    }

    @Test
    fun testUnknownLabelsRespectLocale() {
        val prev = Locale.getDefault()
        try {
            val emptyItem = MediaItem(1, "file://x.jpg", "x.jpg", "image/jpeg", MediaType.IMAGE, size = 0, dateModified = 0)
            Locale.setDefault(Locale.US)
            assertEquals("Unknown", emptyItem.formattedSize)
            assertEquals("Unknown", emptyItem.formattedDate)

            Locale.setDefault(Locale.forLanguageTag("tr-TR"))
            assertEquals("Bilinmiyor", emptyItem.formattedSize)
            assertEquals("Bilinmiyor", emptyItem.formattedDate)
        } finally {
            Locale.setDefault(prev)
        }
    }

    @Test
    fun testFormattedDuration() {
        val itemShort = MediaItem(1, "file://test.mp4", "test.mp4", "video/mp4", MediaType.VIDEO, durationMs = 65000)
        assertEquals("01:05", itemShort.formattedDuration)

        val itemLong = MediaItem(2, "file://test.mp4", "test.mp4", "video/mp4", MediaType.VIDEO, durationMs = 3665000)
        assertEquals("1:01:05", itemLong.formattedDuration)
    }

    @Test
    fun testResolutionText() {
        val item = MediaItem(1, "file://test.jpg", "test.jpg", "image/jpeg", MediaType.IMAGE, width = 1920, height = 1080)
        assertEquals("1920x1080", item.resolutionText)
    }

    @Test
    fun testNewFormatMediaItems() {
        val jxl = MediaItem(1, "file://photo.jxl", "photo.jxl", "image/jxl", MediaType.IMAGE, size = 1024)
        assertEquals(MediaType.IMAGE, jxl.mediaType)
        assertEquals("1.0 KB", jxl.formattedSize)

        val tif = MediaItem(2, "file://scan.tif", "scan.tif", "image/tiff", MediaType.IMAGE, size = 4096)
        assertEquals(MediaType.IMAGE, tif.mediaType)

        val gpp = MediaItem(3, "file://clip.3gpp", "clip.3gpp", "video/3gpp", MediaType.VIDEO, durationMs = 12000)
        assertEquals(MediaType.VIDEO, gpp.mediaType)
        assertEquals("00:12", gpp.formattedDuration)

        val m4a = MediaItem(4, "file://track.m4a", "track.m4a", "audio/mp4", MediaType.AUDIO, durationMs = 185000)
        assertEquals(MediaType.AUDIO, m4a.mediaType)
        assertEquals("03:05", m4a.formattedDuration)

        val ogg = MediaItem(5, "file://voice.ogg", "voice.ogg", "audio/ogg", MediaType.AUDIO, durationMs = 45000)
        assertEquals(MediaType.AUDIO, ogg.mediaType)
        assertEquals("00:45", ogg.formattedDuration)
    }

    @Test
    fun testUpdateCheckerCompareVersions() {
        assertTrue(UpdateChecker.compareVersions("v1.6.1", "1.6.0") > 0)
        assertEquals(0, UpdateChecker.compareVersions("v1.6.0", "1.6.0"))
        assertTrue(UpdateChecker.compareVersions("v1.5.9", "1.6.0") < 0)
        assertTrue(UpdateChecker.compareVersions("v1.6.0-beta1", "1.6.0") < 0)
        assertTrue(UpdateChecker.compareVersions("v1.6.0", "1.6.0-rc2") > 0)
        assertTrue(UpdateChecker.compareVersions("v1.6.1-beta1", "1.6.0") > 0)
        assertTrue(UpdateChecker.compareVersions("v2.0", "1.6.0") > 0)
    }

    @Test
    fun testM3uParserRejectsHlsManifestsAndParsesIptv() {
        val hlsMaster = listOf(
            "#EXTM3U",
            "#EXT-X-VERSION:3",
            "#EXT-X-STREAM-INF:BANDWIDTH=1280000,RESOLUTION=720x480",
            "url_0/playlist.m3u8"
        )
        assertTrue(M3uParser.parseLines(hlsMaster).isEmpty())
        assertFalse(M3uParser.isChannelPlaylist(hlsMaster.joinToString("\n")))

        val hlsMedia = listOf(
            "#EXTM3U",
            "#EXT-X-TARGETDURATION:10",
            "#EXTINF:9.009,",
            "seg0.ts",
            "#EXTINF:9.009,",
            "seg1.ts"
        )
        assertTrue(M3uParser.parseLines(hlsMedia).isEmpty())
        assertFalse(M3uParser.isChannelPlaylist(hlsMedia.joinToString("\n")))

        val iptvLines = listOf(
            "\uFEFF#EXTM3U",
            "#EXTINF:-1 group-title=\"News, Live\" tvg-logo=\"https://img.test/a,b.png\",CNN, International",
            "https://live.example.com/cnn/index.m3u8",
            "#EXTINF:-1,Radio One",
            "https://radio.example.com/stream.mp3?token=abc"
        )
        assertTrue(M3uParser.isChannelPlaylist(iptvLines.joinToString("\n")))
        val parsed = M3uParser.parseLines(iptvLines)
        assertEquals(2, parsed.size)
        assertEquals("CNN, International", parsed[0].name)
        assertEquals(MediaType.VIDEO, parsed[0].mediaType)
        assertEquals("application/x-mpegurl", parsed[0].mimeType)
        assertEquals("Radio One", parsed[1].name)
        assertEquals(MediaType.AUDIO, parsed[1].mediaType)
        assertEquals("audio/mpeg", parsed[1].mimeType)
    }

    @Test
    fun testMediaRepositoryPathAndMimeSanitization() {
        assertEquals("Download/MediaViewer", MediaRepository.sanitizeRelativeDir("../../.."))
        assertEquals("etc/passwd", MediaRepository.sanitizeRelativeDir("../../etc/passwd/.."))
        assertEquals("Pictures/Holiday", MediaRepository.sanitizeRelativeDir("/Pictures\\Holiday/../"))
        assertEquals("photo.jpg", MediaRepository.sanitizeFileName("../../folder/photo.jpg"))
        assertEquals("media", MediaRepository.sanitizeFileName(".."))

        assertEquals("image/jxl", MediaRepository.inferMimeTypeFromName("tatil fotoğrafı (1).jxl"))
        assertEquals("image/tiff", MediaRepository.inferMimeTypeFromName("scan 2026.TIFF"))
        assertEquals("audio/opus", MediaRepository.inferMimeTypeFromName("ses kaydı.opus"))
        assertEquals("video/3gpp", MediaRepository.inferMimeTypeFromName("clip.3gpp"))

        assertEquals("DOWNLOADS" to "Download/DownloadSomething", MediaRepository.resolveScopedRelativePath("DownloadSomething", MediaType.IMAGE))
        assertEquals("IMAGES" to "Pictures/Vacation", MediaRepository.resolveScopedRelativePath("pictures/Vacation", MediaType.IMAGE))
        assertEquals("DOWNLOADS" to "Download/Music", MediaRepository.resolveScopedRelativePath("Music", MediaType.IMAGE))
        assertTrue(MediaRepository.isNetworkScheme("https"))
        assertTrue(MediaRepository.isNetworkScheme("RTSP"))
        assertFalse(MediaRepository.isNetworkScheme("content"))
    }

    @Test
    fun testTiffDecoderCompressionAndPredictor() {
        // PackBits: literal 3 bytes [10, 20, 30] (n=2), then repeat 4x byte 99 (n=-3 -> 0xFD)
        val packBitsSrc = byteArrayOf(2, 10, 20, 30, (-3).toByte(), 99)
        val packDecoded = TiffDecoder.decodePackBits(packBitsSrc, 64)
        assertNotNull(packDecoded)
        assertEquals(listOf(10, 20, 30, 99, 99, 99, 99), packDecoded!!.map { it.toInt() and 0xFF })
        assertNull(TiffDecoder.decodePackBits(packBitsSrc, 4)) // exceeds maxOutput cap

        // Horizontal Predictor=2 (8-bit RGB, width=3, height=1)
        val raw8 = byteArrayOf(
            10, 20, 30,
            5, 5, 5,
            1, 2, 3
        )
        TiffDecoder.applyHorizontalPredictor(raw8, width = 3, height = 1, samplesPerPixel = 3, bps = 8, le = true)
        assertEquals(listOf(10, 20, 30, 15, 25, 35, 16, 27, 38), raw8.map { it.toInt() and 0xFF })

        // Horizontal Predictor=2 (16-bit Grayscale LE, width=2, height=1): [0x0100, +0x0050] -> [0x0100, 0x0150]
        val raw16 = byteArrayOf(0x00, 0x01, 0x50, 0x00)
        TiffDecoder.applyHorizontalPredictor(raw16, width = 2, height = 1, samplesPerPixel = 1, bps = 16, le = true)
        assertEquals(listOf(0x00, 0x01, 0x50, 0x01), raw16.map { it.toInt() and 0xFF })

        // LZW: Clear(256), 'A'(65), 'B'(66), 258("AB"), EOI(257) -> "ABAB"
        val lzwSrc = byteArrayOf(
            0x80.toByte(), 0x10.toByte(), 0x48.toByte(),
            0x50.toByte(), 0x28.toByte(), 0x08.toByte()
        )
        val lzwDecoded = TiffDecoder.decodeLzw(lzwSrc, 64)
        assertNotNull(lzwDecoded)
        assertEquals("ABAB", String(lzwDecoded!!, Charsets.US_ASCII))
        assertNull(TiffDecoder.decodeLzw(lzwSrc, 2)) // exceeds maxOutput cap

        // StreamManager type inference with trimmed URL and DASH/RTMP
        assertEquals("DASH", StreamManager.inferStreamType("  https://cdn.test/live.mpd  "))
        assertEquals("RTMP", StreamManager.inferStreamType("rtmp://live.test/app/key"))
    }

    @Test
    fun testExcludedJunkEntryFilter() {
        assertTrue(MediaRepository.isExcludedJunkEntry(".trashed-123456.jpg", "/storage/emulated/0/DCIM/.trashed-123456.jpg"))
        assertTrue(MediaRepository.isExcludedJunkEntry(".nomedia", "/storage/emulated/0/DCIM/.nomedia"))
        assertTrue(MediaRepository.isExcludedJunkEntry("thumb.jpg", "/storage/emulated/0/DCIM/.thumbnails/thumb.jpg"))
        assertTrue(MediaRepository.isExcludedJunkEntry("a.png", "/storage/emulated/0/Android/data/com.app/cache/a.png"))
        assertTrue(MediaRepository.isExcludedJunkEntry("", "/storage/emulated/0/DCIM/Camera/x.jpg"))
        assertFalse(MediaRepository.isExcludedJunkEntry("IMG_001.jpg", "/storage/emulated/0/DCIM/Camera/IMG_001.jpg"))
        assertFalse(MediaRepository.isExcludedJunkEntry("photo.jxl", "/storage/emulated/0/Download/photo.jxl"))
    }
}
