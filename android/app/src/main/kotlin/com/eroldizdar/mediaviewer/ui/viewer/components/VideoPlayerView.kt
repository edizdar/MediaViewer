package com.eroldizdar.mediaviewer.ui.viewer.components

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.graphics.Bitmap
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent as AndroidKeyEvent
import android.view.PixelCopy
import android.view.SurfaceView
import android.view.TextureView
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.Toast
import androidx.annotation.OptIn
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.BrightnessHigh
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.ContentCut
import androidx.compose.material.icons.filled.FastForward
import androidx.compose.material.icons.filled.FastRewind
import androidx.compose.material.icons.filled.FitScreen
import androidx.compose.material.icons.filled.HighQuality
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem as ExoMediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.rtsp.RtspMediaSource
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.eroldizdar.mediaviewer.BuildConfig
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.data.StreamManager
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.AccentRed
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.OverlayDark
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import com.eroldizdar.mediaviewer.util.ImageEditor
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Locale

@OptIn(UnstableApi::class)
@Composable
fun VideoPlayerView(
    item: MediaItem,
    isCurrentPage: Boolean,
    controlsVisible: Boolean,
    onToggleControls: () -> Unit,
    onTrimClicked: ((Long) -> Unit)? = null,
    playPauseFocusRequester: FocusRequester? = null,
    onDpadUpFromControls: () -> Unit = {},
    onDpadDownFromControls: () -> Unit = {},
    remoteCommand: Pair<Long, String>? = null,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val audioManager = remember(context) { context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager }
    val activity = remember(context) { context.findActivity() }
    val currentOnToggleControls by rememberUpdatedState(onToggleControls)

    val isRtsp = item.uriString.startsWith("rtsp://", ignoreCase = true)
    val isNetworkStream = item.uriString.startsWith("http://", ignoreCase = true) ||
        item.uriString.startsWith("https://", ignoreCase = true) ||
        isRtsp

    val bufferMode = remember(item.uriString) { StreamManager.getBufferMode(context) }

    // ExoPlayer instance configured with network latency tuning, cross-protocol redirects, and custom HTTP data source
    val exoPlayer = remember {
        val loadControl = DefaultLoadControl.Builder()
            .setBufferDurationsMs(
                /* minBufferMs = */ if (bufferMode == "LOW_LATENCY") 3_000 else 15_000,
                /* maxBufferMs = */ if (bufferMode == "LOW_LATENCY") 10_000 else 50_000,
                /* bufferForPlaybackMs = */ if (bufferMode == "LOW_LATENCY") 500 else 1_500,
                /* bufferForPlaybackAfterRebufferMs = */ if (bufferMode == "LOW_LATENCY") 1_000 else 3_000
            )
            .build()

        val httpDataSourceFactory = DefaultHttpDataSource.Factory()
            .setUserAgent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 MediaViewer/${BuildConfig.VERSION_NAME}")
            .setConnectTimeoutMs(15_000)
            .setReadTimeoutMs(15_000)
            .setAllowCrossProtocolRedirects(true)

        val dataSourceFactory = DefaultDataSource.Factory(context, httpDataSourceFactory)
        val mediaSourceFactory = DefaultMediaSourceFactory(dataSourceFactory)

        // Prefer FFmpeg software audio decoder (AC3 / E-AC3 / DTS / TrueHD etc.) and fall back between decoders.
        // Many TV boxes/phones have no hardware decoder for these codecs, which results in silent video.
        val renderersFactory = DefaultRenderersFactory(context)
            .setEnableDecoderFallback(true)
            .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)

        val audioAttributes = AudioAttributes.Builder()
            .setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MOVIE)
            .build()

        ExoPlayer.Builder(context, renderersFactory)
            .setMediaSourceFactory(mediaSourceFactory)
            .setLoadControl(loadControl)
            .setAudioAttributes(audioAttributes, /* handleAudioFocus = */ true)
            .build().apply {
                repeatMode = Player.REPEAT_MODE_OFF
                volume = 1f
            }
    }

    var isPlaying by remember(item.uriString) { mutableStateOf(false) }
    var currentPosition by remember(item.uriString) { mutableLongStateOf(0L) }
    var duration by remember(item.uriString) { mutableLongStateOf(0L) }
    var isSeeking by remember(item.uriString) { mutableStateOf(false) }
    var isBuffering by remember(item.uriString) { mutableStateOf(true) }
    var playerErrorMessage by remember(item.uriString) { mutableStateOf<String?>(null) }
    var isLiveStream by remember(item.uriString) {
        mutableStateOf(isRtsp || (isNetworkStream && item.uriString.contains(".m3u8", ignoreCase = true)))
    }
    var playbackSpeed by remember(item.uriString) { mutableFloatStateOf(1.0f) }
    var resizeMode by remember { mutableIntStateOf(AspectRatioFrameLayout.RESIZE_MODE_FIT) }

    // Quality selection states (stable key + compact chip text)
    var showQualityMenu by remember(item.uriString) { mutableStateOf(false) }
    var selectedQualityKey by remember(item.uriString) { mutableStateOf("AUTO") }

    // Non-state holder for PlayerView to avoid triggering recompositions on AndroidView update
    val playerViewHolder = remember { arrayOfNulls<PlayerView>(1) }

    // Brightness restore tracking so window brightness override never leaks after leaving video
    val originalBrightness = remember(activity) { activity?.window?.attributes?.screenBrightness }
    var brightnessModified by remember { mutableStateOf(false) }

    DisposableEffect(activity) {
        onDispose {
            if (brightnessModified && activity != null && originalBrightness != null) {
                try {
                    val params = activity.window.attributes
                    params.screenBrightness = originalBrightness
                    activity.window.attributes = params
                } catch (_: Exception) {}
            }
        }
    }

    // Gesture HUD states
    var showBrightnessHud by remember { mutableStateOf(false) }
    var brightnessPercent by remember { mutableIntStateOf(50) }
    var showVolumeHud by remember { mutableStateOf(false) }
    var volumePercent by remember { mutableIntStateOf(50) }
    var seekNotice by remember { mutableStateOf<Pair<Long, String>?>(null) }
    var seekNoticeSeq by remember { mutableLongStateOf(0L) }
    var showSpeedMenu by remember(item.uriString) { mutableStateOf(false) }
    var lastHandledCommandId by remember { mutableLongStateOf(-1L) }

    // Handle TV remote playback commands (Play/Pause, Pause, Seek +/-10s, Quality menu)
    LaunchedEffect(remoteCommand, isCurrentPage, item.uriString) {
        if (!isCurrentPage || remoteCommand == null) return@LaunchedEffect
        if (remoteCommand.first == lastHandledCommandId) return@LaunchedEffect
        lastHandledCommandId = remoteCommand.first

        when (remoteCommand.second) {
            "PLAY_PAUSE" -> {
                if (exoPlayer.isPlaying) {
                    exoPlayer.pause()
                } else {
                    playerErrorMessage = null
                    if (exoPlayer.playbackState == Player.STATE_ENDED) {
                        exoPlayer.seekTo(0L)
                    }
                    if (exoPlayer.playbackState == Player.STATE_IDLE || exoPlayer.playerError != null) {
                        exoPlayer.prepare()
                    }
                    exoPlayer.play()
                }
            }
            "PAUSE" -> {
                exoPlayer.pause()
            }
            "SEEK_FORWARD" -> {
                if (!isLiveStream) {
                    val effectiveDuration = exoPlayer.duration.takeIf { it > 0L } ?: duration
                    if (effectiveDuration > 0L) {
                        val target = (exoPlayer.currentPosition + 10_000L).coerceAtMost(effectiveDuration)
                        exoPlayer.seekTo(target)
                        currentPosition = target
                        seekNoticeSeq++
                        seekNotice = seekNoticeSeq to context.getString(R.string.seek_forward_10s)
                    }
                }
            }
            "SEEK_BACKWARD" -> {
                if (!isLiveStream) {
                    val effectiveDuration = exoPlayer.duration.takeIf { it > 0L } ?: duration
                    if (effectiveDuration > 0L) {
                        val target = (exoPlayer.currentPosition - 10_000L).coerceAtLeast(0L)
                        exoPlayer.seekTo(target)
                        currentPosition = target
                        seekNoticeSeq++
                        seekNotice = seekNoticeSeq to context.getString(R.string.seek_backward_10s)
                    }
                }
            }
            "QUALITY_MENU" -> {
                showQualityMenu = true
            }
        }
    }

    // Load media item into player only when this page becomes active (prevents simultaneous decoders/streams)
    var preparedUri by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(item.uriString, isCurrentPage) {
        if (!isCurrentPage) {
            exoPlayer.playWhenReady = false
            exoPlayer.pause()
            if (isNetworkStream || isLiveStream) {
                exoPlayer.stop()
                exoPlayer.clearMediaItems()
                preparedUri = null
            }
            if (brightnessModified && activity != null && originalBrightness != null) {
                try {
                    val params = activity.window.attributes
                    params.screenBrightness = originalBrightness
                    activity.window.attributes = params
                    brightnessModified = false
                } catch (_: Exception) {}
            }
            return@LaunchedEffect
        }
        if (preparedUri != item.uriString) {
            playerErrorMessage = null
            isBuffering = true
            currentPosition = 0L
            duration = 0L
            playbackSpeed = 1.0f
            selectedQualityKey = "AUTO"
            exoPlayer.playbackParameters = PlaybackParameters(1.0f)
            exoPlayer.trackSelectionParameters = exoPlayer.trackSelectionParameters
                .buildUpon()
                .clearVideoSizeConstraints()
                .build()

            val uri = item.uri
            if (isRtsp) {
                // Force TCP transport for RTSP to prevent packet loss over lossy Wi-Fi/mobile networks
                val rtspSource = RtspMediaSource.Factory()
                    .setForceUseRtpTcp(true)
                    .createMediaSource(ExoMediaItem.fromUri(uri))
                exoPlayer.setMediaSource(rtspSource)
            } else {
                val mediaItem = ExoMediaItem.fromUri(uri)
                exoPlayer.setMediaItem(mediaItem)
            }
            exoPlayer.prepare()
            preparedUri = item.uriString
        }
        exoPlayer.volume = 1f
        exoPlayer.playWhenReady = true
        exoPlayer.play()
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, exoPlayer) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE || event == Lifecycle.Event.ON_STOP) {
                exoPlayer.playWhenReady = false
                exoPlayer.pause()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }

    // Listen to player state (keyed on item.uriString so listener always binds to current state delegates)
    DisposableEffect(exoPlayer, item.uriString) {
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(playing: Boolean) {
                isPlaying = playing
            }

            override fun onPlayerError(error: PlaybackException) {
                isBuffering = false
                val causeMsg = error.cause?.message ?: error.message ?: context.getString(R.string.stream_error_generic)
                playerErrorMessage = context.getString(R.string.stream_error_detail, causeMsg)
            }

            override fun onPlaybackStateChanged(state: Int) {
                isBuffering = state == Player.STATE_BUFFERING
                if (state == Player.STATE_READY) {
                    playerErrorMessage = null
                    val d = exoPlayer.duration
                    duration = d.coerceAtLeast(0L)
                    isLiveStream = exoPlayer.isCurrentMediaItemLive || isRtsp || (isNetworkStream && d <= 0L)
                } else if (state == Player.STATE_ENDED && duration > 0L) {
                    currentPosition = duration
                }
            }
        }
        exoPlayer.addListener(listener)
        onDispose {
            exoPlayer.removeListener(listener)
        }
    }

    // Cleanly detach surface before releasing ExoPlayer on final disposal
    DisposableEffect(exoPlayer) {
        onDispose {
            playerViewHolder[0]?.player = null
            playerViewHolder[0] = null
            exoPlayer.release()
        }
    }

    // Position update loop
    LaunchedEffect(isPlaying, item.uriString) {
        while (isPlaying) {
            if (!isSeeking) {
                currentPosition = exoPlayer.currentPosition.coerceAtLeast(0L)
            }
            val d = exoPlayer.duration
            if (d > 0L) duration = d
            delay(500)
        }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(Color.Black)
            // Gesture handling: Tap, Double tap, Vertical drags
            .pointerInput(item.uriString) {
                detectTapGestures(
                    onTap = { currentOnToggleControls() },
                    onDoubleTap = { offset ->
                        if (!isLiveStream) {
                            val isLeft = offset.x < size.width / 2
                            if (isLeft) {
                                val newPos = (exoPlayer.currentPosition - 10_000L).coerceAtLeast(0L)
                                exoPlayer.seekTo(newPos)
                                currentPosition = newPos
                                seekNoticeSeq++
                                seekNotice = seekNoticeSeq to "⏪ ${context.getString(R.string.seek_backward_10s)}"
                            } else {
                                val effectiveDuration = exoPlayer.duration.takeIf { it > 0L } ?: duration
                                val newPos = if (effectiveDuration > 0L) {
                                    (exoPlayer.currentPosition + 10_000L).coerceAtMost(effectiveDuration)
                                } else {
                                    (exoPlayer.currentPosition + 10_000L).coerceAtLeast(0L)
                                }
                                exoPlayer.seekTo(newPos)
                                currentPosition = newPos
                                seekNoticeSeq++
                                seekNotice = seekNoticeSeq to "⏩ ${context.getString(R.string.seek_forward_10s)}"
                            }
                        }
                    }
                )
            }
            .pointerInput(activity, audioManager) {
                var volumeFloat = 0f
                var dragIsLeft = true
                detectVerticalDragGestures(
                    onDragStart = { offset ->
                        dragIsLeft = offset.x < size.width / 2
                        if (dragIsLeft) {
                            showBrightnessHud = true
                            activity?.let { act ->
                                val curBright = act.window.attributes.screenBrightness
                                val initial = if (curBright < 0f) 0.5f else curBright
                                brightnessPercent = (initial * 100f).toInt().coerceIn(1, 100)
                            }
                        } else {
                            audioManager?.let { am ->
                                val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                                if (max > 0) {
                                    val cur = am.getStreamVolume(AudioManager.STREAM_MUSIC)
                                    volumeFloat = cur.toFloat()
                                    volumePercent = ((cur.toFloat() / max.toFloat()) * 100f).toInt().coerceIn(0, 100)
                                    showVolumeHud = true
                                }
                            }
                        }
                    },
                    onDragEnd = {
                        showBrightnessHud = false
                        showVolumeHud = false
                    },
                    onDragCancel = {
                        showBrightnessHud = false
                        showVolumeHud = false
                    },
                    onVerticalDrag = { change, dragAmount ->
                        change.consume()
                        if (size.height <= 0 || !dragAmount.isFinite()) return@detectVerticalDragGestures
                        val delta = -dragAmount / size.height.toFloat()

                        if (dragIsLeft) {
                            activity?.let { act ->
                                val params = act.window.attributes
                                val cur = if (params.screenBrightness < 0f) 0.5f else params.screenBrightness
                                val next = (cur + delta).coerceIn(0.01f, 1.0f)
                                params.screenBrightness = next
                                act.window.attributes = params
                                brightnessModified = true
                                brightnessPercent = (next * 100f).toInt().coerceIn(1, 100)
                                showBrightnessHud = true
                            }
                        } else {
                            audioManager?.let { am ->
                                val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                                if (max > 0) {
                                    volumeFloat = (volumeFloat + delta * max.toFloat()).coerceIn(0f, max.toFloat())
                                    val next = volumeFloat.toInt().coerceIn(0, max)
                                    val cur = am.getStreamVolume(AudioManager.STREAM_MUSIC)
                                    if (next != cur) {
                                        am.setStreamVolume(AudioManager.STREAM_MUSIC, next, 0)
                                    }
                                    volumePercent = ((volumeFloat / max.toFloat()) * 100f).toInt().coerceIn(0, 100)
                                    showVolumeHud = true
                                }
                            }
                        }
                    }
                )
            }
    ) {
        // AndroidView holding PlayerView (non-focusable so Android TV D-pad stays in Compose hierarchy)
        AndroidView(
            factory = { ctx ->
                PlayerView(ctx).apply {
                    player = exoPlayer
                    useController = false
                    this.resizeMode = resizeMode
                    isFocusable = false
                    isFocusableInTouchMode = false
                    descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
                    layoutParams = FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT
                    )
                    playerViewHolder[0] = this
                }
            },
            update = { playerView ->
                if (playerView.player !== exoPlayer) {
                    playerView.player = exoPlayer
                }
                if (playerView.resizeMode != resizeMode) {
                    playerView.resizeMode = resizeMode
                }
                playerViewHolder[0] = playerView
            },
            onRelease = { playerView ->
                playerView.player = null
                if (playerViewHolder[0] === playerView) {
                    playerViewHolder[0] = null
                }
            },
            modifier = Modifier.fillMaxSize()
        )

        // Buffering indicator
        if (isBuffering && playerErrorMessage == null) {
            Box(
                modifier = Modifier.fillMaxSize(),
                contentAlignment = Alignment.Center
            ) {
                CircularProgressIndicator(
                    color = AccentBlue,
                    modifier = Modifier.size(48.dp)
                )
            }
        }

        // Error message & Retry overlay
        if (playerErrorMessage != null) {
            Surface(
                shape = RoundedCornerShape(14.dp),
                color = OverlayDark,
                modifier = Modifier
                    .align(Alignment.Center)
                    .padding(24.dp)
            ) {
                Column(
                    modifier = Modifier.padding(20.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text(
                        text = "⚠️ " + stringResource(R.string.stream_error_title),
                        color = AccentRed,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp
                    )
                    Text(
                        text = playerErrorMessage ?: stringResource(R.string.stream_error_generic),
                        color = TextSecondary,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center
                    )
                    Button(
                        onClick = {
                            playerErrorMessage = null
                            isBuffering = true
                            exoPlayer.prepare()
                            exoPlayer.play()
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(stringResource(R.string.reconnect))
                    }
                }
            }
        }

        // Live Stream Badge
        if (isLiveStream) {
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = OverlayDark,
                modifier = Modifier
                    .align(Alignment.TopStart)
                    .padding(start = 16.dp, top = 60.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .background(AccentRed, CircleShape)
                    )
                    Text(
                        text = stringResource(R.string.live_badge),
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 11.sp
                    )
                    Text(
                        text = "• ${StreamManager.inferStreamType(item.uriString)}",
                        color = AccentCyan,
                        fontSize = 11.sp
                    )
                }
            }
        }

        // Gesture HUD - Brightness
        if (showBrightnessHud) {
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = OverlayDark,
                modifier = Modifier
                    .align(Alignment.CenterStart)
                    .padding(start = 32.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(
                        imageVector = Icons.Default.BrightnessHigh,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(24.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = "$brightnessPercent%",
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp
                    )
                }
            }
        }

        // Gesture HUD - Volume
        if (showVolumeHud) {
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = OverlayDark,
                modifier = Modifier
                    .align(Alignment.CenterEnd)
                    .padding(end = 32.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.VolumeUp,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(24.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = "$volumePercent%",
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp
                    )
                }
            }
        }

        // Double Tap / Remote Seek Notice
        seekNotice?.let { (seq, text) ->
            LaunchedEffect(seq) {
                delay(700)
                if (seekNotice?.first == seq) {
                    seekNotice = null
                }
            }
            Surface(
                shape = RoundedCornerShape(16.dp),
                color = OverlayDark,
                modifier = Modifier.align(Alignment.Center)
            ) {
                Text(
                    text = text,
                    color = Color.White,
                    fontWeight = FontWeight.Bold,
                    fontSize = 20.sp,
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp)
                )
            }
        }

        // Bottom Controls Overlay
        AnimatedVisibility(
            visible = controlsVisible,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier.align(Alignment.BottomCenter)
        ) {
            Surface(
                color = OverlayDark,
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .navigationBarsPadding()
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    // Seekbar & Time Row (if not a pure live stream without duration)
                    if (!isLiveStream || duration > 0L) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = formatMillis(currentPosition),
                                style = MaterialTheme.typography.bodySmall.copy(
                                    color = TextPrimary,
                                    fontWeight = FontWeight.SemiBold
                                )
                            )

                            Slider(
                                value = if (duration > 0L) {
                                    (currentPosition.toFloat() / duration.toFloat()).coerceIn(0f, 1f)
                                } else 0f,
                                onValueChange = { fraction ->
                                    isSeeking = true
                                    currentPosition = (fraction.coerceIn(0f, 1f) * duration).toLong()
                                },
                                onValueChangeFinished = {
                                    exoPlayer.seekTo(currentPosition)
                                    isSeeking = false
                                },
                                enabled = duration > 0L,
                                colors = SliderDefaults.colors(
                                    thumbColor = AccentBlue,
                                    activeTrackColor = AccentBlue,
                                    inactiveTrackColor = Color.White.copy(alpha = 0.25f)
                                ),
                                modifier = Modifier
                                    .weight(1f)
                                    .padding(horizontal = 8.dp)
                            )

                            Text(
                                text = formatMillis(duration),
                                style = MaterialTheme.typography.bodySmall.copy(
                                    color = TextSecondary,
                                    fontWeight = FontWeight.Normal
                                )
                            )
                        }
                    } else {
                        // Live Stream Indicator Bar
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 4.dp, vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text(
                                text = "🔴 " + stringResource(R.string.live_stream_bar, StreamManager.inferStreamType(item.uriString)),
                                color = AccentRed,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold
                            )
                            Text(
                                text = if (bufferMode == "LOW_LATENCY") {
                                    "⚡ " + stringResource(R.string.stream_buffer_low_short)
                                } else {
                                    "🛡️ " + stringResource(R.string.stream_buffer_balanced_short)
                                },
                                color = AccentCyan,
                                fontSize = 11.sp
                            )
                        }
                    }

                    val primaryRowKeyNav = Modifier.onKeyEvent { event ->
                        if (event.type == KeyEventType.KeyDown &&
                            event.nativeKeyEvent.keyCode == AndroidKeyEvent.KEYCODE_DPAD_UP
                        ) {
                            onDpadUpFromControls()
                            true
                        } else false
                    }

                    val secondaryRowKeyNav = Modifier.onKeyEvent { event ->
                        if (event.type == KeyEventType.KeyDown &&
                            event.nativeKeyEvent.keyCode == AndroidKeyEvent.KEYCODE_DPAD_DOWN
                        ) {
                            onDpadDownFromControls()
                            true
                        } else false
                    }

                    // Row 1: Primary Playback Transport Controls (always centered, never overflows on narrow phones)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(20.dp, Alignment.CenterHorizontally),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (!isLiveStream) {
                            VideoControlFocusButton(
                                onClick = {
                                    val target = (exoPlayer.currentPosition - 10_000L).coerceAtLeast(0L)
                                    exoPlayer.seekTo(target)
                                    currentPosition = target
                                },
                                modifier = primaryRowKeyNav
                            ) {
                                Icon(
                                    imageVector = Icons.Default.FastRewind,
                                    contentDescription = stringResource(R.string.seek_backward_10s),
                                    tint = Color.White,
                                    modifier = Modifier.size(28.dp)
                                )
                            }
                        }

                        var playFocused by remember { mutableStateOf(false) }
                        Surface(
                            shape = CircleShape,
                            color = AccentBlue,
                            modifier = Modifier
                                .size(48.dp)
                                .border(
                                    width = if (playFocused) 3.dp else 0.dp,
                                    color = if (playFocused) AccentCyan else Color.Transparent,
                                    shape = CircleShape
                                )
                        ) {
                            IconButton(
                                onClick = {
                                    if (isPlaying) {
                                        exoPlayer.pause()
                                    } else {
                                        playerErrorMessage = null
                                        if (exoPlayer.playbackState == Player.STATE_ENDED) {
                                            exoPlayer.seekTo(0L)
                                        }
                                        if (exoPlayer.playbackState == Player.STATE_IDLE || exoPlayer.playerError != null) {
                                            exoPlayer.prepare()
                                        }
                                        exoPlayer.play()
                                    }
                                },
                                modifier = Modifier
                                    .then(if (playPauseFocusRequester != null) Modifier.focusRequester(playPauseFocusRequester) else Modifier)
                                    .then(primaryRowKeyNav)
                                    .onFocusChanged { playFocused = it.isFocused }
                            ) {
                                Icon(
                                    imageVector = if (isPlaying) Icons.Default.Pause else Icons.Default.PlayArrow,
                                    contentDescription = stringResource(if (isPlaying) R.string.pause else R.string.play),
                                    tint = Color.White,
                                    modifier = Modifier.size(28.dp)
                                )
                            }
                        }

                        if (!isLiveStream) {
                            VideoControlFocusButton(
                                onClick = {
                                    val effectiveDuration = exoPlayer.duration.takeIf { it > 0L } ?: duration
                                    val target = if (effectiveDuration > 0L) {
                                        (exoPlayer.currentPosition + 10_000L).coerceAtMost(effectiveDuration)
                                    } else {
                                        (exoPlayer.currentPosition + 10_000L).coerceAtLeast(0L)
                                    }
                                    exoPlayer.seekTo(target)
                                    currentPosition = target
                                },
                                modifier = primaryRowKeyNav
                            ) {
                                Icon(
                                    imageVector = Icons.Default.FastForward,
                                    contentDescription = stringResource(R.string.seek_forward_10s),
                                    tint = Color.White,
                                    modifier = Modifier.size(28.dp)
                                )
                            }
                        } else {
                            VideoControlFocusButton(
                                onClick = {
                                    playerErrorMessage = null
                                    exoPlayer.seekToDefaultPosition()
                                    exoPlayer.prepare()
                                    exoPlayer.play()
                                    Toast.makeText(context, context.getString(R.string.stream_refreshed), Toast.LENGTH_SHORT).show()
                                },
                                modifier = primaryRowKeyNav
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Refresh,
                                    contentDescription = stringResource(R.string.refresh),
                                    tint = Color.White,
                                    modifier = Modifier.size(28.dp)
                                )
                            }
                        }
                    }

                    // Row 2: Secondary Tools (horizontally scrollable on ultra-narrow screens)
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        // Aspect ratio mode toggle
                        VideoControlFocusButton(
                            onClick = {
                                resizeMode = if (resizeMode == AspectRatioFrameLayout.RESIZE_MODE_FIT) {
                                    AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                                } else {
                                    AspectRatioFrameLayout.RESIZE_MODE_FIT
                                }
                            },
                            modifier = secondaryRowKeyNav
                        ) {
                            Icon(
                                imageVector = Icons.Default.FitScreen,
                                contentDescription = stringResource(R.string.aspect_mode),
                                tint = if (resizeMode == AspectRatioFrameLayout.RESIZE_MODE_ZOOM) AccentCyan else Color.White
                            )
                        }

                        // Snapshot / Capture video frame asynchronously on Dispatchers.IO
                        VideoControlFocusButton(
                            onClick = {
                                playerViewHolder[0]?.let { pv ->
                                    captureVideoFrame(pv) { bmp ->
                                        if (bmp != null) {
                                            val job = scope.launch {
                                                try {
                                                    val safeBaseName = item.name
                                                        .replace(Regex("[^a-zA-Z0-9._-]"), "_")
                                                        .trim('_')
                                                        .ifBlank { "VideoFrame" }
                                                    val savedUri = ImageEditor.saveBitmap(context, bmp, safeBaseName, "_frame")
                                                    if (savedUri != null) {
                                                        Toast.makeText(context, context.getString(R.string.snapshot_saved), Toast.LENGTH_SHORT).show()
                                                    } else {
                                                        Toast.makeText(context, context.getString(R.string.snapshot_failed), Toast.LENGTH_SHORT).show()
                                                    }
                                                } catch (_: Exception) {
                                                    Toast.makeText(context, context.getString(R.string.snapshot_failed), Toast.LENGTH_SHORT).show()
                                                } finally {
                                                    if (!bmp.isRecycled) bmp.recycle()
                                                }
                                            }
                                            if (job.isCancelled && !bmp.isRecycled) {
                                                bmp.recycle()
                                            }
                                        } else {
                                            Toast.makeText(context, context.getString(R.string.snapshot_failed), Toast.LENGTH_SHORT).show()
                                        }
                                    }
                                }
                            },
                            modifier = secondaryRowKeyNav
                        ) {
                            Icon(
                                imageVector = Icons.Default.CameraAlt,
                                contentDescription = stringResource(R.string.capture_frame),
                                tint = Color.White
                            )
                        }

                        // Quality Selector Button
                        val autoLabel = stringResource(R.string.quality_auto)
                        val lowLabel = stringResource(R.string.quality_low)
                        val qualityChipText = when (selectedQualityKey) {
                            "AUTO" -> autoLabel
                            else -> selectedQualityKey
                        }
                        Box {
                            var qualityFocused by remember { mutableStateOf(false) }
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = if (selectedQualityKey != "AUTO") AccentBlue else DarkSurface,
                                modifier = Modifier
                                    .padding(horizontal = 4.dp)
                                    .border(
                                        width = if (qualityFocused) 2.dp else 0.dp,
                                        color = if (qualityFocused) AccentCyan else Color.Transparent,
                                        shape = RoundedCornerShape(8.dp)
                                    )
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    modifier = Modifier
                                        .then(secondaryRowKeyNav)
                                        .onFocusChanged { qualityFocused = it.isFocused }
                                        .clickable { showQualityMenu = true }
                                        .padding(horizontal = 8.dp, vertical = 6.dp)
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.HighQuality,
                                        contentDescription = stringResource(R.string.stream_quality),
                                        tint = Color.White,
                                        modifier = Modifier.size(16.dp)
                                    )
                                    Spacer(modifier = Modifier.width(4.dp))
                                    Text(
                                        text = qualityChipText,
                                        color = Color.White,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold,
                                        maxLines = 1
                                    )
                                }
                            }

                            DropdownMenu(
                                expanded = showQualityMenu,
                                onDismissRequest = { showQualityMenu = false }
                            ) {
                                val qualities = listOf(
                                    Triple("AUTO", autoLabel, 0 to 0),
                                    Triple("1080p", "1080p (Full HD)", 1920 to 1080),
                                    Triple("720p", "720p (HD)", 1280 to 720),
                                    Triple("480p", "480p (SD)", 854 to 480),
                                    Triple("360p", lowLabel, 640 to 360)
                                )
                                qualities.forEach { (key, label, dim) ->
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                text = label,
                                                fontWeight = if (selectedQualityKey == key) FontWeight.Bold else FontWeight.Normal,
                                                color = if (selectedQualityKey == key) AccentBlue else Color.White
                                            )
                                        },
                                        onClick = {
                                            selectedQualityKey = key
                                            val (w, h) = dim
                                            val params = if (w == 0 && h == 0) {
                                                exoPlayer.trackSelectionParameters.buildUpon()
                                                    .clearVideoSizeConstraints()
                                                    .build()
                                            } else {
                                                exoPlayer.trackSelectionParameters.buildUpon()
                                                    .setMaxVideoSize(w, h)
                                                    .build()
                                            }
                                            exoPlayer.trackSelectionParameters = params
                                            showQualityMenu = false
                                            Toast.makeText(
                                                context,
                                                context.getString(R.string.quality_selected, label),
                                                Toast.LENGTH_SHORT
                                            ).show()
                                        }
                                    )
                                }
                            }
                        }

                        // Video Trim button (only if not live)
                        if (!isLiveStream && onTrimClicked != null) {
                            VideoControlFocusButton(
                                onClick = { onTrimClicked.invoke(duration) },
                                modifier = secondaryRowKeyNav
                            ) {
                                Icon(
                                    imageVector = Icons.Default.ContentCut,
                                    contentDescription = stringResource(R.string.trim_video),
                                    tint = Color.White
                                )
                            }
                        }

                        // Speed selector (only for regular video files)
                        if (!isLiveStream) {
                            Box {
                                var speedFocused by remember { mutableStateOf(false) }
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = DarkSurface,
                                    modifier = Modifier
                                        .padding(horizontal = 4.dp)
                                        .border(
                                            width = if (speedFocused) 2.dp else 0.dp,
                                            color = if (speedFocused) AccentCyan else Color.Transparent,
                                            shape = RoundedCornerShape(8.dp)
                                        )
                                ) {
                                    IconButton(
                                        onClick = { showSpeedMenu = true },
                                        modifier = Modifier
                                            .then(secondaryRowKeyNav)
                                            .onFocusChanged { speedFocused = it.isFocused }
                                    ) {
                                        Text(
                                            text = "${playbackSpeed}x",
                                            color = AccentBlue,
                                            fontWeight = FontWeight.Bold,
                                            fontSize = 13.sp
                                        )
                                    }
                                }

                                DropdownMenu(
                                    expanded = showSpeedMenu,
                                    onDismissRequest = { showSpeedMenu = false }
                                ) {
                                    listOf(0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 2.0f).forEach { speed ->
                                        DropdownMenuItem(
                                            text = { Text("${speed}x") },
                                            onClick = {
                                                playbackSpeed = speed
                                                exoPlayer.playbackParameters = PlaybackParameters(speed)
                                                showSpeedMenu = false
                                            }
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

private fun captureVideoFrame(playerView: PlayerView, onCaptured: (Bitmap?) -> Unit) {
    val surfaceView = playerView.videoSurfaceView as? SurfaceView
    if (surfaceView != null && surfaceView.holder.surface.isValid) {
        val width = surfaceView.width
        val height = surfaceView.height
        if (width > 0 && height > 0) {
            val bitmap = try {
                Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
            } catch (_: OutOfMemoryError) {
                onCaptured(null)
                return
            }
            val handler = Handler(Looper.getMainLooper())
            try {
                PixelCopy.request(surfaceView, bitmap, { copyResult ->
                    if (copyResult == PixelCopy.SUCCESS) {
                        onCaptured(bitmap)
                    } else {
                        if (!bitmap.isRecycled) bitmap.recycle()
                        onCaptured(null)
                    }
                }, handler)
                return
            } catch (_: Exception) {
                if (!bitmap.isRecycled) bitmap.recycle()
            }
        }
    }

    val textureView = playerView.videoSurfaceView as? TextureView
    onCaptured(textureView?.bitmap)
}

private fun formatMillis(millis: Long): String {
    if (millis <= 0) return "00:00"
    val totalSeconds = millis / 1000
    val hours = totalSeconds / 3600
    val minutes = (totalSeconds % 3600) / 60
    val seconds = totalSeconds % 60
    return if (hours > 0) {
        String.format(Locale.US, "%d:%02d:%02d", hours, minutes, seconds)
    } else {
        String.format(Locale.US, "%02d:%02d", minutes, seconds)
    }
}

@Composable
private fun VideoControlFocusButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit
) {
    var isFocused by remember { mutableStateOf(false) }
    IconButton(
        onClick = onClick,
        modifier = modifier
            .clip(CircleShape)
            .background(if (isFocused) Color.White.copy(alpha = 0.22f) else Color.Transparent)
            .border(
                width = if (isFocused) 2.dp else 0.dp,
                color = if (isFocused) AccentCyan else Color.Transparent,
                shape = CircleShape
            )
            .onFocusChanged { isFocused = it.isFocused },
        content = content
    )
}
