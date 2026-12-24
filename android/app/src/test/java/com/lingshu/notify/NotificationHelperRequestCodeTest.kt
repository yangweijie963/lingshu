package com.lingshu.notify

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class NotificationHelperRequestCodeTest {

    @Test
    fun requestCode_differsPerThread() {
        val a = NotificationHelper.pendingIntentRequestCode("Queue-4431-b")
        val b = NotificationHelper.pendingIntentRequestCode("Reg-4431-BG")
        assertNotEquals(a, b)
    }

    @Test
    fun requestCode_stableForSameThread() {
        val a = NotificationHelper.pendingIntentRequestCode("Reg-4431-BG")
        val b = NotificationHelper.pendingIntentRequestCode("Reg-4431-BG")
        assertEquals(a, b)
    }

    @Test
    fun requestCode_differsForApprovalFocus() {
        val plain = NotificationHelper.pendingIntentRequestCode("t1", focusApproval = false)
        val focus = NotificationHelper.pendingIntentRequestCode("t1", focusApproval = true)
        assertNotEquals(plain, focus)
    }
}
