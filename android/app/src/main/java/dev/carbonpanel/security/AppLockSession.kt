package dev.carbonpanel.security

/** Unlock state is memory-only: never restore it from saved state or preferences. */
internal data class AppLockSession(
    val enabled: Boolean,
    val unlocked: Boolean = !enabled,
    val pending: Action? = null,
) {
    enum class Action { Unlock, Enable, Disable }
    val locked: Boolean get() = enabled && !unlocked

    fun requiresSecureWindow(foreground: Boolean, allowUnlockedScreenshots: Boolean): Boolean =
        enabled && (locked || !foreground || !allowUnlockedScreenshots)

    fun request(action: Action): AppLockSession {
        if (pending != null) return this
        val allowed = when (action) {
            Action.Unlock -> locked
            Action.Enable -> !enabled && unlocked
            Action.Disable -> enabled && unlocked
        }
        return if (allowed) copy(pending = action) else this
    }

    fun authenticated(): AppLockSession = when (pending) {
        Action.Unlock -> copy(unlocked = true, pending = null)
        Action.Enable -> AppLockSession(enabled = true, unlocked = true)
        Action.Disable -> AppLockSession(enabled = false)
        null -> this
    }

    fun cancelled() = copy(pending = null)
    fun background(keepPending: Boolean = false) = copy(
        unlocked = !enabled,
        pending = if (keepPending) pending else null,
    )
}
