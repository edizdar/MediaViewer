package com.eroldizdar.mediaviewer.ui.viewer.components

import android.view.KeyEvent as AndroidKeyEvent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Audiotrack
import androidx.compose.material.icons.filled.FastForward
import androidx.compose.material.icons.filled.FastRewind
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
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
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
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
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.AccentRed
import com.eroldizdar.mediaviewer.ui.theme.DarkBackground
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.DarkSurfaceElevated
import com.eroldizdar.mediaviewer.ui.theme.TextMuted
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import kotlinx.coroutines.delay
import java.util.Locale

@androidx.annotation.OptIn(UnstableApi::class)
@Composable
fun AudioPlayerView(
    item: MediaItem,
    isCurrentPage: Boolean,
    playPauseFocusRequester: FocusRequester? = null,
    onDpadUpFromControls: () -> Unit = {},
    onDpadDownFromControls: () -> Unit = {},
    remoteCommand: Pair<Long, String>? = null,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current

    val isNetworkStream = item.uriString.startsWith("http://", ignoreCase = true) ||
        item.uriString.startsWith("https://", ignoreCase = true) ||
        item.uriString.startsWith("rtsp://", ignoreCase = true)

    val exoPlayer = remember {
        val renderersFactory = DefaultRenderersFactory(context)
            .setEnableDecoderFallback(true)
            .setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON)
        val audioAttributes = AudioAttributes.Builder()
            .setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
            .build()
        ExoPlayer.Builder(context, renderersFactory)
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
    var playbackSpeed by remember(item.uriString) { mutableFloatStateOf(1.0f) }
    var showSpeedMenu by remember(item.uriString) { mutableStateOf(false) }
    var playerErrorMessage by remember(item.uriString) { mutableStateOf<String?>(null) }
    var preparedUri by remember { mutableStateOf<String?>(null) }
    var lastHandledCommandId by remember { mutableLongStateOf(-1L) }

    // Handle TV remote / keyboard playback commands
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
                val effectiveDuration = exoPlayer.duration.takeIf { it > 0L } ?: duration
                val target = if (effectiveDuration > 0L) {
                    (exoPlayer.currentPosition + 10_000L).coerceAtMost(effectiveDuration)
                } else {
                    (exoPlayer.currentPosition + 10_000L).coerceAtLeast(0L)
                }
                exoPlayer.seekTo(target)
                currentPosition = target
            }
            "SEEK_BACKWARD" -> {
                val target = (exoPlayer.currentPosition - 10_000L).coerceAtLeast(0L)
                exoPlayer.seekTo(target)
                currentPosition = target
            }
        }
    }

    // Prepare audio only when active; pause/stop when leaving page
    LaunchedEffect(item.uriString, isCurrentPage) {
        if (!isCurrentPage) {
            exoPlayer.playWhenReady = false
            exoPlayer.pause()
            if (isNetworkStream) {
                exoPlayer.stop()
                exoPlayer.clearMediaItems()
                preparedUri = null
            }
            return@LaunchedEffect
        }
        if (preparedUri != item.uriString) {
            playerErrorMessage = null
            currentPosition = 0L
            duration = 0L
            playbackSpeed = 1.0f
            exoPlayer.playbackParameters = PlaybackParameters(1.0f)
            val mediaItem = ExoMediaItem.fromUri(item.uri)
            exoPlayer.setMediaItem(mediaItem)
            exoPlayer.prepare()
            preparedUri = item.uriString
        }
        exoPlayer.volume = 1f
        exoPlayer.playWhenReady = true
        exoPlayer.play()
    }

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

    DisposableEffect(exoPlayer, item.uriString) {
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(playing: Boolean) {
                isPlaying = playing
            }

            override fun onPlayerError(error: PlaybackException) {
                val causeMsg = error.cause?.message ?: error.message ?: context.getString(R.string.stream_error_generic)
                playerErrorMessage = causeMsg
            }

            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_READY) {
                    playerErrorMessage = null
                    duration = exoPlayer.duration.coerceAtLeast(0L)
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

    DisposableEffect(exoPlayer) {
        onDispose {
            exoPlayer.release()
        }
    }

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

    // Frame-driven vinyl rotation: runs ONLY while actively playing on the current page
    var discRotation by remember(item.uriString) { mutableFloatStateOf(0f) }
    LaunchedEffect(isPlaying, isCurrentPage, item.uriString) {
        if (isPlaying && isCurrentPage) {
            var lastFrameNs = 0L
            while (true) {
                withFrameNanos { frameNs ->
                    if (lastFrameNs != 0L) {
                        val deltaSec = (frameNs - lastFrameNs) / 1_000_000_000f
                        discRotation = (discRotation + deltaSec * 30f) % 360f
                    }
                    lastFrameNs = frameNs
                }
            }
        }
    }

    val controlKeyNav = Modifier.onKeyEvent { event ->
        if (event.type == KeyEventType.KeyDown) {
            when (event.nativeKeyEvent.keyCode) {
                AndroidKeyEvent.KEYCODE_DPAD_UP -> {
                    onDpadUpFromControls()
                    true
                }
                AndroidKeyEvent.KEYCODE_DPAD_DOWN -> {
                    onDpadDownFromControls()
                    true
                }
                else -> false
            }
        } else false
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(DarkBackground)
            .verticalScroll(rememberScrollState())
            .statusBarsPadding()
            .navigationBarsPadding()
            .padding(horizontal = 24.dp, vertical = 56.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        // Rotating Vinyl / Music Disc
        Surface(
            shape = CircleShape,
            color = DarkSurfaceElevated,
            modifier = Modifier
                .size(200.dp)
                .rotate(discRotation)
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(
                        Brush.radialGradient(
                            colors = listOf(
                                AccentCyan.copy(alpha = 0.4f),
                                DarkSurfaceElevated,
                                DarkSurface
                            )
                        )
                    ),
                contentAlignment = Alignment.Center
            ) {
                Surface(
                    shape = CircleShape,
                    color = AccentBlue.copy(alpha = 0.3f),
                    modifier = Modifier.size(68.dp)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = Icons.Default.Audiotrack,
                            contentDescription = null,
                            tint = Color.White,
                            modifier = Modifier.size(34.dp)
                        )
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(24.dp))

        // Title and Format Badge
        Text(
            text = item.name,
            style = MaterialTheme.typography.titleMedium.copy(
                fontWeight = FontWeight.Bold,
                color = TextPrimary
            ),
            textAlign = TextAlign.Center,
            maxLines = 2
        )

        Spacer(modifier = Modifier.height(8.dp))

        Surface(
            shape = RoundedCornerShape(12.dp),
            color = DarkSurfaceElevated,
            modifier = Modifier.padding(4.dp)
        ) {
            val extension = item.name.substringAfterLast('.', "AUDIO").uppercase(Locale.US)
            Text(
                text = if (item.size > 0L) "$extension • ${item.formattedSize}" else extension,
                style = MaterialTheme.typography.bodySmall.copy(
                    color = AccentCyan,
                    fontWeight = FontWeight.SemiBold
                ),
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
            )
        }

        if (playerErrorMessage != null) {
            Spacer(modifier = Modifier.height(16.dp))
            Surface(
                shape = RoundedCornerShape(12.dp),
                color = DarkSurfaceElevated,
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text(
                        text = stringResource(R.string.audio_error_title),
                        color = AccentRed,
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp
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
                            exoPlayer.prepare()
                            exoPlayer.play()
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                        shape = RoundedCornerShape(8.dp)
                    ) {
                        Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(stringResource(R.string.reconnect))
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(24.dp))

        // Seekbar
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
                value = if (duration > 0L) (currentPosition.toFloat() / duration.toFloat()).coerceIn(0f, 1f) else 0f,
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
                    thumbColor = AccentCyan,
                    activeTrackColor = AccentCyan,
                    inactiveTrackColor = Color.White.copy(alpha = 0.2f)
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

        Spacer(modifier = Modifier.height(16.dp))

        // Controls
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically
        ) {
            // Speed menu
            Box {
                var speedFocused by remember { mutableStateOf(false) }
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = DarkSurfaceElevated,
                    modifier = Modifier.border(
                        width = if (speedFocused) 2.dp else 0.dp,
                        color = if (speedFocused) AccentCyan else Color.Transparent,
                        shape = RoundedCornerShape(8.dp)
                    )
                ) {
                    IconButton(
                        onClick = { showSpeedMenu = true },
                        modifier = Modifier
                            .then(controlKeyNav)
                            .onFocusChanged { speedFocused = it.isFocused }
                    ) {
                        Text(
                            text = "${playbackSpeed}x",
                            color = AccentCyan,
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

            AudioControlFocusButton(
                onClick = {
                    val target = (exoPlayer.currentPosition - 10_000L).coerceAtLeast(0L)
                    exoPlayer.seekTo(target)
                    currentPosition = target
                },
                modifier = controlKeyNav
            ) {
                Icon(
                    imageVector = Icons.Default.FastRewind,
                    contentDescription = stringResource(R.string.seek_backward_10s),
                    tint = Color.White,
                    modifier = Modifier.size(32.dp)
                )
            }

            var playFocused by remember { mutableStateOf(false) }
            Surface(
                shape = CircleShape,
                color = AccentCyan,
                modifier = Modifier
                    .size(56.dp)
                    .border(
                        width = if (playFocused) 3.dp else 0.dp,
                        color = if (playFocused) Color.White else Color.Transparent,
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
                        .then(controlKeyNav)
                        .onFocusChanged { playFocused = it.isFocused }
                ) {
                    Icon(
                        imageVector = if (isPlaying) Icons.Default.Pause else Icons.Default.PlayArrow,
                        contentDescription = stringResource(if (isPlaying) R.string.pause else R.string.play),
                        tint = Color.Black,
                        modifier = Modifier.size(32.dp)
                    )
                }
            }

            AudioControlFocusButton(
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
                modifier = controlKeyNav
            ) {
                Icon(
                    imageVector = Icons.Default.FastForward,
                    contentDescription = stringResource(R.string.seek_forward_10s),
                    tint = Color.White,
                    modifier = Modifier.size(32.dp)
                )
            }

            // Visualizer icon indicator
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = if (isPlaying) AccentCyan.copy(alpha = 0.2f) else DarkSurfaceElevated
            ) {
                Box(modifier = Modifier.padding(10.dp)) {
                    Icon(
                        imageVector = Icons.Default.GraphicEq,
                        contentDescription = null,
                        tint = if (isPlaying) AccentCyan else TextMuted,
                        modifier = Modifier.size(24.dp)
                    )
                }
            }
        }
    }
}

@Composable
private fun AudioControlFocusButton(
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
