package com.eroldizdar.mediaviewer.ui.dialogs

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ResolveInfo
import android.net.Uri
import android.os.Build
import android.os.Environment
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.InsertDriveFile
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.AudioFile
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.VideoFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.DarkSurfaceElevated
import com.eroldizdar.mediaviewer.ui.theme.TextMuted
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

private val MEDIA_EXTENSIONS = setOf(
    "jpg", "jpeg", "png", "apng", "webp", "gif", "bmp", "heic", "heif", "avif",
    "jxl", "tif", "tiff", "svg", "ico", "jp2", "dng", "raw",
    "mp4", "mkv", "avi", "mov", "3gp", "3g2", "3gpp", "3gpp2", "webm", "flv",
    "ts", "mts", "m2ts", "m4v", "wmv", "ogv", "ogm", "mpg", "mpeg", "vob",
    "mp3", "wav", "flac", "m4a", "m4b", "m4r", "aac", "ogg", "oga", "wma",
    "opus", "alac", "aiff", "aif", "amr", "ac3", "eac3", "dts", "ape", "mka",
    "m3u", "m3u8"
)

private val M3U_EXTENSIONS = setOf("m3u", "m3u8")

data class ExternalPickerApp(
    val label: String,
    val packageName: String,
    val activityName: String,
    val action: String
)

private fun queryExternalPickerApps(context: Context): List<ExternalPickerApp> {
    val pm = context.packageManager
    val results = LinkedHashMap<String, ExternalPickerApp>()
    val actions = listOf(Intent.ACTION_OPEN_DOCUMENT, Intent.ACTION_GET_CONTENT)

    for (action in actions) {
        val intent = Intent(action).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
        }
        val matches: List<ResolveInfo> = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.queryIntentActivities(intent, PackageManager.ResolveInfoFlags.of(0L))
            } else {
                @Suppress("DEPRECATION")
                pm.queryIntentActivities(intent, 0)
            }
        } catch (_: Exception) {
            emptyList()
        }
        for (ri in matches) {
            val ai = ri.activityInfo ?: continue
            if (ai.packageName == context.packageName) continue
            val key = "${ai.packageName}/${ai.name}"
            if (!results.containsKey(key)) {
                val label = try {
                    ri.loadLabel(pm).toString()
                } catch (_: Exception) {
                    ai.packageName
                }
                results[key] = ExternalPickerApp(
                    label = label,
                    packageName = ai.packageName,
                    activityName = ai.name,
                    action = action
                )
            }
        }
    }
    return results.values.sortedBy { it.label.lowercase() }
}

private fun getStorageRoots(context: Context): List<File> {
    val roots = LinkedHashMap<String, File>()
    try {
        val primary = Environment.getExternalStorageDirectory()
        if (primary != null && primary.exists() && primary.isDirectory) {
            roots[primary.absolutePath] = primary
        }
    } catch (_: Exception) {}

    // Discover removable SD/USB volumes via app-specific external dirs
    try {
        val appDirs = context.getExternalFilesDirs(null)
        for (dir in appDirs) {
            if (dir == null) continue
            val marker = "/Android/data/"
            val idx = dir.absolutePath.indexOf(marker)
            if (idx > 0) {
                val volRoot = File(dir.absolutePath.substring(0, idx))
                if (volRoot.exists() && volRoot.isDirectory) {
                    roots[volRoot.absolutePath] = volRoot
                }
            }
        }
    } catch (_: Exception) {}
    return roots.values.toList()
}

