package com.eroldizdar.mediaviewer.ui.viewer.components

import android.view.KeyEvent as AndroidKeyEvent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Audiotrack
import androidx.compose.material.icons.filled.LiveTv
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import coil.request.videoFrameMillis
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.model.MediaType
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.AccentCyan
import com.eroldizdar.mediaviewer.ui.theme.DarkBorder
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.OverlayDark
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary

@Composable
fun PlaylistFilmstrip(
    items: List<MediaItem>,
    currentIndex: Int,
    onSelectIndex: (Int) -> Unit,
    activeItemFocusRequester: FocusRequester? = null,
    onDpadUp: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val listState = rememberLazyListState(
        initialFirstVisibleItemIndex = (currentIndex - 2).coerceAtLeast(0)
    )

    LaunchedEffect(currentIndex) {
        if (currentIndex in items.indices) {
            listState.animateScrollToItem((currentIndex - 2).coerceAtLeast(0))
        }
    }

    Surface(
        color = OverlayDark,
        modifier = modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(vertical = 8.dp)) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 2.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = stringResource(R.string.playlist_filmstrip_title),
                    style = MaterialTheme.typography.bodySmall.copy(
                        color = TextSecondary,
                        fontWeight = FontWeight.Bold,
                        fontSize = 12.sp
                    )
                )
                Text(
                    text = if (items.isNotEmpty()) {
                        "${(currentIndex + 1).coerceIn(1, items.size)} / ${items.size}"
                    } else {
                        "0 / 0"
                    },
                    style = MaterialTheme.typography.bodySmall.copy(
                        color = AccentBlue,
                        fontWeight = FontWeight.Bold,
                        fontSize = 12.sp
                    )
                )
            }

            Spacer(modifier = Modifier.height(6.dp))

            LazyRow(
                state = listState,
                contentPadding = PaddingValues(horizontal = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth().height(64.dp)
            ) {
                itemsIndexed(
                    items = items,
                    key = { index, item -> "${index}_${item.uriString}" }
                ) { index, item ->
                    val isSelected = index == currentIndex
                    val context = LocalContext.current
                    val isNetworkStream = item.uriString.startsWith("http://", ignoreCase = true) ||
                        item.uriString.startsWith("https://", ignoreCase = true) ||
                        item.uriString.startsWith("rtsp://", ignoreCase = true)

                    var isFocused by remember { mutableStateOf(false) }

                    Box(
                        modifier = Modifier
                            .height(60.dp)
                            .width(if (isNetworkStream) 110.dp else 60.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(DarkSurface)
                            .border(
                                width = when {
                                    isFocused -> 3.dp
                                    isSelected -> 2.dp
                                    else -> 1.dp
                                },
                                color = when {
                                    isFocused -> AccentCyan
                                    isSelected -> AccentBlue
                                    else -> DarkBorder
                                },
                                shape = RoundedCornerShape(8.dp)
                            )
                            .then(
                                if (isSelected && activeItemFocusRequester != null) {
                                    Modifier.focusRequester(activeItemFocusRequester)
                                } else {
                                    Modifier
                                }
                            )
                            .onFocusChanged { isFocused = it.isFocused }
                            .onKeyEvent { event ->
                                if (event.type == KeyEventType.KeyDown &&
                                    event.nativeKeyEvent.keyCode == AndroidKeyEvent.KEYCODE_DPAD_UP
                                ) {
                                    onDpadUp()
                                    true
                                } else {
                                    false
                                }
                            }
                            .clickable { onSelectIndex(index) }
                    ) {
                        when (item.mediaType) {
                            MediaType.IMAGE -> {
                                val imageRequest = remember(context, item.uriString) {
                                    ImageRequest.Builder(context)
                                        .data(item.uri)
                                        .crossfade(true)
                                        .build()
                                }
                                AsyncImage(
                                    model = imageRequest,
                                    contentDescription = item.name,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                            MediaType.VIDEO -> {
                                if (isNetworkStream) {
                                    Box(
                                        modifier = Modifier
                                            .fillMaxSize()
                                            .background(DarkSurface),
                                        contentAlignment = Alignment.Center
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.LiveTv,
                                            contentDescription = item.name,
                                            tint = if (isSelected) AccentCyan else AccentBlue,
                                            modifier = Modifier
                                                .padding(bottom = 12.dp)
                                                .size(22.dp)
                                        )
                                    }
                                } else {
                                    val videoRequest = remember(context, item.uriString) {
                                        ImageRequest.Builder(context)
                                            .data(item.uri)
                                            .videoFrameMillis(1000)
                                            .crossfade(true)
                                            .build()
                                    }
                                    AsyncImage(
                                        model = videoRequest,
                                        contentDescription = item.name,
                                        contentScale = ContentScale.Crop,
                                        modifier = Modifier.fillMaxSize()
                                    )
                                    Box(
                                        modifier = Modifier.fillMaxSize(),
                                        contentAlignment = Alignment.Center
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.PlayArrow,
                                            contentDescription = null,
                                            tint = Color.White.copy(alpha = 0.85f),
                                            modifier = Modifier.size(20.dp)
                                        )
                                    }
                                }
                            }
                            MediaType.AUDIO -> {
                                Box(
                                    modifier = Modifier.fillMaxSize().background(DarkSurface),
                                    contentAlignment = Alignment.Center
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Audiotrack,
                                        contentDescription = null,
                                        tint = AccentBlue,
                                        modifier = Modifier.size(24.dp)
                                    )
                                }
                            }
                        }

                        if (isNetworkStream && item.name.isNotBlank()) {
                            Text(
                                text = item.name,
                                color = Color.White,
                                fontSize = 10.sp,
                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier
                                    .align(Alignment.BottomCenter)
                                    .fillMaxWidth()
                                    .background(OverlayDark)
                                    .padding(horizontal = 4.dp, vertical = 2.dp)
                            )
                        }
                    }
                }
            }
        }
    }
}
