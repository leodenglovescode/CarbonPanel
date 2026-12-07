package dev.carbonpanel.security

import android.app.Activity
import android.app.KeyguardManager
import android.os.Build
import android.view.WindowManager
import androidx.activity.result.contract.ActivityResultContracts
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import androidx.biometric.BiometricPrompt
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.Lifecycle
import dev.carbonpanel.data.Prefs
import dev.carbonpanel.ui.components.localizeUiText

/** Owns system prompts; app content is only composed while this gate is open. */
class AppLock(private val activity: FragmentActivity) {
    private val prefs = Prefs.get(activity)
    private var session by mutableStateOf(AppLockSession(prefs.biometricLockEnabled))
    val enabled: Boolean get() = session.enabled
    val locked: Boolean get() = session.locked
    var allowUnlockedScreenshots by mutableStateOf(prefs.allowUnlockedScreenshots)
        private set
    private var foreground = false
    var error by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    private var credentialInProgress = false
    private var cancellingPrompt = false
    private val keyguard = activity.getSystemService(KeyguardManager::class.java)
    var canEnable by mutableStateOf(biometricsAvailable())
        private set

    private fun biometricsAvailable() = keyguard.isDeviceSecure &&
        BiometricManager.from(activity).canAuthenticate(BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    private val credential = activity.registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        credentialInProgress = false
        busy = false
        if (it.resultCode == Activity.RESULT_OK) complete()
        else cancel("Authentication cancelled")
    }

    private val prompt = BiometricPrompt(activity, ContextCompat.getMainExecutor(activity),
        object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                if (discardCancelledPrompt()) return
                busy = false
                complete()
            }

            override fun onAuthenticationError(code: Int, message: CharSequence) {
                if (discardCancelledPrompt()) return
                if (credentialInProgress) return
                busy = false
                if (session.pending == null) return
                if (code == BiometricPrompt.ERROR_NEGATIVE_BUTTON) showCredential()
                else cancel(message.toString())
            }
        },
    )

    init { updateSecureWindow() }

    fun resume() {
        foreground = true
        updateSecureWindow()
        canEnable = biometricsAvailable()
        if (locked && !busy && error == null) unlock()
    }

    fun pause() {
        foreground = false
        updateSecureWindow()
    }

    fun background() {
        session = session.background(keepPending = credentialInProgress)
        error = null
        if (!credentialInProgress) {
            // Do not start another request until the cancelled prompt has sent
            // its terminal callback; a late success must not unlock a new session.
            if (busy) {
                cancellingPrompt = true
                prompt.cancelAuthentication()
            }
        }
    }

    fun setEnabled(value: Boolean) {
        if (busy || value == enabled) return
        if (value && !canEnable) {
            error = activity.localizeUiText("Set up fingerprint or face unlock in Android settings first.")
            return
        }
        authenticate(if (value) AppLockSession.Action.Enable else AppLockSession.Action.Disable)
    }

    fun setScreenshotsAllowed(allow: Boolean) {
        prefs.allowUnlockedScreenshots = allow
        allowUnlockedScreenshots = allow
        updateSecureWindow()
    }

    fun unlock() {
        if (!busy) authenticate(AppLockSession.Action.Unlock)
    }

    fun useDevicePin() {
        if (busy) return
        session = session.request(AppLockSession.Action.Unlock)
        if (session.pending != null) showCredential()
    }

    private fun authenticate(action: AppLockSession.Action) {
        session = session.request(action)
        if (session.pending != action) return
        error = null
        if (BiometricManager.from(activity).canAuthenticate(BIOMETRIC_STRONG) != BiometricManager.BIOMETRIC_SUCCESS) {
            showCredential()
            return
        }
        busy = true
        val title = when (action) {
            AppLockSession.Action.Unlock -> "Unlock CarbonPanel"
            AppLockSession.Action.Enable -> "Enable biometric app lock"
            AppLockSession.Action.Disable -> "Disable biometric app lock"
        }
        prompt.authenticate(BiometricPrompt.PromptInfo.Builder()
            .setTitle(activity.localizeUiText(title))
            .setAllowedAuthenticators(BIOMETRIC_STRONG)
            .setNegativeButtonText(activity.localizeUiText("Use device PIN"))
            .build())
    }

    @Suppress("DEPRECATION")
    private fun showCredential() {
        val intent = keyguard.createConfirmDeviceCredentialIntent(activity.localizeUiText("Unlock CarbonPanel"), null)
        if (intent == null) {
            busy = false
            cancel("Device authentication is unavailable")
            return
        }
        credentialInProgress = true
        busy = true
        error = null
        credential.launch(intent)
    }

    private fun complete() {
        if (session.pending == null) return
        val authenticated = session.authenticated()
        // Persist changes only after success. A failed write must not disable the gate.
        try {
            if (authenticated.enabled != enabled) prefs.biometricLockEnabled = authenticated.enabled
            session = authenticated
            error = null
            updateSecureWindow()
        } catch (_: Exception) {
            cancel("Could not save app lock setting")
        }
    }

    private fun cancel(message: String) {
        session = session.cancelled()
        error = activity.localizeUiText(message)
    }

    private fun discardCancelledPrompt(): Boolean {
        if (!cancellingPrompt) return false
        cancellingPrompt = false
        busy = false
        if (activity.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) resume()
        return true
    }

    private fun updateSecureWindow() {
        if (session.requiresSecureWindow(foreground, allowUnlockedScreenshots)) {
            activity.window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        } else {
            activity.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            activity.setRecentsScreenshotEnabled(!enabled)
        }
    }
}
