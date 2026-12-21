package com.eroldizdar.mediaviewer

import android.app.Application
import android.os.Build
import android.os.Handler
import android.os.Looper
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.decode.GifDecoder
import coil.decode.ImageDecoderDecoder
import coil.decode.SvgDecoder
import coil.decode.VideoFrameDecoder
import coil.disk.DiskCache
import coil.memory.MemoryCache
import com.eroldizdar.mediaviewer.util.TiffDecoder
import com.google.android.gms.ads.MobileAds
import kotlinx.coroutines.flow.MutableStateFlow

class MediaViewerApp : Application(), ImageLoaderFactory {
    companion object {
        val isAdsInitialized = MutableStateFlow(false)
    }

    override fun onCreate() {
        super.onCreate()
        Handler(Looper.getMainLooper()).post {
            try {
                MobileAds.initialize(this) {
                    isAdsInitialized.value = true
                }
            } catch (_: Exception) {}
        }
    }

    override fun newImageLoader(): ImageLoader {
        return ImageLoader.Builder(this)
            .components {
                add(VideoFrameDecoder.Factory())
                add(SvgDecoder.Factory())
                add(TiffDecoder.Factory())
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    add(ImageDecoderDecoder.Factory())
                } else {
                    add(GifDecoder.Factory())
                }
            }
            .memoryCache {
                MemoryCache.Builder(this)
                    .maxSizePercent(0.25)
                    .build()
            }
            .diskCache {
                DiskCache.Builder()
                    .directory(cacheDir.resolve("image_cache"))
                    .maxSizePercent(0.05)
                    .build()
            }
            .crossfade(true)
            .build()
    }
}
