package com.lingshu.notify

import android.content.Context
import com.lingshu.api.ThreadSummary

/**
 * 统一会话状态追踪：前台 SessionsViewModel 与后台 LingshuSyncService 共用，
 * 避免同一状态变化被推送两次系统通知。
 */
object ThreadStatusTracker {
    private val lock = Any()
    private val lastStatuses = mutableMapOf<String, String>()

    fun clear() {
        synchronized(lock) {
            lastStatuses.clear()
        }
    }

    fun process(context: Context, threads: List<ThreadSummary>) {
        synchronized(lock) {
            for (thread in threads) {
                val prev = lastStatuses[thread.id]
                val cur = thread.status
                if (prev != null && prev != cur) {
                    when (cur) {
                        "waiting_approval", "error", "idle" -> {
                            if (prev == "running" || prev == "waiting_approval" || cur == "waiting_approval") {
                                NotificationHelper.notifyThreadStatus(
                                    context,
                                    thread.id,
                                    thread.title,
                                    if (cur == "idle" && prev == "running") "done" else cur
                                )
                            }
                        }
                    }
                }
                lastStatuses[thread.id] = cur
            }
        }
    }
}
