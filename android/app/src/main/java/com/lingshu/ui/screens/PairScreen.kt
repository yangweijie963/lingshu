package com.lingshu.ui.screens

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.*
import androidx.compose.material3.Icon
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import com.google.zxing.integration.android.IntentIntegrator
import com.lingshu.R
import com.lingshu.data.PreferencesManager
import com.lingshu.pairing.PairUri
import com.lingshu.repository.LingshuRepository
import com.lingshu.ui.components.LingshuOutlinedButton
import com.lingshu.ui.components.LingshuPrimaryButton
import com.lingshu.ui.components.lingshuTextFieldColors
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.viewmodel.PairingUiState
import com.lingshu.viewmodel.PairingViewModel

@Composable
fun PairScreen(
    prefsManager: PreferencesManager,
    onPaired: () -> Unit,
    initialPairUri: String? = null
) {
    val context = LocalContext.current
    val activity = context as ComponentActivity
    val repository = remember { LingshuRepository() }
    val viewModel: PairingViewModel = viewModel(
        factory = PairingViewModel.Factory(repository, prefsManager)
    )
    val uiState by viewModel.uiState.collectAsState()
    val colors = lingshuColors()

    var host by remember { mutableStateOf(prefsManager.host) }
    var port by remember { mutableStateOf(prefsManager.port.toString()) }
    var inviteCode by remember { mutableStateOf("") }
    var deviceName by remember { mutableStateOf(prefsManager.deviceName ?: "Android 手机") }
    var scanError by remember { mutableStateOf<String?>(null) }
    var manualExpanded by remember { mutableStateOf(false) }
    var pairingTarget by remember { mutableStateOf<String?>(null) }

    fun applyPairUri(raw: String) {
        val info = PairUri.parse(raw)
        host = info.host
        port = info.port.toString()
        inviteCode = info.invite
        scanError = null
        manualExpanded = true
    }

    fun beginPair(h: String, p: String, invite: String) {
        pairingTarget = "$h:$p"
        scanError = null
        viewModel.pair(h, p, invite, deviceName)
    }

    val scanLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode != Activity.RESULT_OK) {
            // 用户取消扫码：不报错
            return@rememberLauncherForActivityResult
        }
        val intentResult = IntentIntegrator.parseActivityResult(result.resultCode, result.data)
        val contents = intentResult?.contents
        if (contents.isNullOrBlank()) {
            scanError = "未识别到二维码内容，请对准电脑端「手机遥控」二维码重试"
            return@rememberLauncherForActivityResult
        }
        try {
            val info = PairUri.parse(contents)
            applyPairUri(contents)
            beginPair(info.host, info.port.toString(), info.invite)
        } catch (e: Exception) {
            scanError = e.message ?: "不是灵枢配对二维码，请扫描电脑端「手机遥控」页的二维码"
            manualExpanded = true
        }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            launchScan(activity, scanLauncher)
        } else {
            scanError = "需要相机权限才能扫码；也可手动填写连接信息"
        }
    }

    fun startScan() {
        scanError = null
        val granted = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.CAMERA
        ) == PackageManager.PERMISSION_GRANTED
        if (granted) {
            launchScan(activity, scanLauncher)
        } else {
            permissionLauncher.launch(Manifest.permission.CAMERA)
        }
    }

    LaunchedEffect(initialPairUri) {
        if (!initialPairUri.isNullOrBlank()) {
            try {
                applyPairUri(initialPairUri)
            } catch (e: Exception) {
                scanError = e.message ?: "无法识别配对内容"
            }
        }
    }

    LaunchedEffect(uiState) {
        if (uiState is PairingUiState.Success) {
            onPaired()
        }
    }

    val loading = uiState is PairingUiState.Loading

    Scaffold(
        containerColor = colors.pageBg,
        contentWindowInsets = WindowInsets(0)
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 28.dp, vertical = 32.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Image(
                painter = painterResource(R.drawable.lingshu_brand),
                contentDescription = null,
                modifier = Modifier.size(88.dp)
            )
            Spacer(modifier = Modifier.height(24.dp))
            Text(
                text = "灵枢",
                style = MaterialTheme.typography.headlineMedium,
                color = colors.textPrimary
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "手机遥控电脑上的灵枢，扫码即可配对",
                style = MaterialTheme.typography.bodyMedium,
                color = colors.textSecondary,
                textAlign = TextAlign.Center
            )
            Spacer(modifier = Modifier.height(36.dp))

            LingshuPrimaryButton(
                text = if (loading) "正在配对…" else "扫描二维码",
                onClick = { startScan() },
                enabled = !loading,
                loading = loading,
                modifier = Modifier.fillMaxWidth(),
                leading = {
                    if (!loading) {
                        Icon(Icons.Default.QrCodeScanner, contentDescription = null)
                    }
                }
            )

            // 扫码后配对状态：紧挨主按钮，避免只藏在折叠区底部
            if (loading) {
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = "正在配对 ${pairingTarget ?: "$host:$port"}…",
                    style = MaterialTheme.typography.bodyMedium,
                    color = colors.textPrimary,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(8.dp))
                CircularProgressIndicator(
                    modifier = Modifier.size(22.dp),
                    strokeWidth = 2.dp,
                    color = colors.textPrimary
                )
            }

            Spacer(modifier = Modifier.height(16.dp))

            LingshuOutlinedButton(
                text = if (manualExpanded) "收起手动输入" else "手动输入连接信息",
                onClick = { manualExpanded = !manualExpanded },
                enabled = !loading,
                modifier = Modifier.fillMaxWidth()
            )

            AnimatedVisibility(visible = manualExpanded) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 20.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp)
                ) {
                    OutlinedTextField(
                        value = host,
                        onValueChange = { host = it },
                        label = { Text("电脑 IP") },
                        enabled = !loading,
                        colors = lingshuTextFieldColors(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = port,
                        onValueChange = { port = it },
                        label = { Text("端口") },
                        enabled = !loading,
                        colors = lingshuTextFieldColors(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = inviteCode,
                        onValueChange = { inviteCode = it.uppercase() },
                        label = { Text("邀请码（6 位）") },
                        enabled = !loading,
                        colors = lingshuTextFieldColors(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = deviceName,
                        onValueChange = { deviceName = it },
                        label = { Text("设备名称") },
                        enabled = !loading,
                        colors = lingshuTextFieldColors(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    LingshuPrimaryButton(
                        text = "配对",
                        onClick = {
                            beginPair(host, port, inviteCode)
                        },
                        enabled = !loading,
                        loading = loading,
                        modifier = Modifier.fillMaxWidth()
                    )
                    Text(
                        text = "用 USB 连接电脑时，打开 USB 调试后，电脑地址可填 127.0.0.1。",
                        style = MaterialTheme.typography.bodySmall,
                        textAlign = TextAlign.Center,
                        color = colors.textSecondary,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            }

            val errorText = when {
                uiState is PairingUiState.Error -> (uiState as PairingUiState.Error).message
                scanError != null -> scanError
                else -> null
            }
            if (errorText != null) {
                Spacer(modifier = Modifier.height(16.dp))
                Text(
                    text = errorText,
                    color = colors.danger,
                    textAlign = TextAlign.Center,
                    style = MaterialTheme.typography.bodySmall
                )
            }

            Spacer(modifier = Modifier.height(24.dp))
        }
    }
}

private fun launchScan(
    activity: ComponentActivity,
    scanLauncher: androidx.activity.result.ActivityResultLauncher<android.content.Intent>
) {
    val integrator = IntentIntegrator(activity)
    integrator.setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
    integrator.setPrompt("扫描电脑端「手机遥控」二维码")
    integrator.setBeepEnabled(false)
    integrator.setOrientationLocked(false)
    scanLauncher.launch(integrator.createScanIntent())
}
