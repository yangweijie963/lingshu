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
        "approval"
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

    fun chineseToolName(rawName: String): String {
        val n = rawName.trim().lowercase()
        return when {
            n.isBlank() -> "工具调用"
            n.contains("read_file") || n == "read" -> "读取文件"
            n.contains("write_file") || n == "write" -> "写入文件"
            n.contains("str_replace") || n.contains("edit_file") || n.contains("apply_patch") ||
                n.contains("search_replace") -> "编辑文件"
            n.contains("run_command") || n.contains("shell") || n.contains("bash") ||
                n.contains("exec") || n.contains("command") -> "执行命令"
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

    /** 从 preview / arguments / params 提取人类可读细节；残缺 `{` 返回 null。 */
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
        val preview = stringOf(payload["preview"])?.trim().orEmpty()
        val arguments = payload["arguments"] ?: payload["args"] ?: payload["params"]
        val argText = stringOf(arguments)?.trim().orEmpty()
        val probe = preview.ifBlank { argText }
        if (probe.isEmpty()) {
            // 仅有工具名、无任何参数时仍可展示；仅当明显是残缺 JSON 时过滤
            return false
        }
        if (probe == "{" || probe == "[" || probe == "{}" || probe == "[]") return true
        if ((probe.startsWith("{") || probe.startsWith("[")) && !looksLikeCompleteJson(probe)) {
            return true
        }
        return false
    }

    /** 工具折叠摘要；残缺分片返回空串（调用方应跳过）。 */
    fun toolSummary(kind: String, payload: Map<String, Any>): String {
        if (isIncompleteToolFragment(payload)) return ""
        val name = stringOf(payload["name"])?.trim().orEmpty()
        val label = chineseToolName(name)
        val detail = extractToolDetail(payload)?.trim().orEmpty()
        val cleaned = detail.takeIf { it.isNotBlank() && !it.contains('{') && !it.contains('[') }
            ?: detail.takeIf { it.isNotBlank() && looksLikePathOrCommand(it) }
            ?: ""
        val base = when {
            cleaned.isNotBlank() -> "$label $cleaned"
            label.isNotBlank() -> label
            kind == "tool_result" -> "工具结果"
            else -> "工具调用"
        }
        return base.replace(Regex("""\s+"""), " ").trim().take(120)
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

    fun messageText(payload: Map<String, Any>): String {
        stringOf(payload["text"])?.takeIf { it.isNotBlank() }?.let { return it }
        stringOf(payload["message"])?.takeIf { it.isNotBlank() }?.let { return it }
        stringOf(payload["reason"])?.takeIf { it.isNotBlank() }?.let { return it }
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
        else -> messageText(payload)
    }

    fun shortPath(path: String): String {
        val normalized = path.replace('\\', '/').trim()
        if (normalized.isBlank()) return ""
        // glob / 通配符保留原样，避免 **/*.kt 被截成 *.kt
        if (normalized.contains('*') || normalized.contains('?')) return normalized.take(80)
        val name = normalized.substringAfterLast('/')
        return name.ifBlank { normalized }.take(80)
    }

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
                return it.lineSequence().first().trim().take(80)
            }
        }
        val searchKeys = listOf("pattern", "query", "search", "regex")
        for (k in searchKeys) {
            stringOf(map[k])?.trim()?.takeIf { it.isNotBlank() }?.let {
                return it.take(60)
            }
        }
        // 不要把整份 Map/JSON 甩出去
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
        // 粗平衡：引号外的括号计数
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

    private fun unescapeJson(s: String): String =
        s.replace("\\\"", "\"")
            .replace("\\\\", "\\")
            .replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace("\\/", "/")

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
        // Map / List / JSONObject 等复杂结构不直接展示
        else -> null
    }
}
