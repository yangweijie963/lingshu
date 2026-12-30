package com.lingshu.ui.util

import com.lingshu.api.ThreadEvent

/**
 * 计划模式纯逻辑：解析事件 / 文案，禁止把 payload 或 JSON 直接展示给用户。
 */
object PlanMode {

    const val KIND_PLAN = "plan"
    const val KIND_PLAN_MODE = "plan_mode"

    const val ACTION_APPROVE_EXECUTE = "approve_execute"
    const val ACTION_REVISE = "revise"

    const val LABEL_APPROVE_EXECUTE = "批准并开始执行"
    const val LABEL_REVISE = "继续修改计划"
    const val CHIP_LABEL = "计划模式"
    const val CARD_TITLE = "计划已就绪"
    const val CARD_HINT = "确认后开始执行，或继续修改计划。"

    fun isPlanEvent(kind: String): Boolean = kind == KIND_PLAN

    fun isPlanModeEvent(kind: String): Boolean = kind == KIND_PLAN_MODE

    fun isControlKind(kind: String): Boolean = isPlanModeEvent(kind)

    fun isValidAction(action: String): Boolean =
        action == ACTION_APPROVE_EXECUTE || action == ACTION_REVISE

    fun chipVisible(planMode: Boolean): Boolean = planMode

    fun parseEnabled(payload: Map<String, Any>): Boolean? {
        return when (val v = payload["enabled"] ?: payload["plan_mode"]) {
            is Boolean -> v
            is Number -> v.toInt() != 0
            is String -> when (v.trim().lowercase()) {
                "true", "1", "yes" -> true
                "false", "0", "no" -> false
                else -> null
            }
            else -> null
        }
    }

    fun parseActions(payload: Map<String, Any>): List<String> {
        val raw = payload["actions"] ?: return listOf(ACTION_APPROVE_EXECUTE, ACTION_REVISE)
        val items: List<*> = when (raw) {
            is List<*> -> raw
            is Array<*> -> raw.toList()
            else -> return listOf(ACTION_APPROVE_EXECUTE, ACTION_REVISE)
        }
        val parsed = items.mapNotNull { item ->
            EventFormatter.stringOf(item)?.trim()?.takeIf { it.isNotEmpty() }
        }
        val known = parsed.filter { isValidAction(it) }
        return known.ifEmpty { listOf(ACTION_APPROVE_EXECUTE, ACTION_REVISE) }
    }

    fun hasApproveExecute(payload: Map<String, Any>): Boolean =
        ACTION_APPROVE_EXECUTE in parseActions(payload)

    fun hasRevise(payload: Map<String, Any>): Boolean =
        ACTION_REVISE in parseActions(payload)

    fun approveLabel(payload: Map<String, Any>): String =
        labelOf(payload, ACTION_APPROVE_EXECUTE, LABEL_APPROVE_EXECUTE)

    fun reviseLabel(payload: Map<String, Any>): String =
        labelOf(payload, ACTION_REVISE, LABEL_REVISE)

    /**
     * 对话流展示文案：只用固定中文，绝不回退到 payload.toString()。
     */
    fun displayBody(payload: Map<String, Any>): String {
        val title = CARD_TITLE
        val hint = CARD_HINT
        val combined = "$title。$hint"
        if (combined.contains('{') || combined.contains('[')) return CARD_TITLE
        // payload 仅用于确认动作存在；不把 actions / labels 原文拼进正文
        parseActions(payload)
        return combined
    }

    /**
     * 仍在计划模式且最新 plan 卡片之后没有新的用户消息时，该卡片可操作。
     */
    fun pendingPlanEventId(
        events: List<ThreadEvent>,
        planMode: Boolean
    ): Int? {
        if (!planMode) return null
        val lastPlanIndex = events.indexOfLast { isPlanEvent(it.kind) }
        if (lastPlanIndex < 0) return null
        val after = events.subList(lastPlanIndex + 1, events.size)
        if (after.any { it.kind == "user" }) return null
        return events[lastPlanIndex].id
    }

    fun pendingPlanDisplayId(
        displayIdsAndKinds: List<Pair<String, String>>,
        pendingPlanEventId: Int?
    ): String? {
        if (pendingPlanEventId == null) return null
        val id = pendingPlanEventId.toString()
        return if (displayIdsAndKinds.any { it.first == id && isPlanEvent(it.second) }) id else null
    }

    private fun labelOf(payload: Map<String, Any>, action: String, fallback: String): String {
        val labels = payload["labels"] as? Map<*, *> ?: return fallback
        val raw = EventFormatter.stringOf(labels[action])?.trim().orEmpty()
        if (raw.isBlank()) return fallback
        if (raw.contains('{') || raw.contains('[')) return fallback
        return raw
    }
}
