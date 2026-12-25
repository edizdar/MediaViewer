package com.eroldizdar.mediaviewer.ui.viewer.components

import android.graphics.Bitmap
import android.widget.Toast
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Done
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.eroldizdar.mediaviewer.R
import com.eroldizdar.mediaviewer.model.MediaItem
import com.eroldizdar.mediaviewer.ui.theme.AccentBlue
import com.eroldizdar.mediaviewer.ui.theme.ChipSelected
import com.eroldizdar.mediaviewer.ui.theme.ChipUnselected
import com.eroldizdar.mediaviewer.ui.theme.DarkBackground
import com.eroldizdar.mediaviewer.ui.theme.DarkSurface
import com.eroldizdar.mediaviewer.ui.theme.TextPrimary
import com.eroldizdar.mediaviewer.ui.theme.TextSecondary
import com.eroldizdar.mediaviewer.util.ImageEditor
import kotlinx.coroutines.launch
import kotlin.math.abs

private enum class DragMode {
    NONE,
    MOVE,
    TOP_LEFT,
    TOP_RIGHT,
    BOTTOM_LEFT,
    BOTTOM_RIGHT
}

@Composable
fun ImageCropDialog(
    item: MediaItem,
    onDismiss: () -> Unit,
    onSaved: () -> Unit
) {
    val context = LocalContext.current
    val density = LocalDensity.current
    val scope = rememberCoroutineScope()

    var originalBitmap by remember(item.uriString) { mutableStateOf<Bitmap?>(null) }
    var isLoading by remember(item.uriString) { mutableStateOf(true) }
    var isSaving by remember(item.uriString) { mutableStateOf(false) }

    // Normalized crop rect relative to image (0f..1f)
    var cropLeft by remember(item.uriString) { mutableFloatStateOf(0.1f) }
    var cropTop by remember(item.uriString) { mutableFloatStateOf(0.1f) }
    var cropRight by remember(item.uriString) { mutableFloatStateOf(0.9f) }
    var cropBottom by remember(item.uriString) { mutableFloatStateOf(0.9f) }

    var selectedRatioKey by remember(item.uriString) { mutableStateOf("FREE") }
    var fixedAspectRatio by remember(item.uriString) { mutableStateOf<Float?>(null) } // width / height

    LaunchedEffect(item.uriString) {
        isLoading = true
        originalBitmap = ImageEditor.loadBitmapFromUri(context, item.uri, 2560)
        isLoading = false
    }

    Dialog(
        onDismissRequest = { if (!isSaving) onDismiss() },
        properties = DialogProperties(usePlatformDefaultWidth = false)
    ) {
        Surface(
            color = DarkBackground,
            modifier = Modifier.fillMaxSize()
        ) {
            Column(modifier = Modifier.fillMaxSize()) {
                // Top Action Bar
                Surface(
                    color = DarkSurface,
                    modifier = Modifier.fillMaxWidth().statusBarsPadding()
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        IconButton(
                            onClick = { if (!isSaving) onDismiss() },
                            enabled = !isSaving
                        ) {
                            Icon(
                                imageVector = Icons.Default.Close,
                                contentDescription = stringResource(R.string.close),
                                tint = Color.White
                            )
                        }

                        Text(
                            text = stringResource(R.string.crop_title),
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontWeight = FontWeight.Bold,
                                color = TextPrimary,
                                fontSize = 16.sp
                            )
                        )

                        Button(
                            onClick = {
                                val bmp = originalBitmap ?: return@Button
                                if (isSaving || bmp.width <= 0 || bmp.height <= 0) return@Button
                                isSaving = true
                                scope.launch {
                                    var cropped: Bitmap? = null
                                    try {
                                        val pixelX = (cropLeft * bmp.width).toInt().coerceIn(0, bmp.width - 1)
                                        val pixelY = (cropTop * bmp.height).toInt().coerceIn(0, bmp.height - 1)
                                        val pixelW = ((cropRight - cropLeft) * bmp.width).toInt().coerceIn(1, bmp.width - pixelX)
                                        val pixelH = ((cropBottom - cropTop) * bmp.height).toInt().coerceIn(1, bmp.height - pixelY)

                                        cropped = ImageEditor.cropBitmap(bmp, pixelX, pixelY, pixelW, pixelH)
                                        val savedUri = ImageEditor.saveBitmap(context, cropped, item.name, "_crop")
                                        if (savedUri != null) {
                                            Toast.makeText(context, context.getString(R.string.saved_to_gallery), Toast.LENGTH_SHORT).show()
                                            onSaved()
                                            onDismiss()
                                        } else {
                                            Toast.makeText(context, context.getString(R.string.failed_to_save), Toast.LENGTH_SHORT).show()
                                        }
                                    } catch (_: OutOfMemoryError) {
                                        Toast.makeText(context, context.getString(R.string.failed_to_save), Toast.LENGTH_SHORT).show()
                                    } catch (_: Exception) {
                                        Toast.makeText(context, context.getString(R.string.failed_to_save), Toast.LENGTH_SHORT).show()
                                    } finally {
                                        if (cropped != null && cropped !== bmp && !cropped.isRecycled) {
                                            cropped.recycle()
                                        }
                                        isSaving = false
                                    }
                                }
                            },
                            enabled = !isSaving && originalBitmap != null,
                            colors = ButtonDefaults.buttonColors(containerColor = AccentBlue),
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            if (isSaving) {
                                CircularProgressIndicator(color = Color.White, modifier = Modifier.size(16.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                            } else {
                                Icon(Icons.Default.Done, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                            }
                            Text(stringResource(R.string.save))
                        }
                    }
                }

                // Interactive Crop Area
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .background(Color.Black),
                    contentAlignment = Alignment.Center
                ) {
                    val bmp = originalBitmap
                    if (isLoading) {
                        CircularProgressIndicator(color = AccentBlue)
                    } else if (bmp != null && bmp.width > 0 && bmp.height > 0) {
                        BoxWithConstraints(
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(16.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            val containerWidth = constraints.maxWidth.toFloat()
                            val containerHeight = constraints.maxHeight.toFloat()
                            if (containerWidth <= 0f || containerHeight <= 0f) {
                                return@BoxWithConstraints
                            }

                            val bmpAspect = bmp.width.toFloat() / bmp.height.toFloat()
                            val containerAspect = containerWidth / containerHeight

                            val displayW: Float
                            val displayH: Float

                            if (bmpAspect > containerAspect) {
                                displayW = containerWidth
                                displayH = containerWidth / bmpAspect
                            } else {
                                displayH = containerHeight
                                displayW = containerHeight * bmpAspect
                            }

                            if (!displayW.isFinite() || !displayH.isFinite() || displayW <= 0f || displayH <= 0f) {
                                return@BoxWithConstraints
                            }

                            val displayWDp = with(density) { displayW.toDp() }
                            val displayHDp = with(density) { displayH.toDp() }
                            val hitRadiusPx = with(density) { 28.dp.toPx() }

                            var activeDragMode by remember { mutableStateOf(DragMode.NONE) }

                            Box(
                                modifier = Modifier
                                    .size(width = displayWDp, height = displayHDp)
                                    .pointerInput(item.uriString, displayW, displayH, bmpAspect, hitRadiusPx) {
                                        detectDragGestures(
                                            onDragStart = { startPos ->
                                                val cLeft = cropLeft * displayW
                                                val cTop = cropTop * displayH
                                                val cRight = cropRight * displayW
                                                val cBottom = cropBottom * displayH

                                                activeDragMode = when {
                                                    Offset(cLeft, cTop).minus(startPos).getDistance() <= hitRadiusPx -> DragMode.TOP_LEFT
                                                    Offset(cRight, cTop).minus(startPos).getDistance() <= hitRadiusPx -> DragMode.TOP_RIGHT
                                                    Offset(cLeft, cBottom).minus(startPos).getDistance() <= hitRadiusPx -> DragMode.BOTTOM_LEFT
                                                    Offset(cRight, cBottom).minus(startPos).getDistance() <= hitRadiusPx -> DragMode.BOTTOM_RIGHT
                                                    startPos.x in cLeft..cRight && startPos.y in cTop..cBottom -> DragMode.MOVE
                                                    else -> DragMode.NONE
                                                }
                                            },
                                            onDragEnd = { activeDragMode = DragMode.NONE },
                                            onDragCancel = { activeDragMode = DragMode.NONE },
                                            onDrag = { change, dragAmount ->
                                                change.consume()
                                                if (!dragAmount.x.isFinite() || !dragAmount.y.isFinite()) return@detectDragGestures
                                                val dxNorm = dragAmount.x / displayW
                                                val dyNorm = dragAmount.y / displayH
                                                val minSizeNorm = 0.1f
                                                val ratio = fixedAspectRatio

                                                if (activeDragMode == DragMode.MOVE) {
                                                    val w = (cropRight - cropLeft).coerceIn(0f, 1f)
                                                    val h = (cropBottom - cropTop).coerceIn(0f, 1f)
                                                    val newL = (cropLeft + dxNorm).coerceIn(0f, (1f - w).coerceAtLeast(0f))
                                                    val newT = (cropTop + dyNorm).coerceIn(0f, (1f - h).coerceAtLeast(0f))
                                                    cropLeft = newL
                                                    cropRight = (newL + w).coerceAtMost(1f)
                                                    cropTop = newT
                                                    cropBottom = (newT + h).coerceAtMost(1f)
                                                } else if (ratio != null && ratio > 0f) {
                                                    // Enforce locked aspect ratio with opposite corner anchored
                                                    val targetNormAspect = ratio / bmpAspect
                                                    val minW = if (targetNormAspect >= 1f) {
                                                        minSizeNorm.coerceAtMost(1f / targetNormAspect) * targetNormAspect
                                                    } else {
                                                        minSizeNorm.coerceAtMost(targetNormAspect)
                                                    }
                                                    val curW = cropRight - cropLeft
                                                    val curH = cropBottom - cropTop

                                                    when (activeDragMode) {
                                                        DragMode.BOTTOM_RIGHT -> {
                                                            val maxW = (1f - cropLeft).coerceAtLeast(0f)
                                                            val maxH = (1f - cropTop).coerceAtLeast(0f)
                                                            val boundMaxW = minOf(maxW, maxH * targetNormAspect).coerceAtLeast(0.01f)
                                                            val candW = if (abs(dxNorm) >= abs(dyNorm * targetNormAspect)) {
                                                                curW + dxNorm
                                                            } else {
                                                                (curH + dyNorm) * targetNormAspect
                                                            }
                                                            val newW = candW.coerceIn(minW.coerceAtMost(boundMaxW), boundMaxW)
                                                            val newH = newW / targetNormAspect
                                                            cropRight = (cropLeft + newW).coerceAtMost(1f)
                                                            cropBottom = (cropTop + newH).coerceAtMost(1f)
                                                        }
                                                        DragMode.TOP_LEFT -> {
                                                            val maxW = cropRight.coerceAtLeast(0f)
                                                            val maxH = cropBottom.coerceAtLeast(0f)
                                                            val boundMaxW = minOf(maxW, maxH * targetNormAspect).coerceAtLeast(0.01f)
                                                            val candW = if (abs(dxNorm) >= abs(dyNorm * targetNormAspect)) {
                                                                curW - dxNorm
                                                            } else {
                                                                (curH - dyNorm) * targetNormAspect
                                                            }
                                                            val newW = candW.coerceIn(minW.coerceAtMost(boundMaxW), boundMaxW)
                                                            val newH = newW / targetNormAspect
                                                            cropLeft = (cropRight - newW).coerceAtLeast(0f)
                                                            cropTop = (cropBottom - newH).coerceAtLeast(0f)
                                                        }
                                                        DragMode.TOP_RIGHT -> {
                                                            val maxW = (1f - cropLeft).coerceAtLeast(0f)
                                                            val maxH = cropBottom.coerceAtLeast(0f)
                                                            val boundMaxW = minOf(maxW, maxH * targetNormAspect).coerceAtLeast(0.01f)
                                                            val candW = if (abs(dxNorm) >= abs(dyNorm * targetNormAspect)) {
                                                                curW + dxNorm
                                                            } else {
                                                                (curH - dyNorm) * targetNormAspect
                                                            }
                                                            val newW = candW.coerceIn(minW.coerceAtMost(boundMaxW), boundMaxW)
                                                            val newH = newW / targetNormAspect
                                                            cropRight = (cropLeft + newW).coerceAtMost(1f)
                                                            cropTop = (cropBottom - newH).coerceAtLeast(0f)
                                                        }
                                                        DragMode.BOTTOM_LEFT -> {
                                                            val maxW = cropRight.coerceAtLeast(0f)
                                                            val maxH = (1f - cropTop).coerceAtLeast(0f)
                                                            val boundMaxW = minOf(maxW, maxH * targetNormAspect).coerceAtLeast(0.01f)
                                                            val candW = if (abs(dxNorm) >= abs(dyNorm * targetNormAspect)) {
                                                                curW - dxNorm
                                                            } else {
                                                                (curH + dyNorm) * targetNormAspect
                                                            }
                                                            val newW = candW.coerceIn(minW.coerceAtMost(boundMaxW), boundMaxW)
                                                            val newH = newW / targetNormAspect
                                                            cropLeft = (cropRight - newW).coerceAtLeast(0f)
                                                            cropBottom = (cropTop + newH).coerceAtMost(1f)
                                                        }
                                                        else -> {}
                                                    }
                                                } else {
                                                    when (activeDragMode) {
                                                        DragMode.TOP_LEFT -> {
                                                            cropLeft = (cropLeft + dxNorm).coerceIn(0f, (cropRight - minSizeNorm).coerceAtLeast(0f))
                                                            cropTop = (cropTop + dyNorm).coerceIn(0f, (cropBottom - minSizeNorm).coerceAtLeast(0f))
                                                        }
                                                        DragMode.TOP_RIGHT -> {
                                                            cropRight = (cropRight + dxNorm).coerceIn((cropLeft + minSizeNorm).coerceAtMost(1f), 1f)
                                                            cropTop = (cropTop + dyNorm).coerceIn(0f, (cropBottom - minSizeNorm).coerceAtLeast(0f))
                                                        }
                                                        DragMode.BOTTOM_LEFT -> {
                                                            cropLeft = (cropLeft + dxNorm).coerceIn(0f, (cropRight - minSizeNorm).coerceAtLeast(0f))
                                                            cropBottom = (cropBottom + dyNorm).coerceIn((cropTop + minSizeNorm).coerceAtMost(1f), 1f)
                                                        }
                                                        DragMode.BOTTOM_RIGHT -> {
                                                            cropRight = (cropRight + dxNorm).coerceIn((cropLeft + minSizeNorm).coerceAtMost(1f), 1f)
                                                            cropBottom = (cropBottom + dyNorm).coerceIn((cropTop + minSizeNorm).coerceAtMost(1f), 1f)
                                                        }
                                                        else -> {}
                                                    }
                                                }
                                            }
                                        )
                                    }
                            ) {
                                // Background Image
                                Image(
                                    bitmap = bmp.asImageBitmap(),
                                    contentDescription = item.name,
                                    contentScale = ContentScale.FillBounds,
                                    modifier = Modifier.fillMaxSize()
                                )

                                // Darkened Overlay + White Crop Window + Grid Lines
                                Canvas(modifier = Modifier.fillMaxSize()) {
                                    val cLeft = cropLeft * size.width
                                    val cTop = cropTop * size.height
                                    val cRight = cropRight * size.width
                                    val cBottom = cropBottom * size.height
                                    val cWidth = (cRight - cLeft).coerceAtLeast(1f)
                                    val cHeight = (cBottom - cTop).coerceAtLeast(1f)

                                    val cropRect = Rect(cLeft, cTop, cRight, cBottom)
                                    val cropPath = Path().apply { addRect(cropRect) }

                                    clipPath(cropPath, clipOp = ClipOp.Difference) {
                                        drawRect(Color.Black.copy(alpha = 0.7f))
                                    }

                                    drawRect(
                                        color = Color.White,
                                        topLeft = Offset(cLeft, cTop),
                                        size = Size(cWidth, cHeight),
                                        style = Stroke(width = 2.dp.toPx())
                                    )

                                    val thirdW = cWidth / 3f
                                    val thirdH = cHeight / 3f
                                    val gridColor = Color.White.copy(alpha = 0.45f)

                                    drawLine(gridColor, Offset(cLeft + thirdW, cTop), Offset(cLeft + thirdW, cBottom), strokeWidth = 1.dp.toPx())
                                    drawLine(gridColor, Offset(cLeft + 2 * thirdW, cTop), Offset(cLeft + 2 * thirdW, cBottom), strokeWidth = 1.dp.toPx())
                                    drawLine(gridColor, Offset(cLeft, cTop + thirdH), Offset(cRight, cTop + thirdH), strokeWidth = 1.dp.toPx())
                                    drawLine(gridColor, Offset(cLeft, cTop + 2 * thirdH), Offset(cRight, cTop + 2 * thirdH), strokeWidth = 1.dp.toPx())

                                    val handleLen = 20.dp.toPx().coerceAtMost(minOf(cWidth, cHeight) / 2f)
                                    val handleThickness = 4.dp.toPx()
                                    val handleColor = AccentBlue

                                    // Top-Left
                                    drawLine(handleColor, Offset(cLeft - 2f, cTop), Offset(cLeft + handleLen, cTop), strokeWidth = handleThickness)
                                    drawLine(handleColor, Offset(cLeft, cTop - 2f), Offset(cLeft, cTop + handleLen), strokeWidth = handleThickness)

                                    // Top-Right
                                    drawLine(handleColor, Offset(cRight - handleLen, cTop), Offset(cRight + 2f, cTop), strokeWidth = handleThickness)
                                    drawLine(handleColor, Offset(cRight, cTop - 2f), Offset(cRight, cTop + handleLen), strokeWidth = handleThickness)

                                    // Bottom-Left
                                    drawLine(handleColor, Offset(cLeft - 2f, cBottom), Offset(cLeft + handleLen, cBottom), strokeWidth = handleThickness)
                                    drawLine(handleColor, Offset(cLeft, cBottom - handleLen), Offset(cLeft, cBottom + 2f), strokeWidth = handleThickness)

                                    // Bottom-Right
                                    drawLine(handleColor, Offset(cRight - handleLen, cBottom), Offset(cRight + 2f, cBottom), strokeWidth = handleThickness)
                                    drawLine(handleColor, Offset(cRight, cBottom - handleLen), Offset(cRight, cBottom + 2f), strokeWidth = handleThickness)
                                }
                            }
                        }
                    } else {
                        Text(
                            text = stringResource(R.string.image_load_failed),
                            color = TextSecondary,
                            fontSize = 14.sp
                        )
                    }
                }

                // Bottom Aspect Ratio Selector Bar
                Surface(
                    color = DarkSurface,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    val freeLabel = stringResource(R.string.crop_free)
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState())
                            .navigationBarsPadding()
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        val ratios = listOf(
                            Triple("FREE", freeLabel, null),
                            Triple("1:1", "1:1", 1.0f),
                            Triple("16:9", "16:9", 16f / 9f),
                            Triple("4:3", "4:3", 4f / 3f),
                            Triple("9:16", "9:16", 9f / 16f)
                        )

                        ratios.forEach { (key, label, ratioVal) ->
                            val isSelected = selectedRatioKey == key
                            FilterChip(
                                selected = isSelected,
                                enabled = !isSaving,
                                onClick = {
                                    selectedRatioKey = key
                                    fixedAspectRatio = ratioVal

                                    val bmp = originalBitmap
                                    if (ratioVal != null && bmp != null && bmp.width > 0 && bmp.height > 0) {
                                        val curW = (cropRight - cropLeft).coerceAtLeast(0.1f)
                                        val curH = (cropBottom - cropTop).coerceAtLeast(0.1f)
                                        val centerNormX = (cropLeft + cropRight) / 2f
                                        val centerNormY = (cropTop + cropBottom) / 2f

                                        val bmpAspect = bmp.width.toFloat() / bmp.height.toFloat()
                                        val targetAspectInNorm = ratioVal / bmpAspect

                                        var newWNorm: Float
                                        var newHNorm: Float

                                        if (curW / curH > targetAspectInNorm) {
                                            newHNorm = curH
                                            newWNorm = curH * targetAspectInNorm
                                        } else {
                                            newWNorm = curW
                                            newHNorm = curW / targetAspectInNorm
                                        }

                                        // Scale proportionally so aspect ratio stays exact within 0..1 bounds
                                        if (newWNorm > 1f) {
                                            newWNorm = 1f
                                            newHNorm = (newWNorm / targetAspectInNorm).coerceAtMost(1f)
                                        }
                                        if (newHNorm > 1f) {
                                            newHNorm = 1f
                                            newWNorm = (newHNorm * targetAspectInNorm).coerceAtMost(1f)
                                        }

                                        val minSide = 0.1f
                                        if (newWNorm < minSide && targetAspectInNorm <= 1f) {
                                            newWNorm = minSide.coerceAtMost(targetAspectInNorm)
                                            newHNorm = (newWNorm / targetAspectInNorm).coerceAtMost(1f)
                                        } else if (newHNorm < minSide && targetAspectInNorm > 1f) {
                                            newHNorm = minSide.coerceAtMost(1f / targetAspectInNorm)
                                            newWNorm = (newHNorm * targetAspectInNorm).coerceAtMost(1f)
                                        }

                                        cropLeft = (centerNormX - newWNorm / 2f).coerceIn(0f, (1f - newWNorm).coerceAtLeast(0f))
                                        cropRight = (cropLeft + newWNorm).coerceAtMost(1f)
                                        cropTop = (centerNormY - newHNorm / 2f).coerceIn(0f, (1f - newHNorm).coerceAtLeast(0f))
                                        cropBottom = (cropTop + newHNorm).coerceAtMost(1f)
                                    }
                                },
                                label = {
                                    Text(
                                        text = label,
                                        style = MaterialTheme.typography.bodySmall.copy(
                                            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal
                                        )
                                    )
                                },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = ChipSelected,
                                    selectedLabelColor = Color.White,
                                    containerColor = ChipUnselected,
                                    labelColor = TextSecondary
                                ),
                                border = null,
                                shape = RoundedCornerShape(14.dp)
                            )
                        }
                    }
                }
            }
        }
    }
}
