package com.lingshu.viewmodel

import com.lingshu.api.ApprovalInfo
import com.lingshu.api.QueuedMessage
import com.lingshu.api.ThreadEvent

/**
 * 详情页实时控制事件处理（纯逻辑，便于单测）。
 *
 * 注意：`approval` / `done` 等不进对话流，但仍须驱动 pendingApprovals 与 threadStatus。
 */
object SessionLiveControl {

    data class Snapshot(
        val pendingApprovals: List<ApprovalInfo> = emptyList(),
        val threadStatus: String = "idle",
        val queue: List<QueuedMessage> = emptyList(),
        val shouldRefreshDiff: Boolean = false,
        val shouldReloadThread: Boolean = false
    )

    fun applyEvents(
        events: List<ThreadEvent>,
        current: Snapshot
    ): Snapshot {
        var approvals = current.pendingApprovals
        var status = current.threadStatus
        var queue = current.queue
        var refreshDiff = false
        var reloadThread = false

        for (event in events) {
            when (event.kind) {
                "queue_updated" -> {
                    queue = SessionDetailViewModel.parseQueuePayload(event.payload["queue"])
                }
                "queued" -> {
                    val id = event.payload["id"] as? String
                    val text = event.payload["text"] as? String
                    if (id != null && text != null) {
                        if (queue.none { it.id == id }) {
                            queue = queue + QueuedMessage(
                                id = id,
                                text = text,
                                createdAt = (event.payload["created_at"] as? Number)?.toDouble()
                                    ?: 0.0
                            )
                        }
                    }
                }
                "approval" -> {
                    val approvalId = event.payload["id"] as? String ?: continue
                    val reason = (event.payload["reason"] as? String) ?: "需要批准"
                    if (approvals.none { it.id == approvalId }) {
                        approvals = approvals + ApprovalInfo(approvalId, reason)
                    }
                    status = "waiting_approval"
                }
                "approval_resolved" -> {
                    val approvalId = event.payload["id"] as? String
                    if (approvalId != null) {
                        approvals = approvals.filter { it.id != approvalId }
                    }
                    // 审批通过后任务通常继续运行；最终 idle 由 done 驱动
                    if (status == "waiting_approval") {
                        status = "running"
                    }
                }
                "done" -> {
                    status = "idle"
                    refreshDiff = true
                    reloadThread = true
                }
                "error" -> {
                    status = "error"
                    refreshDiff = true
                    reloadThread = true
                }
                "interrupted" -> {
                    status = "idle"
                    refreshDiff = true
                    reloadThread = true
                }
                "tool_result" -> {
                    refreshDiff = true
                }
            }
        }

        return Snapshot(
            pendingApprovals = approvals,
            threadStatus = status,
            queue = queue,
            shouldRefreshDiff = refreshDiff,
            shouldReloadThread = reloadThread
        )
    }
}
