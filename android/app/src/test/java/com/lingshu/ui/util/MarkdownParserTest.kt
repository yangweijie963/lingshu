package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkdownParserTest {

    @Test
    fun parsesHeadingsListsAndCodeFence() {
        val md = """
            # Title
            ## Sub
            - item a
            1. one
            ```kotlin
            val x = 1
            ```
            paragraph **bold** and *it* and `code`
        """.trimIndent()
        val blocks = MarkdownParser.parse(md)
        assertTrue(blocks.any { it is MarkdownParser.Block.Heading && it.level == 1 && it.text == "Title" })
        assertTrue(blocks.any { it is MarkdownParser.Block.Heading && it.level == 2 })
        assertTrue(blocks.any { it is MarkdownParser.Block.Bullet && it.text == "item a" })
        assertTrue(blocks.any { it is MarkdownParser.Block.Numbered && it.index == 1 })
        val code = blocks.filterIsInstance<MarkdownParser.Block.Code>().single()
        assertEquals("kotlin", code.language)
        assertTrue(code.code.contains("val x = 1"))
        assertTrue(blocks.any { it is MarkdownParser.Block.Paragraph })
    }

    @Test
    fun parseInline_boldItalicCode() {
        val spans = MarkdownParser.parseInline("a **b** c *d* e `f`")
        assertEquals(
            listOf("a ", "b", " c ", "d", " e ", "f"),
            spans.map {
                when (it) {
                    is MarkdownParser.Span.Text -> it.value
                    is MarkdownParser.Span.Bold -> it.value
                    is MarkdownParser.Span.Italic -> it.value
                    is MarkdownParser.Span.Code -> it.value
                }
            }
        )
        assertTrue(spans[1] is MarkdownParser.Span.Bold)
        assertTrue(spans[3] is MarkdownParser.Span.Italic)
        assertTrue(spans[5] is MarkdownParser.Span.Code)
    }
}
