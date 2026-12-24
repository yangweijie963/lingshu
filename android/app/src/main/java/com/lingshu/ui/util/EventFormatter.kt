package com.lingshu.ui.util

/**
 * 对话事件展示文案：禁止原始 Map / 英文 kind / 内部 id 裸露。
 */
object EventFormatter {

    private val HIDDEN_KINDS = setOf("queued", "queue_updated")

    fun shouldDisplay(kind: String): Boolean = kind !in HIDDEN_KINDS

    fun isUser(kind: String): Boolean = kind == "user"

    fun isAssistantLike(kind: String): Boolean =
        kind == "assistant" || kind == "delta" || kind == "notice"

    fun isToolLike(kind: String): Boolean =
        kind == "tool" || kind == "tool_result"

    fun isTerminal(kind: String): Boolean =
        kind == "done" || kind == "error" || kind == "interrupted"

    fun isApprovalResolved(kind: String): Boolean = kind == "approval_resolved"

    /** 工具折叠摘要；无可用字段时返回中性短句，绝不 toString Map。 */
    fun toolSummary(kind: String, payload: Map<String, Any>): String {
        val name = stringOf(payload["name"])?.trim().orEmpty()
        val preview = stringOf(payload["preview"])?.trim().orEmpty()
        val output = stringOf(payload["output"])?.trim().orEmpty()
        val detail = preview.ifBlank { output }.lineSequence().firstOrNull()?.trim().orEmpty()
        val base = when {
            name.contains("write", ignoreCase = true) || name.contains("写入") ->
                if (detail.isNotBlank()) "写入文件 $detail" else "写入文件"
            name.contains("read", ignoreCase = true) || name.contains("读取") ->
                if (detail.isNotBlank()) "读取文件 $detail" else "读取文件"
            name.contains("shell", ignoreCase = true) ||
                name.contains("exec", ignoreCase = true) ||
                name.contains("command", ignoreCase = true) ||
                name.contains("执行") ->
                if (detail.isNotBlank()) "执行命令 $detail" else "执行命令"
            name.isNotBlank() && detail.isNotBlank() -> "$name · $detail"
            name.isNotBlank() -> name
            detail.isNotBlank() -> detail
            kind == "tool_result" -> "工具结果"
            else -> "工具调用"
        }
        return base.take(120)
    }

    fun toolDetail(payload: Map<String, Any>): String {
        val parts = mutableListOf<String>()
        stringOf(payload["name"])?.takeIf { it.isNotBlank() }?.let { parts += it }
        stringOf(payload["preview"])?.takeIf { it.isNotBlank() }?.let { parts += it }
        stringOf(payload["output"])?.takeIf { it.isNotBlank() }?.let { parts += it }
        stringOf(payload["text"])?.takeIf { it.isNotBlank() }?.let { parts += it }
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
        "done" -> "已完成"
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

    private fun stringOf(value: Any?): String? = when (value) {
        null -> null
        is String -> value
        is Number, is Boolean -> value.toString()
        // Map / List 等复杂结构不直接展示
        else -> null
    }
}
