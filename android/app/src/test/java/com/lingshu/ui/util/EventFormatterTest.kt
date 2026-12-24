package com.lingshu.ui.util

import com.lingshu.api.ThreadEvent
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EventFormatterTest {

    @Test
    fun hidesQueueAndDoneKinds() {
        assertFalse(EventFormatter.shouldDisplay("queued"))
        assertFalse(EventFormatter.shouldDisplay("queue_updated"))
        assertFalse(EventFormatter.shouldDisplay("done"))
        assertFalse(EventFormatter.shouldDisplay("completed"))
        assertFalse(EventFormatter.shouldDisplay("turn_completed"))
        assertTrue(EventFormatter.shouldDisplay("assistant"))
        assertTrue(EventFormatter.shouldDisplay("delta"))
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
        assertEquals(
            "编辑文件 x.py",
            EventFormatter.toolSummary("tool", mapOf("name" to "str_replace", "preview" to "x.py"))
        )
        assertEquals(
            "查找文件 **/*.kt",
            EventFormatter.toolSummary("tool", mapOf("name" to "glob", "preview" to "**/*.kt"))
        )
        assertEquals(
            "搜索代码 TODO",
            EventFormatter.toolSummary(
                "tool",
                mapOf("name" to "grep", "preview" to """{"pattern":"TODO"}""")
            )
        )
        assertEquals("查看 Git 状态", EventFormatter.toolSummary("tool", mapOf("name" to "git_status")))
        assertEquals("查看 Git 改动", EventFormatter.toolSummary("tool", mapOf("name" to "git_diff")))
    }

    @Test
    fun toolSummary_parsesJsonStringPreview_noRawBraces() {
        val s = EventFormatter.toolSummary(
            "tool",
            mapOf(
                "name" to "read_file",
                "preview" to """{"path": "vbs-launch.err"}"""
            )
        )
        assertEquals("读取文件 vbs-launch.err", s)
        assertFalse(s.contains("{"))
    }

    @Test
    fun toolSummary_parsesArgumentsMap() {
        val s = EventFormatter.toolSummary(
            "tool_call",
            mapOf(
                "name" to "write_file",
                "arguments" to mapOf(
                    "path" to "ui_test_4431.txt",
                    "content" to "hello"
                )
            )
        )
        assertEquals("写入文件 ui_test_4431.txt", s)
        assertFalse(s.contains("{"))
        assertFalse(s.contains("hello"))
    }

    @Test
    fun incompleteToolFragment_detectedAndSkipped() {
        assertTrue(
            EventFormatter.isIncompleteToolFragment(mapOf("name" to "read_file", "preview" to "{"))
        )
        assertTrue(
            EventFormatter.isIncompleteToolFragment(
                mapOf("name" to "write_file", "preview" to """{"path":""")
            )
        )
        assertEquals(
            "",
            EventFormatter.toolSummary("tool", mapOf("name" to "str_replace", "preview" to "{"))
        )
        assertFalse(
            EventFormatter.isIncompleteToolFragment(
                mapOf("name" to "read_file", "preview" to """{"path":"a.txt"}""")
            )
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

    @Test
    fun normalize_mergesConsecutiveDeltas_preservesMarkdown() {
        val events = listOf(
            ThreadEvent(1, "delta", 1.0, mapOf("text" to "**粗")),
            ThreadEvent(2, "delta", 1.1, mapOf("text" to "体** 标题")),
            ThreadEvent(3, "delta", 1.2, mapOf("text" to "\n- 列表"))
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(1, out.size)
        assertEquals("assistant", out[0].kind)
        assertEquals("**粗体** 标题\n- 列表", out[0].text)
        assertTrue(out[0].streaming)
    }

    @Test
    fun normalize_dedupesStreamThenFinalAssistant() {
        val events = listOf(
            ThreadEvent(1, "user", 1.0, mapOf("text" to "hi")),
            ThreadEvent(2, "delta", 1.1, mapOf("text" to "收")),
            ThreadEvent(3, "delta", 1.2, mapOf("text" to "到")),
            ThreadEvent(4, "assistant", 1.3, mapOf("text" to "收到")),
            ThreadEvent(5, "done", 1.4, mapOf("status" to "ok"))
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(2, out.size)
        assertEquals("user", out[0].kind)
        assertEquals("hi", out[0].text)
        assertEquals("assistant", out[1].kind)
        assertEquals("收到", out[1].text)
        assertFalse(out.any { it.kind == "done" || it.text.contains("已完成") })
    }

    @Test
    fun normalize_dropsIncompleteToolFragments_andJsonArgs() {
        val events = listOf(
            ThreadEvent(1, "tool", 1.0, mapOf("name" to "read_file", "preview" to "{")),
            ThreadEvent(
                2,
                "tool",
                1.1,
                mapOf("name" to "read_file", "preview" to """{"path":"vbs-launch.err"}""")
            ),
            ThreadEvent(3, "tool", 1.2, mapOf("name" to "write_file", "preview" to "{")),
            ThreadEvent(
                4,
                "tool_call",
                1.3,
                mapOf(
                    "name" to "write_file",
                    "arguments" to """{"path":"ui_test.txt","content":"x"}"""
                )
            ),
            ThreadEvent(5, "tool", 1.4, mapOf("name" to "str_replace", "preview" to "{")),
            ThreadEvent(
                6,
                "tool",
                1.5,
                mapOf("name" to "str_replace", "preview" to """{"path":"/tmp/a.kt"}""")
            )
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(3, out.size)
        assertEquals("读取文件 vbs-launch.err", out[0].text)
        assertEquals("写入文件 ui_test.txt", out[1].text)
        assertEquals("编辑文件 a.kt", out[2].text)
        out.forEach { assertFalse(it.text.contains("{")) }
    }

    @Test
    fun normalize_hidesDoneCompletedLabels() {
        val events = listOf(
            ThreadEvent(1, "assistant", 1.0, mapOf("text" to "完成了")),
            ThreadEvent(2, "done", 1.1, emptyMap()),
            ThreadEvent(3, "completed", 1.2, mapOf("label" to "已完成")),
            ThreadEvent(4, "turn_completed", 1.3, emptyMap())
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(1, out.size)
        assertEquals("完成了", out[0].text)
    }
}
