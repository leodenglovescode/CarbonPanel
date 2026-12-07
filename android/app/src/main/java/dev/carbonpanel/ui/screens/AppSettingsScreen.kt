package dev.carbonpanel.ui.screens

import dev.carbonpanel.R
import androidx.compose.ui.res.stringResource
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.platform.LocalContext
import dev.carbonpanel.data.ChooserBackground
import dev.carbonpanel.data.Prefs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dev.carbonpanel.data.SavedServer
import dev.carbonpanel.data.NetUnit
import dev.carbonpanel.ui.PanelViewModel
import dev.carbonpanel.ui.components.*
import androidx.compose.material3.Text as MaterialText
import dev.carbonpanel.ui.components.LocalizedText as Text
import dev.carbonpanel.ui.theme.AccentChoice
import dev.carbonpanel.ui.theme.ThemeMode
import dev.carbonpanel.security.AppLock
import java.text.NumberFormat
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun AppSettingsScreen(
    appLock: AppLock,
    viewModel: PanelViewModel,
    servers: List<SavedServer>,
    activeServerId: String?,
    onBack: () -> Unit,
    onAdd: () -> Unit,
    onRename: (String, String) -> Unit,
    onRemove: (String) -> Unit,
) {
    val context = LocalContext.current
    val prefs = remember(context) { Prefs.get(context) }
    val scope = rememberCoroutineScope()
    var chooserVersion by remember { mutableStateOf(ChooserBackground.version(context)) }
    var chooserTransparency by remember { mutableFloatStateOf(prefs.chooserCardTransparency.toFloat()) }
    var chooserBusy by remember { mutableStateOf(false) }
    var chooserError by remember { mutableStateOf<String?>(null) }
    val choosePhoto = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            chooserBusy = true; chooserError = null
            try {
                withContext(Dispatchers.IO) { ChooserBackground.save(context, uri) }
                chooserVersion = ChooserBackground.version(context)
            } catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { chooserError = e.message ?: "Could not save photo" }
            finally { chooserBusy = false }
        }
    }
    val theme by viewModel.themeMode.collectAsStateWithLifecycle()
    val accent by viewModel.accent.collectAsStateWithLifecycle()
    val backdrop by viewModel.backdropEnabled.collectAsStateWithLifecycle()
    val netUnit by viewModel.widgetNetUnit.collectAsStateWithLifecycle()
    val widgetRefresh by viewModel.widgetRefresh.collectAsStateWithLifecycle()
    var interval by remember { mutableStateOf(viewModel.pollInterval) }
    var editing by remember { mutableStateOf<SavedServer?>(null) }
    var removing by remember { mutableStateOf<SavedServer?>(null) }
    var name by remember { mutableStateOf("") }
    editing?.let { server ->
        AlertDialog(onDismissRequest = { editing = null }, title = { Text("Rename server") },
            text = { OutlinedTextField(value = name, onValueChange = { name = it },
                label = { Text("Server name") }, singleLine = true) },
            confirmButton = { TextButton(enabled = name.isNotBlank(), onClick = {
                onRename(server.id, name); editing = null
            }) { Text("Save") } },
            dismissButton = { TextButton(onClick = { editing = null }) { Text("Cancel") } })
    }
    removing?.let { server ->
        ConfirmDialog(title = "Remove server",
            body = stringResource(R.string.ui_fmt_forget_server, server.name),
            confirmLabel = "Remove",
            onConfirm = { onRemove(server.id); removing = null }, onDismiss = { removing = null })
    }
    Scaffold(topBar = {
        CenterAlignedTopAppBar(title = { Text("App settings", style = MaterialTheme.typography.titleMedium) },
            navigationIcon = { IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = localizeUiText("Back"))
            } })
    }) { padding ->
        LazyColumn(Modifier.fillMaxSize().padding(padding), contentPadding = PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { LanguageSetting() }
            item { SectionLabel("Security") }
            item {
                PanelCard(Modifier.fillMaxWidth()) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Biometric app lock", style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.weight(1f))
                        Switch(checked = appLock.enabled,
                            enabled = !appLock.busy && (appLock.enabled || appLock.canEnable),
                            onCheckedChange = appLock::setEnabled)
                    }
                    if (!appLock.enabled && !appLock.canEnable) {
                        MonoText("Set up fingerprint or face unlock in Android settings first.")
                    }
                    if (appLock.enabled) {
                        Row(
                            modifier = Modifier.toggleable(
                                value = appLock.allowUnlockedScreenshots,
                                enabled = !appLock.busy,
                                role = Role.Switch,
                                onValueChange = appLock::setScreenshotsAllowed,
                            ),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                stringResource(R.string.ui_allow_unlocked_screenshots),
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.weight(1f),
                            )
                            Switch(
                                checked = appLock.allowUnlockedScreenshots,
                                enabled = !appLock.busy,
                                onCheckedChange = null,
                            )
                        }
                    }
                    appLock.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }
            item { SectionLabel("Appearance") }
            item {
                PanelCard(Modifier.fillMaxWidth()) {
                    SegmentedFilterWrapped(options = ThemeMode.entries.toList(), selected = theme,
                        label = { it.name }, onSelect = viewModel::setThemeMode)
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        MonoText("Accent")
                        MonoText(accent.label)
                    }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        AccentChoice.entries.filter { it != AccentChoice.Dynamic || AccentChoice.dynamicSupported }
                            .forEach { choice ->
                                AccentSwatch(choice, selected = choice == accent) { viewModel.setAccent(choice) }
                            }
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Panel background", style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.weight(1f))
                        Switch(checked = backdrop, onCheckedChange = viewModel::setBackdropEnabled)
                    }
                }
            }
            item { SectionLabel("Server chooser background") }
            item {
                PanelCard(Modifier.fillMaxWidth()) {
                    MonoText("Saved only on this phone. This photo is never uploaded or taken from a server.")
                    if (chooserVersion > 0) {
                        val colors = MaterialTheme.colorScheme
                        val label = stringResource(R.string.ui_chooser_card_transparency)
                        val locale = LocalConfiguration.current.locales[0]
                        val percent = remember(locale) { NumberFormat.getPercentInstance(locale) }
                        Box(Modifier.fillMaxWidth().height(100.dp)) {
                            LocalChooserBackdrop(enabled = true, version = chooserVersion) {
                                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                    Surface(
                                        shape = RoundedCornerShape(18.dp),
                                        color = colors.surface.copy(alpha = 1f - chooserTransparency / 100f),
                                        border = androidx.compose.foundation.BorderStroke(1.dp, colors.outlineVariant),
                                    ) {
                                        Text(stringResource(R.string.app_name), Modifier.padding(horizontal = 24.dp, vertical = 12.dp))
                                    }
                                }
                            }
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            MonoText(label, Modifier.weight(1f))
                            MonoText(percent.format(chooserTransparency / 100.0))
                        }
                        Slider(
                            value = chooserTransparency,
                            onValueChange = { chooserTransparency = it.roundToInt().toFloat() },
                            onValueChangeFinished = { prefs.chooserCardTransparency = chooserTransparency.roundToInt() },
                            valueRange = 0f..90f,
                            modifier = Modifier.fillMaxWidth().semantics { contentDescription = label },
                        )
                    }
                    Row {
                        TextButton(enabled = !chooserBusy, onClick = {
                            choosePhoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                        }) { Text(if (chooserBusy) "Saving…" else "Choose local photo") }
                        if (chooserVersion > 0) TextButton(enabled = !chooserBusy, onClick = {
                            scope.launch {
                                chooserBusy = true; chooserError = null
                                try { withContext(Dispatchers.IO) { ChooserBackground.remove(context) }; chooserVersion = 0 }
                                catch (e: kotlinx.coroutines.CancellationException) { throw e }
                                catch (e: Exception) { chooserError = e.message ?: "Could not remove photo" }
                                finally { chooserBusy = false }
                            }
                        }) { Text("Remove") }
                    }
                    chooserError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }
            item { SectionLabel("Refresh interval") }
            item {
                PanelCard(Modifier.fillMaxWidth(), spacing = 4) {
                    SegmentedFilterWrapped(options = listOf(.4f, 1f, 2f, 5f), selected = interval,
                        label = { if (it < 1) "${it}s" else "${it.toInt()}s" },
                        onSelect = { interval = it; viewModel.pollInterval = it })
                    MonoText("Polling pauses when the app is in the background.")
                }
            }
            item { SectionLabel("Home screen widget") }
            item {
                PanelCard(Modifier.fillMaxWidth(), spacing = 6) {
                    MonoText("Follows the last selected server")
                    SegmentedFilterWrapped(options = NetUnit.entries.toList(), selected = netUnit,
                        label = { it.label }, onSelect = viewModel::setWidgetNetUnit)
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    MonoText("Refresh every")
                    SegmentedFilterWrapped(options = listOf(15, 30, 60, 180), selected = widgetRefresh,
                        label = { if (it >= 60) "${it / 60}H" else "${it}M" }, onSelect = viewModel::setWidgetRefresh)
                }
            }
            item {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    SectionLabel("SAVED SERVERS", Modifier.weight(1f))
                    TextButton(onClick = onAdd) {
                        Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp)); Text("Add server")
                    }
                }
            }
            if (servers.isEmpty()) item { EmptyState("No saved servers", "Add a server to start monitoring") }
            items(servers, key = { it.id }) { server ->
                PanelCard(Modifier.fillMaxWidth(), spacing = 4) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            MaterialText(server.name, style = MaterialTheme.typography.bodyMedium,
                                maxLines = 1, overflow = TextOverflow.Ellipsis)
                            MonoText(server.username)
                        }
                        IconButton(onClick = { name = server.name; editing = server }) {
                            Icon(Icons.Default.Edit, contentDescription = localizeUiText("Rename server"),
                                tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                        }
                        IconButton(onClick = { removing = server }) {
                            Icon(Icons.Default.DeleteOutline, contentDescription = localizeUiText("Remove server"),
                                tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(18.dp))
                        }
                    }
                    server.endpoints.forEach { MonoText(it, maxLines = 1) }
                    if (server.id == activeServerId) StatusPill("Selected", MaterialTheme.colorScheme.primary)
                }
            }
        }
    }
}

