package dev.carbonpanel.ui.components

import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.app.LocaleManagerCompat
import androidx.core.os.LocaleListCompat
import dev.carbonpanel.R

private val appLanguages = mapOf(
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
internal fun LanguageSetting() {
    val systemLocales = LocaleManagerCompat.getSystemLocales(LocalContext.current)
    val systemName = (0 until systemLocales.size()).firstNotNullOfOrNull { index ->
        appLanguages[systemLocales[index]?.language]
    } ?: appLanguages.getValue("en")
    val system = "${stringResource(R.string.ui_system_language)} ($systemName)"
    val options = listOf("" to system) + appLanguages.toList()
    val activeTag = AppCompatDelegate.getApplicationLocales()[0]?.language.orEmpty()
    var expanded by remember { mutableStateOf(false) }

    PanelCard(Modifier.fillMaxWidth()) {
        SectionLabel("Language")
        Box {
            OutlinedButton(onClick = { expanded = true }) {
                Text(appLanguages[activeTag] ?: system)
            }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                options.forEach { (tag, name) ->
                    DropdownMenuItem(
                        text = { Text(name) },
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
