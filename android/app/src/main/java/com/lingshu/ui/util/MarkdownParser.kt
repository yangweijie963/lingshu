package com.lingshu.ui.util

/**
 * 轻量 Markdown 块解析（标题 / 列表 / 代码块 / 段落），供 Compose 渲染。
 */
object MarkdownParser {

    sealed class Block {
        data class Heading(val level: Int, val text: String) : Block()
        data class Paragraph(val text: String) : Block()
        data class Bullet(val text: String) : Block()
        data class Numbered(val index: Int, val text: String) : Block()
        data class Code(val language: String, val code: String) : Block()
    }

    fun parse(source: String): List<Block> {
        if (source.isBlank()) return emptyList()
        val lines = source.replace("\r\n", "\n").split('\n')
        val blocks = mutableListOf<Block>()
        var i = 0
        val para = StringBuilder()

        fun flushPara() {
            val t = para.toString().trimEnd()
            if (t.isNotBlank()) blocks += Block.Paragraph(t)
            para.clear()
        }

        while (i < lines.size) {
            val line = lines[i]
            val fence = fenceMatch(line)
            if (fence != null) {
                flushPara()
                val lang = fence
                val code = StringBuilder()
                i++
                while (i < lines.size && !lines[i].trimStart().startsWith("```")) {
                    if (code.isNotEmpty()) code.append('\n')
                    code.append(lines[i])
                    i++
                }
                blocks += Block.Code(lang, code.toString())
                if (i < lines.size) i++ // closing fence
                continue
            }

            val heading = Regex("""^(#{1,3})\s+(.*)$""").matchEntire(line.trimEnd())
            if (heading != null) {
                flushPara()
                blocks += Block.Heading(heading.groupValues[1].length, heading.groupValues[2].trim())
                i++
                continue
            }

            val bullet = Regex("""^[-*•]\s+(.*)$""").matchEntire(line.trimEnd())
            if (bullet != null) {
                flushPara()
                blocks += Block.Bullet(bullet.groupValues[1].trim())
                i++
                continue
            }

            val numbered = Regex("""^(\d+)[.)]\s+(.*)$""").matchEntire(line.trimEnd())
            if (numbered != null) {
                flushPara()
                blocks += Block.Numbered(
                    numbered.groupValues[1].toIntOrNull() ?: 1,
                    numbered.groupValues[2].trim()
                )
                i++
                continue
            }

            if (line.isBlank()) {
                flushPara()
                i++
                continue
            }

            if (para.isNotEmpty()) para.append('\n')
            para.append(line)
            i++
        }
        flushPara()
        return blocks
    }

    private fun fenceMatch(line: String): String? {
        val t = line.trimEnd()
        if (!t.startsWith("```")) return null
        return t.removePrefix("```").trim()
    }

    /** 行内样式：粗体 / 斜体 / 行内代码，输出 Annotated 片段描述。 */
    sealed class Span {
        data class Text(val value: String) : Span()
        data class Bold(val value: String) : Span()
        data class Italic(val value: String) : Span()
        data class Code(val value: String) : Span()
    }

    fun parseInline(text: String): List<Span> {
        if (text.isEmpty()) return emptyList()
        val spans = mutableListOf<Span>()
        var i = 0
        val plain = StringBuilder()
        fun flush() {
            if (plain.isNotEmpty()) {
                spans += Span.Text(plain.toString())
                plain.clear()
            }
        }
        while (i < text.length) {
            when {
                text.startsWith("`", i) -> {
                    val end = text.indexOf('`', i + 1)
                    if (end > i) {
                        flush()
                        spans += Span.Code(text.substring(i + 1, end))
                        i = end + 1
                    } else {
                        plain.append(text[i])
                        i++
                    }
                }
                text.startsWith("**", i) -> {
                    val end = text.indexOf("**", i + 2)
                    if (end > i) {
                        flush()
                        spans += Span.Bold(text.substring(i + 2, end))
                        i = end + 2
                    } else {
                        plain.append(text[i])
                        i++
                    }
                }
                text.startsWith("*", i) && !text.startsWith("**", i) -> {
                    val end = text.indexOf('*', i + 1)
                    if (end > i) {
                        flush()
                        spans += Span.Italic(text.substring(i + 1, end))
                        i = end + 1
                    } else {
                        plain.append(text[i])
                        i++
                    }
                }
                else -> {
                    plain.append(text[i])
                    i++
                }
            }
        }
        flush()
        return spans
    }
}
