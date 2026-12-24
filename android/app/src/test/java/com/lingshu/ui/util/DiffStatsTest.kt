package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Test

class DiffStatsTest {

    @Test
    fun countsAddAndDelIgnoringHeaders() {
        val diff = """
            --- a/foo
            +++ b/foo
            @@ -1,2 +1,3 @@
             keep
            -old
            +new
            +extra
        """.trimIndent()
        val s = DiffStats.forFileDiff(diff)
        assertEquals(2, s.additions)
        assertEquals(1, s.deletions)
    }

    @Test
    fun aggregatesFiles() {
        val total = DiffStats.forFiles(
            listOf("+a\n-b\n", "+c\n+d\n")
        )
        assertEquals(3, total.additions)
        assertEquals(1, total.deletions)
        assertEquals("2 个文件改动  +3  -1", DiffStats.summarizeLabel(2, total))
    }

    @Test
    fun parseDisplayLines_usesHunkLineNumbers() {
        val diff = """
            --- a/foo
            +++ b/foo
            @@ -10,2 +10,3 @@
             keep
            -old
            +new
            +extra
        """.trimIndent()
        val lines = DiffStats.parseDisplayLines(diff)
        assertEquals(listOf(null, 10, 11, 11, 12), lines.map { it.lineNo })
        assertEquals(DiffStats.DiffLineKind.HUNK, lines[0].kind)
        assertEquals(DiffStats.DiffLineKind.ADD, lines.last().kind)
    }
}
