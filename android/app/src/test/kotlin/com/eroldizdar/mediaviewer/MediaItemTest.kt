package com.eroldizdar.mediaviewer

import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import junit.framework.TestCase.assertEquals
import org.junit.Test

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
}
