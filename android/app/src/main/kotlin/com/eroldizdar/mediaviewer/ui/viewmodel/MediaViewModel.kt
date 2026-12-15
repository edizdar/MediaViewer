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
import kotlinx.coroutines.Dispatchers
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
    val isExternal: Boolean = false
)

class MediaViewModel(
    val repository: MediaRepository = MediaRepository()
) : ViewModel() {

    private val _galleryState = MutableStateFlow(GalleryUiState())
    val galleryState: StateFlow<GalleryUiState> = _galleryState.asStateFlow()

    private val _viewerState = MutableStateFlow<ViewerUiState?>(null)
    val viewerState: StateFlow<ViewerUiState?> = _viewerState.asStateFlow()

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
        viewModelScope.launch {
            _galleryState.update { it.copy(isLoading = true) }
            val m3uFiles = repository.queryLocalM3uFiles(context)
            _galleryState.update { it.copy(localM3uFiles = m3uFiles, isLoading = false) }
        }
    }

    fun loadMedia(context: Context) {
        viewModelScope.launch {
            _galleryState.update { it.copy(isLoading = true) }
            val currentFilter = _galleryState.value.currentFilter
            if (currentFilter == MediaTypeFilter.IPTV) {
                val m3uFiles = repository.queryLocalM3uFiles(context)
                _galleryState.update { it.copy(localM3uFiles = m3uFiles, isLoading = false) }
            } else {
                val items = repository.queryAllMedia(context, currentFilter)
                _galleryState.update { it.copy(mediaList = items, isLoading = false) }
                // Scan M3U files in background without delaying initial gallery display
                viewModelScope.launch {
                    val m3uFiles = repository.queryLocalM3uFiles(context)
                    _galleryState.update { it.copy(localM3uFiles = m3uFiles) }
                }
            }
        }
    }

    fun openMediaItem(items: List<MediaItem>, index: Int) {
        _viewerState.value = ViewerUiState(
            items = items,
            initialIndex = index.coerceIn(0, (items.size - 1).coerceAtLeast(0)),
            isExternal = false
        )
    }

    fun openExternalUri(context: Context, uri: Uri, onLoaded: () -> Unit = {}) {
        viewModelScope.launch {
            val isM3u = withContext(Dispatchers.IO) {
                val pathOrUri = uri.toString().lowercase()
                val mime = context.contentResolver.getType(uri)?.lowercase() ?: ""
                var detected = pathOrUri.endsWith(".m3u") || pathOrUri.endsWith(".m3u8") ||
                        mime.contains("mpegurl") || mime.contains("m3u")

                if (!detected) {
                    try {
                        context.contentResolver.query(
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

                // Also check file content header for #EXTM3U or #EXTINF if still not recognized
                if (!detected) {
                    try {
                        context.contentResolver.openInputStream(uri)?.use { stream ->
                            val firstLine = java.io.BufferedReader(java.io.InputStreamReader(stream)).readLine()?.trim() ?: ""
                            if (firstLine.startsWith("#EXTM3U", ignoreCase = true) || firstLine.startsWith("#EXTINF", ignoreCase = true)) {
                                detected = true
                            }
                        }
                    } catch (_: Exception) {}
                }
                detected
            }

            if (isM3u) {
                val parsedItems = com.eroldizdar.mediaviewer.util.M3uParser.parseFromUri(context, uri)
                if (parsedItems.isNotEmpty()) {
                    _viewerState.value = ViewerUiState(
                        items = parsedItems,
                        initialIndex = 0,
                        isExternal = true
                    )
                    onLoaded()
                    return@launch
                }
            }
            val item = repository.resolveUri(context, uri)
            val siblings = repository.getSiblings(context, item)
            val initialIndex = siblings.indexOfFirst { it.uriString == item.uriString }.let {
                if (it != -1) it else 0
            }
            _viewerState.value = ViewerUiState(
                items = siblings,
                initialIndex = initialIndex,
                isExternal = true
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
        return repository.deleteItem(context, item)
    }

    fun onItemDeleted(context: Context, item: MediaItem) {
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
                _viewerState.value = cur.copy(items = newItems, initialIndex = targetIndex)
            }
        }
        loadMedia(context)
    }

    fun executeDeleteAfterPermission(context: Context, item: MediaItem, onDone: (Boolean) -> Unit) {
        viewModelScope.launch {
            val success = repository.directDelete(context, item)
            if (success) {
                onItemDeleted(context, item)
            }
            onDone(success)
        }
    }

    fun deleteMediaItem(context: Context, item: MediaItem, onDone: (Boolean) -> Unit) {
        viewModelScope.launch {
            when (val result = repository.deleteItem(context, item)) {
                is DeleteRequestResult.Success -> {
                    onItemDeleted(context, item)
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
        return repository.deleteItems(context, items)
    }

    suspend fun copyItems(context: Context, items: List<MediaItem>, targetRelativeDir: String): BatchCopyResult {
        return repository.copyItems(context, items, targetRelativeDir)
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
                    initialIndex = cur.initialIndex.coerceAtMost(newItems.size - 1)
                )
            }
        }
        loadMedia(context)
    }
}
