package com.eroldizdar.mediaviewer.ui.dialogs

import android.content.ClipboardManager
import android.content.Context
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.LiveTv
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.data.SavedStream
import com.eroldizdar.mediaviewer.data.StreamManager
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.AccentRed
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.TextMuted
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import com.eroldizdar.mediaviewer.util.M3uParser
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NetworkStreamDialog(
    onDismiss: () -> Unit,
    onPlayStream: (MediaItem) -> Unit,
    onPlayPlaylist: (List<MediaItem>) -> Unit = {}
) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()
    var selectedTabIndex by remember { mutableIntStateOf(0) } // 0: Enter URL, 1: Saved Streams

    var urlText by remember { mutableStateOf("") }
    var nameText by remember { mutableStateOf("") }
    var saveStreamChecked by remember { mutableStateOf(true) }
    var bufferMode by remember { mutableStateOf(StreamManager.getBufferMode(context)) }
    var isLoadingM3u by remember { mutableStateOf(false) }

    var savedStreams by remember { mutableStateOf(StreamManager.getSavedStreams(context)) }

    fun isValidStreamUrl(url: String): Boolean {
        val lower = url.lowercase()
        return lower.startsWith("http://") ||
            lower.startsWith("https://") ||
            lower.startsWith("rtsp://") ||
            lower.startsWith("rtmp://") ||
            lower.startsWith("udp://") ||
            lower.startsWith("content://") ||
            lower.startsWith("file://")
    }

    fun isM3uChannelPlaylistUrl(url: String, type: String = ""): Boolean {
        val pathPart = url.substringBefore('?').lowercase()
        val lower = url.lowercase()
        val isLocalContent = lower.startsWith("content://") || lower.startsWith("file://")
        if (isLocalContent) return true
        // Never treat direct HLS .m3u8 media/master playlists as IPTV channel lists
        if (pathPart.endsWith(".m3u8")) return false
        return pathPart.endsWith(".m3u") ||
            lower.contains("type=m3u") ||
            lower.contains("output=m3u") ||
            lower.contains("/get.php") ||
            type.contains("M3U DOSYA", ignoreCase = true) ||
            type.contains("IPTV (M3U)", ignoreCase = true)
    }

    fun launchStreamOrPlaylist(stream: SavedStream) {
        if (isLoadingM3u) return
        StreamManager.setBufferMode(context, stream.bufferMode)
        val streamItem = stream.toMediaItem()
        if (isM3uChannelPlaylistUrl(stream.url, stream.type)) {
            coroutineScope.launch {
                isLoadingM3u = true
                try {
                    val parsed = M3uParser.parseFromUri(context, Uri.parse(stream.url))
                    val validParsed = parsed.filter { it.uriString.contains("://") }
                    onDismiss()
                    if (validParsed.isNotEmpty()) {
                        onPlayPlaylist(validParsed)
                    } else {
                        onPlayStream(streamItem)
                    }
                } catch (_: Exception) {
                    onDismiss()
                    onPlayStream(streamItem)
                } finally {
                    isLoadingM3u = false
                }
            }
        } else {
            onDismiss()
            onPlayStream(streamItem)
        }
    }

    AlertDialog(
        onDismissRequest = { if (!isLoadingM3u) onDismiss() },
        containerColor = DarkSurface,
        shape = RoundedCornerShape(20.dp),
        title = {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.LiveTv,
                    contentDescription = null,
                    tint = AccentCyan,
                    modifier = Modifier.size(26.dp)
                )
                Text(
                    text = stringResource(R.string.stream_dialog_title),
                    style = MaterialTheme.typography.titleMedium.copy(
                        fontWeight = FontWeight.Bold,
                        color = TextPrimary
                    ),
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }
        },
        text = {
            Column(modifier = Modifier.fillMaxWidth()) {
                PrimaryTabRow(
                    selectedTabIndex = selectedTabIndex,
                    containerColor = Color.Transparent,
                    contentColor = AccentBlue
                ) {
                    Tab(
                        selected = selectedTabIndex == 0,
                        onClick = { if (!isLoadingM3u) selectedTabIndex = 0 },
                        text = {
                            Text(
                                text = stringResource(R.string.stream_tab_url),
                                fontSize = 13.sp,
                                fontWeight = if (selectedTabIndex == 0) FontWeight.Bold else FontWeight.Normal,
                                color = if (selectedTabIndex == 0) AccentBlue else TextSecondary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    )
                    Tab(
                        selected = selectedTabIndex == 1,
                        onClick = { if (!isLoadingM3u) selectedTabIndex = 1 },
                        text = {
                            Text(
                                text = stringResource(R.string.stream_tab_saved, savedStreams.size),
                                fontSize = 13.sp,
                                fontWeight = if (selectedTabIndex == 1) FontWeight.Bold else FontWeight.Normal,
                                color = if (selectedTabIndex == 1) AccentBlue else TextSecondary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    )
                }

                Spacer(modifier = Modifier.height(14.dp))

                if (selectedTabIndex == 0) {
                    Column(
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .verticalScroll(rememberScrollState())
                    ) {
                        Text(
                            text = stringResource(R.string.stream_url_hint_desc),
                            fontSize = 12.sp,
                            color = TextSecondary
                        )

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            OutlinedTextField(
                                value = urlText,
                                onValueChange = { urlText = it },
                                placeholder = {
                                    Text(
                                        text = stringResource(R.string.stream_url_placeholder),
                                        fontSize = 12.sp,
                                        color = TextMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                },
                                modifier = Modifier.weight(1f),
                                singleLine = true,
                                enabled = !isLoadingM3u,
                                colors = OutlinedTextFieldDefaults.colors(
                                    focusedBorderColor = AccentBlue,
                                    unfocusedBorderColor = Color(0xFF2E3846),
                                    focusedTextColor = TextPrimary,
                                    unfocusedTextColor = TextPrimary
                                ),
                                shape = RoundedCornerShape(10.dp)
                            )

                            OutlinedButton(
                                enabled = !isLoadingM3u,
                                onClick = {
                                    try {
                                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                                        val clipData = clipboard?.primaryClip
                                        if (clipData != null && clipData.itemCount > 0) {
                                            val pasted = clipData.getItemAt(0)?.text?.toString()?.trim() ?: ""
                                            if (pasted.isNotBlank()) {
                                                urlText = pasted
                                                if (nameText.isBlank()) {
                                                    nameText = StreamManager.inferStreamName(pasted)
                                                }
                                                Toast.makeText(context, context.getString(R.string.stream_pasted), Toast.LENGTH_SHORT).show()
                                            } else {
                                                Toast.makeText(context, context.getString(R.string.stream_clipboard_empty), Toast.LENGTH_SHORT).show()
                                            }
                                        } else {
                                            Toast.makeText(context, context.getString(R.string.stream_clipboard_empty), Toast.LENGTH_SHORT).show()
                                        }
                                    } catch (_: Exception) {
                                        Toast.makeText(context, context.getString(R.string.stream_clipboard_error), Toast.LENGTH_SHORT).show()
                                    }
                                },
                                shape = RoundedCornerShape(10.dp),
                                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 12.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.ContentPaste,
                                    contentDescription = stringResource(R.string.stream_paste),
                                    tint = AccentCyan,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(4.dp))
                                Text(stringResource(R.string.stream_paste), fontSize = 12.sp, color = TextPrimary)
                            }
                        }

                        OutlinedTextField(
                            value = nameText,
                            onValueChange = { nameText = it },
                            label = { Text(stringResource(R.string.stream_name_label), fontSize = 12.sp) },
                            placeholder = {
                                Text(
                                    text = stringResource(R.string.stream_name_placeholder),
                                    fontSize = 12.sp,
                                    color = TextMuted
                                )
                            },
                            modifier = Modifier.fillMaxWidth(),
                            singleLine = true,
                            enabled = !isLoadingM3u,
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = AccentBlue,
                                unfocusedBorderColor = Color(0xFF2E3846),
                                focusedTextColor = TextPrimary,
                                unfocusedTextColor = TextPrimary
                            ),
                            shape = RoundedCornerShape(10.dp)
                        )

                        Text(
                            text = stringResource(R.string.stream_buffer_section),
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = AccentCyan
                        )

                        Card(
                            colors = CardDefaults.cardColors(containerColor = Color(0xFF1E2230)),
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(modifier = Modifier.padding(6.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(8.dp))
                                        .clickable(enabled = !isLoadingM3u) { bufferMode = "LOW_LATENCY" }
                                        .padding(vertical = 4.dp)
                                ) {
                                    RadioButton(
                                        selected = bufferMode == "LOW_LATENCY",
                                        onClick = null,
                                        enabled = !isLoadingM3u,
                                        colors = RadioButtonDefaults.colors(selectedColor = AccentBlue)
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Column {
                                        Text(
                                            text = stringResource(R.string.stream_buffer_low_latency_title),
                                            fontSize = 12.sp,
                                            color = TextPrimary
                                        )
                                        Text(
                                            text = stringResource(R.string.stream_buffer_low_latency_desc),
                                            fontSize = 10.sp,
                                            color = TextSecondary
                                        )
                                    }
                                }

                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(8.dp))
                                        .clickable(enabled = !isLoadingM3u) { bufferMode = "BALANCED" }
                                        .padding(vertical = 4.dp)
                                ) {
                                    RadioButton(
                                        selected = bufferMode == "BALANCED",
                                        onClick = null,
                                        enabled = !isLoadingM3u,
                                        colors = RadioButtonDefaults.colors(selectedColor = AccentBlue)
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Column {
                                        Text(
                                            text = stringResource(R.string.stream_buffer_balanced_title),
                                            fontSize = 12.sp,
                                            color = TextPrimary
                                        )
                                        Text(
                                            text = stringResource(R.string.stream_buffer_balanced_desc),
                                            fontSize = 10.sp,
                                            color = TextSecondary
                                        )
                                    }
                                }
                            }
                        }

                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(8.dp))
                                .clickable(enabled = !isLoadingM3u) { saveStreamChecked = !saveStreamChecked }
                                .padding(vertical = 4.dp)
                        ) {
                            Checkbox(
                                checked = saveStreamChecked,
                                onCheckedChange = null,
                                enabled = !isLoadingM3u,
                                colors = CheckboxDefaults.colors(checkedColor = AccentBlue)
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = stringResource(R.string.stream_save_checkbox),
                                fontSize = 12.sp,
                                color = TextPrimary
                            )
                        }
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(260.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(savedStreams, key = { it.id }) { stream ->
                            var isFocused by remember { mutableStateOf(false) }
                            Card(
                                colors = CardDefaults.cardColors(containerColor = Color(0xFF1E2230)),
                                shape = RoundedCornerShape(10.dp),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .border(
                                        width = if (isFocused) 2.dp else 0.dp,
                                        color = if (isFocused) AccentCyan else Color.Transparent,
                                        shape = RoundedCornerShape(10.dp)
                                    )
                                    .onFocusChanged { isFocused = it.isFocused }
                                    .clickable(enabled = !isLoadingM3u) {
                                        launchStreamOrPlaylist(stream)
                                    }
                            ) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(
                                            text = stream.name,
                                            fontSize = 13.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = TextPrimary,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                        Text(
                                            text = "${stream.type} • ${
                                                if (stream.bufferMode == "LOW_LATENCY") {
                                                    stringResource(R.string.stream_buffer_low_short)
                                                } else {
                                                    stringResource(R.string.stream_buffer_balanced_short)
                                                }
                                            }",
                                            fontSize = 11.sp,
                                            color = AccentCyan,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                        Text(
                                            text = stream.url,
                                            fontSize = 10.sp,
                                            color = TextMuted,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                    }

                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        IconButton(
                                            enabled = !isLoadingM3u,
                                            onClick = { launchStreamOrPlaylist(stream) }
                                        ) {
                                            Icon(
                                                imageVector = Icons.Default.PlayArrow,
                                                contentDescription = stringResource(R.string.play),
                                                tint = AccentBlue
                                            )
                                        }

                                        if (!stream.id.startsWith("sample_")) {
                                            IconButton(
                                                enabled = !isLoadingM3u,
                                                onClick = {
                                                    StreamManager.deleteStream(context, stream.id)
                                                    savedStreams = StreamManager.getSavedStreams(context)
                                                }
                                            ) {
                                                Icon(
                                                    imageVector = Icons.Default.Delete,
                                                    contentDescription = stringResource(R.string.delete),
                                                    tint = AccentRed.copy(alpha = 0.7f),
                                                    modifier = Modifier.size(18.dp)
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
        },
        confirmButton = {
            if (selectedTabIndex == 0) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedButton(
                        onClick = {
                            val cleanUrl = urlText.trim()
                            if (!isValidStreamUrl(cleanUrl)) {
                                Toast.makeText(context, context.getString(R.string.stream_invalid_url), Toast.LENGTH_SHORT).show()
                                return@OutlinedButton
                            }
                            StreamManager.saveStream(context, nameText, cleanUrl, bufferMode = bufferMode)
                            savedStreams = StreamManager.getSavedStreams(context)
                            Toast.makeText(context, context.getString(R.string.stream_saved_success), Toast.LENGTH_SHORT).show()
                            selectedTabIndex = 1
                        },
                        enabled = urlText.isNotBlank() && !isLoadingM3u,
                        shape = RoundedCornerShape(10.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                    ) {
                        Text(stringResource(R.string.save), maxLines = 1)
                    }

                    Button(
                        onClick = {
                            val cleanUrl = urlText.trim()
                            if (!isValidStreamUrl(cleanUrl)) {
                                Toast.makeText(context, context.getString(R.string.stream_invalid_url), Toast.LENGTH_SHORT).show()
                                return@Button
                            }
                            StreamManager.setBufferMode(context, bufferMode)
                            if (saveStreamChecked) {
                                StreamManager.saveStream(context, nameText, cleanUrl, bufferMode = bufferMode)
                                savedStreams = StreamManager.getSavedStreams(context)
                            }
                            val stream = SavedStream(
                                id = System.currentTimeMillis().toString(),
                                name = nameText.ifBlank { StreamManager.inferStreamName(cleanUrl) },
                                url = cleanUrl,
                                bufferMode = bufferMode
                            )
                            launchStreamOrPlaylist(stream)
                        },
                        enabled = urlText.isNotBlank() && !isLoadingM3u,
                        colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                        shape = RoundedCornerShape(10.dp),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
                    ) {
                        if (isLoadingM3u) {
                            CircularProgressIndicator(color = Color.White, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(stringResource(R.string.loading), maxLines = 1)
                        } else {
                            Text(stringResource(R.string.play), fontWeight = FontWeight.Bold, maxLines = 1)
                        }
                    }
                }
            } else {
                Button(
                    onClick = {
                        val firstStream = savedStreams.firstOrNull()
                        if (firstStream != null) {
                            launchStreamOrPlaylist(firstStream)
                        }
                    },
                    enabled = savedStreams.isNotEmpty() && !isLoadingM3u,
                    colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                    shape = RoundedCornerShape(10.dp)
                ) {
                    if (isLoadingM3u) {
                        CircularProgressIndicator(color = Color.White, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(stringResource(R.string.loading), maxLines = 1)
                    } else {
                        Text(stringResource(R.string.play), fontWeight = FontWeight.Bold, maxLines = 1)
                    }
                }
            }
        },
        dismissButton = {
            TextButton(
                enabled = !isLoadingM3u,
                onClick = onDismiss
            ) {
                Text(stringResource(R.string.close), color = TextSecondary)
            }
        }
    )
}
