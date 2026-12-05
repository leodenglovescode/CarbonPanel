package dev.carbonpanel.ui.screens

import dev.carbonpanel.R
import androidx.compose.ui.res.stringResource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import dev.carbonpanel.ui.components.LocalizedText as Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.carbonpanel.data.AppInfo
import dev.carbonpanel.ui.Load
import dev.carbonpanel.ui.PanelViewModel
import dev.carbonpanel.ui.components.*
import dev.carbonpanel.ui.theme.Danger

private enum class AppScope(val value: String) {
    All(""), Network("network"), Local("local"),
}

@Composable
fun AppsScreen(viewModel: PanelViewModel) {
    val state by viewModel.apps.collectAsStateWithLifecycle()
    val busy by viewModel.busy.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) { viewModel.loadApps() }

    var scope by remember { mutableStateOf(AppScope.All) }
    var query by remember { mutableStateOf("") }
    val filter = query.trim()
    val display = when (val value = state) {
        is Load.Ok -> value.copy(data = value.data.filter { app ->
            (scope == AppScope.All || app.binding_scope == scope.value) &&
                listOf(app.port.toString(), app.pid?.toString().orEmpty(), app.process_name,
                    app.label, app.user, app.cmdline, app.bound_addresses.joinToString(", "))
                    .any { it.contains(filter, ignoreCase = true) }
        })
        else -> value
    }
    var labelling by remember { mutableStateOf<AppInfo?>(null) }
    var killing by remember { mutableStateOf<AppInfo?>(null) }

    labelling?.let { app ->
        var text by remember(app.port) { mutableStateOf(app.custom_label.orEmpty()) }
        AlertDialog(
            onDismissRequest = { labelling = null },
            title = { Text(stringResource(R.string.ui_fmt_label_port, app.port), style = MaterialTheme.typography.titleMedium) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (app.auto_label.isNotBlank()) MonoText(app.auto_label)
                    OutlinedTextField(
                        value = text,
                        onValueChange = { text = it },
                        label = { Text("Custom label") },
                        placeholder = { Text("Leave blank to clear") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    viewModel.setAppLabel(app.port, text.trim()); labelling = null
                }) { Text("Save") }
            },
            dismissButton = { TextButton(onClick = { labelling = null }) { Text("Cancel") } },
            containerColor = MaterialTheme.colorScheme.surface,
        )
    }

    killing?.let { app ->
        ConfirmDialog(
            title = "Kill process",
            body = stringResource(R.string.ui_fmt_kill_port_process, app.process_name, app.pid ?: "?", app.port),
            confirmLabel = "Kill",
            onConfirm = { app.pid?.let { viewModel.killApp(app.port, it, app.protocol) } },
            onDismiss = { killing = null },
        )
    }

    LoadList(
        state = display,
        onRefresh = { viewModel.loadApps(refresh = true) },
        emptyTitle = if (filter.isEmpty() && scope == AppScope.All) "Nothing listening" else "No matches",
        header = {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    SectionLabel("Listening ports")
                    SearchField(query, { query = it }, placeholder = stringResource(R.string.filter_apps_by_address))
                    if (state.dataOrNull.orEmpty().any { it.binding_scope.isNotEmpty() }) {
                        val network = stringResource(R.string.network_bound)
                        val local = stringResource(R.string.local_only)
                        SegmentedFilterWrapped(
                            options = AppScope.entries,
                            selected = scope,
                            label = { when (it) {
                                AppScope.Network -> network
                                AppScope.Local -> local
                                AppScope.All -> "All"
                            } },
                            onSelect = { scope = it },
                        )
                    }
                }
            }
        },
    ) { apps ->
        items(apps, key = { "${it.protocol}:${it.port}" }) { app ->
            PanelCard(Modifier.fillMaxWidth()) {
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.Top,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            app.label.ifBlank { app.process_name }.ifBlank { "Unknown" },
                            style = MaterialTheme.typography.bodyMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        val owner = listOf(app.process_name, app.user, app.pid?.let { "PID $it" }.orEmpty())
                            .filter { it.isNotBlank() }.joinToString(" · ")
                        if (owner.isNotBlank()) MonoText(owner, maxLines = 1)
                    }
                    StatusPill("${app.protocol.uppercase()}/${app.port}", MaterialTheme.colorScheme.primary)
                }
                if (app.bound_addresses.isNotEmpty()) {
                    val scopeLabel = when (app.binding_scope) {
                        "network" -> stringResource(R.string.network_bound)
                        "local" -> stringResource(R.string.local_only)
                        else -> localizeUiText("Unknown")
                    }
                    DetailRow(scopeLabel, app.bound_addresses.joinToString(", "))
                }
                if (app.cmdline.isNotBlank()) MonoText(app.cmdline, maxLines = 2)
                Row(
                    horizontalArrangement = Arrangement.spacedBy(2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if ("port${app.port}" in busy) {
                        InlineSpinner()
                    } else {
                        TextButton(onClick = { labelling = app }) { Text("Label") }
                        if (app.pid != null) {
                            TextButton(onClick = { killing = app }) { Text("Kill", color = Danger) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun ProcessesScreen(viewModel: PanelViewModel) {
    val state by viewModel.processes.collectAsStateWithLifecycle()
    val sort by viewModel.processSort.collectAsStateWithLifecycle()
    val busy by viewModel.busy.collectAsStateWithLifecycle()

    LaunchedEffect(Unit) { viewModel.loadProcesses() }

    var killing by remember { mutableStateOf<dev.carbonpanel.data.ProcessMetrics?>(null) }

    killing?.let { p ->
        ConfirmDialog(
            title = "Kill process",
            body = stringResource(R.string.ui_fmt_terminate_process, p.name, p.pid),
            confirmLabel = "Kill",
            onConfirm = { viewModel.killProcess(p.pid, p.name, force = false) },
            onDismiss = { killing = null },
        )
    }

    LoadList(
        state = state,
        onRefresh = { viewModel.loadProcesses(refresh = true) },
        emptyTitle = "No processes",
        header = {
            item {
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    SectionLabel("Top processes")
                    Row {
                        TextButton(onClick = { viewModel.setProcessSort("cpu") }) {
                            Text(
                                "CPU",
                                color = if (sort == "cpu") MaterialTheme.colorScheme.primary
                                        else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        TextButton(onClick = { viewModel.setProcessSort("memory") }) {
                            Text(
                                "MEM",
                                color = if (sort == "memory") MaterialTheme.colorScheme.primary
                                        else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
            }
        },
    ) { procs ->
        // The server ranks by CPU; re-sorting locally avoids a round trip just
        // to reorder a list already in memory.
        val sorted = if (sort == "memory") procs.sortedByDescending { it.memory_mb } else procs
        items(sorted, key = { it.pid }) { p ->
            PanelCard(Modifier.fillMaxWidth(), spacing = 4) {
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            p.name,
                            style = MaterialTheme.typography.bodyMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        MonoText("pid ${p.pid} · ${p.user} · ${p.status}", maxLines = 1)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            "%.1f%%".format(p.cpu_percent),
                            style = MaterialTheme.typography.bodySmall,
                            color = usageColor(p.cpu_percent.coerceAtMost(100.0)),
                        )
                        MonoText(formatMb(p.memory_mb))
                    }
                    if ("pid${p.pid}" in busy) {
                        InlineSpinner()
                    } else {
                        TextButton(onClick = { killing = p }) { Text("Kill", color = Danger) }
                    }
                }
            }
        }
    }
}
