package com.lingshu.ui.util

/**
 * 对话事件展示文案：禁止原始 Map / 英文 kind / 内部 id / 原始 JSON 裸露。
 *
 * JSON 解析不依赖 org.json（JVM 单测 stub 不可靠），仅提取扁平字符串字段。
 */
object EventFormatter {

    private val HIDDEN_KINDS = setOf(
        "queued",
        "queue_updated",
        "done",
        "completed",
        "turn_completed",
        "approval",
        "plan_mode",
        "goal"
    )

    private val DELTA_KINDS = setOf(
        "delta",
        "assistant_delta",
        "text_delta",
        "assistant_chunk"
    )

    private val ASSISTANT_FINAL_KINDS = setOf(
        "assistant",
        "assistant_message"
    )

    private val TOOL_KINDS = setOf(
        "tool",
        "tool_call",
        "tool_call_start",
        "tool_call_delta",
        "tool_result"
    )

    fun shouldDisplay(kind: String): Boolean = kind !in HIDDEN_KINDS

    fun isUser(kind: String): Boolean = kind == "user"

    fun isDelta(kind: String): Boolean = kind in DELTA_KINDS

    fun isAssistantFinal(kind: String): Boolean = kind in ASSISTANT_FINAL_KINDS

    fun isAssistantLike(kind: String): Boolean =
        isDelta(kind) || isAssistantFinal(kind) || kind == "notice"

    fun isToolLike(kind: String): Boolean = kind in TOOL_KINDS

    fun isTerminal(kind: String): Boolean =
        kind == "error" || kind == "interrupted"

    fun isApprovalResolved(kind: String): Boolean = kind == "approval_resolved"

    fun isPlan(kind: String): Boolean = PlanMode.isPlanEvent(kind)

    fun chineseToolName(rawName: String): String {
        val n = rawName.trim().lowercase()
        return when {
            n.isBlank() -> "工具调用"
            n.contains("read_file") || n == "read" -> "读取文件"
            n.contains("write_file") || n == "write" -> "写入文件"
            n.contains("str_replace") || n.contains("edit_file") || n.contains("apply_patch") ||
                n.contains("search_replace") -> "编辑文件"
            n.contains("run_command") || n.contains("run_shell") || n.contains("shell") ||
                n.contains("bash") || n.contains("exec") || n.contains("command") -> "执行命令"
            n.contains("list_files") || n.contains("glob") -> "查找文件"
            n.contains("grep") || n.contains("search") -> "搜索代码"
            n.contains("git_status") -> "查看 Git 状态"
            n.contains("git_diff") -> "查看 Git 改动"
            n.contains("写入") -> "写入文件"
            n.contains("读取") -> "读取文件"
            n.contains("执行") -> "执行命令"
            else -> rawName.trim().ifBlank { "工具调用" }
        }
    }

    /** 从 preview / arguments / params / output 提取人类可读细节；残缺 `{` 返回 null。 */
    fun extractToolDetail(payload: Map<String, Any>): String? {
        val candidates = listOf(
            payload["preview"],
            payload["arguments"],
            payload["args"],
            payload["params"],
            payload["input"],
            payload["output"]
        )
        for (raw in candidates) {
            val parsed = humanizeToolValue(raw) ?: continue
            if (parsed.isNotBlank()) return parsed
        }
        return null
    }

    fun isIncompleteToolFragment(payload: Map<String, Any>): Boolean {
        val mapArgs = sequenceOf(
            payload["arguments"],
            payload["args"],
            payload["params"],
            payload["input"]
        ).firstOrNull { it is Map<*, *> }

        val probes = listOf(
            stringOf(payload["preview"])?.trim().orEmpty(),
            stringOf(payload["arguments"] ?: payload["args"] ?: payload["params"])?.trim().orEmpty(),
            stringOf(payload["output"])?.trim().orEmpty()
        ).filter { it.isNotEmpty() }

        if (probes.isEmpty() && mapArgs == null) {
            // 无任何参数 / 结果 → 视为空工具行
            return true
        }
        for (probe in probes) {
            if (probe == "{" || probe == "[" || probe == "{}" || probe == "[]") return true
            if ((probe.startsWith("{") || probe.startsWith("[")) && !looksLikeCompleteJson(probe)) {
                return true
            }
        }
        return false
    }

