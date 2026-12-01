package dev.carbonpanel.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import dev.carbonpanel.data.Prefs
import dev.carbonpanel.security.AppLock
import dev.carbonpanel.ui.components.LocalizedText as Text
import dev.carbonpanel.ui.theme.AccentChoice
import dev.carbonpanel.ui.theme.CarbonTheme
import dev.carbonpanel.ui.theme.ThemeMode

@Composable
fun AppLockedScreen(appLock: AppLock) {
    val prefs = Prefs.get(LocalContext.current)
    CarbonTheme(
        mode = ThemeMode.entries.firstOrNull { it.name == prefs.themeMode } ?: ThemeMode.System,
        accent = AccentChoice.entries.firstOrNull { it.name == prefs.accent } ?: AccentChoice.Carbon,
    ) {
        Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).padding(32.dp),
                verticalArrangement = Arrangement.spacedBy(20.dp, Alignment.CenterVertically),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(Icons.Default.Lock, contentDescription = null, modifier = Modifier.size(40.dp),
                    tint = MaterialTheme.colorScheme.primary)
                Text("CarbonPanel locked", style = MaterialTheme.typography.headlineSmall)
                Button(onClick = appLock::unlock, enabled = !appLock.busy) { Text("Unlock") }
                TextButton(onClick = appLock::useDevicePin, enabled = !appLock.busy) { Text("Use device PIN") }
                appLock.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        }
    }
}
