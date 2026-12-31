package com.lingshu.ui.screens

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.speech.RecognizerIntent
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.lingshu.repository.LingshuRepository
import com.lingshu.ui.components.*
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.ChatEventNormalizer
import com.lingshu.ui.util.DiffStats
import com.lingshu.ui.util.PlanMode
import com.lingshu.viewmodel.DetailUiState
import com.lingshu.viewmodel.SessionDetailViewModel
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SessionDetailScreen(
    threadId: String,
    navController: NavController
) {
    key(threadId) {
        SessionDetailContent(threadId = threadId, navController = navController)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SessionDetailContent(
    threadId: String,
    navController: NavController
) {
    val colors = lingshuColors()
    val repository = remember(threadId) { LingshuRepository() }
    val viewModel: SessionDetailViewModel = viewModel(
        key = threadId,
        factory = SessionDetailViewModel.Factory(repository, threadId)
    )
    val uiState by viewModel.uiState.collectAsState()
    val events by viewModel.events.collectAsState()
    val pendingApprovals by viewModel.pendingApprovals.collectAsState()
    val sendError by viewModel.sendError.collectAsState()
    val truncatedNotice by viewModel.truncatedNotice.collectAsState()
    val diffFiles by viewModel.diffFiles.collectAsState()
    val diffError by viewModel.diffError.collectAsState()
    val threadStatus by viewModel.threadStatus.collectAsState()
    val queue by viewModel.queue.collectAsState()
    val planMode by viewModel.planMode.collectAsState()
    val pendingPlanEventId by viewModel.pendingPlanEventId.collectAsState()
    val planActionBusy by viewModel.planActionBusy.collectAsState()
    val goal by viewModel.goal.collectAsState()
    val context = LocalContext.current

    var messageText by remember(threadId) { mutableStateOf("") }
    var pendingClear by remember(threadId) { mutableStateOf<String?>(null) }
    var selectedTab by remember(threadId) { mutableStateOf(0) }
    var expandedDiffPath by remember(threadId) { mutableStateOf<String?>(null) }
    val busy = threadStatus == "running" || threadStatus == "waiting_approval"
    val showComposer = selectedTab == 0

    val speechLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode != Activity.RESULT_OK) return@rememberLauncherForActivityResult
        val spoken = result.data
            ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            ?.firstOrNull()
            ?.trim()
            .orEmpty()
        if (spoken.isNotBlank()) {
            messageText = if (messageText.isBlank()) spoken else "$messageText$spoken"
        }
    }

    val displayEvents = remember(events) {
        ChatEventNormalizer.normalize(events)
    }
    val diffStats = remember(diffFiles) {
        DiffStats.forFiles(diffFiles.map { it.diff })
    }

    LaunchedEffect(threadId) {
        viewModel.loadDetail()
    }

    LaunchedEffect(sendError, pendingClear) {
        if (sendError != null && pendingClear != null) {
            messageText = pendingClear ?: messageText
            pendingClear = null
        } else if (sendError == null && pendingClear != null && uiState is DetailUiState.Success) {
            pendingClear = null
        }
    }

    val title = when (val s = uiState) {
        is DetailUiState.Success -> s.detail.title
        is DetailUiState.Gone -> "会话已失效"
        else -> "会话详情"
    }

    Scaffold(
        containerColor = colors.pageBg,
        contentWindowInsets = WindowInsets(0),
        topBar = {
            TopAppBar(
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        if (uiState is DetailUiState.Success && threadStatus != "idle") {
                            Box(
                                modifier = Modifier
                                    .size(8.dp)
                                    .clip(CircleShape)
                                    .background(threadStatusColor(threadStatus))
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                        }
                        Text(
                            text = title,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            color = colors.textPrimary,
                            style = MaterialTheme.typography.titleMedium,
                            modifier = Modifier.weight(1f)
                        )
                        if (planMode) {
                            PlanModeChip(modifier = Modifier.padding(start = 8.dp))
                        }
                    }
                },
                navigationIcon = {
                    IconButton(onClick = { navController.navigateUp() }) {
                        Icon(
                            Icons.Default.ArrowBack,
                            contentDescription = "返回",
                            tint = colors.textPrimary
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = colors.pageBg)
            )
        },
        bottomBar = {
            if (uiState !is DetailUiState.Gone && showComposer) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(colors.surfaceElevated)
                ) {
                    pendingApprovals.firstOrNull()?.let { approval ->
                        ApprovalCard(
                            approval = approval,
                            onApprove = { viewModel.resolveApproval(approval.id, true) },
                            onReject = { viewModel.resolveApproval(approval.id, false) },
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                        )
                    }
                    ComposerBar(
                        value = messageText,
                        onValueChange = {
                            messageText = it
                            if (sendError != null) viewModel.clearSendError()
                        },
                        placeholder = if (busy) "任务进行中，可继续输入…" else "输入任务…",
                        onSend = {
                            if (messageText.isNotBlank()) {
                                val toSend = messageText
                                pendingClear = toSend
                                messageText = ""
                                viewModel.sendMessage(toSend)
                            }
                        },
                        enabledSend = messageText.isNotBlank(),
                        showStop = busy,
                        onStop = { viewModel.interrupt() },
                        queue = queue,
                        sendError = sendError,
                        planMode = planMode,
                        goal = goal,
                        onGoalPause = { viewModel.goalAction("pause") },
                        onGoalResume = { viewModel.goalAction("resume") },
                        onGoalClear = { viewModel.goalAction("clear") },
                        onVoiceClick = {
                            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                                putExtra(
                                    RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
                                )
                                putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.CHINA)
                                putExtra(RecognizerIntent.EXTRA_PROMPT, "请说话…")
                            }
                            try {
                                speechLauncher.launch(intent)
                            } catch (_: ActivityNotFoundException) {
                                Toast.makeText(
                                    context,
                                    "本机没有可用的语音识别服务",
                                    Toast.LENGTH_SHORT
                                ).show()
                            }
                        },
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(colors.surfaceElevated)
                            .imePadding()
                            .navigationBarsPadding()
                            .padding(horizontal = 12.dp, vertical = 8.dp)
                    )
                }
            } else if (uiState !is DetailUiState.Gone && !showComposer) {
                // 改动 Tab：仍展示待审批卡片（如有），隐藏输入框
                pendingApprovals.firstOrNull()?.let { approval ->
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(colors.surfaceElevated)
                            .navigationBarsPadding()
                    ) {
                        ApprovalCard(
                            approval = approval,
                            onApprove = { viewModel.resolveApproval(approval.id, true) },
                            onReject = { viewModel.resolveApproval(approval.id, false) },
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                        )
                    }
                }
            }
        }
    ) { padding ->
        when (val state = uiState) {
            is DetailUiState.Loading -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(padding),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = colors.textPrimary)
                }
            }
            is DetailUiState.Success -> {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(padding)
                ) {
                    TabRow(
                        selectedTabIndex = selectedTab,
                        containerColor = colors.pageBg,
                        contentColor = colors.textPrimary,
                        indicator = { tabPositions ->
                            if (selectedTab < tabPositions.size) {
                                TabRowDefaults.Indicator(
                                    modifier = Modifier
                                        .tabIndicatorOffset(tabPositions[selectedTab])
                                        .height(3.dp),
                                    color = colors.textPrimary
                                )
                            }
                        },
                        divider = {
                            Divider(color = colors.border, thickness = 0.5.dp)
                        }
                    ) {
                        Tab(
                            selected = selectedTab == 0,
                            onClick = { selectedTab = 0 },
                            selectedContentColor = colors.textPrimary,
                            unselectedContentColor = colors.textSecondary,
                            text = { Text("输出") }
                        )
                        Tab(
                            selected = selectedTab == 1,
                            onClick = {
                                selectedTab = 1
                                viewModel.refreshDiff()
                            },
                            selectedContentColor = colors.textPrimary,
                            unselectedContentColor = colors.textSecondary,
                            text = { Text("改动") }
                        )
                    }
                    when (selectedTab) {
                        0 -> {
                            LazyColumn(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(horizontal = 16.dp),
                                contentPadding = PaddingValues(top = 8.dp, bottom = 16.dp)
                            ) {
                                if (!truncatedNotice.isNullOrBlank()) {
                                    item("truncated") {
                                        Text(
                                            text = "较早的对话记录未完整显示",
                                            color = colors.textSecondary,
                                            style = MaterialTheme.typography.bodySmall,
                                            modifier = Modifier.padding(vertical = 8.dp)
                                        )
                                    }
                                }
                                items(displayEvents, key = { it.id }) { event ->
                                    ChatEventItem(
                                        event = event,
                                        pendingPlanEventId = pendingPlanEventId?.toString(),
                                        planActionsEnabled = !planActionBusy,
                                        onApprovePlan = {
                                            viewModel.planAction(PlanMode.ACTION_APPROVE_EXECUTE)
                                        },
                                        onRevisePlan = {
                                            viewModel.planAction(PlanMode.ACTION_REVISE)
                                        }
                                    )
                                }
                            }
                        }
                        1 -> {
                            LazyColumn(
                                modifier = Modifier.fillMaxSize(),
                                contentPadding = PaddingValues(bottom = 24.dp)
                            ) {
                                if (!diffError.isNullOrBlank()) {
                                    item("diff-error") {
                                        Text(
                                            text = diffError ?: "",
                                            color = colors.danger,
                                            style = MaterialTheme.typography.bodySmall,
                                            modifier = Modifier.padding(16.dp)
                                        )
                                    }
                                }
                                if (diffFiles.isNotEmpty()) {
                                    item("diff-summary") {
                                        DiffSummaryHeader(
                                            fileCount = diffFiles.size,
                                            stats = diffStats
                                        )
                                    }
                                }
                                if (diffFiles.isEmpty() && diffError.isNullOrBlank()) {
                                    item("diff-empty") {
                                        Text(
                                            text = "暂无改动",
                                            color = colors.textSecondary,
                                            modifier = Modifier.padding(16.dp)
                                        )
                                    }
                                }
                                items(diffFiles, key = { it.path }) { file ->
                                    DiffFileRow(
                                        file = file,
                                        expanded = expandedDiffPath == file.path,
                                        onToggle = {
                                            expandedDiffPath =
                                                if (expandedDiffPath == file.path) null else file.path
                                        }
                                    )
                                }
                            }
                        }
                    }
                }
            }
            is DetailUiState.Error -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(padding),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            state.message,
                            color = colors.danger,
                            style = MaterialTheme.typography.bodyMedium
                        )
                        Spacer(modifier = Modifier.height(16.dp))
                        LingshuPrimaryButton(text = "重试", onClick = { viewModel.loadDetail() })
                    }
                }
            }
            is DetailUiState.Gone -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(padding),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            state.message,
                            color = colors.danger,
                            style = MaterialTheme.typography.bodyMedium
                        )
                        Spacer(modifier = Modifier.height(16.dp))
                        LingshuOutlinedButton(
                            text = "返回列表",
                            onClick = { navController.navigateUp() }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun threadStatusColor(status: String) = when (status) {
    "running" -> lingshuColors().statusRunning
    "waiting_approval" -> lingshuColors().statusWaiting
    "error" -> lingshuColors().statusError
    else -> lingshuColors().textSecondary
}
