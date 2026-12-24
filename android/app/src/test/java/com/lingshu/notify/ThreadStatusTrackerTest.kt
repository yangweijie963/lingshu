package com.lingshu.notify

import com.lingshu.api.ThreadSummary
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class ThreadStatusTrackerTest {
    private val notified = mutableListOf<Triple<String, String, String>>()

    @Before
    fun setUp() {
        ThreadStatusTracker.clear()
        notified.clear()
        ThreadStatusTracker.notifyHandler = { id, title, status ->
            notified.add(Triple(id, title, status))
        }
    }

    @After
    fun tearDown() {
        ThreadStatusTracker.notifyHandler = null
        ThreadStatusTracker.clear()
    }

    private fun thread(id: String, status: String, title: String = "t-$id") =
        ThreadSummary(
            id = id,
            title = title,
            status = status,
            createdAt = 1.0,
            eventCount = 0
        )

    @Test
    fun coldStartBaselineDoesNotNotify() {
        ThreadStatusTracker.process(
            null,
            listOf(
                thread("a", "waiting_approval"),
                thread("b", "error"),
                thread("c", "idle")
            )
        )
        assertTrue(ThreadStatusTracker.isBaselineInitialized())
        assertTrue(notified.isEmpty())
    }

    @Test
    fun afterBaseline_newThreadAlreadyWaitingApproval_notifies() {
        ThreadStatusTracker.process(null, listOf(thread("old", "idle")))
        assertTrue(notified.isEmpty())

        ThreadStatusTracker.process(
            null,
            listOf(
                thread("old", "idle"),
                thread("new", "waiting_approval", "NotifBG-a8ea63ac")
            )
        )
        assertEquals(1, notified.size)
        assertEquals("new", notified[0].first)
        assertEquals("waiting_approval", notified[0].third)
    }

    @Test
    fun afterBaseline_newThreadError_notifies() {
        ThreadStatusTracker.process(null, emptyList())
        ThreadStatusTracker.processOne(null, "x", "fail", "error")
        assertEquals(1, notified.size)
        assertEquals("error", notified[0].third)
    }

    @Test
    fun sameStatusNotDuplicated() {
        ThreadStatusTracker.process(null, listOf(thread("a", "running")))
        ThreadStatusTracker.processOne(null, "a", "a", "waiting_approval")
        ThreadStatusTracker.processOne(null, "a", "a", "waiting_approval")
        ThreadStatusTracker.process(
            null,
            listOf(thread("a", "waiting_approval"))
        )
        assertEquals(1, notified.size)
        assertEquals("waiting_approval", notified[0].third)
    }

    @Test
    fun afterApprove_waitingApprovalAgain_notifiesAgain() {
        ThreadStatusTracker.process(null, listOf(thread("a", "running")))
        ThreadStatusTracker.processOne(null, "a", "a", "waiting_approval")
        assertEquals(1, notified.size)

        ThreadStatusTracker.processOne(null, "a", "a", "running")
        ThreadStatusTracker.processOne(null, "a", "a", "waiting_approval")
        assertEquals(2, notified.size)
        assertEquals("waiting_approval", notified[1].third)
    }

    @Test
    fun runningToIdle_notifiesDone() {
        ThreadStatusTracker.process(null, listOf(thread("a", "running")))
        ThreadStatusTracker.processOne(null, "a", "a", "idle")
        assertEquals(1, notified.size)
        assertEquals("done", notified[0].third)
    }

    @Test
    fun resolveNotifyStatus_firstSeenIdle_noNotify() {
        assertNull(ThreadStatusTracker.resolveNotifyStatus(null, "idle"))
        assertNull(ThreadStatusTracker.resolveNotifyStatus(null, "running"))
        assertEquals("waiting_approval", ThreadStatusTracker.resolveNotifyStatus(null, "waiting_approval"))
        assertEquals("error", ThreadStatusTracker.resolveNotifyStatus(null, "error"))
        assertEquals("done", ThreadStatusTracker.resolveNotifyStatus(null, "done"))
    }

    @Test
    fun resolveNotifyStatus_transitions() {
        assertEquals(
            "waiting_approval",
            ThreadStatusTracker.resolveNotifyStatus("running", "waiting_approval")
        )
        assertEquals("done", ThreadStatusTracker.resolveNotifyStatus("running", "idle"))
        assertEquals("error", ThreadStatusTracker.resolveNotifyStatus("running", "error"))
        assertNull(ThreadStatusTracker.resolveNotifyStatus("idle", "idle"))
        assertNull(ThreadStatusTracker.resolveNotifyStatus("idle", "running"))
        assertFalse(
            ThreadStatusTracker.resolveNotifyStatus("waiting_approval", "running") != null &&
                ThreadStatusTracker.resolveNotifyStatus("waiting_approval", "running") == "done"
        )
    }
}
