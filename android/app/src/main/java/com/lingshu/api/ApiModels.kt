package com.lingshu.api

import com.google.gson.annotations.SerializedName

// 配对请求
data class PairRequest(
    val invite: String,
    val name: String = "Android 手机"
)

// 配对响应
data class PairResponse(
    @SerializedName("device_id") val deviceId: String,
    val name: String,
    val token: String
)

// 状态响应
data class StatusResponse(
    val brand: String,
    val workdir: String,
    val model: String,
    val mock: Boolean = false,
    @SerializedName("base_url") val baseUrl: String,
    @SerializedName("has_api_key") val hasApiKey: Boolean,
    @SerializedName("thread_count") val threadCount: Int,
    @SerializedName("device_count") val deviceCount: Int,
    val host: String,
    @SerializedName("approval_mode") val approvalMode: String = "ask",
    @SerializedName("approval_mode_help") val approvalModeHelp: String = ""
)

// 排队消息
data class QueuedMessage(
    val id: String,
    val text: String = "",
    @SerializedName("created_at") val createdAt: Double = 0.0
)

// 目标状态（Phase 2B）
data class GoalInfo(
    val description: String = "",
    val acceptance: String = "",
    @SerializedName("max_rounds") val maxRounds: Int = 5,
    val round: Int = 0,
    val status: String = "running",
    @SerializedName("status_label") val statusLabel: String = "",
    val active: Boolean = false
)

data class GoalResponse(
    val goal: GoalInfo? = null
)

data class GoalActionRequest(
    val action: String,
    val description: String? = null,
    val acceptance: String? = null,
    @SerializedName("max_rounds") val maxRounds: Int? = null
)

// 会话摘要
data class ThreadSummary(
    val id: String,
    val title: String,
    val status: String, // "idle" | "running" | "waiting_approval" | "error"
    @SerializedName("created_at") val createdAt: Double,
    @SerializedName("event_count") val eventCount: Int,
    val queue: List<QueuedMessage> = emptyList(),
    @SerializedName("plan_mode") val planMode: Boolean = false,
    val goal: GoalInfo? = null
)

// 会话列表响应
data class ThreadsResponse(
    val threads: List<ThreadSummary>
)

// 创建会话请求
data class CreateThreadRequest(
    val title: String = ""
)

// 发送消息请求
data class PostMessageRequest(
    val text: String
)

// 事件
data class ThreadEvent(
    val id: Int,
    val kind: String,
    val ts: Double,
    val payload: Map<String, Any>
)

// 事件响应
data class EventsResponse(
    val events: List<ThreadEvent>,
    val truncated: Boolean = false,
    @SerializedName("truncated_before_id") val truncatedBeforeId: Int = 0
)

// 会话详情
data class ThreadDetail(
    val id: String,
    val title: String,
    val status: String,
    @SerializedName("created_at") val createdAt: Double,
    @SerializedName("event_count") val eventCount: Int,
    val events: List<ThreadEvent>,
    val approvals: List<ApprovalInfo>,
    val truncated: Boolean = false,
    @SerializedName("truncated_before_id") val truncatedBeforeId: Int = 0,
    val queue: List<QueuedMessage> = emptyList(),
    @SerializedName("plan_mode") val planMode: Boolean = false,
    val goal: GoalInfo? = null
)

// 审批信息
data class ApprovalInfo(
    val id: String,
    val reason: String
)

// 审批响应请求
data class ResolveApprovalRequest(
    val allow: Boolean
)

// 模型切换请求
data class SetModelRequest(
    val model: String
)

// 审批模式切换
data class SetApprovalModeRequest(
    @SerializedName("approval_mode") val approvalMode: String
)

// 计划模式开关
data class PlanModeRequest(
    val enabled: Boolean
)

// 计划操作
data class PlanActionRequest(
    val action: String
)

// 工作区改动（与电脑端 /v1/workspace/diff 共用）
data class WorkspaceDiffResponse(
    val workdir: String,
    @SerializedName("is_git") val isGit: Boolean = false,
    val files: List<DiffFile> = emptyList(),
    val error: String? = null
)

data class DiffFile(
    val path: String,
    val status: String,
    val staged: Boolean = false,
    val diff: String = ""
)

// 通用错误响应
data class ErrorResponse(
    val error: String
)
