package com.lingshu.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavController
import com.lingshu.data.PreferencesManager
import com.lingshu.notify.BatteryOptimizationHelper
import com.lingshu.notify.LingshuSyncService
import com.lingshu.notify.OemKeepAliveHelper
import com.lingshu.repository.LingshuRepository
import com.lingshu.ui.components.LingshuOutlinedButton
import com.lingshu.ui.components.lingshuTextFieldColors
import com.lingshu.ui.theme.AppearanceMode
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.viewmodel.ModelSwitchState
import com.lingshu.viewmodel.SessionsViewModel

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    navController: NavController,
    prefsManager: PreferencesManager,
    onAppearanceChanged: (String) -> Unit,
    onLogout: () -> Unit
) {
    val context = LocalContext.current
    val colors = lingshuColors()
    val repository = remember { LingshuRepository() }
    val viewModel: SessionsViewModel = viewModel(
        factory = SessionsViewModel.Factory(repository, prefsManager, context.applicationContext)
    )
    val status by viewModel.status.collectAsState()
    val modelSwitchState by viewModel.modelSwitchState.collectAsState()

    var appearance by remember { mutableStateOf(prefsManager.appearanceMode) }
    var showModelDialog by remember { mutableStateOf(false) }
    var modelInput by remember { mutableStateOf("") }
    var showLogoutDialog by remember { mutableStateOf(false) }
    val oemGuide = remember { OemKeepAliveHelper.guideLineForDevice() }
    val ignoringBattery = remember {
        mutableStateOf(BatteryOptimizationHelper.isIgnoringBatteryOptimizations(context))
    }

    LaunchedEffect(Unit) {
        viewModel.loadSessions()
    }

    LaunchedEffect(modelSwitchState) {
        if (modelSwitchState is ModelSwitchState.Success) {
            showModelDialog = false
            viewModel.clearModelSwitchState()
        }
    }

    Scaffold(
        containerColor = colors.pageBg,
        contentWindowInsets = WindowInsets(0),
        topBar = {
            TopAppBar(
                title = { Text("设置", color = colors.textPrimary) },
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
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .navigationBarsPadding()
                .verticalScroll(rememberScrollState())
        ) {
            SettingsSectionTitle("连接")
            val hostPort = "${prefsManager.host}:${prefsManager.port}"
            SettingsRow(label = "电脑地址", value = hostPort)
            SettingsRow(label = "端口", value = prefsManager.port.toString())
            status?.let { st ->
                SettingsRow(label = "连接状态", value = "已连接")
                SettingsRow(label = "当前模型", value = st.model)
                SettingsRow(label = "工作目录", value = st.workdir)
            } ?: SettingsRow(label = "连接状态", value = "加载中…")

            HairlineDivider()

            SettingsSectionTitle("切换模型")
            TextButton(
                onClick = {
                    modelInput = status?.model.orEmpty()
                    viewModel.clearModelSwitchState()
                    showModelDialog = true
                },
                modifier = Modifier.padding(horizontal = 16.dp)
            ) {
                Text("修改当前模型", color = colors.accent)
            }

            HairlineDivider()

            SettingsSectionTitle("外观")
            val modes = listOf(
                AppearanceMode.SYSTEM to AppearanceMode.label(AppearanceMode.SYSTEM),
                AppearanceMode.LIGHT to AppearanceMode.label(AppearanceMode.LIGHT),
                AppearanceMode.DARK to AppearanceMode.label(AppearanceMode.DARK)
            )
            Column(modifier = Modifier.padding(horizontal = 8.dp)) {
                modes.forEach { (mode, label) ->
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .selectable(
                                selected = appearance == mode,
                                onClick = {
                                    appearance = mode
                                    prefsManager.appearanceMode = mode
                                    onAppearanceChanged(mode)
                                },
                                role = Role.RadioButton
                            )
                            .padding(horizontal = 12.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        RadioButton(
                            selected = appearance == mode,
                            onClick = null,
                            colors = RadioButtonDefaults.colors(
                                selectedColor = colors.accent,
                                unselectedColor = colors.textSecondary
                            )
                        )
                        Spacer(Modifier.width(12.dp))
                        Text(label, color = colors.textPrimary, style = MaterialTheme.typography.bodyLarge)
                    }
                }
            }

            HairlineDivider()

            SettingsSectionTitle("后台通知保活")
            Column(modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                Text(
                    text = oemGuide,
                    style = MaterialTheme.typography.bodySmall,
                    color = colors.textSecondary
                )
                Spacer(modifier = Modifier.height(12.dp))
                if (!ignoringBattery.value) {
                    LingshuOutlinedButton(
                        text = "允许后台运行（电池）",
                        onClick = {
                            BatteryOptimizationHelper.openRequest(context)
                            ignoringBattery.value =
                                BatteryOptimizationHelper.isIgnoringBatteryOptimizations(context)
                        },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                }
                LingshuOutlinedButton(
                    text = "后台通知保活设置",
                    onClick = { OemKeepAliveHelper.openSettings(context); Unit },
                    modifier = Modifier.fillMaxWidth()
                )
            }

            HairlineDivider()

            SettingsSectionTitle("配对")
            TextButton(
                onClick = { showLogoutDialog = true },
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
            ) {
                Text("退出配对", color = colors.danger)
            }

            Spacer(modifier = Modifier.height(32.dp))
        }
    }

    if (showModelDialog) {
        val switching = modelSwitchState is ModelSwitchState.Loading
        val switchError = (modelSwitchState as? ModelSwitchState.Error)?.message
        AlertDialog(
            onDismissRequest = {
                if (!switching) {
                    showModelDialog = false
                    viewModel.clearModelSwitchState()
                }
            },
            containerColor = colors.pageBg,
            titleContentColor = colors.textPrimary,
            textContentColor = colors.textSecondary,
            title = { Text("切换模型") },
            text = {
                Column {
                    Text(
                        "将修改电脑端灵枢当前使用的模型。",
                        style = MaterialTheme.typography.bodySmall,
                        color = colors.textSecondary
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    OutlinedTextField(
                        value = modelInput,
                        onValueChange = { modelInput = it },
                        label = { Text("模型名") },
                        placeholder = { Text("例如 gpt-4o") },
                        singleLine = true,
                        enabled = !switching,
                        colors = lingshuTextFieldColors(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    if (switchError != null) {
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(switchError, color = colors.danger, style = MaterialTheme.typography.bodySmall)
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = { viewModel.setModel(modelInput) },
                    enabled = !switching && modelInput.isNotBlank()
                ) {
                    if (switching) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = colors.accent
                        )
                    } else {
                        Text("确认")
                    }
                }
            },
            dismissButton = {
                TextButton(
                    onClick = {
                        showModelDialog = false
                        viewModel.clearModelSwitchState()
                    },
                    enabled = !switching
                ) {
                    Text("取消")
                }
            }
        )
    }

    if (showLogoutDialog) {
        AlertDialog(
            onDismissRequest = { showLogoutDialog = false },
            containerColor = colors.pageBg,
            titleContentColor = colors.textPrimary,
            textContentColor = colors.textSecondary,
            title = { Text("退出配对？") },
            text = { Text("将清除本机配对信息，需重新扫码或填写邀请码。") },
            confirmButton = {
                TextButton(onClick = {
                    LingshuSyncService.stop(context)
                    prefsManager.clearPairing()
                    showLogoutDialog = false
                    onLogout()
                }) {
                    Text("退出")
                }
            },
            dismissButton = {
                TextButton(onClick = { showLogoutDialog = false }) {
                    Text("取消")
                }
            }
        )
    }
}

@Composable
private fun SettingsSectionTitle(title: String) {
    val colors = lingshuColors()
    Text(
        text = title,
        style = MaterialTheme.typography.titleSmall,
        color = colors.textPrimary,
        modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
    )
}

@Composable
private fun SettingsRow(label: String, value: String) {
    val colors = lingshuColors()
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top
    ) {
        Text(label, style = MaterialTheme.typography.bodyMedium, color = colors.textSecondary)
        Spacer(modifier = Modifier.width(16.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.bodyMedium,
            color = colors.textPrimary,
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun HairlineDivider() {
    Divider(
        modifier = Modifier.padding(horizontal = 16.dp),
        thickness = 0.5.dp,
        color = lingshuColors().border
    )
}