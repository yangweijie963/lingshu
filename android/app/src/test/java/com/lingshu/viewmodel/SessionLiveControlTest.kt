package com.lingshu.viewmodel

import com.lingshu.api.ApprovalInfo
import com.lingshu.api.ThreadEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionLiveControlTest {

    @Test
    fun approval_setsWaitingAndPendingCard() {
        val next = SessionLiveControl.applyEvents(
            listOf(
                ThreadEvent(
                    10,
                    "approval",
                    1.0,
                    mapOf("id" to "appr-1", "reason" to "执行危险命令")
                )
            ),
            SessionLiveControl.Snapshot(threadStatus = "running")
        )
        assertEquals("waiting_approval", next.threadStatus)
        assertEquals(1, next.pendingApprovals.size)
        assertEquals("appr-1", next.pendingApprovals[0].id)
        assertEquals("执行危险命令", next.pendingApprovals[0].reason)
        assertFalse(next.shouldReloadThread)
    }

    @Test
    fun approvalResolved_clearsCardAndResumesRunning() {
        val next = SessionLiveControl.applyEvents(
            listOf(
                ThreadEvent(
                    11,
                    "approval_resolved",
                    1.1,
                    mapOf("id" to "appr-1", "allowed" to true)
                )
            ),
            SessionLiveControl.Snapshot(
                pendingApprovals = listOf(ApprovalInfo("appr-1", "x")),
                threadStatus = "waiting_approval"
            )
        )
        assertTrue(next.pendingApprovals.isEmpty())
        assertEquals("running", next.threadStatus)
    }

    @Test
    fun done_setsIdleAndRequestsReload() {
        val next = SessionLiveControl.applyEvents(
            listOf(ThreadEvent(12, "done", 1.2, mapOf("ok" to true))),
            SessionLiveControl.Snapshot(threadStatus = "running")
        )
        assertEquals("idle", next.threadStatus)
        assertTrue(next.shouldReloadThread)
        assertTrue(next.shouldRefreshDiff)
    }

    @Test
    fun error_and_interrupted_updateStatus() {
        val err = SessionLiveControl.applyEvents(
            listOf(ThreadEvent(1, "error", 1.0, mapOf("message" to "boom"))),
            SessionLiveControl.Snapshot(threadStatus = "running")
        )
        assertEquals("error", err.threadStatus)
        assertTrue(err.shouldReloadThread)

        val interrupted = SessionLiveControl.applyEvents(
            listOf(ThreadEvent(2, "interrupted", 1.1, mapOf("ok" to true))),
            SessionLiveControl.Snapshot(threadStatus = "running")
        )
        assertEquals("idle", interrupted.threadStatus)
        assertTrue(interrupted.shouldReloadThread)
    }

    @Test
    fun controlEvents_workEvenWhenHiddenFromChat() {
        // 模拟 ViewModel：先 apply 控制事件，再 filterDisplayEvents
        val events = listOf(
            ThreadEvent(1, "approval", 1.0, mapOf("id" to "a", "reason" to "r")),
            ThreadEvent(2, "done", 1.1, mapOf("ok" to true))
        )
        val snap = SessionLiveControl.applyEvents(
            events,
            SessionLiveControl.Snapshot(threadStatus = "running")
        )
        assertEquals("idle", snap.threadStatus) // done 覆盖 approval 的 waiting
        val display = SessionDetailViewModel.filterDisplayEvents(events)
        assertTrue(display.isEmpty())
    }

    @Test
    fun planModeEvent_togglesBadgeWithoutEnteringChat() {
        val on = SessionLiveControl.applyEvents(
            listOf(ThreadEvent(20, "plan_mode", 2.0, mapOf("enabled" to true))),
            SessionLiveControl.Snapshot(threadStatus = "idle")
        )
        assertTrue(on.planMode)
        assertTrue(SessionDetailViewModel.filterDisplayEvents(
            listOf(ThreadEvent(20, "plan_mode", 2.0, mapOf("enabled" to true)))
        ).isEmpty())

        val off = SessionLiveControl.applyEvents(
            listOf(ThreadEvent(21, "plan_mode", 2.1, mapOf("enabled" to false))),
            SessionLiveControl.Snapshot(planMode = true, pendingPlanEventId = 9)
        )
        assertFalse(off.planMode)
        assertEquals(null, off.pendingPlanEventId)
    }

    @Test
    fun planEvent_setsPendingCardAndPlanMode() {
        val next = SessionLiveControl.applyEvents(
            listOf(
                ThreadEvent(
                    30,
                    "plan",
                    3.0,
                    mapOf("actions" to listOf("approve_execute", "revise"))
                )
            ),
            SessionLiveControl.Snapshot(threadStatus = "idle")
        )
        assertTrue(next.planMode)
        assertEquals(30, next.pendingPlanEventId)
        val display = SessionDetailViewModel.filterDisplayEvents(
            listOf(
                ThreadEvent(
                    30,
                    "plan",
                    3.0,
                    mapOf("actions" to listOf("approve_execute", "revise"))
                )
            )
        )
        assertEquals(1, display.size)
        assertEquals("plan", display[0].kind)
    }
}
