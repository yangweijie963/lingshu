package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EventFormatterTest {

    @Test
    fun hidesQueueKinds() {
        assertFalse(EventFormatter.shouldDisplay("queued"))
        assertFalse(EventFormatter.shouldDisplay("queue_updated"))
        assertTrue(EventFormatter.shouldDisplay("assistant"))
    }

    @Test
    fun displayBody_neverFallsBackToMapToString() {
        val body = EventFormatter.displayBody(
            "mystery",
            mapOf("id" to "abc", "nested" to mapOf("x" to 1))
        )
        assertEquals("", body)
        assertFalse(body.contains("id="))
        assertFalse(body.contains("{"))
    }

    @Test
    fun approvalResolved_labelsOnly() {
        assertEquals("已批准", EventFormatter.approvalResolvedLabel(mapOf("allowed" to true, "id" to "x")))
        assertEquals("已拒绝", EventFormatter.approvalResolvedLabel(mapOf("allowed" to false, "id" to "x")))
        assertFalse(
            EventFormatter.displayBody("approval_resolved", mapOf("id" to "x", "allowed" to false))
                .contains("id")
        )
    }

    @Test
    fun toolSummary_prefersFriendlyChinese() {
        assertEquals(
            "写入文件 foo.txt",
            EventFormatter.toolSummary("tool", mapOf("name" to "write_file", "preview" to "foo.txt"))
        )
        assertEquals(
            "执行命令 ls -la",
            EventFormatter.toolSummary("tool", mapOf("name" to "shell", "preview" to "ls -la"))
        )
        assertEquals(
            "读取文件 a.kt",
            EventFormatter.toolSummary("tool_result", mapOf("name" to "read_file", "output" to "a.kt\nmore"))
        )
    }

    @Test
    fun toolSummary_noRawJson() {
        val s = EventFormatter.toolSummary("tool", mapOf("weird" to mapOf("a" to 1)))
        assertEquals("工具调用", s)
        assertFalse(s.contains("{"))
    }

    @Test
    fun messageText_fromKnownKeys() {
        assertEquals("hello", EventFormatter.messageText(mapOf("text" to "hello")))
        assertEquals("err", EventFormatter.messageText(mapOf("message" to "err")))
    }
}
