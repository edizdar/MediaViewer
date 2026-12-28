package com.eroldizdar.mediaviewer.ui.gallery

import android.Manifest
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.view.KeyEvent as AndroidKeyEvent
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.DriveFileMove
import androidx.compose.material.icons.automirrored.filled.PlaylistPlay
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Audiotrack
import androidx.compose.material.icons.filled.BrokenImage
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Checklist
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.LiveTv
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.SelectAll
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import coil.compose.AsyncImage
import coil.request.ImageRequest
import coil.request.videoFrameMillis
import com.eroldizdar.mediaviewer.BuildConfig
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.data.SavedStream
import com.eroldizdar.mediaviewer.data.StreamManager
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import com.eroldizdar.mediaviewer.model.MediaTypeFilter
import com.eroldizdar.mediaviewer.ui.components.BannerAdView
import com.eroldizdar.mediaviewer.ui.dialogs.FileBrowserDialog
import com.eroldizdar.mediaviewer.ui.dialogs.NetworkStreamDialog
import com.eroldizdar.mediaviewer.ui.dialogs.SettingsDialog
import com.eroldizdar.mediaviewer.ui.theme.AccentAmber
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentBlueLight
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.AccentRed
import com.eroldizdar.mediaviewer.ui.theme.ChipSelected
import com.eroldizdar.mediaviewer.ui.theme.ChipUnselected
import com.eroldizdar.mediaviewer.ui.theme.DarkBackground
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.DarkSurfaceElevated
import com.eroldizdar.mediaviewer.ui.theme.TextMuted
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import com.eroldizdar.mediaviewer.ui.viewer.components.MediaInfoDialog
import com.eroldizdar.mediaviewer.ui.viewmodel.MediaViewModel
import com.eroldizdar.mediaviewer.util.AppUpdateInfo
import com.eroldizdar.mediaviewer.util.M3uParser
import com.eroldizdar.mediaviewer.util.SettingsManager
import com.eroldizdar.mediaviewer.util.ThumbnailLoader
import com.eroldizdar.mediaviewer.util.UpdateChecker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GalleryScreen(
    viewModel: MediaViewModel,
    onItemClick: (items: List<MediaItem>, index: Int) -> Unit,
    onDeleteItem: (MediaItem) -> Unit = {},
    onDeleteItems: (List<MediaItem>) -> Unit = {}
) {
    val context = LocalContext.current
    val state by viewModel.galleryState.collectAsState()

    // Permission launcher
    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { _ ->
        val hasPerms = checkMediaPermissions(context)
        viewModel.updatePermissionStatus(hasPerms, context)
    }

    var savedStreams by remember { mutableStateOf(StreamManager.getSavedStreams(context)) }
    var isDownloadingUpdate by remember { mutableStateOf(false) }
    var updateDownloadProgress by remember { mutableIntStateOf(0) }
    val lifecycleOwner = LocalLifecycleOwner.current

    // In-app file browser state & external app result launcher
    var showFileBrowser by remember { mutableStateOf(false) }
    var fileBrowserM3uOnly by remember { mutableStateOf(false) }

    fun handlePickedM3uUri(uri: Uri) {
        try {
            context.contentResolver.takePersistableUriPermission(
                uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
        } catch (_: Exception) {}
        var displayName = uri.lastPathSegment?.substringAfterLast("/") ?: "IPTV Listesi.m3u"
        try {
            context.contentResolver.query(
                uri,
                arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),
                null, null, null
            )?.use { cursor ->
                if (cursor.moveToFirst()) {
                    cursor.getString(0)?.takeIf { it.isNotBlank() }?.let { displayName = it }
                }
            }
        } catch (_: Exception) {}
        StreamManager.saveStream(
            context = context,
            name = displayName,
            url = uri.toString(),
            type = "M3U DOSYA",
            bufferMode = "BALANCED"
        )
        savedStreams = StreamManager.getSavedStreams(context)
        Toast.makeText(context, context.getString(R.string.iptv_playlist_saved), Toast.LENGTH_SHORT).show()
        viewModel.openExternalUri(context, uri)
    }

    val externalPickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val uri = result.data?.data
            if (uri != null) {
                if (fileBrowserM3uOnly) handlePickedM3uUri(uri) else viewModel.openExternalUri(context, uri)
            }
        }
    }

    // Check permissions on start and whenever returning from system Settings
    LaunchedEffect(Unit) {
        val hasPerms = checkMediaPermissions(context)
        viewModel.updatePermissionStatus(hasPerms, context)
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                val hasPerms = checkMediaPermissions(context)
                if (hasPerms && !viewModel.galleryState.value.hasPermission) {
                    viewModel.updatePermissionStatus(true, context)
                }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }

    var showSettingsDialog by remember { mutableStateOf(false) }
    var showStreamDialog by remember { mutableStateOf(false) }
    var showTopMenu by remember { mutableStateOf(false) }
    var showAboutDialog by remember { mutableStateOf(false) }
    var contextMenuTarget by remember { mutableStateOf<Pair<Int, MediaItem>?>(null) }
    var deleteConfirmItem by remember { mutableStateOf<MediaItem?>(null) }
    var infoItem by remember { mutableStateOf<MediaItem?>(null) }
    var updateInfo by remember { mutableStateOf<AppUpdateInfo?>(null) }
    var showUpdateBanner by remember { mutableStateOf(false) }
    val coroutineScope = rememberCoroutineScope()
    val tabFilters = remember {
        listOf(
            MediaTypeFilter.ALL,
            MediaTypeFilter.PHOTOS,
            MediaTypeFilter.VIDEOS,
            MediaTypeFilter.AUDIO,
            MediaTypeFilter.IPTV
        )
    }
    val pagerState = rememberPagerState(
        initialPage = tabFilters.indexOf(state.currentFilter).coerceAtLeast(0),
        pageCount = { tabFilters.size }
    )
    val gridState = rememberLazyGridState()
    var selectionMode by remember { mutableStateOf(false) }
    var selectedUris by remember { mutableStateOf<Set<String>>(emptySet()) }
    var fileOpMode by remember { mutableStateOf<String?>(null) }
    var fileOpTargets by remember { mutableStateOf<List<MediaItem>>(emptyList()) }
    var showBatchDeleteConfirm by remember { mutableStateOf(false) }
    var isFileOpRunning by remember { mutableStateOf(false) }

    LaunchedEffect(pagerState.settledPage) {
        val settledFilter = tabFilters.getOrNull(pagerState.settledPage) ?: return@LaunchedEffect
        if (settledFilter != state.currentFilter) {
            if (settledFilter == MediaTypeFilter.IPTV) {
                savedStreams = StreamManager.getSavedStreams(context)
            }
            viewModel.setFilter(settledFilter, context)
        }
    }

    LaunchedEffect(state.currentFilter) {
        gridState.scrollToItem(0, 0)
        selectionMode = false
        selectedUris = emptySet()
        val targetPage = tabFilters.indexOf(state.currentFilter)
        if (targetPage >= 0 && pagerState.currentPage != targetPage) {
            pagerState.animateScrollToPage(targetPage)
        }
    }

    // Prune stale URIs if mediaList updates while selection mode is active
    LaunchedEffect(state.mediaList) {
        if (selectedUris.isNotEmpty()) {
            val validUris = state.mediaList.map { it.uriString }.toSet()
            val pruned = selectedUris.intersect(validUris)
            if (pruned.size != selectedUris.size) {
                selectedUris = pruned
            }
        }
    }

    BackHandler(enabled = selectionMode) {
        selectionMode = false
        selectedUris = emptySet()
    }

    val triggerDelete: (MediaItem) -> Unit = { item ->
        if (SettingsManager.confirmDeleteState.value) {
            deleteConfirmItem = item
        } else {
            onDeleteItem(item)
        }
    }

    // Automatic silent background update check (2.5s after launch)
    LaunchedEffect(Unit) {
        delay(2500)
        try {
            val info = UpdateChecker.checkForUpdates(BuildConfig.VERSION_NAME)
            if (info != null && info.isNewer) {
                updateInfo = info
                showUpdateBanner = true
            }
        } catch (_: Exception) {}
    }

    Scaffold(
        containerColor = DarkBackground,
        topBar = {
            if (selectionMode) {
                val selectedItems = state.mediaList.filter { it.uriString in selectedUris }
                TopAppBar(
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = Color(0xFF1A2744),
                        titleContentColor = TextPrimary
                    ),
                    navigationIcon = {
                        IconButton(onClick = {
                            selectionMode = false
                            selectedUris = emptySet()
                        }) {
                            Icon(
                                imageVector = Icons.Default.Close,
                                contentDescription = stringResource(R.string.close),
                                tint = TextPrimary
                            )
                        }
                    },
                    title = {
                        Text(
                            text = stringResource(R.string.selected_count, selectedItems.size),
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontWeight = FontWeight.Bold,
                                fontSize = 16.sp
                            ),
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    },
                    actions = {
                        IconButton(onClick = {
                            val currentUris = state.mediaList.map { it.uriString }.toSet()
                            selectedUris = if (currentUris.isNotEmpty() && selectedUris.containsAll(currentUris)) {
                                emptySet()
                            } else {
                                currentUris
                            }
                        }) {
                            Icon(
                                imageVector = Icons.Default.SelectAll,
                                contentDescription = stringResource(R.string.select_all),
                                tint = AccentCyan
                            )
                        }
                        IconButton(onClick = {
                            if (selectedItems.isEmpty()) {
                                Toast.makeText(context, context.getString(R.string.no_items_selected), Toast.LENGTH_SHORT).show()
                            } else {
                                fileOpTargets = selectedItems
                                fileOpMode = "COPY"
                            }
                        }) {
                            Icon(
                                imageVector = Icons.Default.ContentCopy,
                                contentDescription = stringResource(R.string.copy),
                                tint = TextPrimary
                            )
                        }
                        IconButton(onClick = {
                            if (selectedItems.isEmpty()) {
                                Toast.makeText(context, context.getString(R.string.no_items_selected), Toast.LENGTH_SHORT).show()
                            } else {
                                fileOpTargets = selectedItems
                                fileOpMode = "MOVE"
                            }
                        }) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Filled.DriveFileMove,
                                contentDescription = stringResource(R.string.move),
                                tint = AccentBlue
                            )
                        }
                        IconButton(onClick = {
                            if (selectedItems.isEmpty()) {
                                Toast.makeText(context, context.getString(R.string.no_items_selected), Toast.LENGTH_SHORT).show()
                            } else {
                                showBatchDeleteConfirm = true
                            }
                        }) {
                            Icon(
                                imageVector = Icons.Default.Delete,
                                contentDescription = stringResource(R.string.delete),
                                tint = AccentRed
                            )
                        }
                    }
                )
            } else {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = DarkSurface,
                    titleContentColor = TextPrimary
                ),
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Image(
                            painter = painterResource(R.drawable.app_logo),
                            contentDescription = "Media Viewer Logo",
                            modifier = Modifier
                                .size(36.dp)
                                .clip(RoundedCornerShape(8.dp))
                        )
                        Spacer(modifier = Modifier.width(10.dp))
                        Column {
                            Text(
                                text = stringResource(R.string.app_name),
                                style = MaterialTheme.typography.titleMedium.copy(
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 18.sp
                                ),
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            if (state.currentFilter != MediaTypeFilter.IPTV && state.mediaList.isNotEmpty()) {
                                Text(
                                    text = stringResource(R.string.media_count_format, state.mediaList.size),
                                    style = MaterialTheme.typography.bodySmall.copy(
                                        color = TextSecondary,
                                        fontSize = 11.sp
                                    ),
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }
                    }
                },
                actions = {
                    if (state.currentFilter != MediaTypeFilter.IPTV && state.mediaList.isNotEmpty()) {
                        IconButton(
                            onClick = {
                                selectionMode = true
                                selectedUris = emptySet()
                            }
                        ) {
                            Icon(
                                imageVector = Icons.Default.Checklist,
                                contentDescription = stringResource(R.string.select_mode),
                                tint = TextSecondary
                            )
                        }
                    }

                    // Quick Action: IPTV / M3U Tab
                    IconButton(
                        onClick = {
                            savedStreams = StreamManager.getSavedStreams(context)
                            viewModel.setFilter(MediaTypeFilter.IPTV, context)
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Default.LiveTv,
                            contentDescription = stringResource(R.string.tab_iptv),
                            tint = if (state.currentFilter == MediaTypeFilter.IPTV) AccentCyan else TextSecondary
                        )
                    }

                    // Quick Action: Open File (In-app browser + external file manager chooser)
                    IconButton(
                        onClick = {
                            fileBrowserM3uOnly = false
                            showFileBrowser = true
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Default.FolderOpen,
                            contentDescription = stringResource(R.string.open_file),
                            tint = AccentBlue
                        )
                    }

                    // Clean Top-Right Overflow Menu (⋮)
                    Box {
                        IconButton(onClick = { showTopMenu = true }) {
                            Icon(
                                imageVector = Icons.Default.MoreVert,
                                contentDescription = stringResource(R.string.menu),
                                tint = TextPrimary
                            )
                        }

                        DropdownMenu(
                            expanded = showTopMenu,
                            onDismissRequest = { showTopMenu = false }
                        ) {
                            DropdownMenuItem(
                                text = { Text(stringResource(R.string.stream_open)) },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.Default.LiveTv,
                                        contentDescription = null,
                                        tint = AccentCyan,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showTopMenu = false
                                    showStreamDialog = true
                                }
                            )

                            DropdownMenuItem(
                                text = { Text(stringResource(R.string.refresh)) },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.Default.Refresh,
                                        contentDescription = null,
                                        tint = TextSecondary,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showTopMenu = false
                                    viewModel.loadMedia(context)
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
                                    showTopMenu = false
                                    showSettingsDialog = true
                                }
                            )

                            DropdownMenuItem(
                                text = { Text(stringResource(R.string.about_and_developer)) },
                                leadingIcon = {
                                    Icon(
                                        imageVector = Icons.Default.Info,
                                        contentDescription = null,
                                        tint = AccentCyan,
                                        modifier = Modifier.size(20.dp)
                                    )
                                },
                                onClick = {
                                    showTopMenu = false
                                    showAboutDialog = true
                                }
                            )
                        }
                    }
                }
            )
            }
        },
        bottomBar = {
            BannerAdView()
        }
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
        ) {
            // Update notification banner (when new version published on GitHub)
            val activeUpdate = updateInfo
            if (showUpdateBanner && activeUpdate != null) {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    colors = CardDefaults.cardColors(containerColor = Color(0xFF1E3A8A)),
                    shape = RoundedCornerShape(10.dp)
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = stringResource(R.string.update_available_banner, activeUpdate.tagName),
                            color = Color.White,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.weight(1f)
                        )
                        TextButton(
                            enabled = !isDownloadingUpdate,
                            onClick = {
                                if (isDownloadingUpdate) return@TextButton
                                isDownloadingUpdate = true
                                updateDownloadProgress = 0
                                coroutineScope.launch {
                                    val ok = try {
                                        UpdateChecker.downloadAndInstallApk(
                                            context = context,
                                            url = activeUpdate.downloadUrl,
                                            onProgress = { pct -> updateDownloadProgress = pct }
                                        )
                                    } catch (_: Exception) {
                                        false
                                    } finally {
                                        isDownloadingUpdate = false
                                    }
                                    if (!ok) {
                                        Toast.makeText(
                                            context,
                                            context.getString(R.string.update_download_error),
                                            Toast.LENGTH_SHORT
                                        ).show()
                                        UpdateChecker.openDownloadUrl(context, activeUpdate.downloadUrl)
                                    }
                                }
                            }
                        ) {
                            Text(
                                text = if (isDownloadingUpdate) {
                                    stringResource(R.string.update_downloading, updateDownloadProgress)
                                } else {
                                    stringResource(R.string.update_download)
                                },
                                color = AccentCyan,
                                fontWeight = FontWeight.Bold
                            )
                        }
                        IconButton(
                            onClick = { showUpdateBanner = false },
                            modifier = Modifier.size(28.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Close,
                                contentDescription = stringResource(R.string.close),
                                tint = Color.White.copy(alpha = 0.7f),
                                modifier = Modifier.size(16.dp)
                            )
                        }
                    }
                }
            }

            // Filter Tabs
            FilterTabBar(
                currentFilter = state.currentFilter,
                onFilterSelected = { filter ->
                    viewModel.setFilter(filter, context)
                }
            )

            // Content (Swipeable HorizontalPager synchronized with FilterTabBar)
            HorizontalPager(
                state = pagerState,
                userScrollEnabled = !selectionMode,
                beyondViewportPageCount = 0,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .clipToBounds()
                    .padding(horizontal = 4.dp)
            ) { page ->
                val pageFilter = tabFilters[page]
                when {
                    pageFilter == MediaTypeFilter.IPTV -> {
                        IptvTabContent(
                            savedStreams = savedStreams,
                            localM3uFiles = state.localM3uFiles,
                            onAddStream = { showStreamDialog = true },
                            onPickM3uFile = {
                                fileBrowserM3uOnly = true
                                showFileBrowser = true
                            },
                            onOpenSavedStream = { stream ->
                                val lowerUrl = stream.url.lowercase()
                                val pathPart = lowerUrl.substringBefore('?')
                                val isLocalContent = lowerUrl.startsWith("content://") || lowerUrl.startsWith("file://")
                                val isM3uPlaylist = isLocalContent ||
                                    pathPart.endsWith(".m3u") ||
                                    lowerUrl.contains("type=m3u") ||
                                    lowerUrl.contains("output=m3u") ||
                                    lowerUrl.contains("/get.php") ||
                                    stream.type.contains("M3U DOSYA", ignoreCase = true) ||
                                    stream.type.contains("IPTV (M3U)", ignoreCase = true)
                                if (isLocalContent) {
                                    viewModel.openExternalUri(context, Uri.parse(stream.url))
                                } else if (isM3uPlaylist && !pathPart.endsWith(".m3u8")) {
                                    coroutineScope.launch {
                                        try {
                                            val parsed = M3uParser.parseFromUri(context, Uri.parse(stream.url))
                                                .filter { it.uriString.contains("://") }
                                            if (parsed.isNotEmpty()) {
                                                onItemClick(parsed, 0)
                                            } else {
                                                StreamManager.setBufferMode(context, stream.bufferMode)
                                                onItemClick(listOf(stream.toMediaItem()), 0)
                                            }
                                        } catch (_: Exception) {
                                            StreamManager.setBufferMode(context, stream.bufferMode)
                                            onItemClick(listOf(stream.toMediaItem()), 0)
                                        }
                                    }
                                } else {
                                    StreamManager.setBufferMode(context, stream.bufferMode)
                                    onItemClick(listOf(stream.toMediaItem()), 0)
                                }
                            },
                            onDeleteSavedStream = { stream ->
                                StreamManager.deleteStream(context, stream.id)
                                savedStreams = StreamManager.getSavedStreams(context)
                                Toast.makeText(context, context.getString(R.string.stream_remove_success), Toast.LENGTH_SHORT).show()
                            },
                            onOpenLocalM3u = { m3uItem ->
                                StreamManager.saveStream(
                                    context = context,
                                    name = m3uItem.name,
                                    url = m3uItem.uriString,
                                    type = "M3U DOSYA",
                                    bufferMode = "BALANCED"
                                )
                                savedStreams = StreamManager.getSavedStreams(context)
                                viewModel.openExternalUri(context, m3uItem.uri)
                            }
                        )
                    }
                    !state.hasPermission -> {
                        PermissionRequiredContent(
                            onRequestPermission = {
                                requestRequiredPermissions(permissionLauncher)
                            },
                            onOpenFile = {
                                fileBrowserM3uOnly = false
                                showFileBrowser = true
                            }
                        )
                    }
                    pageFilter != state.currentFilter || state.isLoading -> {
                        Box(
                            modifier = Modifier.fillMaxSize(),
                            contentAlignment = Alignment.Center
                        ) {
                            CircularProgressIndicator(color = AccentBlue)
                        }
                    }
                    state.mediaList.isEmpty() -> {
                        EmptyGalleryContent(
                            onOpenFile = {
                                fileBrowserM3uOnly = false
                                showFileBrowser = true
                            }
                        )
                    }
                    else -> {
                        LazyVerticalGrid(
                            state = gridState,
                            columns = GridCells.Adaptive(minSize = 110.dp),
                            contentPadding = PaddingValues(4.dp),
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                            modifier = Modifier.fillMaxSize()
                        ) {
                            itemsIndexed(
                                items = state.mediaList,
                                key = { _, item -> item.uriString }
                            ) { index, item ->
                                MediaThumbnailItem(
                                    item = item,
                                    selectionMode = selectionMode,
                                    isSelected = item.uriString in selectedUris,
                                    onClick = {
                                        if (selectionMode) {
                                            selectedUris = if (item.uriString in selectedUris) {
                                                selectedUris - item.uriString
                                            } else {
                                                selectedUris + item.uriString
                                            }
                                        } else {
                                            onItemClick(state.mediaList, index)
                                        }
                                    },
                                    onLongClick = { contextMenuTarget = index to item },
                                    onDeleteShortcut = { triggerDelete(item) },
                                    onFocused = {
                                        val itemInfo = gridState.layoutInfo.visibleItemsInfo.firstOrNull { it.index == index }
                                        if (itemInfo != null) {
                                            if (itemInfo.row == 0 && (gridState.firstVisibleItemIndex > 0 || gridState.firstVisibleItemScrollOffset > 0)) {
                                                coroutineScope.launch { gridState.animateScrollToItem(0, 0) }
                                            } else if (itemInfo.offset.y < 0) {
                                                coroutineScope.launch { gridState.animateScrollBy(itemInfo.offset.y.toFloat() - 12f) }
                                            }
                                        }
                                    },
                                    onDpadUp = {
                                        val visible = gridState.layoutInfo.visibleItemsInfo
                                        val currentInfo = visible.firstOrNull { it.index == index }
                                        if (currentInfo == null) {
                                            false
                                        } else if (currentInfo.row == 0) {
                                            if (gridState.firstVisibleItemIndex > 0 || gridState.firstVisibleItemScrollOffset > 0) {
                                                coroutineScope.launch { gridState.animateScrollToItem(0, 0) }
                                                true
                                            } else {
                                                false
                                            }
                                        } else {
                                            val aboveInfo = visible.firstOrNull {
                                                it.row == currentInfo.row - 1 && it.column == currentInfo.column
                                            }
                                            if (aboveInfo == null) {
                                                val cols = (visible.maxOfOrNull { it.column } ?: 0) + 1
                                                val targetIndex = (index - cols).coerceAtLeast(0)
                                                coroutineScope.launch { gridState.scrollToItem(targetIndex, 0) }
                                                true
                                            } else {
                                                if (aboveInfo.row == 0 && (aboveInfo.offset.y < 0 || gridState.firstVisibleItemScrollOffset > 0)) {
                                                    coroutineScope.launch { gridState.animateScrollToItem(0, 0) }
                                                }
                                                false
                                            }
                                        }
                                    }
                                )
                            }
                        }
                    }
                }
            }
        }

        if (showFileBrowser) {
            FileBrowserDialog(
                m3uOnly = fileBrowserM3uOnly,
                onDismiss = { showFileBrowser = false },
                onFileSelected = { uri ->
                    if (fileBrowserM3uOnly) handlePickedM3uUri(uri) else viewModel.openExternalUri(context, uri)
                },
                onLaunchExternalIntent = { intent ->
                    try {
                        externalPickerLauncher.launch(intent)
                    } catch (_: ActivityNotFoundException) {
                        Toast.makeText(
                            context,
                            context.getString(R.string.file_browser_no_apps),
                            Toast.LENGTH_SHORT
                        ).show()
                    } catch (_: Exception) {
                        Toast.makeText(
                            context,
                            context.getString(R.string.file_browser_no_apps),
                            Toast.LENGTH_SHORT
                        ).show()
                    }
                }
            )
        }

        if (showStreamDialog) {
            NetworkStreamDialog(
                onDismiss = {
                    showStreamDialog = false
                    savedStreams = StreamManager.getSavedStreams(context)
                },
                onPlayStream = { streamItem ->
                    showStreamDialog = false
                    savedStreams = StreamManager.getSavedStreams(context)
                    onItemClick(listOf(streamItem), 0)
                },
                onPlayPlaylist = { playlistItems ->
                    showStreamDialog = false
                    savedStreams = StreamManager.getSavedStreams(context)
                    if (playlistItems.isNotEmpty()) {
                        onItemClick(playlistItems, 0)
                    }
                }
            )
        }

        if (showSettingsDialog) {
            SettingsDialog(
                onDismiss = { showSettingsDialog = false },
                onLanguageSelected = {
                    showSettingsDialog = false
                    viewModel.loadMedia(context)
                },
                onCheckUpdates = {
                    coroutineScope.launch {
                        Toast.makeText(context, context.getString(R.string.checking_updates), Toast.LENGTH_SHORT).show()
                        val info = try {
                            UpdateChecker.checkForUpdates(BuildConfig.VERSION_NAME)
                        } catch (_: Exception) {
                            null
                        }
                        if (info != null && info.isNewer) {
                            updateInfo = info
                            showUpdateBanner = true
                        } else if (info != null) {
                            Toast.makeText(context, context.getString(R.string.already_latest_version), Toast.LENGTH_LONG).show()
                        } else {
                            Toast.makeText(context, context.getString(R.string.update_check_failed), Toast.LENGTH_LONG).show()
                        }
                    }
                }
            )
        }

        if (showAboutDialog) {
            AlertDialog(
                onDismissRequest = { showAboutDialog = false },
                shape = RoundedCornerShape(16.dp),
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Image(
                            painter = painterResource(R.drawable.app_logo),
                            contentDescription = null,
                            modifier = Modifier
                                .size(32.dp)
                                .clip(RoundedCornerShape(8.dp))
                        )
                        Column {
                            Text(stringResource(R.string.app_name), fontWeight = FontWeight.Bold, fontSize = 17.sp)
                            Text("v${BuildConfig.VERSION_NAME}", fontSize = 12.sp, color = AccentCyan)
                        }
                    }
                },
                text = {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(
                            text = stringResource(R.string.about_description),
                            fontSize = 13.sp,
                            color = TextSecondary
                        )
                        HorizontalDivider(modifier = Modifier.padding(vertical = 4.dp))
                        Text(
                            text = "👨‍💻 ${stringResource(R.string.developer)}: ${stringResource(R.string.developer_name)}",
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 13.sp
                        )
                        Text(
                            text = "🌐 ${stringResource(R.string.website)}: ${stringResource(R.string.website_url)}",
                            color = AccentCyan,
                            fontSize = 13.sp,
                            modifier = Modifier.clickable {
                                try {
                                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://www.eroldizdar.tr"))
                                    context.startActivity(intent)
                                } catch (_: Exception) {}
                            }
                        )
                    }
                },
                confirmButton = {
                    TextButton(onClick = { showAboutDialog = false }) {
                        Text(stringResource(R.string.close))
                    }
                }
            )
        }

        // Long-press / TV Remote Context Menu Dialog for gallery items
        contextMenuTarget?.let { (targetIndex, targetItem) ->
            AlertDialog(
                onDismissRequest = { contextMenuTarget = null },
                containerColor = DarkSurface,
                shape = RoundedCornerShape(16.dp),
                title = {
                    Text(
                        text = targetItem.name,
                        color = TextPrimary,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis
                    )
                },
                text = {
                    Column(
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        GalleryActionMenuButton(
                            icon = Icons.Default.PlayArrow,
                            label = stringResource(R.string.open_file),
                            tint = AccentBlue,
                            onClick = {
                                contextMenuTarget = null
                                val freshIndex = state.mediaList.indexOfFirst { it.uriString == targetItem.uriString }
                                if (freshIndex >= 0) {
                                    onItemClick(state.mediaList, freshIndex)
                                } else if (targetIndex in state.mediaList.indices) {
                                    onItemClick(state.mediaList, targetIndex)
                                }
                            }
                        )
                        GalleryActionMenuButton(
                            icon = Icons.Default.Checklist,
                            label = stringResource(R.string.select_multi),
                            tint = AccentCyan,
                            onClick = {
                                contextMenuTarget = null
                                selectionMode = true
                                selectedUris = setOf(targetItem.uriString)
                            }
                        )
                        GalleryActionMenuButton(
                            icon = Icons.Default.ContentCopy,
                            label = stringResource(R.string.copy),
                            tint = TextPrimary,
                            onClick = {
                                contextMenuTarget = null
                                fileOpTargets = listOf(targetItem)
                                fileOpMode = "COPY"
                            }
                        )
                        GalleryActionMenuButton(
                            icon = Icons.AutoMirrored.Filled.DriveFileMove,
                            label = stringResource(R.string.move),
                            tint = AccentBlue,
                            onClick = {
                                contextMenuTarget = null
                                fileOpTargets = listOf(targetItem)
                                fileOpMode = "MOVE"
                            }
                        )
                        GalleryActionMenuButton(
                            icon = Icons.Default.Share,
                            label = stringResource(R.string.share),
                            tint = TextPrimary,
                            onClick = {
                                contextMenuTarget = null
                                try {
                                    val shareIntent = Intent(Intent.ACTION_SEND).apply {
                                        type = targetItem.mimeType
                                        putExtra(Intent.EXTRA_STREAM, targetItem.uri)
                                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                    }
                                    context.startActivity(Intent.createChooser(shareIntent, context.getString(R.string.share)))
                                } catch (_: Exception) {}
                            }
                        )
                        GalleryActionMenuButton(
                            icon = Icons.Default.Info,
                            label = stringResource(R.string.file_info),
                            tint = AccentCyan,
                            onClick = {
                                contextMenuTarget = null
                                infoItem = targetItem
                            }
                        )
                        HorizontalDivider(modifier = Modifier.padding(vertical = 2.dp))
                        GalleryActionMenuButton(
                            icon = Icons.Default.Delete,
                            label = stringResource(R.string.delete),
                            tint = AccentRed,
                            isDestructive = true,
                            onClick = {
                                contextMenuTarget = null
                                triggerDelete(targetItem)
                            }
                        )
                    }
                },
                confirmButton = {
                    TextButton(onClick = { contextMenuTarget = null }) {
                        Text(stringResource(R.string.cancel), color = TextSecondary)
                    }
                }
            )
        }

        // Delete Confirmation Dialog for gallery item
        deleteConfirmItem?.let { itemToDelete ->
            AlertDialog(
                onDismissRequest = { deleteConfirmItem = null },
                containerColor = DarkSurface,
                shape = RoundedCornerShape(16.dp),
                title = {
                    Text(
                        text = stringResource(R.string.delete_dialog_title),
                        color = TextPrimary,
                        fontWeight = FontWeight.Bold
                    )
                },
                text = {
                    Text(
                        text = stringResource(R.string.delete_dialog_msg, itemToDelete.name),
                        color = TextSecondary
                    )
                },
                confirmButton = {
                    Button(
                        onClick = {
                            deleteConfirmItem = null
                            onDeleteItem(itemToDelete)
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = AccentRed)
                    ) {
                        Text(stringResource(R.string.delete))
                    }
                },
                dismissButton = {
                    TextButton(onClick = { deleteConfirmItem = null }) {
                        Text(stringResource(R.string.cancel), color = TextSecondary)
                    }
                }
            )
        }

        // Media Info Dialog for gallery item
        infoItem?.let { targetItem ->
            MediaInfoDialog(
                item = targetItem,
                onDismiss = { infoItem = null }
            )
        }

        // Batch delete confirmation dialog
        if (showBatchDeleteConfirm) {
            val selectedItems = state.mediaList.filter { it.uriString in selectedUris }
            AlertDialog(
                onDismissRequest = { showBatchDeleteConfirm = false },
                containerColor = DarkSurface,
                shape = RoundedCornerShape(16.dp),
                title = {
                    Text(
                        text = stringResource(R.string.confirm_batch_delete_title, selectedItems.size),
                        color = TextPrimary,
                        fontWeight = FontWeight.Bold
                    )
                },
                text = {
                    Text(
                        text = stringResource(R.string.confirm_batch_delete_msg, selectedItems.size),
                        color = TextSecondary
                    )
                },
                confirmButton = {
                    Button(
                        onClick = {
                            showBatchDeleteConfirm = false
                            selectionMode = false
                            selectedUris = emptySet()
                            onDeleteItems(selectedItems)
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = AccentRed)
                    ) {
                        Text(stringResource(R.string.delete), color = Color.White, fontWeight = FontWeight.Bold)
                    }
                },
                dismissButton = {
                    TextButton(onClick = { showBatchDeleteConfirm = false }) {
                        Text(stringResource(R.string.cancel), color = TextSecondary)
                    }
                }
            )
        }

        // Destination Folder Picker for Copy / Move
        val activeFileOp = fileOpMode
        if (activeFileOp != null && fileOpTargets.isNotEmpty()) {
            var suggestedFolders by remember(activeFileOp) { mutableStateOf<List<String>>(emptyList()) }
            var customFolderName by remember(activeFileOp) { mutableStateOf("") }

            LaunchedEffect(activeFileOp) {
                suggestedFolders = withContext(Dispatchers.IO) {
                    viewModel.repository.listSuggestedFolders()
                }
            }

            AlertDialog(
                onDismissRequest = {
                    if (!isFileOpRunning) {
                        fileOpMode = null
                        fileOpTargets = emptyList()
                    }
                },
                containerColor = DarkSurface,
                shape = RoundedCornerShape(16.dp),
                title = {
                    Text(
                        text = stringResource(R.string.choose_destination_folder),
                        color = TextPrimary,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp
                    )
                },
                text = {
                    Column(
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        OutlinedTextField(
                            value = customFolderName,
                            onValueChange = { customFolderName = it },
                            singleLine = true,
                            label = { Text(stringResource(R.string.custom_folder_hint), fontSize = 12.sp) },
                            modifier = Modifier.fillMaxWidth()
                        )
                        Column(
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(260.dp)
                                .verticalScroll(rememberScrollState())
                        ) {
                            suggestedFolders.forEach { folderRel ->
                                GalleryActionMenuButton(
                                    icon = Icons.Default.Folder,
                                    label = folderRel,
                                    tint = AccentCyan,
                                    onClick = {
                                        val targets = fileOpTargets
                                        val mode = activeFileOp
                                        val cleanSub = customFolderName
                                            .replace(Regex("[\\\\/:*?\"<>|]"), "")
                                            .replace("..", "")
                                            .trim()
                                        val destDir = if (cleanSub.isNotEmpty()) "$folderRel/$cleanSub" else folderRel
                                        fileOpMode = null
                                        fileOpTargets = emptyList()
                                        isFileOpRunning = true
                                        coroutineScope.launch {
                                            try {
                                                val result = viewModel.copyItems(context, targets, destDir)
                                                selectionMode = false
                                                selectedUris = emptySet()
                                                if (mode == "MOVE") {
                                                    if (result.copied.isNotEmpty()) {
                                                        // Refresh gallery so newly copied items are visible even if user declines delete consent
                                                        viewModel.loadMedia(context)
                                                        if (result.failed.isNotEmpty()) {
                                                            Toast.makeText(
                                                                context,
                                                                context.getString(R.string.copy_partial, result.copied.size, result.failed.size),
                                                                Toast.LENGTH_SHORT
                                                            ).show()
                                                        }
                                                        // Delegate deletion to Activity; it shows completion toast after consent succeeds
                                                        onDeleteItems(result.copied)
                                                    } else {
                                                        Toast.makeText(
                                                            context,
                                                            context.getString(R.string.copy_partial, 0, result.failed.size),
                                                            Toast.LENGTH_SHORT
                                                        ).show()
                                                    }
                                                } else {
                                                    viewModel.loadMedia(context)
                                                    val msg = if (result.failed.isEmpty()) {
                                                        context.getString(R.string.copy_success, result.copied.size)
                                                    } else {
                                                        context.getString(R.string.copy_partial, result.copied.size, result.failed.size)
                                                    }
                                                    Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
                                                }
                                            } catch (_: Exception) {
                                                Toast.makeText(context, context.getString(R.string.file_op_failed), Toast.LENGTH_SHORT).show()
                                            } finally {
                                                isFileOpRunning = false
                                            }
                                        }
                                    }
                                )
                            }
                        }
                    }
                },
                confirmButton = {
                    TextButton(onClick = {
                        fileOpMode = null
                        fileOpTargets = emptyList()
                    }) {
                        Text(stringResource(R.string.cancel), color = TextSecondary)
                    }
                }
            )
        }

        if (isFileOpRunning) {
            AlertDialog(
                onDismissRequest = {},
                containerColor = DarkSurface,
                shape = RoundedCornerShape(14.dp),
                text = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        CircularProgressIndicator(color = AccentCyan, modifier = Modifier.size(28.dp))
                        Text(stringResource(R.string.file_op_in_progress), color = TextPrimary)
                    }
                },
                confirmButton = {}
            )
        }
    }
}