    /**
     * 无有效摘要的空工具行（仅工具名、无可读参数/结果）。
     * 调用方应跳过，避免「执行命令」孤立行。
     */
    fun isEmptyToolRow(kind: String, payload: Map<String, Any>): Boolean {
        if (!isToolLike(kind)) return false
        if (isIncompleteToolFragment(payload)) return true
        val detail = extractToolDetail(payload)?.trim().orEmpty()
        return detail.isBlank()
    }

    /** 工具折叠摘要；残缺分片 / 空行返回空串（调用方应跳过）。 */
    @Suppress("UNUSED_PARAMETER")
    fun toolSummary(kind: String, payload: Map<String, Any>): String {
        if (isIncompleteToolFragment(payload)) return ""
        val name = stringOf(payload["name"])?.trim().orEmpty()
        val label = chineseToolName(name)
        val detail = extractToolDetail(payload)?.trim().orEmpty()
        if (detail.isBlank()) return ""
        // 摘要中禁止出现原始 JSON 括号
        if (detail.contains('{') || detail.contains('[')) {
            if (!looksLikePathOrCommand(detail)) return ""
        }
        val base = "$label $detail"
        // 仅压缩普通空格/换行；不要把已解析路径里的内容二次改写
        return base.replace(Regex("""[ \t\r\n]+"""), " ").trim().take(120)
    }

    fun toolDetail(payload: Map<String, Any>): String {
        if (isIncompleteToolFragment(payload)) return "（无详情）"
        val parts = mutableListOf<String>()
        stringOf(payload["name"])?.takeIf { it.isNotBlank() }?.let {
            parts += chineseToolName(it)
        }
        extractToolDetail(payload)?.takeIf { it.isNotBlank() }?.let { parts += it }
        stringOf(payload["output"])?.takeIf { it.isNotBlank() && !it.trimStart().startsWith("{") }
            ?.let { parts += it.take(2000) }
        return parts.joinToString("\n\n").ifBlank { "（无详情）" }
    }

    /** 最终消息 / 非流式：忽略纯空白。 */
    fun messageText(payload: Map<String, Any>): String {
        stringOf(payload["text"])?.takeIf { it.isNotBlank() }?.let { return it }
        stringOf(payload["message"])?.takeIf { it.isNotBlank() }?.let { return it }
        stringOf(payload["reason"])?.takeIf { it.isNotBlank() }?.let { return it }
        return ""
    }

    /**
     * 流式 delta 正文：保留空白/换行分片（如单独的 `\n`），避免代码块闭合后丢换行。
     */
    fun deltaText(payload: Map<String, Any>): String {
        stringOf(payload["text"])?.let { if (it.isNotEmpty()) return it }
        stringOf(payload["message"])?.let { if (it.isNotEmpty()) return it }
        return ""
    }

    /** 审批回执：已批准 / 已拒绝；绝不输出 id / Map。 */
    fun approvalResolvedLabel(payload: Map<String, Any>): String {
        val allowed = when (val v = payload["allowed"]) {
            is Boolean -> v
            is Number -> v.toInt() != 0
            is String -> v.equals("true", true) || v == "1"
            else -> null
        }
        return when (allowed) {
            true -> "已批准"
            false -> "已拒绝"
            null -> "审批已处理"
        }
    }

    fun terminalLabel(kind: String, payload: Map<String, Any>): String = when (kind) {
        "interrupted" -> "已中断"
        "error" -> messageText(payload).ifBlank { "出错了" }
        else -> ""
    }

