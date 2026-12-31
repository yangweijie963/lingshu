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
        assertFalse(EventFormatter.shouldDisplay("plan_mode"))
        assertTrue(EventFormatter.shouldDisplay("assistant"))
        assertTrue(EventFormatter.shouldDisplay("delta"))
        assertTrue(EventFormatter.shouldDisplay("plan"))
    }

    @Test
    fun planEvent_displayBodyHasNoRawJson() {
        val body = EventFormatter.displayBody(
            "plan",
            mapOf("actions" to listOf("approve_execute", "revise"))
        )
        assertTrue(body.contains("计划已就绪"))
        assertFalse(body.contains("{"))
        assertFalse(body.contains("["))
        assertFalse(body.contains("approve_execute"))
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
        // 无参数的 git_* 视为空工具行，不展示孤立标签
        assertEquals("", EventFormatter.toolSummary("tool", mapOf("name" to "git_status")))
        assertEquals("", EventFormatter.toolSummary("tool", mapOf("name" to "git_diff")))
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
    fun emptyToolRow_nameOnly_isSkipped() {
        assertTrue(EventFormatter.isEmptyToolRow("tool", mapOf("name" to "run_shell")))
        assertTrue(EventFormatter.isEmptyToolRow("tool_result", mapOf("name" to "run_shell")))
        assertEquals("", EventFormatter.toolSummary("tool", mapOf("name" to "run_shell")))
        assertEquals(
            "",
            EventFormatter.toolSummary("tool", mapOf("weird" to mapOf("a" to 1)))
        )
    }

    @Test
    fun windowsPath_backslashT_notDoubleUnescaped() {
        // JSON 源码中的 review-repo\\test.py → 解析后应为 review-repo\test.py
        val rawJson = """{"path":"review-repo\\test.py"}"""
        val s = EventFormatter.toolSummary(
            "tool",
            mapOf("name" to "read_file", "preview" to rawJson)
        )
        assertEquals("读取文件 review-repo\\test.py", s)
        assertFalse(s.contains(" est.py"))
        assertFalse(s.contains('\t'))

        val cmd = EventFormatter.toolSummary(
            "tool",
            mapOf(
                "name" to "run_shell",
                "preview" to """{"command":"python review-repo\\test.py"}"""
            )
        )
        assertEquals("执行命令 python review-repo\\test.py", cmd)
        assertTrue(cmd.contains("review-repo\\test.py"))
    }

    @Test
    fun unescapeJson_singlePass_preservesWindowsPaths() {
        // 捕获组里仍是 JSON 转义形态：\\t 表示反斜杠 + t
        assertEquals(
            "review-repo\\test.py",
            EventFormatter.unescapeJson("review-repo\\\\test.py")
        )
        // 真正的 JSON \\t（制表符）仍可转义
        assertEquals("a\tb", EventFormatter.unescapeJson("a\\tb"))
        assertEquals("a\nb", EventFormatter.unescapeJson("a\\nb"))
        assertEquals("say \"hi\"", EventFormatter.unescapeJson("say \\\"hi\\\""))
        assertEquals("c:\\foo", EventFormatter.unescapeJson("c:\\\\foo"))
    }

    @Test
    fun messageText_fromKnownKeys() {
        assertEquals("hello", EventFormatter.messageText(mapOf("text" to "hello")))
        assertEquals("err", EventFormatter.messageText(mapOf("message" to "err")))
    }

    @Test
    fun deltaText_preservesWhitespaceOnlyChunks() {
        assertEquals("\n", EventFormatter.deltaText(mapOf("text" to "\n")))
        assertEquals(" ", EventFormatter.deltaText(mapOf("text" to " ")))
        assertEquals("", EventFormatter.messageText(mapOf("text" to "\n")))
    }

    @Test
    fun normalize_mergesConsecutiveDeltas_preservesMarkdownAndNewlines() {
        val events = listOf(
            ThreadEvent(1, "delta", 1.0, mapOf("text" to "```\ncode")),
            ThreadEvent(2, "delta", 1.1, mapOf("text" to "\n")),
            ThreadEvent(3, "delta", 1.2, mapOf("text" to "```")),
            ThreadEvent(4, "delta", 1.3, mapOf("text" to "\n")),
            ThreadEvent(5, "delta", 1.4, mapOf("text" to "段落"))
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(1, out.size)
        assertEquals("```\ncode\n```\n段落", out[0].text)
        assertTrue(out[0].streaming)
    }

    @Test
    fun normalize_finalAssistant_replacesDeltaDraft_despiteWhitespaceDiff() {
        // 真机：delta 合并缺空格（110字节 / read_file按），最终 assistant 有空格
        val events = listOf(
            ThreadEvent(1, "delta", 1.0, mapOf("text" to "文件共")),
            ThreadEvent(2, "delta", 1.1, mapOf("text" to "110字节")),
            ThreadEvent(3, "delta", 1.2, mapOf("text" to "，read_file按")),
            ThreadEvent(4, "delta", 1.3, mapOf("text" to "路径读取")),
            ThreadEvent(
                5,
                "assistant",
                1.4,
                mapOf("text" to "文件共 110 字节，read_file 按路径读取")
            )
        )
        val out = ChatEventNormalizer.normalize(events)
        assertEquals(1, out.size)
        assertEquals("assistant", out[0].kind)
        assertEquals("文件共 110 字节，read_file 按路径读取", out[0].text)
        assertFalse(out[0].streaming)
        assertFalse(out.any { it.text.contains("110字节") })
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
    fun normalize_dropsIncompleteAndEmptyToolRows() {
        val events = listOf(
            ThreadEvent(1, "tool", 1.0, mapOf("name" to "read_file", "preview" to "{")),
            ThreadEvent(
                2,
                "tool",
                1.1,
                mapOf("name" to "read_file", "preview" to """{"path":"vbs-launch.err"}""")
            ),
            ThreadEvent(3, "tool", 1.2, mapOf("name" to "run_shell")),
            ThreadEvent(4, "tool_result", 1.3, mapOf("name" to "run_shell")),
            ThreadEvent(
                5,
                "tool",
                1.4,
                mapOf(
                    "name" to "run_shell",
                    "preview" to """{"command":"dir"}"""
                )
            ),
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
        assertEquals("执行命令 dir", out[1].text)
        assertEquals("编辑文件 a.kt", out[2].text)
        out.forEach {
            assertFalse(it.text == "执行命令")
            assertFalse(it.text.contains("{"))
        }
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
