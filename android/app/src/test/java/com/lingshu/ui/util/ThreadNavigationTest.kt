package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ThreadNavigationTest {

    @Test
    fun sessionRoute_andParse() {
        assertEquals("session/abc", ThreadNavigation.sessionRoute("abc"))
        assertEquals("abc", ThreadNavigation.threadIdFromRoute("session/abc"))
        assertEquals(null, ThreadNavigation.threadIdFromRoute("sessions"))
        assertEquals(null, ThreadNavigation.threadIdFromRoute(null))
    }

    @Test
    fun shouldNavigate_requiresValidThread() {
        assertFalse(ThreadNavigation.shouldNavigate(null))
        assertFalse(
            ThreadNavigation.shouldNavigate(
                ThreadNavigation.Request(threadId = "  ", nonce = 1L)
            )
        )
        assertTrue(
            ThreadNavigation.shouldNavigate(
                ThreadNavigation.Request(threadId = "Reg-4431-BG", nonce = 2L)
            )
        )
    }

    @Test
    fun needsSessionSwitch_whenAlreadyOnAnotherSession() {
        assertTrue(
            ThreadNavigation.needsSessionSwitch("session/Queue-4431-b", "Reg-4431-BG")
        )
        assertFalse(
            ThreadNavigation.needsSessionSwitch("session/Reg-4431-BG", "Reg-4431-BG")
        )
        assertTrue(
            ThreadNavigation.needsSessionSwitch("sessions", "Reg-4431-BG")
        )
        assertTrue(
            ThreadNavigation.needsSessionSwitch("settings", "Reg-4431-BG")
        )
    }

    @Test
    fun nonce_distinguishesRepeatedClicks() {
        val a = ThreadNavigation.Request("t1", focusApproval = false, nonce = 1L)
        val b = ThreadNavigation.Request("t1", focusApproval = false, nonce = 2L)
        assertTrue(a.nonce != b.nonce)
        assertTrue(ThreadNavigation.shouldNavigate(a))
        assertTrue(ThreadNavigation.shouldNavigate(b))
    }
}