@Composable
private fun FilterTabBar(
    currentFilter: MediaTypeFilter,
    onFilterSelected: (MediaTypeFilter) -> Unit
) {
    val tabScrollState = rememberScrollState()
    val filters = listOf(
        MediaTypeFilter.ALL to stringResource(R.string.tab_all),
        MediaTypeFilter.PHOTOS to stringResource(R.string.tab_photos),
        MediaTypeFilter.VIDEOS to stringResource(R.string.tab_videos),
        MediaTypeFilter.AUDIO to stringResource(R.string.tab_audio),
        MediaTypeFilter.IPTV to stringResource(R.string.tab_iptv)
    )

    LaunchedEffect(currentFilter, tabScrollState.maxValue) {
        val idx = filters.indexOfFirst { it.first == currentFilter }
        if (idx >= 0 && tabScrollState.maxValue > 0 && filters.size > 1) {
            val targetScroll = (tabScrollState.maxValue * idx) / (filters.size - 1)
            tabScrollState.animateScrollTo(targetScroll)
        }
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(DarkSurface)
            .horizontalScroll(tabScrollState)
            .padding(horizontal = 12.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {

        filters.forEach { (filter, label) ->
            val isSelected = currentFilter == filter
            var isFocused by remember { mutableStateOf(false) }
            FilterChip(
                selected = isSelected,
                onClick = { onFilterSelected(filter) },
                modifier = Modifier
                    .onFocusChanged { isFocused = it.isFocused }
                    .border(
                        width = if (isFocused) 2.dp else 0.dp,
                        color = if (isFocused) AccentCyan else Color.Transparent,
                        shape = RoundedCornerShape(16.dp)
                    ),
                leadingIcon = if (filter == MediaTypeFilter.IPTV) {
                    {
                        Icon(
                            imageVector = Icons.Default.LiveTv,
                            contentDescription = null,
                            tint = if (isSelected) Color.White else AccentCyan,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                } else null,
                label = {
                    Text(
                        text = label,
                        style = MaterialTheme.typography.bodySmall.copy(
                            fontWeight = if (isSelected || isFocused) FontWeight.Bold else FontWeight.Normal
                        )
                    )
                },
                colors = FilterChipDefaults.filterChipColors(
                    selectedContainerColor = if (filter == MediaTypeFilter.IPTV) AccentCyan.copy(alpha = 0.85f) else ChipSelected,
                    selectedLabelColor = Color.White,
                    containerColor = ChipUnselected,
                    labelColor = if (filter == MediaTypeFilter.IPTV) AccentCyan else TextSecondary
                ),
                border = null,
                shape = RoundedCornerShape(16.dp)
            )
        }
    }
}

@Composable
private fun IptvTabContent(
    savedStreams: List<SavedStream>,
    localM3uFiles: List<MediaItem>,
    onAddStream: () -> Unit,
    onPickM3uFile: () -> Unit,
    onOpenSavedStream: (SavedStream) -> Unit,
    onDeleteSavedStream: (SavedStream) -> Unit,
    onOpenLocalM3u: (MediaItem) -> Unit
) {
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    LazyColumn(
        state = listState,
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 10.dp),
        contentPadding = PaddingValues(vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // Quick action buttons
        item {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                var addFocused by remember { mutableStateOf(false) }
                Button(
                    onClick = onAddStream,
                    colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier
                        .weight(1f)
                        .onFocusChanged {
                            addFocused = it.isFocused
                            if (it.isFocused && (listState.firstVisibleItemIndex > 0 || listState.firstVisibleItemScrollOffset > 0)) {
                                scope.launch { listState.animateScrollToItem(0, 0) }
                            }
                        }
                        .border(
                            width = if (addFocused) 2.dp else 0.dp,
                            color = if (addFocused) Color.White else Color.Transparent,
                            shape = RoundedCornerShape(10.dp)
                        )
                ) {
                    Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = stringResource(R.string.iptv_add_stream),
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                var pickFocused by remember { mutableStateOf(false) }
                Button(
                    onClick = onPickM3uFile,
                    colors = ButtonDefaults.buttonColors(containerColor = DarkSurfaceElevated),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier
                        .weight(1f)
                        .onFocusChanged {
                            pickFocused = it.isFocused
                            if (it.isFocused && (listState.firstVisibleItemIndex > 0 || listState.firstVisibleItemScrollOffset > 0)) {
                                scope.launch { listState.animateScrollToItem(0, 0) }
                            }
                        }
                        .border(
                            width = if (pickFocused) 2.dp else 1.dp,
                            color = if (pickFocused) AccentCyan else AccentCyan.copy(alpha = 0.4f),
                            shape = RoundedCornerShape(10.dp)
                        )
                ) {
                    Icon(Icons.Default.FolderOpen, contentDescription = null, tint = AccentCyan, modifier = Modifier.size(18.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = stringResource(R.string.iptv_pick_m3u),
                        color = TextPrimary,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
        }

        // Section 1: Auto-discovered local M3U / M3U8 files
        item {
            Text(
                text = stringResource(R.string.iptv_device_m3u_section),
                color = AccentCyan,
                fontWeight = FontWeight.Bold,
                fontSize = 14.sp,
                modifier = Modifier.padding(top = 4.dp)
            )
        }

        if (localM3uFiles.isEmpty()) {
            item {
                Card(
                    colors = CardDefaults.cardColors(containerColor = DarkSurfaceElevated),
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = stringResource(R.string.iptv_no_device_m3u),
                        color = TextSecondary,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(12.dp)
                    )
                }
            }
        } else {
            items(localM3uFiles, key = { "m3u_${it.uriString}" }) { m3uItem ->
                var isFocused by remember { mutableStateOf(false) }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (isFocused) AccentCyan.copy(alpha = 0.18f) else DarkSurfaceElevated)
                        .border(
                            width = if (isFocused) 2.dp else 1.dp,
                            color = if (isFocused) AccentCyan else Color.White.copy(alpha = 0.08f),
                            shape = RoundedCornerShape(10.dp)
                        )
                        .onFocusChanged { isFocused = it.isFocused }
                        .clickable { onOpenLocalM3u(m3uItem) }
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.PlaylistPlay,
                        contentDescription = null,
                        tint = AccentCyan,
                        modifier = Modifier.size(26.dp)
                    )
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = m3uItem.name,
                            color = TextPrimary,
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 14.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            text = m3uItem.path ?: m3uItem.formattedSize,
                            color = TextSecondary,
                            fontSize = 11.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Icon(
                        imageVector = Icons.Default.PlayArrow,
                        contentDescription = null,
                        tint = AccentBlue,
                        modifier = Modifier.size(22.dp)
                    )
                }
            }
        }

        // Section 2: Saved IPTV Streams & Playlists
        item {
            Text(
                text = stringResource(R.string.iptv_saved_section),
                color = AccentBlue,
                fontWeight = FontWeight.Bold,
                fontSize = 14.sp,
                modifier = Modifier.padding(top = 8.dp)
            )
        }

        items(savedStreams, key = { "stream_${it.id}" }) { stream ->
            var isFocused by remember { mutableStateOf(false) }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(if (isFocused) AccentBlue.copy(alpha = 0.22f) else DarkSurfaceElevated)
                    .border(
                        width = if (isFocused) 2.dp else 1.dp,
                        color = if (isFocused) AccentCyan else Color.White.copy(alpha = 0.08f),
                        shape = RoundedCornerShape(10.dp)
                    )
                    .onFocusChanged { isFocused = it.isFocused }
                    .clickable { onOpenSavedStream(stream) }
                    .padding(start = 12.dp, end = 4.dp, top = 10.dp, bottom = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.LiveTv,
                    contentDescription = null,
                    tint = AccentCyan,
                    modifier = Modifier.size(24.dp)
                )
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = stream.name,
                        color = TextPrimary,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 14.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${stream.type} • ${stream.url}",
                        color = TextSecondary,
                        fontSize = 11.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                if (!stream.id.startsWith("sample_")) {
                    IconButton(onClick = { onDeleteSavedStream(stream) }) {
                        Icon(
                            imageVector = Icons.Default.Delete,
                            contentDescription = stringResource(R.string.delete),
                            tint = AccentRed.copy(alpha = 0.85f),
                            modifier = Modifier.size(20.dp)
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun GalleryActionMenuButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    label: String,
    tint: Color,
    isDestructive: Boolean = false,
    onClick: () -> Unit
) {
    var isFocused by remember { mutableStateOf(false) }
    val bgColor = when {
        isFocused && isDestructive -> AccentRed.copy(alpha = 0.25f)
        isFocused -> AccentCyan.copy(alpha = 0.2f)
        isDestructive -> AccentRed.copy(alpha = 0.1f)
        else -> DarkSurfaceElevated
    }
    val borderColor = when {
        isFocused && isDestructive -> AccentRed
        isFocused -> AccentCyan
        else -> Color.Transparent
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(bgColor)
            .border(
                width = if (isFocused) 2.dp else 0.dp,
                color = borderColor,
                shape = RoundedCornerShape(10.dp)
            )
            .onFocusChanged { isFocused = it.isFocused }
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = tint,
            modifier = Modifier.size(22.dp)
        )
        Text(
            text = label,
            color = if (isDestructive) AccentRed else TextPrimary,
            fontWeight = if (isFocused || isDestructive) FontWeight.Bold else FontWeight.Medium,
            fontSize = 15.sp
        )
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun MediaThumbnailItem(
    item: MediaItem,
    selectionMode: Boolean = false,
    isSelected: Boolean = false,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    onDeleteShortcut: () -> Unit,
    onFocused: () -> Unit = {},
    onDpadUp: () -> Boolean = { false }
) {
    val context = LocalContext.current
    var isFocused by remember { mutableStateOf(false) }
    var longPressConsumed by remember { mutableStateOf(false) }

    Box(
        modifier = Modifier
            .aspectRatio(1f)
            .clip(RoundedCornerShape(8.dp))
            .background(DarkSurfaceElevated)
            .border(
                width = when {
                    isFocused -> 3.dp
                    isSelected -> 3.dp
                    else -> 0.dp
                },
                color = when {
                    isFocused -> AccentCyan
                    isSelected -> AccentBlue
                    else -> Color.Transparent
                },
                shape = RoundedCornerShape(8.dp)
            )
            .onFocusChanged {
                isFocused = it.isFocused
                if (it.isFocused) {
                    onFocused()
                } else {
                    longPressConsumed = false
                }
            }
            .onPreviewKeyEvent { event ->
                val keyCode = event.nativeKeyEvent.keyCode
                when (event.type) {
                    KeyEventType.KeyDown -> {
                        when (keyCode) {
                            AndroidKeyEvent.KEYCODE_DPAD_UP -> onDpadUp()
                            AndroidKeyEvent.KEYCODE_MENU, AndroidKeyEvent.KEYCODE_INFO -> {
                                onLongClick()
                                true
                            }
                            AndroidKeyEvent.KEYCODE_DEL,
                            AndroidKeyEvent.KEYCODE_FORWARD_DEL,
                            AndroidKeyEvent.KEYCODE_PROG_RED -> {
                                onDeleteShortcut()
                                true
                            }
                            AndroidKeyEvent.KEYCODE_DPAD_CENTER,
                            AndroidKeyEvent.KEYCODE_ENTER,
                            AndroidKeyEvent.KEYCODE_NUMPAD_ENTER -> {
                                if (event.nativeKeyEvent.isLongPress || event.nativeKeyEvent.repeatCount >= 1) {
                                    if (!longPressConsumed) {
                                        longPressConsumed = true
                                        onLongClick()
                                    }
                                    true
                                } else {
                                    false
                                }
                            }
                            else -> false
                        }
                    }
                    KeyEventType.KeyUp -> {
                        if (longPressConsumed && (
                                keyCode == AndroidKeyEvent.KEYCODE_DPAD_CENTER ||
                                keyCode == AndroidKeyEvent.KEYCODE_ENTER ||
                                keyCode == AndroidKeyEvent.KEYCODE_NUMPAD_ENTER
                            )
                        ) {
                            longPressConsumed = false
                            true
                        } else {
                            false
                        }
                    }
                    else -> false
                }
            }
            .combinedClickable(
                onClick = onClick,
                onLongClick = onLongClick
            )
    ) {
        when (item.mediaType) {
            MediaType.IMAGE -> {
                var loadFailed by remember(item.uriString) { mutableStateOf(false) }
                val lowerName = item.name.lowercase()
                val isAnimated = lowerName.endsWith(".gif") ||
                    lowerName.endsWith(".webp") ||
                    lowerName.endsWith(".apng") ||
                    lowerName.endsWith(".jxl") ||
                    item.mimeType.lowercase() in setOf("image/gif", "image/webp", "image/apng", "image/jxl")

                if (loadFailed) {
                    val extBadge = item.name.substringAfterLast('.', "").uppercase().ifBlank { "IMG" }
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .background(DarkSurfaceElevated)
                            .padding(8.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.BrokenImage,
                                contentDescription = item.name,
                                tint = TextMuted,
                                modifier = Modifier.size(28.dp)
                            )
                            Text(
                                text = extBadge,
                                color = AccentBlue,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold
                            )
                            Text(
                                text = item.name,
                                color = TextMuted,
                                fontSize = 9.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                } else {
                    AsyncImage(
                        model = ImageRequest.Builder(context)
                            .data(item.uri)
                            .size(360)
                            .crossfade(!isAnimated)
                            .build(),
                        contentDescription = item.name,
                        contentScale = ContentScale.Crop,
                        onError = { loadFailed = true },
                        onSuccess = { loadFailed = false },
                        modifier = Modifier.fillMaxSize()
                    )
                }
            }
            MediaType.VIDEO -> {
                VideoThumbnailView(item = item)

                // Video duration & play icon badge
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.verticalGradient(
                                colors = listOf(
                                    Color.Black.copy(alpha = 0.35f),
                                    Color.Transparent,
                                    Color.Black.copy(alpha = 0.75f)
                                )
                            )
                        )
                )

                // Small Play icon at top-left
                Surface(
                    shape = CircleShape,
                    color = Color.Black.copy(alpha = 0.6f),
                    modifier = Modifier
                        .padding(6.dp)
                        .size(24.dp)
                        .align(Alignment.TopStart)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = Icons.Default.PlayArrow,
                            contentDescription = null,
                            tint = Color.White,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                }

                // Duration at bottom-right
                if (item.formattedDuration.isNotEmpty()) {
                    Surface(
                        shape = RoundedCornerShape(4.dp),
                        color = Color.Black.copy(alpha = 0.75f),
                        modifier = Modifier
                            .padding(6.dp)
                            .align(Alignment.BottomEnd)
                    ) {
                        Text(
                            text = item.formattedDuration,
                            color = Color.White,
                            style = MaterialTheme.typography.bodySmall.copy(
                                fontSize = 10.sp,
                                fontWeight = FontWeight.SemiBold
                            ),
                            modifier = Modifier.padding(horizontal = 5.dp, vertical = 2.dp)
                        )
                    }
                }
            }
            MediaType.AUDIO -> {
                // Audio tile
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.linearGradient(
                                colors = listOf(DarkSurfaceElevated, AccentCyan.copy(alpha = 0.25f))
                            )
                        )
                        .padding(8.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center
                    ) {
                        Surface(
                            shape = CircleShape,
                            color = AccentCyan.copy(alpha = 0.2f),
                            modifier = Modifier.size(40.dp)
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Icon(
                                    imageVector = Icons.Default.Audiotrack,
                                    contentDescription = null,
                                    tint = AccentCyan,
                                    modifier = Modifier.size(24.dp)
                                )
                            }
                        }
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = item.name,
                            style = MaterialTheme.typography.bodySmall.copy(
                                fontSize = 11.sp,
                                color = TextPrimary
                            ),
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            textAlign = TextAlign.Center
                        )
                        if (item.formattedDuration.isNotEmpty()) {
                            Spacer(modifier = Modifier.height(2.dp))
                            Text(
                                text = item.formattedDuration,
                                style = MaterialTheme.typography.bodySmall.copy(
                                    fontSize = 10.sp,
                                    color = TextSecondary
                                )
                            )
                        }
                    }
                }
            }
        }

        if (selectionMode) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(if (isSelected) AccentBlue.copy(alpha = 0.25f) else Color.Transparent)
            )
            Surface(
                shape = CircleShape,
                color = if (isSelected) AccentCyan else Color.Black.copy(alpha = 0.55f),
                modifier = Modifier
                    .padding(6.dp)
                    .size(24.dp)
                    .align(Alignment.TopStart)
                    .border(1.5.dp, Color.White, CircleShape)
            ) {
                if (isSelected) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = Icons.Default.CheckCircle,
                            contentDescription = null,
                            tint = Color.Black,
                            modifier = Modifier.size(18.dp)
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun VideoThumbnailView(item: MediaItem) {
    val context = LocalContext.current
    var bitmap by remember(item.uriString) { mutableStateOf<Bitmap?>(null) }
    var loadFinished by remember(item.uriString) { mutableStateOf(false) }

    LaunchedEffect(item.uriString) {
        bitmap = ThumbnailLoader.loadVideoThumbnail(context, item.uri)
        loadFinished = true
    }

    val currentBmp = bitmap
    if (currentBmp != null) {
        Image(
            bitmap = currentBmp.asImageBitmap(),
            contentDescription = item.name,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize()
        )
    } else if (loadFinished) {
        val fallbackRequest = remember(context, item.uriString) {
            ImageRequest.Builder(context)
                .data(item.uri)
                .videoFrameMillis(1000)
                .crossfade(true)
                .build()
        }
        AsyncImage(
            model = fallbackRequest,
            contentDescription = item.name,
            contentScale = ContentScale.Crop,
            modifier = Modifier.fillMaxSize()
        )
    }
}

@Composable
private fun PermissionRequiredContent(
    onRequestPermission: () -> Unit,
    onOpenFile: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Surface(
            shape = CircleShape,
            color = AccentAmber.copy(alpha = 0.15f),
            modifier = Modifier.size(72.dp)
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = Icons.Default.Security,
                    contentDescription = null,
                    tint = AccentAmber,
                    modifier = Modifier.size(36.dp)
                )
            }
        }
        Spacer(modifier = Modifier.height(16.dp))
        Text(
            text = stringResource(R.string.permission_required_title),
            style = MaterialTheme.typography.titleMedium.copy(
                fontWeight = FontWeight.Bold,
                color = TextPrimary
            )
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = stringResource(R.string.permission_required_desc),
            style = MaterialTheme.typography.bodyMedium.copy(color = TextSecondary),
            textAlign = TextAlign.Center
        )
        Spacer(modifier = Modifier.height(20.dp))
        Button(
            onClick = onRequestPermission,
            colors = ButtonDefaults.buttonColors(containerColor = AccentBlue)
        ) {
            Text(stringResource(R.string.grant_permission))
        }
        Spacer(modifier = Modifier.height(12.dp))
        Button(
            onClick = onOpenFile,
            colors = ButtonDefaults.buttonColors(containerColor = ChipUnselected)
        ) {
            Icon(Icons.Default.FolderOpen, contentDescription = null, tint = AccentBlueLight)
            Spacer(modifier = Modifier.width(8.dp))
            Text(stringResource(R.string.open_file), color = TextPrimary)
        }
    }
}

@Composable
private fun EmptyGalleryContent(
    onOpenFile: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Surface(
            shape = CircleShape,
            color = DarkSurfaceElevated,
            modifier = Modifier.size(64.dp)
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = Icons.Default.Image,
                    contentDescription = null,
                    tint = TextMuted,
                    modifier = Modifier.size(32.dp)
                )
            }
        }
        Spacer(modifier = Modifier.height(16.dp))
        Text(
            text = stringResource(R.string.no_media_found),
            style = MaterialTheme.typography.titleMedium.copy(
                fontWeight = FontWeight.Bold,
                color = TextPrimary
            )
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = stringResource(R.string.no_media_found_desc),
            style = MaterialTheme.typography.bodyMedium.copy(color = TextSecondary),
            textAlign = TextAlign.Center
        )
        Spacer(modifier = Modifier.height(20.dp))
        Button(
            onClick = onOpenFile,
            colors = ButtonDefaults.buttonColors(containerColor = AccentBlue)
        ) {
            Icon(Icons.Default.FolderOpen, contentDescription = null)
            Spacer(modifier = Modifier.width(8.dp))
            Text(stringResource(R.string.open_file))
        }
    }
}

private fun checkMediaPermissions(context: Context): Boolean {
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        val img = ContextCompat.checkSelfPermission(context, Manifest.permission.READ_MEDIA_IMAGES)
        val vid = ContextCompat.checkSelfPermission(context, Manifest.permission.READ_MEDIA_VIDEO)
        val aud = ContextCompat.checkSelfPermission(context, Manifest.permission.READ_MEDIA_AUDIO)
        val visualSelected = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED
            ) == PackageManager.PERMISSION_GRANTED
        } else false
        img == PackageManager.PERMISSION_GRANTED ||
            vid == PackageManager.PERMISSION_GRANTED ||
            aud == PackageManager.PERMISSION_GRANTED ||
            visualSelected
    } else {
        val ext = ContextCompat.checkSelfPermission(context, Manifest.permission.READ_EXTERNAL_STORAGE)
        ext == PackageManager.PERMISSION_GRANTED
    }
}

private fun requestRequiredPermissions(
    launcher: androidx.activity.result.ActivityResultLauncher<Array<String>>
) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        launcher.launch(
            arrayOf(
                Manifest.permission.READ_MEDIA_IMAGES,
                Manifest.permission.READ_MEDIA_VIDEO,
                Manifest.permission.READ_MEDIA_AUDIO
            )
        )
    } else if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.Q) {
        launcher.launch(
            arrayOf(
                Manifest.permission.READ_EXTERNAL_STORAGE,
                Manifest.permission.WRITE_EXTERNAL_STORAGE
            )
        )
    } else {
        launcher.launch(arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE))
    }
}
