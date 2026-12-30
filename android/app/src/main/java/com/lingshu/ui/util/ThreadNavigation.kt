package com.lingshu.ui.util

/**
 * 通知深度链接导航：每次点击都带 nonce，确保即便目标 thread 相同也能触发 Compose 副作用。
 */
object ThreadNavigation {

    data class Request(
        val threadId: String,
        val focusApproval: Boolean = false,
        val nonce: Long
    )

    fun sessionRoute(threadId: String): String = "session/$threadId"

    /**
     * 从当前 Nav 路由解析 threadId（形如 `session/{id}`）。
     */
    fun threadIdFromRoute(route: String?): String? {
        if (route.isNullOrBlank()) return null
        val prefix = "session/"
        if (!route.startsWith(prefix)) return null
        return route.removePrefix(prefix).substringBefore('/').takeIf { it.isNotBlank() }
    }

    /**
     * 是否应执行导航。只要 Request 有效即导航；
     * 已在目标会话时仍返回 true（由 popUpTo + 新 entry / ViewModel key 保证刷新）。
     */
    fun shouldNavigate(request: Request?): Boolean =
        request != null && request.threadId.isNotBlank()

    /**
     * 从另一会话切到目标会话时，需要先弹出当前 session 详情再进入目标。
     */
    fun needsSessionSwitch(currentRoute: String?, targetThreadId: String): Boolean {
        if (targetThreadId.isBlank()) return false
        val current = threadIdFromRoute(currentRoute)
        return current != targetThreadId
    }
}
