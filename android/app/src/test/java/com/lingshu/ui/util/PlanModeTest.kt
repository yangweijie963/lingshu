package com.lingshu.ui.util

import com.lingshu.api.ThreadEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PlanModeTest {

    @Test
    fun parseActions_defaultsAndKnownValues() {
        assertEquals(
            listOf(PlanMode.ACTION_APPROVE_EXECUTE, PlanMode.ACTION_REVISE),
            PlanMode.parseActions(emptyMap())
        )
        assertEquals(
            listOf(PlanMode.ACTION_APPROVE_EXECUTE, PlanMode.ACTION_REVISE),
            PlanMode.parseActions(
                mapOf("actions" to listOf("approve_execute", "revise"))
            )
        )
        assertTrue(PlanMode.hasApproveExecute(mapOf("actions" to listOf("approve_execute"))))
        assertTrue(PlanMode.isValidAction("approve_execute"))
        assertTrue(PlanMode.isValidAction("revise"))
        assertFalse(PlanMode.isValidAction("delete"))
    }

    @Test
    fun labels_preferPayloadThenFallback_neverJson() {
        val payload = mapOf(
            "actions" to listOf("approve_execute", "revise"),
            "labels" to mapOf(
                "approve_execute" to "批准并开始执行",
                "revise" to "继续修改计划"
            )
        )
        assertEquals("批准并开始执行", PlanMode.approveLabel(payload))
        assertEquals("继续修改计划", PlanMode.reviseLabel(payload))
        assertEquals(PlanMode.LABEL_APPROVE_EXECUTE, PlanMode.approveLabel(emptyMap()))
        assertEquals(
            PlanMode.LABEL_REVISE,
            PlanMode.reviseLabel(mapOf("labels" to mapOf("revise" to """{"x":1}""")))
        )
    }

    @Test
    fun displayBody_isHumanReadable_noRawJson() {
        val body = PlanMode.displayBody(
            mapOf(
                "actions" to listOf("approve_execute", "revise"),
                "labels" to mapOf("approve_execute" to "批准并开始执行")
            )
        )
        assertTrue(body.contains("计划已就绪"))
        assertFalse(body.contains("{"))
        assertFalse(body.contains("approve_execute"))
        assertFalse(body.contains("actions"))
        assertEquals(body, EventFormatter.displayBody("plan", mapOf("actions" to listOf("approve_execute"))))
        assertFalse(EventFormatter.displayBody("plan", mapOf("nested" to mapOf("x" to 1))).contains("{"))
    }

    @Test
    fun parseEnabled_fromPlanModeEvent() {
        assertEquals(true, PlanMode.parseEnabled(mapOf("enabled" to true)))
        assertEquals(false, PlanMode.parseEnabled(mapOf("enabled" to false)))
        assertEquals(true, PlanMode.parseEnabled(mapOf("plan_mode" to true)))
        assertEquals(true, PlanMode.parseEnabled(mapOf("enabled" to "true")))
        assertNull(PlanMode.parseEnabled(emptyMap()))
        assertTrue(PlanMode.chipVisible(true))
        assertFalse(PlanMode.chipVisible(false))
    }

    @Test
    fun pendingPlanEventId_requiresPlanModeAndNoLaterUserMessage() {
        val events = listOf(
            ThreadEvent(1, "user", 1.0, mapOf("text" to "做个计划")),
            ThreadEvent(2, "assistant", 1.1, mapOf("text" to "目标：改文件。步骤：1。验证：测试。")),
            ThreadEvent(
                3,
                "plan",
                1.2,
                mapOf("actions" to listOf("approve_execute", "revise"))
            )
        )
        assertEquals(3, PlanMode.pendingPlanEventId(events, planMode = true))
        assertNull(PlanMode.pendingPlanEventId(events, planMode = false))

        val afterUser = events + ThreadEvent(4, "user", 1.3, mapOf("text" to "再改一步"))
        assertNull(PlanMode.pendingPlanEventId(afterUser, planMode = true))
    }

    @Test
    fun normalize_keepsPlanCard_hidesPlanModeControl() {
        val events = listOf(
            ThreadEvent(1, "assistant", 1.0, mapOf("text" to "目标与步骤已列出")),
            ThreadEvent(2, "plan_mode", 1.1, mapOf("enabled" to true)),
            ThreadEvent(
                3,
                "plan",
                1.2,
                mapOf(
                    "actions" to listOf("approve_execute", "revise"),
                    "labels" to mapOf(
                        "approve_execute" to "批准并开始执行",
                        "revise" to "继续修改计划"
                    )
                )
            )
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(2, out.size)
        assertEquals("assistant", out[0].kind)
        assertEquals("plan", out[1].kind)
        assertTrue(out[1].text.contains("计划已就绪"))
        assertFalse(out[1].text.contains("{"))
        assertFalse(out.any { it.kind == "plan_mode" })
        assertFalse(EventFormatter.shouldDisplay("plan_mode"))
        assertTrue(EventFormatter.shouldDisplay("plan"))
    }
}
