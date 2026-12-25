package com.eroldizdar.mediaviewer.ui.viewmodel

import android.content.Context
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.eroldizdar.mediaviewer.data.BatchCopyResult
import com.eroldizdar.mediaviewer.data.BatchDeleteResult
import com.eroldizdar.mediaviewer.data.DeleteRequestResult
import com.eroldizdar.mediaviewer.data.MediaRepository
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaTypeFilter
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class GalleryUiState(
    val mediaList: List<MediaItem> = emptyList(),
    val localM3uFiles: List<MediaItem> = emptyList(),
    val currentFilter: MediaTypeFilter = MediaTypeFilter.ALL,
    val isLoading: Boolean = false,
    val hasPermission: Boolean = false
)

data class ViewerUiState(
    val items: List<MediaItem> = emptyList(),
    val initialIndex: Int = 0,
    val isExternal: Boolean = false,
    val sessionId: Long = 0L
)

class MediaViewModel(
    val repository: MediaRepository = MediaRepository()
) : ViewModel() {

    private val _galleryState = MutableStateFlow(GalleryUiState())
    val galleryState: StateFlow<GalleryUiState> = _galleryState.asStateFlow()

    private val _viewerState = MutableStateFlow<ViewerUiState?>(null)
    val viewerState: StateFlow<ViewerUiState?> = _viewerState.asStateFlow()

    private var loadMediaJob: Job? = null
    private var loadM3uJob: Job? = null
    private var openUriJob: Job? = null
    private var nextViewerSessionId: Long = 1L

    var handledInitialIntent: Boolean = false

    fun updatePermissionStatus(granted: Boolean, context: Context) {
        _galleryState.update { it.copy(hasPermission = granted) }
        if (granted) {
            loadMedia(context)
        }
    }

    fun setFilter(filter: MediaTypeFilter, context: Context) {
        _galleryState.update { it.copy(currentFilter = filter) }
        if (filter == MediaTypeFilter.IPTV) {
            loadLocalM3uFiles(context)
        } else {
            loadMedia(context)
        }
    }

    fun loadLocalM3uFiles(context: Context) {
        val appContext = context.applicationContext
        loadMediaJob?.cancel()
        loadM3uJob?.cancel()
        loadM3uJob = viewModelScope.launch {
            _galleryState.update { it.copy(isLoading = true) }
            try {
                val m3uFiles = repository.queryLocalM3uFiles(appContext)
                _galleryState.update { it.copy(localM3uFiles = m3uFiles, isLoading = false) }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _galleryState.update { it.copy(isLoading = false) }
            }
        }
    }

    fun loadMedia(context: Context) {
        val appContext = context.applicationContext
        loadMediaJob?.cancel()
        loadMediaJob = viewModelScope.launch {
            _galleryState.update { it.copy(isLoading = true) }
            val currentFilter = _galleryState.value.currentFilter
            try {
                if (currentFilter == MediaTypeFilter.IPTV) {
                    val m3uFiles = repository.queryLocalM3uFiles(appContext)
                    _galleryState.update { it.copy(localM3uFiles = m3uFiles, isLoading = false) }
                } else {
                    val items = repository.queryAllMedia(appContext, currentFilter)
                    if (_galleryState.value.currentFilter == currentFilter) {
                        _galleryState.update { it.copy(mediaList = items, isLoading = false) }
                    } else {
                        _galleryState.update { it.copy(isLoading = false) }
                    }
                    // Scan M3U files in background without delaying initial gallery display
                    loadM3uJob?.cancel()
                    loadM3uJob = viewModelScope.launch {
                        try {
                            val m3uFiles = repository.queryLocalM3uFiles(appContext)
                            _galleryState.update { it.copy(localM3uFiles = m3uFiles) }
                        } catch (e: CancellationException) {
                            throw e
                        } catch (_: Exception) {}
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _galleryState.update { it.copy(isLoading = false) }
            }
        }
    }

    fun openMediaItem(items: List<MediaItem>, index: Int) {
        if (items.isEmpty()) return
        _viewerState.value = ViewerUiState(
            items = items,
            initialIndex = index.coerceIn(0, (items.size - 1).coerceAtLeast(0)),
            isExternal = false,
            sessionId = nextViewerSessionId++
        )
    }

    fun openExternalUri(context: Context, uri: Uri, onLoaded: () -> Unit = {}) {
        val appContext = context.applicationContext
        openUriJob?.cancel()
        openUriJob = viewModelScope.launch {
            val isM3u = withContext(Dispatchers.IO) {
                val pathOrUri = uri.toString().substringBefore('?').lowercase()
                val mime = try {
                    appContext.contentResolver.getType(uri)?.lowercase() ?: ""
                } catch (_: Exception) {
                    ""
                }
                var detected = pathOrUri.endsWith(".m3u") || pathOrUri.endsWith(".m3u8") ||
                        mime.contains("mpegurl") || mime.contains("m3u")

                if (!detected && !MediaRepository.isNetworkScheme(uri.scheme)) {
                    try {
                        appContext.contentResolver.query(
                            uri,
                            arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),
                            null, null, null
                        )?.use { cursor ->
                            if (cursor.moveToFirst()) {
                                val name = cursor.getString(0)?.lowercase() ?: ""
                                if (name.endsWith(".m3u") || name.endsWith(".m3u8")) {
                                    detected = true
                                }
                            }
                        }
                    } catch (_: Exception) {}
                }

                // Bounded header sniff (max 256 bytes, BOM-safe) for #EXTM3U or #EXTINF without OOM on large binaries
                if (!detected && !MediaRepository.isNetworkScheme(uri.scheme)) {
                    try {
                        appContext.contentResolver.openInputStream(uri)?.use { stream ->
                            val headerBuf = ByteArray(256)
                            val read = stream.read(headerBuf)
                            if (read > 0) {
                                val firstLine = String(headerBuf, 0, read, Charsets.UTF_8)
                                    .removePrefix("\uFEFF")
                                    .lineSequence()
                                    .firstOrNull()
                                    ?.trim()
                                    ?: ""
                                if (firstLine.startsWith("#EXTM3U", ignoreCase = true) ||
                                    firstLine.startsWith("#EXTINF", ignoreCase = true)
                                ) {
                                    detected = true
                                }
                            }
                        }
                    } catch (_: Exception) {}
                }
                detected
            }

            if (isM3u) {
                val parsedItems = com.eroldizdar.mediaviewer.util.M3uParser.parseFromUri(appContext, uri)
                if (parsedItems.isNotEmpty()) {
                    _viewerState.value = ViewerUiState(
                        items = parsedItems,
                        initialIndex = 0,
                        isExternal = true,
                        sessionId = nextViewerSessionId++
                    )
                    onLoaded()
                    return@launch
                }
            }
            val item = repository.resolveUri(appContext, uri)
            val canonicalUriStr = withContext(Dispatchers.IO) {
                repository.findCanonicalMediaStoreUri(appContext, item)?.toString()
            }
            val siblings = repository.getSiblings(appContext, item)
            val foundIndex = siblings.indexOfFirst {
                it.uriString == item.uriString || (canonicalUriStr != null && it.uriString == canonicalUriStr)
            }
            val viewerItems = if (foundIndex != -1) siblings else listOf(item)
            val initialIndex = if (foundIndex != -1) foundIndex else 0
            _viewerState.value = ViewerUiState(
                items = viewerItems,
                initialIndex = initialIndex,
                isExternal = true,
                sessionId = nextViewerSessionId++
            )
            onLoaded()
        }
    }

    var pendingDeleteItem: MediaItem? = null
    var pendingDeleteItems: List<MediaItem> = emptyList()
    var pendingRemainingDeleteItems: List<MediaItem> = emptyList()

    fun closeViewer() {
        _viewerState.value = null
    }

    suspend fun requestDeleteItem(context: Context, item: MediaItem): DeleteRequestResult {
        return repository.deleteItem(context.applicationContext, item)
    }

    fun onItemDeleted(context: Context, item: MediaItem) {
        _galleryState.update { cur ->
            cur.copy(mediaList = cur.mediaList.filterNot { it.uriString == item.uriString })
        }
        _viewerState.value?.let { cur ->
            val deletedIndex = cur.items.indexOfFirst { it.uriString == item.uriString }
            val newItems = cur.items.filterNot { it.uriString == item.uriString }
            if (newItems.isEmpty()) {
                _viewerState.value = null
            } else {
                val targetIndex = if (deletedIndex != -1) {
                    deletedIndex.coerceAtMost(newItems.size - 1)
                } else {
                    cur.initialIndex.coerceAtMost(newItems.size - 1)
                }
                _viewerState.value = cur.copy(
                    items = newItems,
                    initialIndex = targetIndex,
                    sessionId = nextViewerSessionId++
                )
            }
        }
        loadMedia(context)
    }

    fun executeDeleteAfterPermission(context: Context, item: MediaItem, onDone: (Boolean) -> Unit) {
        val appContext = context.applicationContext
        viewModelScope.launch {
            val success = repository.directDelete(appContext, item)
            if (success) {
                onItemDeleted(appContext, item)
            }
            onDone(success)
        }
    }

    fun deleteMediaItem(context: Context, item: MediaItem, onDone: (Boolean) -> Unit) {
        val appContext = context.applicationContext
        viewModelScope.launch {
            when (val result = repository.deleteItem(appContext, item)) {
                is DeleteRequestResult.Success -> {
                    onItemDeleted(appContext, item)
                    onDone(true)
                }
                is DeleteRequestResult.NeedsUserConsent -> {
                    // Handled via Activity launcher
                    onDone(false)
                }
                is DeleteRequestResult.Failed -> {
                    onDone(false)
                }
            }
        }
    }

    fun refreshAfterEdit(context: Context) {
        loadMedia(context)
    }

    suspend fun requestDeleteItems(context: Context, items: List<MediaItem>): BatchDeleteResult {
        return repository.deleteItems(context.applicationContext, items)
    }

    suspend fun copyItems(context: Context, items: List<MediaItem>, targetRelativeDir: String): BatchCopyResult {
        return repository.copyItems(context.applicationContext, items, targetRelativeDir)
    }

    fun onItemsDeleted(context: Context, items: List<MediaItem>) {
        if (items.isEmpty()) return
        val deletedUris = items.map { it.uriString }.toSet()
        _galleryState.update { cur ->
            cur.copy(mediaList = cur.mediaList.filterNot { it.uriString in deletedUris })
        }
        _viewerState.value?.let { cur ->
            val newItems = cur.items.filterNot { it.uriString in deletedUris }
            if (newItems.isEmpty()) {
                _viewerState.value = null
            } else {
                _viewerState.value = cur.copy(
                    items = newItems,
                    initialIndex = cur.initialIndex.coerceAtMost(newItems.size - 1),
                    sessionId = nextViewerSessionId++
                )
            }
        }
        loadMedia(context)
    }
}
