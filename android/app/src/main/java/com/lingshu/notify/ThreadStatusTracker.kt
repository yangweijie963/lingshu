package com.lingshu.notify

import android.content.Context
import com.lingshu.api.ThreadSummary

/**
 * 统一会话状态追踪：前台 SessionsViewModel 与后台 LingshuSyncService 共用。
 *
 * - 冷启动首次基线（baselineInitialized=false）：只记录状态，不推送历史通知。
 * - 基线之后：状态变化或**新出现且已是 waiting_approval/error/done** 的会话必须通知。
 * - 同一 (threadId, notifyStatus) 不重复；离开后再进入可再报。
 */
object ThreadStatusTracker {
    private val lock = Any()
    private val lastStatuses = mutableMapOf<String, String>()
    private val lastNotified = mutableMapOf<String, String>()
    private var baselineInitialized = false

    /** 单元测试可注入；生产路径走 NotificationHelper。 */
    @Volatile
    var notifyHandler: ((threadId: String, title: String, status: String) -> Unit)? = null

    fun clear() {
        synchronized(lock) {
            lastStatuses.clear()
            lastNotified.clear()
            baselineInitialized = false
        }
    }

    fun isBaselineInitialized(): Boolean = synchronized(lock) { baselineInitialized }

    fun process(context: Context?, threads: List<ThreadSummary>) {
        val snapshots = threads.map { ThreadStatusSnap(it.id, it.title, it.status) }
        processSnaps(context, snapshots)
    }

    fun processOne(
        context: Context?,
        threadId: String,
        title: String,
        status: String
    ) {
        processSnaps(context, listOf(ThreadStatusSnap(threadId, title, status)))
    }

    private fun processSnaps(context: Context?, snaps: List<ThreadStatusSnap>) {
        synchronized(lock) {
            if (!baselineInitialized) {
                for (snap in snaps) {
                    lastStatuses[snap.id] = snap.status
                }
                baselineInitialized = true
                return
            }
            for (snap in snaps) {
                val prev = lastStatuses[snap.id]
                val cur = snap.status
                val notifyStatus = resolveNotifyStatus(prev, cur)
                if (notifyStatus == null) {
                    lastStatuses[snap.id] = cur
                    val last = lastNotified[snap.id]
                    if (last != null && last != cur) {
                        // 已离开上次通知状态，允许再次进入时再报
                        lastNotified.remove(snap.id)
                    }
                } else {
                    if (lastNotified[snap.id] != notifyStatus) {
                        lastNotified[snap.id] = notifyStatus
                        dispatchNotify(context, snap.id, snap.title, notifyStatus)
                    }
                    lastStatuses[snap.id] = cur
                }
            }
        }
    }

    /**
     * @return 需要推送的状态标签（waiting_approval / error / done），或 null 表示不推送。
     */
    internal fun resolveNotifyStatus(prev: String?, cur: String): String? {
        if (prev == null) {
            // 基线后新会话：首次观测已是终态/待批准
            return when (cur) {
                "waiting_approval" -> "waiting_approval"
                "error" -> "error"
                "done" -> "done"
                // hub 完成态是 idle；全新空闲会话不误报
                else -> null
            }
        }
        if (prev == cur) return null
        return when (cur) {
            "waiting_approval" -> "waiting_approval"
            "error" -> "error"
            "idle" -> if (prev == "running" || prev == "waiting_approval") "done" else null
            "done" -> "done"
            else -> null
        }
    }

    private fun dispatchNotify(
        context: Context?,
        threadId: String,
        title: String,
        status: String
    ) {
        val handler = notifyHandler
        if (handler != null) {
            handler(threadId, title, status)
            return
        }
        if (context != null) {
            NotificationHelper.notifyThreadStatus(context, threadId, title, status)
        }
    }

    private data class ThreadStatusSnap(
        val id: String,
        val title: String,
        val status: String
    )
}
