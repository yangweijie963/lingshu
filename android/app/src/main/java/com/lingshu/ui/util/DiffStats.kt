package com.lingshu.ui.util

data class LineDiffStats(val additions: Int, val deletions: Int) {
    val totalChanges: Int get() = additions + deletions
}

object DiffStats {

    fun forFileDiff(diff: String): LineDiffStats {
        var add = 0
        var del = 0
        diff.lineSequence().forEach { line ->
            when {
                line.startsWith("+++") || line.startsWith("---") -> Unit
                line.startsWith("@@") -> Unit
                line.startsWith('+') -> add++
                line.startsWith('-') -> del++
            }
        }
        return LineDiffStats(add, del)
    }

    fun forFiles(diffs: List<String>): LineDiffStats {
        var add = 0
        var del = 0
        diffs.forEach { d ->
            val s = forFileDiff(d)
            add += s.additions
            del += s.deletions
        }
        return LineDiffStats(add, del)
    }

    fun summarizeLabel(fileCount: Int, stats: LineDiffStats): String {
        val add = if (stats.additions > 0) "  +${stats.additions}" else ""
        val del = if (stats.deletions > 0) "  -${stats.deletions}" else ""
        return "$fileCount 个文件改动$add$del"
    }

    enum class DiffLineKind { HUNK, ADD, DEL, CONTEXT, META }

    data class DiffDisplayLine(
        val lineNo: Int?,
        val text: String,
        val kind: DiffLineKind
    )

    fun parseDisplayLines(diff: String): List<DiffDisplayLine> {
        if (diff.isBlank()) return emptyList()
        val out = mutableListOf<DiffDisplayLine>()
        var oldLine = 0
        var newLine = 0
        val hunk = Regex("""^@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@""")
        diff.lineSequence().forEach { line ->
            when {
                line.startsWith("---") || line.startsWith("+++") ->
                    out += DiffDisplayLine(null, line, DiffLineKind.META)
                line.startsWith("@@") -> {
                    val m = hunk.find(line)
                    oldLine = m?.groupValues?.get(1)?.toIntOrNull() ?: oldLine
                    newLine = m?.groupValues?.get(2)?.toIntOrNull() ?: newLine
                    out += DiffDisplayLine(null, line, DiffLineKind.HUNK)
                }
                line.startsWith('+') -> {
                    out += DiffDisplayLine(newLine, line, DiffLineKind.ADD)
                    newLine++
                }
                line.startsWith('-') -> {
                    out += DiffDisplayLine(oldLine, line, DiffLineKind.DEL)
                    oldLine++
                }
                else -> {
                    val shown = if (line.startsWith(' ')) line else line
                    out += DiffDisplayLine(newLine.takeIf { it > 0 }, shown, DiffLineKind.CONTEXT)
                    if (oldLine > 0) oldLine++
                    if (newLine > 0) newLine++
                }
            }
        }
        return out.filter { it.kind != DiffLineKind.META }
    }
}
