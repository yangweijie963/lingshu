package com.lingshu.viewmodel

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PairingViewModelTest {
    @Test
    fun formatPairingFailure_timeout_mentions_usb_fallback() {
        val msg = PairingViewModel.formatPairingFailure(
            "192.168.1.20",
            17820,
            "failed to connect to /192.168.1.20 (port 17820) after 10000ms: timeout"
        )
        assertTrue(msg.contains("无法连接到 192.168.1.20:17820"))
        assertTrue(msg.contains("USB"))
        assertTrue(msg.contains("127.0.0.1"))
    }

    @Test
    fun formatPairingFailure_connectionRefused() {
        val msg = PairingViewModel.formatPairingFailure(
            "10.0.0.2",
            17820,
            "java.net.ConnectException: Connection refused"
        )
        assertEquals(
            "无法连接到 10.0.0.2:17820，若在公司网络请改用 USB + 127.0.0.1",
            msg
        )
    }

    @Test
    fun formatPairingFailure_keeps_invite_errors() {
        val msg = PairingViewModel.formatPairingFailure("127.0.0.1", 17820, "邀请码无效或已过期")
        assertEquals("邀请码无效或已过期", msg)
        assertFalse(msg.contains("USB"))
    }

    @Test
    fun formatPairingFailure_empty_raw() {
        assertEquals("配对失败", PairingViewModel.formatPairingFailure("h", 1, null))
        assertEquals("配对失败", PairingViewModel.formatPairingFailure("h", 1, "  "))
    }
}
