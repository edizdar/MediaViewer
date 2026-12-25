package com.eroldizdar.mediaviewer

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.animation.Crossfade
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.ui.Modifier
import android.provider.MediaStore
import androidx.lifecycle.lifecycleScope
import com.eroldizdar.mediaviewer.data.BatchDeleteResult
import com.eroldizdar.mediaviewer.data.DeleteRequestResult
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.ui.gallery.GalleryScreen
import com.eroldizdar.mediaviewer.ui.theme.MediaViewerTheme
import com.eroldizdar.mediaviewer.ui.viewmodel.MediaViewModel
import com.eroldizdar.mediaviewer.ui.viewer.MediaViewerScreen
import com.eroldizdar.mediaviewer.util.LanguageManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

class MainActivity : ComponentActivity() {

    private val viewModel: MediaViewModel by viewModels()

    private val deleteLauncher: ActivityResultLauncher<IntentSenderRequest> =
        registerForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { result ->
            val item = viewModel.pendingDeleteItem
            viewModel.pendingDeleteItem = null

            if (item != null) {
                if (result.resultCode == Activity.RESULT_OK) {
                    if (Build.VERSION.SDK_INT == Build.VERSION_CODES.Q) {
                        viewModel.executeDeleteAfterPermission(this@MainActivity, item) { success ->
                            if (success) {
                                Toast.makeText(this@MainActivity, getString(R.string.delete_success), Toast.LENGTH_SHORT).show()
                            } else {
                                Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                            }
                        }
                    } else {
                        // On Android 11+ (API 30+), MediaStore.createDeleteRequest automatically removes the file upon user consent
                        viewModel.onItemDeleted(this@MainActivity, item)
                        Toast.makeText(this@MainActivity, getString(R.string.delete_success), Toast.LENGTH_SHORT).show()
                    }
                } else if (result.resultCode == Activity.RESULT_CANCELED) {
                    // User explicitly cancelled or denied the system confirmation prompt
                } else {
                    // Custom OEM result codes (Realme UI, ColorOS, MIUI)
                    lifecycleScope.launch {
                        val exists = withContext(Dispatchers.IO) {
                            try {
                                val p = item.path
                                if (p != null && File(p).exists()) {
                                    true
                                } else {
                                    val canonical = viewModel.repository.findCanonicalMediaStoreUri(this@MainActivity, item) ?: item.uri
                                    val count = contentResolver.query(canonical, arrayOf(MediaStore.MediaColumns._ID), null, null, null)?.use { it.count } ?: 0
                                    count > 0
                                }
                            } catch (_: Exception) {
                                false
                            }
                        }
                        if (!exists) {
                            viewModel.onItemDeleted(this@MainActivity, item)
                            Toast.makeText(this@MainActivity, getString(R.string.delete_success), Toast.LENGTH_SHORT).show()
                        } else {
                            Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            } else if (viewModel.pendingDeleteItems.isNotEmpty()) {
                val consentedItems = viewModel.pendingDeleteItems
                val remainingItems = viewModel.pendingRemainingDeleteItems
                viewModel.pendingDeleteItems = emptyList()
                viewModel.pendingRemainingDeleteItems = emptyList()

                if (result.resultCode == Activity.RESULT_OK) {
                    if (Build.VERSION.SDK_INT == Build.VERSION_CODES.Q) {
                        val firstItem = consentedItems.firstOrNull()
                        if (firstItem != null) {
                            viewModel.executeDeleteAfterPermission(this@MainActivity, firstItem) { success ->
                                if (remainingItems.isNotEmpty()) {
                                    deleteMediaItemsWithPermission(remainingItems)
                                } else if (success) {
                                    Toast.makeText(this@MainActivity, getString(R.string.delete_success), Toast.LENGTH_SHORT).show()
                                } else {
                                    Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                                }
                            }
                        }
                    } else {
                        viewModel.onItemsDeleted(this@MainActivity, consentedItems)
                        Toast.makeText(
                            this@MainActivity,
                            getString(R.string.batch_delete_success, consentedItems.size),
                            Toast.LENGTH_SHORT
                        ).show()
                    }
                } else if (result.resultCode != Activity.RESULT_CANCELED && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    // Custom OEM result codes for batch delete: verify which items were actually removed
                    lifecycleScope.launch {
                        val actuallyDeleted = withContext(Dispatchers.IO) {
                            consentedItems.filter { target ->
                                try {
                                    val p = target.path
                                    if (p != null && File(p).exists()) {
                                        false
                                    } else {
                                        val canonical = viewModel.repository.findCanonicalMediaStoreUri(this@MainActivity, target) ?: target.uri
                                        val count = contentResolver.query(canonical, arrayOf(MediaStore.MediaColumns._ID), null, null, null)?.use { it.count } ?: 0
                                        count == 0
                                    }
                                } catch (_: Exception) {
                                    true
                                }
                            }
                        }
                        if (actuallyDeleted.isNotEmpty()) {
                            viewModel.onItemsDeleted(this@MainActivity, actuallyDeleted)
                            Toast.makeText(
                                this@MainActivity,
                                getString(R.string.batch_delete_success, actuallyDeleted.size),
                                Toast.LENGTH_SHORT
                            ).show()
                        } else {
                            Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            }
        }

    private fun deleteMediaItemWithPermission(itemToDelete: MediaItem) {
        lifecycleScope.launch {
            when (val result = viewModel.requestDeleteItem(this@MainActivity, itemToDelete)) {
                is DeleteRequestResult.Success -> {
                    viewModel.onItemDeleted(this@MainActivity, itemToDelete)
                    Toast.makeText(this@MainActivity, getString(R.string.delete_success), Toast.LENGTH_SHORT).show()
                }
                is DeleteRequestResult.NeedsUserConsent -> {
                    viewModel.pendingDeleteItems = emptyList()
                    viewModel.pendingRemainingDeleteItems = emptyList()
                    viewModel.pendingDeleteItem = itemToDelete
                    try {
                        deleteLauncher.launch(
                            IntentSenderRequest.Builder(result.intentSender).build()
                        )
                    } catch (e: Exception) {
                        e.printStackTrace()
                        viewModel.pendingDeleteItem = null
                        Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                    }
                }
                is DeleteRequestResult.Failed -> {
                    Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    private fun deleteMediaItemsWithPermission(items: List<MediaItem>) {
        if (items.isEmpty()) return
        lifecycleScope.launch {
            when (val result = viewModel.requestDeleteItems(this@MainActivity, items)) {
                is BatchDeleteResult.Success -> {
                    viewModel.onItemsDeleted(this@MainActivity, result.deleted)
                    Toast.makeText(
                        this@MainActivity,
                        getString(R.string.batch_delete_success, result.deleted.size),
                        Toast.LENGTH_SHORT
                    ).show()
                }
                is BatchDeleteResult.NeedsUserConsent -> {
                    if (result.alreadyDeleted.isNotEmpty()) {
                        viewModel.onItemsDeleted(this@MainActivity, result.alreadyDeleted)
                    }
                    viewModel.pendingDeleteItem = null
                    viewModel.pendingDeleteItems = result.consentItems
                    viewModel.pendingRemainingDeleteItems = result.remainingItems
                    try {
                        deleteLauncher.launch(
                            IntentSenderRequest.Builder(result.intentSender).build()
                        )
                    } catch (e: Exception) {
                        e.printStackTrace()
                        viewModel.pendingDeleteItems = emptyList()
                        viewModel.pendingRemainingDeleteItems = emptyList()
                        Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                    }
                }
                is BatchDeleteResult.Failed -> {
                    if (result.alreadyDeleted.isNotEmpty()) {
                        viewModel.onItemsDeleted(this@MainActivity, result.alreadyDeleted)
                    }
                    Toast.makeText(this@MainActivity, getString(R.string.delete_failed), Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        LanguageManager.init(this)
        com.eroldizdar.mediaviewer.util.SettingsManager.init(this)

        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        )

        if (!viewModel.handledInitialIntent) {
            handleIntent(intent)
        }

        setContent {
            val currentLang by LanguageManager.currentLanguageState

            key(currentLang) {
                MediaViewerTheme {
                    Surface(
                        modifier = Modifier.fillMaxSize(),
                        color = MaterialTheme.colorScheme.background
                    ) {
                        val viewerState by viewModel.viewerState.collectAsState()

                        Crossfade(
                            targetState = viewerState != null,
                            label = "screen_transition"
                        ) { isViewing ->
                            val state = viewerState
                            if (isViewing && state != null) {
                                key(state.sessionId, state.items.size, state.items.firstOrNull()?.uriString) {
                                    MediaViewerScreen(
                                        items = state.items,
                                        initialIndex = state.initialIndex,
                                        onBack = {
                                            viewModel.closeViewer()
                                            if (state.isExternal) {
                                                finish()
                                            }
                                        },
                                        onDelete = { itemToDelete ->
                                            deleteMediaItemWithPermission(itemToDelete)
                                        },
                                        onModified = {
                                            viewModel.refreshAfterEdit(this@MainActivity)
                                        }
                                    )
                                }
                            } else {
                                GalleryScreen(
                                    viewModel = viewModel,
                                    onItemClick = { items, index ->
                                        viewModel.openMediaItem(items, index)
                                    },
                                    onDeleteItem = { itemToDelete ->
                                        deleteMediaItemWithPermission(itemToDelete)
                                    },
                                    onDeleteItems = { itemsToDelete ->
                                        deleteMediaItemsWithPermission(itemsToDelete)
                                    }
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        LanguageManager.applyLocale(this, LanguageManager.currentLanguageState.value)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        val uri = intent?.data ?: intent?.clipData?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.uri
        if (intent?.action == Intent.ACTION_VIEW && uri != null) {
            viewModel.handledInitialIntent = true
            viewModel.openExternalUri(this, uri)
        }
    }
}