    /**
     * 统一正文提取：永不回退到 payload.toString()。
     */
    fun displayBody(kind: String, payload: Map<String, Any>): String = when {
        isApprovalResolved(kind) -> approvalResolvedLabel(payload)
        isToolLike(kind) -> toolSummary(kind, payload)
        isTerminal(kind) -> terminalLabel(kind, payload)
        isPlan(kind) -> PlanMode.displayBody(payload)
        kind == "auto_review" -> {
            stringOf(payload["message"])?.trim()?.takeIf { it.isNotEmpty() }
                ?: stringOf(payload["reason"])?.trim()?.takeIf { it.isNotEmpty() }
                ?: "自动审查事件"
        }
        kind == "goal" -> {
            val desc = stringOf(payload["description"])?.trim().orEmpty()
            if (desc.isBlank()) "目标已清除"
            else {
                val label = stringOf(payload["status_label"])?.trim().orEmpty()
                "目标：$desc" + if (label.isNotBlank()) " · $label" else ""
            }
        }
        else -> messageText(payload)
    }

    /**
     * 短路径展示：保留 Windows 反斜杠路径原样（如 review-repo\test.py），
     * 长 Unix 路径取文件名。
     */
    fun shortPath(path: String): String {
        val trimmed = path.trim()
        if (trimmed.isBlank()) return ""
        if (trimmed.contains('*') || trimmed.contains('?')) return trimmed.take(80)
        if ('\\' in trimmed) {
            if (trimmed.length <= 80) return trimmed
            return trimmed.substringAfterLast('\\').ifBlank { trimmed }.take(80)
        }
        val name = trimmed.substringAfterLast('/')
        return name.ifBlank { trimmed }.take(80)
    }

    /** 空白归一化，用于助手去重比较。 */
    fun normalizeAssistantText(text: String): String =
        text.replace(Regex("""\s+"""), " ").trim()

    private fun humanizeToolValue(value: Any?): String? {
        when (value) {
            null -> return null
            is Map<*, *> -> {
                @Suppress("UNCHECKED_CAST")
                val map = value as Map<String, Any?>
                return extractFromArgMap(map)
            }
            is String -> {
                val t = value.trim()
                if (t.isEmpty() || t == "{" || t == "[") return null
                if (t.startsWith("{") || t.startsWith("[")) {
                    if (!looksLikeCompleteJson(t)) return null
                    parseJsonObject(t)?.let { return extractFromArgMap(it) }
                    return null
                }
                val firstLine = t.lineSequence().first().trim()
                return when {
                    looksLikePathOrCommand(firstLine) || firstLine.contains('.') ->
                        shortPath(firstLine).ifBlank { firstLine.take(80) }
                    else -> firstLine.take(80)
                }
            }
            is Number, is Boolean -> return value.toString()
            else -> return null
        }
    }

    private fun extractFromArgMap(map: Map<String, Any?>): String? {
        val pathKeys = listOf("path", "file_path", "filepath", "filename", "file", "target")
        for (k in pathKeys) {
            stringOf(map[k])?.trim()?.takeIf { it.isNotBlank() }?.let {
                return shortPath(it)
            }
        }
        val cmdKeys = listOf("command", "cmd", "shell", "script")
        for (k in cmdKeys) {
            stringOf(map[k])?.trim()?.takeIf { it.isNotBlank() }?.let {
                // 命令行保留 Windows 反斜杠，不做 shortPath
                return it.lineSequence().first().trim().take(80)
            }
        }
        val searchKeys = listOf("pattern", "query", "search", "regex")
        for (k in searchKeys) {
            stringOf(map[k])?.trim()?.takeIf { it.isNotBlank() }?.let {
                return it.take(60)
            }
        }
        return null
    }

