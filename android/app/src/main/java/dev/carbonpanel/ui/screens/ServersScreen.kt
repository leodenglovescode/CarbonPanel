package dev.carbonpanel.ui.screens

import dev.carbonpanel.R
import androidx.compose.ui.res.stringResource
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.carbonpanel.data.SavedServer
import dev.carbonpanel.ui.ServerPreview
import dev.carbonpanel.ui.ServersViewModel
import dev.carbonpanel.ui.components.*
import androidx.compose.material3.Text as MaterialText
import dev.carbonpanel.ui.components.LocalizedText as Text
import dev.carbonpanel.ui.theme.Info

@Composable
fun ServersScreen(servers: List<SavedServer>, viewModel: ServersViewModel, onSelect: (String) -> Unit,
    onSettings: () -> Unit, onReorder: (List<String>) -> Unit) {
    val previews by viewModel.previews.collectAsStateWithLifecycle()
    // Reordering must not cancel in-flight previews or blank the gauges.
    LaunchedEffect(servers.map { it.id }.toSet()) { viewModel.setServers(servers.map { it.id }) }
    val listState = rememberLazyListState()
    var ordered by remember(servers) { mutableStateOf(servers) }
    var draggedId by remember { mutableStateOf<String?>(null) }
    var dragTop by remember { mutableFloatStateOf(0f) }
    var dragHeight by remember { mutableIntStateOf(0) }
    val haptics = LocalHapticFeedback.current
    val edge = with(LocalDensity.current) { 64.dp.toPx() }
    val scrollStep = with(LocalDensity.current) { 12.dp.toPx() }
    val currentOnReorder by rememberUpdatedState(onReorder)

    fun moveDraggedCard() {
        val id = draggedId ?: return
        val center = dragTop + dragHeight / 2f
        val target = listState.layoutInfo.visibleItemsInfo.firstOrNull {
            it.key != id && ordered.any { server -> server.id == it.key } &&
                center >= it.offset && center <= it.offset + it.size
        } ?: return
        val from = ordered.indexOfFirst { it.id == id }
        val to = ordered.indexOfFirst { it.id == target.key }
        if (from >= 0 && to >= 0) ordered = ordered.toMutableList().apply { add(to, removeAt(from)) }
    }
    val currentMove by rememberUpdatedState(::moveDraggedCard)
    LaunchedEffect(draggedId) {
        while (draggedId != null) {
            withFrameNanos { }
            val layout = listState.layoutInfo
            val scroll = when {
                dragTop < edge -> -scrollStep
                dragTop + dragHeight > layout.viewportEndOffset - edge -> scrollStep
                else -> 0f
            }
            if (scroll != 0f) {
                listState.scrollBy(scroll)
                currentMove()
            }
        }
    }
    LazyColumn(
        state = listState,
        userScrollEnabled = draggedId == null,
        modifier = Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing)
            .pointerInput(servers, listState) {
                detectDragGesturesAfterLongPress(
                    onDragStart = { position ->
                        val item = listState.layoutInfo.visibleItemsInfo.firstOrNull {
                            position.y >= it.offset && position.y <= it.offset + it.size &&
                                ordered.any { server -> server.id == it.key }
                        }
                        if (item != null && ordered.size > 1) {
                            draggedId = item.key as String
                            dragTop = item.offset.toFloat()
                            dragHeight = item.size
                            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        }
                    },
                    onDrag = { change, amount ->
                        if (draggedId != null) {
                            change.consume()
                            dragTop += amount.y
                            moveDraggedCard()
                        }
                    },
                    onDragEnd = {
                        if (draggedId != null) currentOnReorder(ordered.map { it.id })
                        draggedId = null
                    },
                    onDragCancel = { draggedId = null; ordered = servers },
                )
            },
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Your servers", style = MaterialTheme.typography.headlineSmall)
                    Spacer(Modifier.height(6.dp))
                    MonoText(stringResource(R.string.ui_fmt_server_count, servers.size))
                }
                FilledTonalIconButton(onClick = onSettings) {
                    Icon(Icons.Default.Settings, contentDescription = localizeUiText("App settings"))
                }
            }
        }
        items(ordered, key = { it.id }) { server ->
            val dragging = draggedId == server.id
            val upLabel = localizeUiText("Move up")
            val downLabel = localizeUiText("Move down")
            Box(Modifier.zIndex(if (dragging) 1f else 0f)
                .graphicsLayer {
                    translationY = if (dragging) dragTop -
                        (listState.layoutInfo.visibleItemsInfo.firstOrNull { it.key == server.id }?.offset ?: 0) else 0f
                    shadowElevation = if (dragging) 8.dp.toPx() else 0f
                }.semantics {
                    customActions = buildList {
                        val index = ordered.indexOfFirst { it.id == server.id }
                        fun move(to: Int): Boolean {
                            ordered = ordered.toMutableList().apply { add(to, removeAt(index)) }
                            currentOnReorder(ordered.map { it.id })
                            return true
                        }
                        if (index > 0) add(CustomAccessibilityAction(upLabel) { move(index - 1) })
                        if (index < ordered.lastIndex) add(CustomAccessibilityAction(downLabel) { move(index + 1) })
                    }
                }) {
                ServerCard(server, previews[server.id]) { onSelect(server.id) }
            }
        }
    }
}

