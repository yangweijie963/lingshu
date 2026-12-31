package com.lingshu.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.lingshu.api.ApprovalInfo
import com.lingshu.api.DiffFile
import com.lingshu.api.ThreadDetail
import com.lingshu.api.ThreadEvent
import com.lingshu.api.ThreadSummary
import com.lingshu.repository.LingshuRepository
import com.lingshu.repository.SessionGoneException
import com.lingshu.ui.util.PlanMode
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

class SessionDetailViewModel(
    private val repository: LingshuRepository,
    private val threadId: String
) : ViewModel() {
    
    private val _uiState = MutableStateFlow<DetailUiState>(DetailUiState.Loading)
    val uiState: StateFlow<DetailUiState> = _uiState
    
    private val _events = MutableStateFlow<List<ThreadEvent>>(emptyList())
    val events: StateFlow<List<ThreadEvent>> = _events
    
    private val _pendingApprovals = MutableStateFlow<List<ApprovalInfo>>(emptyList())
    val pendingApprovals: StateFlow<List<ApprovalInfo>> = _pendingApprovals

    private val _sendError = MutableStateFlow<String?>(null)
    val sendError: StateFlow<String?> = _sendError

    private val _sessionGone = MutableStateFlow(false)
    val sessionGone: StateFlow<Boolean> = _sessionGone

    private val _truncatedNotice = MutableStateFlow<String?>(null)
    val truncatedNotice: StateFlow<String?> = _truncatedNotice

    private val _diffFiles = MutableStateFlow<List<DiffFile>>(emptyList())
    val diffFiles: StateFlow<List<DiffFile>> = _diffFiles

    private val _diffError = MutableStateFlow<String?>(null)
    val diffError: StateFlow<String?> = _diffError

    private val _threadStatus = MutableStateFlow("idle")
    val threadStatus: StateFlow<String> = _threadStatus

    private val _queue = MutableStateFlow<List<com.lingshu.api.QueuedMessage>>(emptyList())
    val queue: StateFlow<List<com.lingshu.api.QueuedMessage>> = _queue

    private val _planMode = MutableStateFlow(false)
    val planMode: StateFlow<Boolean> = _planMode

    private val _pendingPlanEventId = MutableStateFlow<Int?>(null)
    val pendingPlanEventId: StateFlow<Int?> = _pendingPlanEventId

    private val _planActionBusy = MutableStateFlow(false)
    val planActionBusy: StateFlow<Boolean> = _planActionBusy

    private val _goal = MutableStateFlow<com.lingshu.ui.util.GoalMode.GoalUi?>(null)
    val goal: StateFlow<com.lingshu.ui.util.GoalMode.GoalUi?> = _goal
    
    private var isObservingEvents = false

    init {
        com.lingshu.notify.NotificationHelper.foregroundThreadId = threadId
    }

    override fun onCleared() {
        if (com.lingshu.notify.NotificationHelper.foregroundThreadId == threadId) {
            com.lingshu.notify.NotificationHelper.foregroundThreadId = null
        }
        super.onCleared()
    }
    
    fun loadDetail() {
        viewModelScope.launch {
            // 仅首次进入时整页 Loading；发送失败后刷新不要整页替换
            if (_uiState.value !is DetailUiState.Success) {
                _uiState.value = DetailUiState.Loading
            }
            
            val result = repository.getThread(threadId)
            result.onSuccess { detail ->
                _events.value = filterDisplayEvents(detail.events)
                _pendingApprovals.value = detail.approvals
                _threadStatus.value = detail.status
                _queue.value = detail.queue
                applyPlanState(detail.planMode, detail.events)
                applyGoalFromDetail(detail.goal)
                _uiState.value = DetailUiState.Success(detail)
                _sessionGone.value = false
                if (detail.truncated) {
                    _truncatedNotice.value = "较早的对话记录未完整显示。"
                }
                
                if (!isObservingEvents) {
                    startObservingEvents()
                }
                refreshDiff()
            }.onFailure { error ->
                val message = error.message ?: "加载失败"
                if (message.contains("不存在") || message.contains("HTTP 404")) {
                    _sessionGone.value = true
                    _uiState.value = DetailUiState.Gone(message.ifBlank { "会话不存在或电脑端已重启，请返回列表" })
                } else if (_uiState.value !is DetailUiState.Success) {
                    _uiState.value = DetailUiState.Error(message)
                } else {
                    _sendError.value = message
                }
            }
        }
    }

    fun refreshDiff() {
        viewModelScope.launch {
            val result = repository.getWorkspaceDiff()
            result.onSuccess { payload ->
                _diffFiles.value = payload.files
                _diffError.value = payload.error
            }.onFailure { error ->
                _diffError.value = error.message ?: "加载改动失败"
            }
        }
    }
    
    fun sendMessage(text: String) {
        viewModelScope.launch {
            _sendError.value = null
            val result = repository.postMessage(threadId, text)
            result.onSuccess {
                applyThreadSummary(it)
                loadDetail()
            }.onFailure { error ->
                // 保留页面与输入，只显示错误
                _sendError.value = error.message ?: "发送失败"
            }
        }
    }

    fun interrupt() {
        viewModelScope.launch {
            _sendError.value = null
            val result = repository.interruptThread(threadId)
            result.onSuccess {
                applyThreadSummary(it)
                loadDetail()
            }.onFailure { error ->
                _sendError.value = error.message ?: "中断失败"
            }
        }
    }

    fun clearSendError() {
        _sendError.value = null
    }
    
    fun setPlanMode(enabled: Boolean) {
        viewModelScope.launch {
            _sendError.value = null
            val result = repository.setPlanMode(threadId, enabled)
            result.onSuccess {
                applyThreadSummary(it)
                loadDetail()
            }.onFailure { error ->
                _sendError.value = error.message ?: "无法切换计划模式"
            }
        }
    }

    fun planAction(action: String) {
        if (!PlanMode.isValidAction(action) || _planActionBusy.value) return
        viewModelScope.launch {
            _planActionBusy.value = true
            _sendError.value = null
            val result = repository.planAction(threadId, action)
            result.onSuccess {
                applyThreadSummary(it)
                _pendingPlanEventId.value = null
                loadDetail()
            }.onFailure { error ->
                _sendError.value = error.message ?: "计划操作失败"
            }
            _planActionBusy.value = false
        }
    }

    fun resolveApproval(approvalId: String, allow: Boolean) {
        viewModelScope.launch {
            val result = repository.resolveApproval(approvalId, allow)
            result.onSuccess {
                _pendingApprovals.value = _pendingApprovals.value.filter {
                    it.id != approvalId
                }
                if (_threadStatus.value == "waiting_approval") {
                    _threadStatus.value = "running"
                }
                // 拉一次详情，确保与电脑端 approvals/status 对齐
                loadDetail()
            }
        }
    }
    
    private fun startObservingEvents() {
        isObservingEvents = true
        viewModelScope.launch {
            try {
                repository.observeEvents(threadId)
                    .catch { error ->
                        if (error is SessionGoneException) {
                            _sessionGone.value = true
                            _uiState.value = DetailUiState.Gone(error.message ?: "会话已失效")
                        }
                    }
                    .collect { packet ->
                        if (packet.truncated) {
                            _truncatedNotice.value = "较早的对话记录未完整显示。"
                        }
                        val newEvents = packet.events
                        // 控制事件（approval/done 等）必须在过滤前处理，否则前台无法实时出审批卡 / 回 idle
                        val control = SessionLiveControl.applyEvents(
                            newEvents,
                            SessionLiveControl.Snapshot(
                                pendingApprovals = _pendingApprovals.value,
                                threadStatus = _threadStatus.value,
                                queue = _queue.value,
                                planMode = _planMode.value,
                                pendingPlanEventId = _pendingPlanEventId.value
                            )
                        )
                        _pendingApprovals.value = control.pendingApprovals
                        _threadStatus.value = control.threadStatus
                        _queue.value = control.queue
                        _planMode.value = control.planMode
                        _pendingPlanEventId.value = control.pendingPlanEventId
                        if (control.shouldRefreshDiff) {
                            refreshDiff()
                        }

                        val displayNew = filterDisplayEvents(newEvents)
                        val currentEvents = _events.value
                        val allEvents = (currentEvents + displayNew).distinctBy { it.id }
                            .sortedBy { it.id }
                        _events.value = allEvents
                        applyGoalFromEvents(newEvents)

                        if (control.shouldReloadThread) {
                            // 对齐服务端最终 status / queue / approvals（done/error/interrupted）
                            repository.getThread(threadId).onSuccess { detail ->
                                _threadStatus.value = detail.status
                                _queue.value = detail.queue
                                _pendingApprovals.value = detail.approvals
                                applyPlanState(detail.planMode, allEvents)
                                applyGoalFromDetail(detail.goal)
                                val current = (_uiState.value as? DetailUiState.Success)?.detail
                                if (current != null) {
                                    _uiState.value = DetailUiState.Success(
                                        current.copy(
                                            status = detail.status,
                                            events = allEvents,
                                            approvals = detail.approvals,
                                            queue = detail.queue,
                                            planMode = detail.planMode,
                                            goal = detail.goal
                                        )
                                    )
                                }
                            }
                        }

                        val current = (_uiState.value as? DetailUiState.Success)?.detail
                        if (current != null) {
                            _uiState.value = DetailUiState.Success(
                                current.copy(
                                    events = allEvents,
                                    approvals = _pendingApprovals.value,
                                    status = _threadStatus.value,
                                    queue = _queue.value,
                                    planMode = _planMode.value
                                )
                            )
                        }
                    }
            } catch (e: SessionGoneException) {
                _sessionGone.value = true
                _uiState.value = DetailUiState.Gone(e.message ?: "会话已失效")
            }
        }
    }

    class Factory(
        private val repository: LingshuRepository,
        private val threadId: String
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            return SessionDetailViewModel(repository, threadId) as T
        }
    }

    companion object {
        private val HIDDEN_EVENT_KINDS = setOf(
            "queued",
            "queue_updated",
            "done",
            "completed",
            "turn_completed",
            "approval",
            "plan_mode"
        )

        fun filterDisplayEvents(events: List<ThreadEvent>): List<ThreadEvent> =
            events.filter { it.kind !in HIDDEN_EVENT_KINDS }

        @Suppress("UNCHECKED_CAST")
        fun parseQueuePayload(raw: Any?): List<com.lingshu.api.QueuedMessage> {
            val list = raw as? List<*> ?: return emptyList()
            return list.mapNotNull { item ->
                val map = item as? Map<*, *> ?: return@mapNotNull null
                val id = map["id"] as? String ?: return@mapNotNull null
                val text = map["text"] as? String ?: ""
                val created = when (val c = map["created_at"]) {
                    is Number -> c.toDouble()
                    else -> 0.0
                }
                com.lingshu.api.QueuedMessage(id = id, text = text, createdAt = created)
            }
        }
    }

    private fun applyThreadSummary(summary: ThreadSummary) {
        _threadStatus.value = summary.status
        _queue.value = summary.queue
        _planMode.value = summary.planMode
        if (!summary.planMode) {
            _pendingPlanEventId.value = null
        }
        applyGoalFromDetail(summary.goal)
    }

    private fun applyPlanState(planMode: Boolean, events: List<ThreadEvent>) {
        _planMode.value = planMode
        _pendingPlanEventId.value = PlanMode.pendingPlanEventId(events, planMode)
    }

    private fun applyGoalFromDetail(goal: com.lingshu.api.GoalInfo?) {
        if (goal == null) {
            _goal.value = null
            return
        }
        _goal.value = com.lingshu.ui.util.GoalMode.GoalUi(
            description = goal.description,
            status = goal.status,
            statusLabel = goal.statusLabel.ifBlank {
                com.lingshu.ui.util.GoalMode.statusLabel(goal.status)
            },
            round = goal.round,
            maxRounds = goal.maxRounds,
            active = goal.active
        )
    }

    private fun applyGoalFromEvents(events: List<ThreadEvent>) {
        for (ev in events) {
            if (!com.lingshu.ui.util.GoalMode.isGoalEvent(ev.kind)) continue
            val payload = ev.payload
            if (payload.isEmpty()) {
                _goal.value = null
            } else {
                _goal.value = com.lingshu.ui.util.GoalMode.parseGoal(payload)
            }
        }
    }

    fun goalAction(action: String) {
        viewModelScope.launch {
            val result = repository.goalAction(threadId, action)
            result.onSuccess { resp ->
                applyGoalFromDetail(resp.goal)
            }.onFailure { error ->
                _sendError.value = error.message ?: "目标操作失败"
            }
        }
    }
}

sealed class DetailUiState {
    object Loading : DetailUiState()
    data class Success(val detail: ThreadDetail) : DetailUiState()
    data class Error(val message: String) : DetailUiState()
    data class Gone(val message: String) : DetailUiState()
}
