package dev.carbonpanel.security

import org.junit.Assert.*
import org.junit.Test
import dev.carbonpanel.security.AppLockSession.Action

class AppLockSessionTest {
    @Test fun screenshotOptInOnlyAppliesWhileUnlockedAndInForeground() {
        val locked = AppLockSession(enabled = true)
        val unlocked = locked.request(Action.Unlock).authenticated()
        assertTrue(locked.requiresSecureWindow(foreground = true, allowUnlockedScreenshots = true))
        assertTrue(unlocked.requiresSecureWindow(foreground = false, allowUnlockedScreenshots = true))
        assertTrue(unlocked.requiresSecureWindow(foreground = true, allowUnlockedScreenshots = false))
        assertFalse(unlocked.requiresSecureWindow(foreground = true, allowUnlockedScreenshots = true))
        assertFalse(AppLockSession(enabled = false).requiresSecureWindow(
            foreground = true, allowUnlockedScreenshots = false,
        ))
    }

    @Test fun enabledLockStartsClosedAndIgnoresUnsolicitedSuccess() {
        val session = AppLockSession(enabled = true)
        assertTrue(session.locked)
        assertTrue(session.authenticated().locked)
        assertEquals(session, session.request(Action.Disable))
        assertEquals(session, session.request(Action.Enable))
    }

    @Test fun enablingAndDisablingRequireSuccessfulAuthentication() {
        val unlocked = AppLockSession(enabled = false)
        val enabling = unlocked.request(Action.Enable)
        assertFalse(enabling.enabled)
        assertFalse(enabling.cancelled().enabled)
        val enabled = enabling.authenticated()
        assertTrue(enabled.enabled)
        assertFalse(enabled.locked)
        val disabling = enabled.request(Action.Disable)
        assertTrue(disabling.enabled)
        assertTrue(disabling.cancelled().enabled)
        assertFalse(disabling.authenticated().enabled)
    }

    @Test fun backgroundInvalidatesUnlockAndLateBiometricSuccess() {
        val locked = AppLockSession(enabled = true)
        val pending = locked.request(Action.Unlock)
        assertTrue(pending.cancelled().locked)
        assertFalse(pending.authenticated().locked)
        assertTrue(pending.authenticated().background().locked)
        assertTrue(pending.background().authenticated().locked)
        assertTrue(pending.authenticated().background().authenticated().locked)
    }

    @Test fun credentialActivityCanCompleteTheExistingRequestAfterReturning() {
        val pending = AppLockSession(enabled = true).request(Action.Unlock)
        val background = pending.background(keepPending = true)
        assertTrue(background.locked)
        assertFalse(background.authenticated().locked)
        assertTrue(background.cancelled().authenticated().locked)
        // A second request cannot replace an authentication already in progress.
        assertEquals(pending, pending.request(Action.Disable))
    }
}
