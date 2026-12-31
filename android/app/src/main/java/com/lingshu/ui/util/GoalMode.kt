package com.lingshu.ui.util

/**
 * 目标模式纯逻辑：解析会话 goal 状态，驱动安卓状态条。
 */
object GoalMode {

    const val KIND_GOAL = "goal"

    const val STATUS_RUNNING = "running"
    const val STATUS_PAUSED = "paused"
    const val STATUS_ACHIEVED = "achieved"
    const val STATUS_LIMIT = "limit"

    const val LABEL_RUNNING = "进行中"
    const val LABEL_PAUSED = "已暂停"
    const val LABEL_ACHIEVED = "已达成"
    const val LABEL_LIMIT = "已达上限"

    data class GoalUi(
        val description: String,
        val status: String,
        val statusLabel: String,
        val round: Int,
        val maxRounds: Int,
        val active: Boolean
    )

    fun isGoalEvent(kind: String): Boolean = kind == KIND_GOAL

    fun statusLabel(status: String): String = when (status) {
        STATUS_RUNNING -> LABEL_RUNNING
        STATUS_PAUSED -> LABEL_PAUSED
        STATUS_ACHIEVED -> LABEL_ACHIEVED
        STATUS_LIMIT -> LABEL_LIMIT
        else -> status
    }

    fun barVisible(goal: GoalUi?): Boolean {
        if (goal == null) return false
        return goal.active || goal.status == STATUS_ACHIEVED || goal.status == STATUS_LIMIT
    }

    fun parseGoal(payload: Map<String, Any>?): GoalUi? {
        if (payload == null) return null
        val description = EventFormatter.stringOf(payload["description"])?.trim().orEmpty()
        if (description.isBlank()) return null
        val status = EventFormatter.stringOf(payload["status"])?.trim().orEmpty().ifBlank { STATUS_RUNNING }
        val label = EventFormatter.stringOf(payload["status_label"])?.trim().orEmpty()
            .ifBlank { statusLabel(status) }
        val round = intOf(payload["round"]) ?: 0
        val maxRounds = (intOf(payload["max_rounds"]) ?: 5).coerceIn(1, 20)
        val active = when (val v = payload["active"]) {
            is Boolean -> v
            else -> status == STATUS_RUNNING || status == STATUS_PAUSED
        }
        return GoalUi(
            description = description,
            status = status,
            statusLabel = label,
            round = round,
            maxRounds = maxRounds,
            active = active
        )
    }

    fun parseGoalFromAny(raw: Any?): GoalUi? {
        @Suppress("UNCHECKED_CAST")
        val map = raw as? Map<String, Any> ?: return null
        return parseGoal(map)
    }

    fun metaText(goal: GoalUi): String = "${goal.round}/${goal.maxRounds} 轮 · ${goal.statusLabel}"

    fun canPause(goal: GoalUi?): Boolean = goal?.status == STATUS_RUNNING

    fun canResume(goal: GoalUi?): Boolean = goal?.status == STATUS_PAUSED

    private fun intOf(value: Any?): Int? = when (value) {
        is Number -> value.toInt()
        is String -> value.trim().toIntOrNull()
        else -> null
    }
}