@Composable
fun FileBrowserDialog(
    m3uOnly: Boolean = false,
    onDismiss: () -> Unit,
    onFileSelected: (Uri) -> Unit,
    onLaunchExternalIntent: (Intent) -> Unit
) {
    val context = LocalContext.current
    val roots = remember { getStorageRoots(context) }
    var currentDir by remember {
        mutableStateOf(roots.firstOrNull() ?: Environment.getExternalStorageDirectory())
    }
    var filterMediaOnly by remember { mutableStateOf(!m3uOnly) }
    var entries by remember { mutableStateOf<List<File>>(emptyList()) }
    var showAppChooser by remember { mutableStateOf(false) }
    var externalApps by remember { mutableStateOf<List<ExternalPickerApp>>(emptyList()) }

    LaunchedEffect(currentDir, filterMediaOnly, m3uOnly) {
        entries = withContext(Dispatchers.IO) {
            try {
                val list = currentDir?.listFiles() ?: return@withContext emptyList()
                val filtered = list.filter { f ->
                    if (f.name.startsWith(".")) return@filter false
                    if (f.isDirectory) return@filter true
                    val ext = f.extension.lowercase()
                    when {
                        m3uOnly -> ext in M3U_EXTENSIONS
                        filterMediaOnly -> ext in MEDIA_EXTENSIONS
                        else -> true
                    }
                }
                filtered.sortedWith(compareBy({ !it.isDirectory }, { it.name.lowercase() }))
            } catch (_: Exception) {
                emptyList()
            }
        }
    }

    if (showAppChooser) {
        AlertDialog(
            onDismissRequest = { showAppChooser = false },
            containerColor = DarkSurface,
            title = {
                Text(
                    text = stringResource(R.string.file_browser_choose_app),
                    color = TextPrimary,
                    fontWeight = FontWeight.Bold,
                    fontSize = 16.sp
                )
            },
            text = {
                if (externalApps.isEmpty()) {
                    Text(
                        text = stringResource(R.string.file_browser_no_apps),
                        color = TextSecondary,
                        fontSize = 14.sp
                    )
                } else {
                    LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(max = 320.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        items(externalApps, key = { "${it.packageName}/${it.activityName}" }) { app ->
                            Surface(
                                color = DarkSurfaceElevated,
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        showAppChooser = false
                                        val intent = Intent(app.action).apply {
                                            addCategory(Intent.CATEGORY_OPENABLE)
                                            type = "*/*"
                                            setClassName(app.packageName, app.activityName)
                                        }
                                        onDismiss()
                                        onLaunchExternalIntent(intent)
                                    }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 12.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                                        contentDescription = null,
                                        tint = AccentBlue,
                                        modifier = Modifier.size(20.dp)
                                    )
                                    Spacer(Modifier.width(12.dp))
                                    Column {
                                        Text(
                                            text = app.label,
                                            color = TextPrimary,
                                            fontWeight = FontWeight.Medium,
                                            fontSize = 14.sp,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                        Text(
                                            text = app.packageName,
                                            color = TextMuted,
                                            fontSize = 11.sp,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showAppChooser = false }) {
                    Text(stringResource(R.string.close), color = TextSecondary)
                }
            }
        )
        return
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = DarkSurface,
        title = {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    text = stringResource(R.string.file_browser_title),
                    color = TextPrimary,
                    fontWeight = FontWeight.Bold,
                    fontSize = 17.sp
                )
                if (!m3uOnly) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        FilterChip(
                            selected = filterMediaOnly,
                            onClick = { filterMediaOnly = true },
                            label = { Text(stringResource(R.string.file_browser_filter_media), fontSize = 11.sp) }
                        )
                        FilterChip(
                            selected = !filterMediaOnly,
                            onClick = { filterMediaOnly = false },
                            label = { Text(stringResource(R.string.file_browser_filter_all), fontSize = 11.sp) }
                        )
                    }
                }
            }
        },
        text = {
            Column(modifier = Modifier.fillMaxWidth()) {
                // Storage root switcher when multiple volumes exist (SD / USB)
                if (roots.size > 1) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(bottom = 6.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        roots.forEachIndexed { idx, root ->
                            val label = if (idx == 0) "Internal" else root.name
                            FilterChip(
                                selected = currentDir.absolutePath.startsWith(root.absolutePath),
                                onClick = { currentDir = root },
                                label = { Text(label, fontSize = 11.sp, maxLines = 1) }
                            )
                        }
                    }
                }

                // Current path + Up button
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    val parent = currentDir.parentFile
                    val canGoUp = parent != null && parent.canRead()
                    IconButton(
                        onClick = { if (parent != null && canGoUp) currentDir = parent },
                        enabled = canGoUp,
                        modifier = Modifier.size(36.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.ArrowUpward,
                            contentDescription = stringResource(R.string.file_browser_up),
                            tint = if (canGoUp) AccentCyan else TextMuted,
                            modifier = Modifier.size(20.dp)
                        )
                    }
                    Text(
                        text = currentDir.absolutePath,
                        color = TextSecondary,
                        fontSize = 12.sp,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                }
                HorizontalDivider(color = DarkSurfaceElevated)
                Spacer(Modifier.height(6.dp))

                if (entries.isEmpty()) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(180.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = stringResource(R.string.file_browser_empty),
                            color = TextMuted,
                            fontSize = 13.sp
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 180.dp, max = 340.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp)
                    ) {
                        items(entries, key = { it.absolutePath }) { file ->
                            val ext = file.extension.lowercase()
                            val icon = when {
                                file.isDirectory -> Icons.Default.Folder
                                ext in setOf("jpg", "jpeg", "png", "apng", "webp", "gif", "bmp", "heic", "heif", "avif", "jxl", "tif", "tiff", "svg", "ico") -> Icons.Default.Image
                                ext in setOf("mp4", "mkv", "avi", "mov", "3gp", "3g2", "3gpp", "3gpp2", "webm", "flv", "ts", "m4v", "wmv", "ogv") -> Icons.Default.VideoFile
                                ext in setOf("mp3", "wav", "flac", "m4a", "aac", "ogg", "opus", "wma", "amr") -> Icons.Default.AudioFile
                                else -> Icons.AutoMirrored.Filled.InsertDriveFile
                            }
                            val tint = when {
                                file.isDirectory -> AccentBlue
                                icon == Icons.Default.VideoFile -> AccentCyan
                                else -> TextSecondary
                            }
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        if (file.isDirectory) {
                                            currentDir = file
                                        } else {
                                            onDismiss()
                                            onFileSelected(Uri.fromFile(file))
                                        }
                                    }
                                    .padding(horizontal = 8.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(
                                    imageVector = icon,
                                    contentDescription = null,
                                    tint = tint,
                                    modifier = Modifier.size(22.dp)
                                )
                                Spacer(Modifier.width(10.dp))
                                Text(
                                    text = file.name,
                                    color = TextPrimary,
                                    fontSize = 14.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f)
                                )
                            }
                        }
                    }
                }
            }
        },
        dismissButton = {
            TextButton(
                onClick = {
                    externalApps = queryExternalPickerApps(context)
                    showAppChooser = true
                }
            ) {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                    contentDescription = null,
                    tint = AccentCyan,
                    modifier = Modifier.size(16.dp)
                )
                Spacer(Modifier.width(4.dp))
                Text(stringResource(R.string.file_browser_pick_app), color = AccentCyan)
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.close), color = TextSecondary)
            }
        }
    )
}