    private fun looksLikeCompleteJson(text: String): Boolean {
        val t = text.trim()
        if (t.length < 2) return false
        val open = t.first()
        val close = t.last()
        if (open == '{' && close != '}') return false
        if (open == '[' && close != ']') return false
        if (open != '{' && open != '[') return false
        var depth = 0
        var inString = false
        var escape = false
        for (ch in t) {
            if (escape) {
                escape = false
                continue
            }
            if (ch == '\\' && inString) {
                escape = true
                continue
            }
            if (ch == '"') {
                inString = !inString
                continue
            }
            if (inString) continue
            when (ch) {
                '{', '[' -> depth++
                '}', ']' -> {
                    depth--
                    if (depth < 0) return false
                }
            }
        }
        return depth == 0 && !inString
    }

    /** 仅解析扁平 JSON 对象中的字符串 / 数字 / 布尔字段。 */
    private fun parseJsonObject(text: String): Map<String, Any?>? {
        val t = text.trim()
        if (!t.startsWith("{") || !looksLikeCompleteJson(t)) return null
        val out = linkedMapOf<String, Any?>()
        val re = Regex(
            """"((?:\\.|[^"\\])*)"\s*:\s*(?:"((?:\\.|[^"\\])*)"|(-?\d+(?:\.\d+)?)|(true|false|null))"""
        )
        for (m in re.findAll(t)) {
            val key = unescapeJson(m.groupValues[1])
            val afterColon = m.value.substringAfter(':').trimStart()
            val resolved: Any? = when {
                afterColon.startsWith("\"") -> unescapeJson(m.groupValues[2])
                m.groupValues[3].isNotEmpty() -> m.groupValues[3]
                m.groupValues[4] == "true" -> true
                m.groupValues[4] == "false" -> false
                m.groupValues[4] == "null" -> null
                else -> null
            }
            out[key] = resolved
        }
        return out.ifEmpty { null }
    }

    /**
     * 单次左到右 JSON 字符串反转义。
     * 严禁先把 `\\` 换成 `\` 再对 `\t`/`\n` 做二次替换（会把 Windows 路径
     * `review-repo\\test.py` 损坏成 `review-repo` + TAB + `est.py`）。
     */
    fun unescapeJson(s: String): String {
        if (!s.contains('\\')) return s
        val out = StringBuilder(s.length)
        var i = 0
        while (i < s.length) {
            val ch = s[i]
            if (ch != '\\' || i + 1 >= s.length) {
                out.append(ch)
                i++
                continue
            }
            when (val next = s[i + 1]) {
                '"' -> { out.append('"'); i += 2 }
                '\\' -> { out.append('\\'); i += 2 }
                '/' -> { out.append('/'); i += 2 }
                'n' -> { out.append('\n'); i += 2 }
                't' -> { out.append('\t'); i += 2 }
                'r' -> { out.append('\r'); i += 2 }
                'b' -> { out.append('\b'); i += 2 }
                'f' -> { out.append('\u000c'); i += 2 }
                'u' -> {
                    if (i + 5 < s.length) {
                        val hex = s.substring(i + 2, i + 6)
                        val code = hex.toIntOrNull(16)
                        if (code != null) {
                            out.append(code.toChar())
                            i += 6
                        } else {
                            out.append('\\')
                            i++
                        }
                    } else {
                        out.append('\\')
                        i++
                    }
                }
                else -> {
                    // 未知转义：保留反斜杠与后续字符（Windows 路径安全）
                    out.append('\\')
                    out.append(next)
                    i += 2
                }
            }
        }
        return out.toString()
    }

    private fun looksLikePathOrCommand(text: String): Boolean {
        val t = text.trim()
        if (t.isEmpty()) return false
        if (t.startsWith("/") || t.startsWith("~/") || t.startsWith("./") || t.startsWith(".\\")) return true
        if (Regex("""^[A-Za-z]:[\\/]""").containsMatchIn(t)) return true
        if (t.contains('/') || t.contains('\\')) return true
        return false
    }

    fun stringOf(value: Any?): String? = when (value) {
        null -> null
        is String -> value
        is Number, is Boolean -> value.toString()
        else -> null
    }
}