@Composable
private fun ServerCard(server: SavedServer, preview: ServerPreview?, onOpen: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    val online = preview?.online == true
    val tone = when {
        preview == null -> colors.onSurfaceVariant
        online -> colors.primary
        else -> colors.error
    }
    val status = when {
        preview == null -> "Connecting…"
        online -> "Online"
        else -> preview.error ?: "Unavailable"
    }
    Surface(shape = RoundedCornerShape(18.dp), color = colors.surface,
        border = BorderStroke(1.dp, colors.outlineVariant)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(32.dp).clip(RoundedCornerShape(10.dp))
                    .background(colors.primary.copy(alpha = .10f)), contentAlignment = Alignment.Center) {
                    Icon(Icons.Default.Dns, contentDescription = null,
                        tint = colors.primary, modifier = Modifier.size(18.dp))
                }
                Column(Modifier.weight(1f)) {
                    MaterialText(server.name, style = MaterialTheme.typography.titleSmall,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                    val endpoint = preview?.endpoint ?: server.endpoints.firstOrNull().orEmpty()
                    MonoText(endpoint.removePrefix("https://"), maxLines = 1)
                }
                Row(verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    Box(Modifier.size(5.dp).background(tone, CircleShape))
                    Text(status, style = MaterialTheme.typography.labelSmall, color = tone,
                        maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.widthIn(max = 100.dp))
                }
            }
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val gaugeSize = ((maxWidth - 100.dp) / 3).coerceIn(44.dp, 56.dp)
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(Modifier.weight(1f), horizontalArrangement = Arrangement.SpaceBetween) {
                        MetricRing("CPU", preview?.snapshot?.cpu?.aggregate, Modifier.width(gaugeSize))
                        MetricRing("RAM", preview?.snapshot?.memory?.percent, Modifier.width(gaugeSize), Info)
                        MetricRing("DISK", preview?.storagePercent, Modifier.width(gaugeSize), colors.tertiary)
                    }
                    FilledTonalButton(onClick = onOpen, modifier = Modifier.heightIn(min = 48.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp), shape = RoundedCornerShape(12.dp)) {
                        Text("Open")
                        Spacer(Modifier.width(5.dp))
                        Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = null, modifier = Modifier.size(16.dp))
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                when {
                    preview?.online == false && preview.snapshot != null -> MonoText("Last known readings")
                    preview?.snapshot?.system != null -> MonoText(stringResource(R.string.ui_fmt_uptime, formatUptime(preview.snapshot.system.uptime_seconds)))
                    else -> MonoText(server.username, maxLines = 1)
                }
                if (server.endpoints.size > 1) MonoText("+${server.endpoints.size - 1} addresses")
            }
        }
    }
}
