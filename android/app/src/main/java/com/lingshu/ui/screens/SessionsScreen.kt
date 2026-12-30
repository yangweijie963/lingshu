package com.lingshu.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.lingshu.data.PreferencesManager
import com.lingshu.notify.LingshuSyncService
import com.lingshu.notify.OemKeepAliveHelper
import com.lingshu.repository.LingshuRepository
import com.lingshu.ui.components.ConnectionStatusStrip
import com.lingshu.ui.components.LingshuPrimaryButton
import com.lingshu.ui.components.OemKeepAliveTipBar
import com.lingshu.ui.components.SessionGroupHeader
import com.lingshu.ui.components.SessionListItem
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.SessionTime
import com.lingshu.viewmodel.SessionsUiState
import com.lingshu.viewmodel.SessionsViewModel

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SessionsScreen(
    navController: NavController,
    prefsManager: PreferencesManager,
    onOpenSettings: () -> Unit,
    @Suppress("UNUSED_PARAMETER") appearanceMode: String
) {
    val context = LocalContext.current
    val colors = lingshuColors()
    val repository = remember { LingshuRepository() }
    val viewModel: SessionsViewModel = viewModel(
        factory = SessionsViewModel.Factory(repository, prefsManager, context.applicationContext)
    )
    val uiState by viewModel.uiState.collectAsState()
    val status by viewModel.status.collectAsState()

    var oemTipDismissed by remember {
        mutableStateOf(prefsManager.oemKeepAliveTipDismissed)
    }
    val oemGuide = remember { OemKeepAliveHelper.guideLineForDevice() }

    LaunchedEffect(Unit) {
        LingshuSyncService.startIfPaired(context)
        viewModel.loadSessions()
    }

    val connected = uiState !is SessionsUiState.Error
    val statusLine = when (uiState) {
        is SessionsUiState.Error -> (uiState as SessionsUiState.Error).message
        else -> if (status != null) "已连接" else "正在连接…"
    }
    val modelLabel = status?.model?.let { "模型：$it" }

    Scaffold(
        containerColor = colors.pageBg,
        contentWindowInsets = WindowInsets(0),
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        "灵枢",
                        color = colors.textPrimary,
                        style = MaterialTheme.typography.headlineMedium
                    )
                },
                actions = {
                    IconButton(onClick = onOpenSettings) {
                        Icon(Icons.Default.Settings, contentDescription = "设置", tint = colors.textPrimary)
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = colors.pageBg,
                    titleContentColor = colors.textPrimary
                )
            )
        },
        floatingActionButton = {
            FloatingActionButton(
                onClick = { viewModel.createSession() },
                containerColor = colors.primaryButtonBg,
                contentColor = colors.primaryButtonFg,
                modifier = Modifier.navigationBarsPadding()
            ) {
                Icon(Icons.Default.Add, contentDescription = "新建会话")
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            ConnectionStatusStrip(
                connected = connected,
                statusLine = statusLine,
                modelName = modelLabel,
                onClick = onOpenSettings
            )

            if (!oemTipDismissed) {
                OemKeepAliveTipBar(
                    guideLine = oemGuide,
                    onOpenSettings = { OemKeepAliveHelper.openSettings(context); Unit },
                    onDismiss = {
                        prefsManager.oemKeepAliveTipDismissed = true
                        oemTipDismissed = true
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 8.dp)
                )
            }

            when (val state = uiState) {
                is SessionsUiState.Loading -> {
                    Box(
                        modifier = Modifier.fillMaxSize(),
                        contentAlignment = Alignment.Center
                    ) {
                        CircularProgressIndicator(color = colors.accent)
                    }
                }
                is SessionsUiState.Empty -> {
                    Box(
                        modifier = Modifier.fillMaxSize(),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "暂无会话\n点击右下角 + 新建",
                            textAlign = TextAlign.Center,
                            color = colors.textSecondary,
                            style = MaterialTheme.typography.bodyMedium
                        )
                    }
                }
                is SessionsUiState.Success -> {
                    val groups = remember(state.threads) {
                        SessionTime.groupItems(state.threads, createdAt = { it.createdAt })
                    }
                    LazyColumn(
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(bottom = 88.dp)
                    ) {
                        groups.forEach { group ->
                            item(key = "header-${group.group}") {
                                SessionGroupHeader(group = group.group)
                            }
                            items(group.items, key = { it.id }) { thread ->
                                SessionListItem(
                                    thread = thread,
                                    onClick = { navController.navigate("session/${thread.id}") }
                                )
                            }
                        }
                    }
                }
                is SessionsUiState.Error -> {
                    Box(
                        modifier = Modifier.fillMaxSize(),
                        contentAlignment = Alignment.Center
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(
                                text = state.message,
                                color = colors.danger,
                                textAlign = TextAlign.Center,
                                style = MaterialTheme.typography.bodyMedium
                            )
                            Spacer(modifier = Modifier.height(16.dp))
                            LingshuPrimaryButton(
                                text = "重试",
                                onClick = { viewModel.loadSessions() }
                            )
                        }
                    }
                }
            }
        }
    }
}