@Composable
private fun AccentSwatch(choice: AccentChoice, selected: Boolean, onClick: () -> Unit) {
    val outline = if (selected) MaterialTheme.colorScheme.onSurface else Color.Transparent
    val description = stringResource(R.string.ui_fmt_accent_color, localizeUiText(choice.label))
    Box(Modifier.size(48.dp).semantics {
        contentDescription = description
        role = Role.RadioButton
        this.selected = selected
    }.clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Box(Modifier.size(26.dp).clip(CircleShape).background(choice.seed)
            .border(2.dp, outline, CircleShape), contentAlignment = Alignment.Center) {
            if (choice == AccentChoice.Dynamic) {
                Text("You", style = MaterialTheme.typography.labelSmall, color = Color.Black)
            }
        }
    }
}

private val appLanguages = listOf(
    "en" to "English",
    "zh" to "简体中文",
    "hi" to "हिन्दी",
    "es" to "Español",
    "ar" to "العربية",
    "fr" to "Français",
    "bn" to "বাংলা",
    "pt" to "Português",
    "id" to "Bahasa Indonesia",
    "ur" to "اردو",
    "ru" to "Русский",
    "de" to "Deutsch",
)

@Composable
private fun LanguageSetting() {
    val system = localizeUiText("System language")
    val options = listOf("" to system) + appLanguages
    val activeTag = AppCompatDelegate.getApplicationLocales()[0]?.toLanguageTag()?.substringBefore('-').orEmpty()
    var expanded by remember { mutableStateOf(false) }

    PanelCard(Modifier.fillMaxWidth()) {
        SectionLabel("Language")
        Box {
            OutlinedButton(onClick = { expanded = true }) {
                MaterialText(
                    options.firstOrNull { (tag, _) -> tag == activeTag }?.second ?: system
                )
            }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                options.forEach { (tag, name) ->
                    DropdownMenuItem(
                        text = { MaterialText(name) },
                        onClick = {
                            expanded = false
                            AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))
                        },
                    )
                }
            }
        }
    }
}
