package com.eroldizdar.mediaviewer.ui.viewer

import android.content.Intent
import android.os.Build
import android.provider.MediaStore
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.focusable
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.input.key.*
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import android.view.KeyEvent as AndroidKeyEvent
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
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.RotateLeft
import androidx.compose.material.icons.automirrored.filled.RotateRight
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.Crop
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Flip
import androidx.compose.material.icons.filled.HighQuality
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import com.eroldizdar.mediaviewer.ui.dialogs.SettingsDialog
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.automirrored.filled.QueueMusic
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Share
import com.eroldizdar.mediaviewer.data.StreamManager
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.AccentRed
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.OverlayDark
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import com.eroldizdar.mediaviewer.ui.viewer.components.AudioPlayerView
import com.eroldizdar.mediaviewer.ui.viewer.components.ImageAdjustmentSheet
import com.eroldizdar.mediaviewer.ui.viewer.components.ImageCropDialog
import com.eroldizdar.mediaviewer.ui.viewer.components.MediaInfoDialog
import com.eroldizdar.mediaviewer.ui.viewer.components.PhotoView
import com.eroldizdar.mediaviewer.ui.viewer.components.PlaylistFilmstrip
import com.eroldizdar.mediaviewer.ui.viewer.components.SmartUpscaleDialog
import com.eroldizdar.mediaviewer.ui.viewer.components.VideoPlayerView
import com.eroldizdar.mediaviewer.ui.viewer.components.VideoTrimSheet
import com.eroldizdar.mediaviewer.util.AppMode
import com.eroldizdar.mediaviewer.util.ImageEditor
import com.eroldizdar.mediaviewer.util.SettingsManager
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun MediaViewerScreen(
    items: List<MediaItem>,
    initialIndex: Int,
    onBack: () -> Unit,
    onDelete: (MediaItem) -> Unit = {},
    onModified: () -> Unit = {}
) {
    if (items.isEmpty()) {
        LaunchedEffect(Unit) {
            onBack()
        }
        return
    }

    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val pagerState = rememberPagerState(
        initialPage = initialIndex.coerceIn(0, items.size - 1),
        pageCount = { items.size }
    )

    val isAdvancedMode = SettingsManager.appModeState.value == AppMode.ADVANCED

    var controlsVisible by remember { mutableStateOf(true) }
    var isCurrentZoomed by remember { mutableStateOf(false) }

    // Dialog & Sheet States
    var showInfoDialog by remember { mutableStateOf(false) }
    var showViewerTopMenu by remember { mutableStateOf(false) }
    var showViewerSettingsDialog by remember { mutableStateOf(false) }
    var showDeleteDialog by remember { mutableStateOf(false) }
    var showAdjustmentSheet by remember { mutableStateOf(false) }
    var showUpscaleDialog by remember { mutableStateOf(false) }
    var showCropDialog by remember { mutableStateOf(false) }
    var showPlaylistFilmstrip by remember { mutableStateOf(false) }
    var showTrimSheet by remember { mutableStateOf(false) }
    var trimTotalDurationMs by remember { mutableLongStateOf(0L) }

    // Image live transform states
    var imageRotation by remember { mutableFloatStateOf(0f) }
    var isImageFlipped by remember { mutableStateOf(false) }

    val currentItem = items.getOrNull(pagerState.currentPage) ?: items.first()

    // Reset rotation, flip and zoom when user swipes to a different media / IPTV channel
    var lastInteractionTime by remember { mutableLongStateOf(System.currentTimeMillis()) }

    LaunchedEffect(pagerState.currentPage) {
        imageRotation = 0f
        isImageFlipped = false
        isCurrentZoomed = false
        controlsVisible = true
        lastInteractionTime = System.currentTimeMillis()
    }

    val focusRequester = remember { FocusRequester() }
    val deleteButtonFocusRequester = remember { FocusRequester() }
    val bookmarkButtonFocusRequester = remember { FocusRequester() }
    val videoControlsFocusRequester = remember { FocusRequester() }
    val filmstripFocusRequester = remember { FocusRequester() }
    var isRootFocused by remember { mutableStateOf(false) }
    var pendingFocusTarget by remember { mutableStateOf<String?>(null) } // "TOP", "VIDEO", "FILMSTRIP"
    var videoRemoteCommand by remember { mutableStateOf<Pair<Long, String>?>(null) }

    val isCurrentStream = currentItem.uriString.startsWith("http://") ||
        currentItem.uriString.startsWith("https://") ||
        currentItem.uriString.startsWith("rtsp://")

    // Smart BackHandler: close open menus/overlays/controls first; exit viewer only when screen is already clean
    BackHandler {
        when {
            showViewerTopMenu -> showViewerTopMenu = false
            showInfoDialog -> showInfoDialog = false
            showDeleteDialog -> showDeleteDialog = false
            showViewerSettingsDialog -> showViewerSettingsDialog = false
            showAdjustmentSheet -> showAdjustmentSheet = false
            showUpscaleDialog -> showUpscaleDialog = false
            showCropDialog -> showCropDialog = false
            showTrimSheet -> showTrimSheet = false
            showPlaylistFilmstrip -> {
                showPlaylistFilmstrip = false
                try { focusRequester.requestFocus() } catch (_: Exception) {}
            }
            controlsVisible && (currentItem.mediaType == MediaType.VIDEO || isCurrentStream) -> {
                controlsVisible = false
                try { focusRequester.requestFocus() } catch (_: Exception) {}
            }
            else -> onBack()
        }
    }

    LaunchedEffect(Unit) {
        try {
            focusRequester.requestFocus()
        } catch (_: Exception) {}
    }

    LaunchedEffect(controlsVisible, showPlaylistFilmstrip, pendingFocusTarget) {
        val target = pendingFocusTarget
        if (target != null) {
            pendingFocusTarget = null
            delay(120)
            try {
                when (target) {
                    "TOP" -> {
                        if (isCurrentStream) bookmarkButtonFocusRequester.requestFocus()
                        else deleteButtonFocusRequester.requestFocus()
                    }
                    "VIDEO" -> videoControlsFocusRequester.requestFocus()
                    "FILMSTRIP" -> filmstripFocusRequester.requestFocus()
                }
            } catch (_: Exception) {}
        } else if (!controlsVisible) {
            showPlaylistFilmstrip = false
            try {
                focusRequester.requestFocus()
            } catch (_: Exception) {}
        }
    }

    val anyModalOpen = showViewerTopMenu || showInfoDialog || showDeleteDialog ||
        showViewerSettingsDialog || showAdjustmentSheet || showUpscaleDialog ||
        showCropDialog || showTrimSheet

    // Auto-hide controls & overlay bars after 4 seconds of inactivity during Video / IPTV playback
    LaunchedEffect(controlsVisible, lastInteractionTime, pagerState.currentPage, anyModalOpen, currentItem.mediaType, isCurrentStream) {
        if (controlsVisible && !anyModalOpen && (currentItem.mediaType == MediaType.VIDEO || isCurrentStream)) {
            delay(4000L)
            controlsVisible = false
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black)
            .focusRequester(focusRequester)
            .onFocusChanged { isRootFocused = it.isFocused }
            .focusable()
            .onPreviewKeyEvent { event ->
                if (event.type == KeyEventType.KeyDown) {
                    lastInteractionTime = System.currentTimeMillis()
                }
                false
            }
            .pointerInput(Unit) {
                awaitPointerEventScope {
                    while (true) {
                        awaitPointerEvent(PointerEventPass.Initial)
                        lastInteractionTime = System.currentTimeMillis()
                    }
                }
            }
            .onKeyEvent { event ->
                if (event.type == KeyEventType.KeyDown) {
                    val keyCode = event.nativeKeyEvent.keyCode

                    // Global remote shortcuts (work whether root or toolbar is focused)
                    when (keyCode) {
                        AndroidKeyEvent.KEYCODE_DEL,
                        AndroidKeyEvent.KEYCODE_FORWARD_DEL,
                        AndroidKeyEvent.KEYCODE_PROG_RED -> {
                            if (!isCurrentStream) {
                                if (SettingsManager.confirmDeleteState.value) {
                                    showDeleteDialog = true
                                } else {
                                    onDelete(currentItem)
                                }
                                return@onKeyEvent true
                            }
                        }
                        AndroidKeyEvent.KEYCODE_MENU -> {
                            controlsVisible = true
                            showViewerTopMenu = true
                            return@onKeyEvent true
                        }
                        AndroidKeyEvent.KEYCODE_MEDIA_PLAY_PAUSE,
                        AndroidKeyEvent.KEYCODE_MEDIA_PLAY,
                        AndroidKeyEvent.KEYCODE_MEDIA_PAUSE,
                        AndroidKeyEvent.KEYCODE_SPACE -> {
                            if (currentItem.mediaType == MediaType.VIDEO) {
                                controlsVisible = true
                                videoRemoteCommand = System.currentTimeMillis() to "PLAY_PAUSE"
                                return@onKeyEvent true
                            }
                        }
                        AndroidKeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> {
                            if (currentItem.mediaType == MediaType.VIDEO) {
                                controlsVisible = true
                                videoRemoteCommand = System.currentTimeMillis() to "SEEK_FORWARD"
                                return@onKeyEvent true
                            }
                        }
                        AndroidKeyEvent.KEYCODE_MEDIA_REWIND -> {
                            if (currentItem.mediaType == MediaType.VIDEO) {
                                controlsVisible = true
                                videoRemoteCommand = System.currentTimeMillis() to "SEEK_BACKWARD"
                                return@onKeyEvent true
                            }
                        }
                        AndroidKeyEvent.KEYCODE_CHANNEL_UP,
                        AndroidKeyEvent.KEYCODE_MEDIA_NEXT -> {
                            if (pagerState.currentPage < items.size - 1) {
                                scope.launch {
                                    pagerState.animateScrollToPage(pagerState.currentPage + 1)
                                }
                                return@onKeyEvent true
                            }
                        }
                        AndroidKeyEvent.KEYCODE_CHANNEL_DOWN,
                        AndroidKeyEvent.KEYCODE_MEDIA_PREVIOUS -> {
                            if (pagerState.currentPage > 0) {
                                scope.launch {
                                    pagerState.animateScrollToPage(pagerState.currentPage - 1)
                                }
                                return@onKeyEvent true
                            }
                        }
                    }

                    // Only intercept D-pad navigation when the viewer root itself holds focus.
                    // When a toolbar button, video control, or filmstrip card has focus, let Compose handle D-pad focus traversal.
                    if (!isRootFocused) {
                        return@onKeyEvent false
                    }

                    when (keyCode) {
                        AndroidKeyEvent.KEYCODE_DPAD_CENTER, AndroidKeyEvent.KEYCODE_ENTER, AndroidKeyEvent.KEYCODE_NUMPAD_ENTER -> {
                            controlsVisible = !controlsVisible
                            if (!controlsVisible) showPlaylistFilmstrip = false
                            true
                        }
                        AndroidKeyEvent.KEYCODE_DPAD_LEFT -> {
                            if (pagerState.currentPage > 0) {
                                scope.launch {
                                    pagerState.animateScrollToPage(pagerState.currentPage - 1)
                                }
                                true
                            } else false
                        }
                        AndroidKeyEvent.KEYCODE_DPAD_RIGHT -> {
                            if (pagerState.currentPage < items.size - 1) {
                                scope.launch {
                                    pagerState.animateScrollToPage(pagerState.currentPage + 1)
                                }
                                true
                            } else false
                        }
                        AndroidKeyEvent.KEYCODE_DPAD_UP -> {
                            if (!controlsVisible) {
                                controlsVisible = true
                                pendingFocusTarget = "TOP"
                            } else {
                                try {
                                    if (isCurrentStream) {
                                        bookmarkButtonFocusRequester.requestFocus()
                                    } else {
                                        deleteButtonFocusRequester.requestFocus()
                                    }
                                } catch (_: Exception) {}
                            }
                            true
                        }
                        AndroidKeyEvent.KEYCODE_DPAD_DOWN -> {
                            if (currentItem.mediaType == MediaType.VIDEO) {
                                if (!controlsVisible || showPlaylistFilmstrip) {
                                    showPlaylistFilmstrip = false
                                    controlsVisible = true
                                    pendingFocusTarget = "VIDEO"
                                } else {
                                    try {
                                        videoControlsFocusRequester.requestFocus()
                                    } catch (_: Exception) {
                                        pendingFocusTarget = "VIDEO"
                                    }
                                }
                                true
                            } else if (items.size > 1) {
                                controlsVisible = true
                                showPlaylistFilmstrip = true
                                pendingFocusTarget = "FILMSTRIP"
                                true
                            } else {
                                controlsVisible = !controlsVisible
                                true
                            }
                        }
                        else -> false
                    }
                } else false
            }
    ) {
        // Horizontal Pager for swiping across items
        HorizontalPager(
            state = pagerState,
            userScrollEnabled = !isCurrentZoomed,
            beyondViewportPageCount = 1,
            key = { page -> "${page}_${items.getOrNull(page)?.uriString ?: page}" },
            modifier = Modifier.fillMaxSize()
        ) { page ->
            val item = items[page]
            val isCurrent = page == pagerState.currentPage

            when (item.mediaType) {
                MediaType.IMAGE -> {
                    PhotoView(
                        item = item,
                        rotation = if (isCurrent) imageRotation else 0f,
                        isFlipped = if (isCurrent) isImageFlipped else false,
                        onToggleControls = { controlsVisible = !controlsVisible },
                        onZoomChanged = { zoomed ->
                            if (isCurrent) isCurrentZoomed = zoomed
                        }
                    )
                }
                MediaType.VIDEO -> {
                    VideoPlayerView(
                        item = item,
                        isCurrentPage = isCurrent,
                        controlsVisible = controlsVisible && !showPlaylistFilmstrip,
                        onToggleControls = { controlsVisible = !controlsVisible },
                        onTrimClicked = if (isAdvancedMode) { dur ->
                            trimTotalDurationMs = dur
                            showTrimSheet = true
                        } else null,
                        playPauseFocusRequester = if (isCurrent) videoControlsFocusRequester else null,
                        onDpadUpFromControls = {
                            try { focusRequester.requestFocus() } catch (_: Exception) {}
                        },
                        onDpadDownFromControls = {
                            if (items.size > 1) {
                                showPlaylistFilmstrip = true
                                pendingFocusTarget = "FILMSTRIP"
                            } else {
                                try { focusRequester.requestFocus() } catch (_: Exception) {}
                            }
                        },
                        remoteCommand = if (isCurrent) videoRemoteCommand else null
                    )
                }
                MediaType.AUDIO -> {
                    AudioPlayerView(
                        item = item,
                        isCurrentPage = isCurrent
                    )
                }
            }
        }

        // Left Navigation Arrow Button (Previous)
        AnimatedVisibility(
            visible = controlsVisible && pagerState.currentPage > 0,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier.align(Alignment.CenterStart)
        ) {
            Surface(
                shape = CircleShape,
                color = Color.Black.copy(alpha = 0.55f),
                modifier = Modifier
                    .padding(start = 12.dp)
                    .size(44.dp)
            ) {
                IconButton(
                    onClick = {
                        scope.launch {
                            pagerState.animateScrollToPage(pagerState.currentPage - 1)
                        }
                    }
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = "Önceki",
                        tint = Color.White
                    )
                }
            }
        }

        // Right Navigation Arrow Button (Next)
        AnimatedVisibility(
            visible = controlsVisible && pagerState.currentPage < items.size - 1,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier.align(Alignment.CenterEnd)
        ) {
            Surface(
                shape = CircleShape,
                color = Color.Black.copy(alpha = 0.55f),
                modifier = Modifier
                    .padding(end = 12.dp)
                    .size(44.dp)
            ) {
                IconButton(
                    onClick = {
                        scope.launch {
                            pagerState.animateScrollToPage(pagerState.currentPage + 1)
                        }
                    }
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.ArrowForward,
                        contentDescription = "Sonraki",
                        tint = Color.White
                    )
                }
            }
        }

        // Top Overlay Bar
        AnimatedVisibility(
            visible = controlsVisible,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier.align(Alignment.TopCenter)
        ) {
            Surface(
                color = OverlayDark,
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 6.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    val returnFocusToRoot: () -> Unit = {
                        try {
                            focusRequester.requestFocus()
                        } catch (_: Exception) {}
                    }

                    ViewerFocusableIconButton(
                        onClick = onBack,
                        onDpadDown = returnFocusToRoot
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = "Geri",
                            tint = Color.White
                        )
                    }

                    Image(
                        painter = painterResource(R.drawable.app_logo),
                        contentDescription = "Media Viewer Logo",
                        modifier = Modifier
                            .size(28.dp)
                            .clip(RoundedCornerShape(6.dp))
                    )

                    Spacer(modifier = Modifier.width(8.dp))

                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = currentItem.name,
                            style = MaterialTheme.typography.titleMedium.copy(
                                color = TextPrimary,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 14.sp
                            ),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = "${pagerState.currentPage + 1} / ${items.size}",
                            style = MaterialTheme.typography.bodySmall.copy(
                                color = TextSecondary,
                                fontSize = 11.sp
                            )
                        )
                    }

                    val isStream = isCurrentStream

                    var isStreamSaved by remember(currentItem.uriString) {
                        mutableStateOf(StreamManager.getSavedStreams(context).any { it.url == currentItem.uriString })
                    }

                    // Quick Action: Share
                    ViewerFocusableIconButton(
                        onClick = {
                            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                                if (isStream) {
                                    type = "text/plain"
                                    putExtra(Intent.EXTRA_TEXT, currentItem.uriString)
                                } else {
                                    type = currentItem.mimeType
                                    putExtra(Intent.EXTRA_STREAM, currentItem.uri)
                                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                }
                            }
                            try {
                                context.startActivity(Intent.createChooser(shareIntent, context.getString(R.string.share)))
                            } catch (_: Exception) {
                                Toast.makeText(context, "Paylaşım uygulaması bulunamadı", Toast.LENGTH_SHORT).show()
                            }
                        },
                        onDpadDown = returnFocusToRoot
                    ) {
                        Icon(
                            imageVector = Icons.Default.Share,
                            contentDescription = "Paylaş",
                            tint = Color.White
                        )
                    }

                    if (isStream) {
                        // Quick Action: Bookmark Stream
                        ViewerFocusableIconButton(
                            onClick = {
                                if (isStreamSaved) {
                                    val found = StreamManager.getSavedStreams(context).firstOrNull { it.url == currentItem.uriString }
                                    if (found != null) {
                                        StreamManager.deleteStream(context, found.id)
                                    }
                                    isStreamSaved = false
                                    Toast.makeText(context, context.getString(R.string.stream_remove_success), Toast.LENGTH_SHORT).show()
                                } else {
                                    StreamManager.saveStream(
                                        context = context,
                                        name = currentItem.name,
                                        url = currentItem.uriString,
                                        type = StreamManager.inferStreamType(currentItem.uriString),
                                        bufferMode = "BALANCED"
                                    )
                                    isStreamSaved = true
                                    Toast.makeText(context, context.getString(R.string.stream_saved_success), Toast.LENGTH_SHORT).show()
                                }
                            },
                            onDpadDown = returnFocusToRoot,
                            modifier = Modifier.focusRequester(bookmarkButtonFocusRequester)
                        ) {
                            Icon(
                                imageVector = if (isStreamSaved) Icons.Default.Bookmark else Icons.Default.BookmarkBorder,
                                contentDescription = stringResource(R.string.stream_save),
                                tint = if (isStreamSaved) AccentCyan else Color.White
                            )
                        }
                    } else {
                        // Quick Action: Delete
                        ViewerFocusableIconButton(
                            onClick = {
                                if (SettingsManager.confirmDeleteState.value) {
                                    showDeleteDialog = true
                                } else {
                                    onDelete(currentItem)
                                }
                            },
                            onDpadDown = returnFocusToRoot,
                            isDestructive = true,
                            modifier = Modifier.focusRequester(deleteButtonFocusRequester)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Delete,
                                contentDescription = stringResource(R.string.delete),
                                tint = AccentRed
                            )
                        }
                    }

                    // Clean Top-Right Overflow Menu (⋮)
                    Box {
                        ViewerFocusableIconButton(
                            onClick = { showViewerTopMenu = true },
                            onDpadDown = returnFocusToRoot
                        ) {
                            Icon(
                                imageVector = Icons.Default.MoreVert,
                                contentDescription = "Diğer",
                                tint = Color.White
                            )
                        }

                        DropdownMenu(
                            expanded = showViewerTopMenu,
                            onDismissRequest = { showViewerTopMenu = false }
                        ) {
                            DropdownMenuItem(
                                text = { Text(if (showPlaylistFilmstrip) "Oynatma Şeridini Gizle" else "Oynatma Şeridini Göster") },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Filled.QueueMusic,
                                        contentDescription = null,
                                        tint = if (showPlaylistFilmstrip) AccentCyan else TextSecondary,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showViewerTopMenu = false
                                    showPlaylistFilmstrip = !showPlaylistFilmstrip
                                }
                            )

                            DropdownMenuItem(
                                text = { Text("Medya Bilgileri") },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.Default.Info,
                                        contentDescription = null,
                                        tint = AccentCyan,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showViewerTopMenu = false
                                    showInfoDialog = true
                                }
                            )

                            HorizontalDivider()

                            DropdownMenuItem(
                                text = { Text(stringResource(R.string.settings)) },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.Default.Settings,
                                        contentDescription = null,
                                        tint = TextSecondary,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showViewerTopMenu = false
                                    showViewerSettingsDialog = true
                                }
                            )
                        }
                    }
                }
            }
        }

        val showBottomContainer = showPlaylistFilmstrip || (currentItem.mediaType == MediaType.IMAGE && isAdvancedMode)

        // Bottom Controls Container (Playlist Filmstrip & Image Tools Toolbar)
        AnimatedVisibility(
            visible = controlsVisible && showBottomContainer,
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
                        .padding(bottom = 8.dp)
                ) {
                    // Playlist Filmstrip
                    if (showPlaylistFilmstrip) {
                        PlaylistFilmstrip(
                            items = items,
                            currentIndex = pagerState.currentPage,
                            onSelectIndex = { targetIdx ->
                                scope.launch {
                                    pagerState.animateScrollToPage(targetIdx)
                                }
                            },
                            activeItemFocusRequester = filmstripFocusRequester,
                            onDpadUp = {
                                showPlaylistFilmstrip = false
                                if (currentItem.mediaType == MediaType.VIDEO) {
                                    pendingFocusTarget = "VIDEO"
                                } else {
                                    try { focusRequester.requestFocus() } catch (_: Exception) {}
                                }
                            }
                        )
                    }

                    // Desktop-matching Image Toolbar (Rotate, Crop, Color Adjust, Upscale) - only in Advanced Mode
                    if (currentItem.mediaType == MediaType.IMAGE && isAdvancedMode) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 8.dp, vertical = 6.dp),
                            horizontalArrangement = Arrangement.SpaceEvenly,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            // Rotate CCW (Sola 90°)
                            IconButton(onClick = { imageRotation = (imageRotation - 90f) % 360f }) {
                                Icon(Icons.AutoMirrored.Filled.RotateLeft, contentDescription = "Sola Döndür", tint = Color.White)
                            }

                            // Rotate CW (Sağa 90°)
                            IconButton(onClick = { imageRotation = (imageRotation + 90f) % 360f }) {
                                Icon(Icons.AutoMirrored.Filled.RotateRight, contentDescription = "Sağa Döndür", tint = Color.White)
                            }

                            // Flip (Aynala)
                            IconButton(onClick = { isImageFlipped = !isImageFlipped }) {
                                Icon(Icons.Default.Flip, contentDescription = "Aynala", tint = Color.White)
                            }

                            // Crop (Kırp)
                            IconButton(onClick = { showCropDialog = true }) {
                                Icon(Icons.Default.Crop, contentDescription = "Kırp", tint = Color.White)
                            }

                            // Adjustments (Renk / Işık Ayarları)
                            IconButton(onClick = { showAdjustmentSheet = true }) {
                                Icon(Icons.Default.Palette, contentDescription = "Renk Ayarları", tint = AccentCyan)
                            }

                            // HD Upscale (HD Yap)
                            IconButton(onClick = { showUpscaleDialog = true }) {
                                Icon(Icons.Default.HighQuality, contentDescription = "HD Büyüt", tint = AccentBlue)
                            }

                            // If rotated or flipped, show quick Save button
                            if (imageRotation != 0f || isImageFlipped) {
                                IconButton(
                                    onClick = {
                                        scope.launch {
                                            val bmp = ImageEditor.loadBitmapFromUri(context, currentItem.uri, 3000)
                                            if (bmp != null) {
                                                var transformed = bmp
                                                if (imageRotation != 0f) {
                                                    transformed = ImageEditor.rotateBitmap(transformed, imageRotation)
                                                }
                                                if (isImageFlipped) {
                                                    transformed = ImageEditor.flipBitmap(transformed, true)
                                                }
                                                val savedUri = ImageEditor.saveBitmap(context, transformed, currentItem.name, "_rotated")
                                                if (savedUri != null) {
                                                    Toast.makeText(context, "Döndürülmüş fotoğraf kaydedildi!", Toast.LENGTH_SHORT).show()
                                                    imageRotation = 0f
                                                    isImageFlipped = false
                                                    onModified()
                                                }
                                            }
                                        }
                                    }
                                ) {
                                    Icon(Icons.Default.Save, contentDescription = "Kaydet", tint = AccentBlue)
                                }
                            }
                        }
                    }
                }
            }
        }

        // Info Dialog
        if (showInfoDialog) {
            MediaInfoDialog(
                item = currentItem,
                onDismiss = { showInfoDialog = false }
            )
        }

        if (showViewerSettingsDialog) {
            SettingsDialog(
                onDismiss = { showViewerSettingsDialog = false },
                onLanguageSelected = { showViewerSettingsDialog = false },
                onCheckUpdates = {}
            )
        }

        // Delete Confirmation Dialog
        if (showDeleteDialog) {
            AlertDialog(
                onDismissRequest = { showDeleteDialog = false },
                containerColor = DarkSurface,
                shape = RoundedCornerShape(16.dp),
                title = { Text(stringResource(R.string.delete_dialog_title), color = TextPrimary, fontWeight = FontWeight.Bold) },
                text = {
                    Text(
                        text = stringResource(R.string.delete_dialog_msg, currentItem.name),
                        color = TextSecondary
                    )
                },
                confirmButton = {
                    Button(
                        onClick = {
                            showDeleteDialog = false
                            onDelete(currentItem)
                        },
                        colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = AccentRed)
                    ) {
                        Text(stringResource(R.string.delete))
                    }
                },
                dismissButton = {
                    TextButton(onClick = { showDeleteDialog = false }) {
                        Text(stringResource(R.string.cancel), color = TextSecondary)
                    }
                }
            )
        }

        // Image Adjustments Sheet
        if (showAdjustmentSheet) {
            ImageAdjustmentSheet(
                item = currentItem,
                onDismiss = { showAdjustmentSheet = false },
                onSaved = { onModified() }
            )
        }

        // Smart HD Upscale Dialog
        if (showUpscaleDialog) {
            SmartUpscaleDialog(
                item = currentItem,
                onDismiss = { showUpscaleDialog = false },
                onSaved = { onModified() }
            )
        }

        // Crop Dialog
        if (showCropDialog) {
            ImageCropDialog(
                item = currentItem,
                onDismiss = { showCropDialog = false },
                onSaved = { onModified() }
            )
        }

        // Video Trim Sheet
        if (showTrimSheet) {
            VideoTrimSheet(
                item = currentItem,
                totalDurationMs = trimTotalDurationMs,
                onDismiss = { showTrimSheet = false },
                onSaved = { onModified() }
            )
        }
    }
}

@Composable
private fun ViewerFocusableIconButton(
    onClick: () -> Unit,
    onDpadDown: () -> Unit,
    modifier: Modifier = Modifier,
    isDestructive: Boolean = false,
    content: @Composable () -> Unit
) {
    var isFocused by remember { mutableStateOf(false) }
    val borderColor = if (isDestructive) AccentRed else AccentCyan
    val bgColor = if (isDestructive) AccentRed.copy(alpha = 0.25f) else Color.White.copy(alpha = 0.2f)

    IconButton(
        onClick = onClick,
        modifier = modifier
            .clip(CircleShape)
            .background(if (isFocused) bgColor else Color.Transparent)
            .border(
                width = if (isFocused) 2.dp else 0.dp,
                color = if (isFocused) borderColor else Color.Transparent,
                shape = CircleShape
            )
            .onFocusChanged { isFocused = it.isFocused }
            .onKeyEvent { event ->
                if (event.type == KeyEventType.KeyDown &&
                    event.nativeKeyEvent.keyCode == AndroidKeyEvent.KEYCODE_DPAD_DOWN
                ) {
                    onDpadDown()
                    true
                } else {
                    false
                }
            },
        content = content
    )
}
