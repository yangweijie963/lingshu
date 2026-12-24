package com.lingshu

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.lingshu.data.PreferencesManager
import com.lingshu.notify.BatteryOptimizationHelper
import com.lingshu.notify.LingshuSyncService
import com.lingshu.notify.NotificationHelper
import com.lingshu.ui.screens.PairScreen
import com.lingshu.ui.screens.SessionDetailScreen
import com.lingshu.ui.screens.SessionsScreen
import com.lingshu.ui.screens.SettingsScreen
import com.lingshu.ui.theme.LingshuTheme
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.ThreadNavigation
import kotlinx.coroutines.flow.MutableStateFlow

class MainActivity : ComponentActivity() {
    private val pendingPairUri = MutableStateFlow<String?>(null)
    private val pendingThreadNav = MutableStateFlow<ThreadNavigation.Request?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        NotificationHelper.ensureChannels(this)
        LingshuSyncService.startIfPaired(this)
        setIntent(intent)
        pendingPairUri.value = intent?.dataString
        captureNotificationIntent(intent)

        setContent {
            val context = LocalContext.current
            val prefsManager = remember { PreferencesManager(context) }
            var appearanceMode by remember { mutableStateOf(prefsManager.appearanceMode) }

            LingshuTheme(appearanceMode = appearanceMode) {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = lingshuColors().pageBg
                ) {
                    val pairUri by pendingPairUri.collectAsState()
                    val threadNav by pendingThreadNav.collectAsState()
                    val permissionLauncher = rememberLauncherForActivityResult(
                        ActivityResultContracts.RequestPermission()
                    ) { }

                    LaunchedEffect(Unit) {
                        if (android.os.Build.VERSION.SDK_INT >= 33) {
                            val granted = ContextCompat.checkSelfPermission(
                                this@MainActivity,
                                Manifest.permission.POST_NOTIFICATIONS
                            ) == PackageManager.PERMISSION_GRANTED
                            if (!granted) {
                                permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                            }
                        }
                        if (prefsManager.isPaired) {
                            BatteryOptimizationHelper.requestIgnoreIfNeeded(
                                this@MainActivity,
                                prefsManager
                            )
                        }
                    }

                    LingshuApp(
                        prefsManager = prefsManager,
                        appearanceMode = appearanceMode,
                        onAppearanceChanged = { appearanceMode = it },
                        pendingPairUri = pairUri,
                        onPairUriConsumed = { pendingPairUri.value = null },
                        pendingThreadNav = threadNav,
                        onThreadNavConsumed = { pendingThreadNav.value = null }
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        pendingPairUri.value = intent.dataString
        captureNotificationIntent(intent)
    }

    private fun captureNotificationIntent(intent: Intent?) {
        val threadId = intent?.getStringExtra(NotificationHelper.EXTRA_THREAD_ID)
        if (!threadId.isNullOrBlank()) {
            val focus = intent.getBooleanExtra(NotificationHelper.EXTRA_FOCUS_APPROVAL, false)
            // 每次通知都写入新 nonce，确保同 thread 重复点击也能触发导航副作用
            pendingThreadNav.value = ThreadNavigation.Request(
                threadId = threadId,
                focusApproval = focus,
                nonce = System.nanoTime()
            )
        }
    }
}

@Composable
private fun LingshuApp(
    prefsManager: PreferencesManager,
    appearanceMode: String,
    onAppearanceChanged: (String) -> Unit,
    pendingPairUri: String? = null,
    onPairUriConsumed: () -> Unit = {},
    pendingThreadNav: ThreadNavigation.Request? = null,
    onThreadNavConsumed: () -> Unit = {}
) {
    val context = LocalContext.current
    val navController = rememberNavController()
    var activePairUri by remember { mutableStateOf<String?>(null) }
    var confirmSwitch by remember { mutableStateOf<String?>(null) }

    val startDestination = if (prefsManager.isPaired) "sessions" else "pairing"

    LaunchedEffect(pendingThreadNav?.nonce, pendingThreadNav?.threadId) {
        val nav = pendingThreadNav ?: return@LaunchedEffect
        if (!ThreadNavigation.shouldNavigate(nav)) {
            onThreadNavConsumed()
            return@LaunchedEffect
        }
        if (!prefsManager.isPaired) {
            onThreadNavConsumed()
            return@LaunchedEffect
        }
        // popUpTo sessions：解决 launchSingleTop 只匹配 destination id、不换 threadId 的问题
        navController.navigate(ThreadNavigation.sessionRoute(nav.threadId)) {
            popUpTo("sessions") { inclusive = false }
            launchSingleTop = true
        }
        onThreadNavConsumed()
    }

    LaunchedEffect(pendingPairUri) {
        val uri = pendingPairUri
        if (uri.isNullOrBlank()) return@LaunchedEffect
        if (prefsManager.isPaired) {
            confirmSwitch = uri
        } else {
            activePairUri = uri
            navController.navigate("pairing") {
                launchSingleTop = true
            }
            onPairUriConsumed()
        }
    }

    if (confirmSwitch != null) {
        val colors = lingshuColors()
        AlertDialog(
            onDismissRequest = {
                confirmSwitch = null
                onPairUriConsumed()
            },
            containerColor = colors.surfaceElevated,
            tonalElevation = 0.dp,
            titleContentColor = colors.textPrimary,
            textContentColor = colors.textSecondary,
            title = { Text("切换到新的电脑？") },
            text = { Text("将用新的连接信息配对；成功前仍保留当前配对。") },
            confirmButton = {
                Button(
                    onClick = {
                        val uri = confirmSwitch
                        confirmSwitch = null
                        activePairUri = uri
                        onPairUriConsumed()
                        navController.navigate("pairing") {
                            launchSingleTop = true
                        }
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colors.primaryButtonBg,
                        contentColor = colors.primaryButtonFg
                    )
                ) { Text("切换") }
            },
            dismissButton = {
                OutlinedButton(onClick = {
                    confirmSwitch = null
                    onPairUriConsumed()
                }) { Text("取消") }
            }
        )
    }

    NavHost(navController = navController, startDestination = startDestination) {
        composable("pairing") {
            PairScreen(
                prefsManager = prefsManager,
                initialPairUri = activePairUri,
                onPaired = {
                    activePairUri = null
                    LingshuSyncService.startIfPaired(context)
                    BatteryOptimizationHelper.requestIgnoreIfNeeded(context, prefsManager)
                    navController.navigate("sessions") {
                        popUpTo("pairing") { inclusive = true }
                    }
                }
            )
        }
        composable("sessions") {
            SessionsScreen(
                navController = navController,
                prefsManager = prefsManager,
                appearanceMode = appearanceMode,
                onOpenSettings = { navController.navigate("settings") }
            )
        }
        composable("settings") {
            SettingsScreen(
                navController = navController,
                prefsManager = prefsManager,
                onAppearanceChanged = onAppearanceChanged,
                onLogout = {
                    navController.navigate("pairing") {
                        popUpTo("sessions") { inclusive = true }
                    }
                }
            )
        }
        composable("session/{threadId}") { backStackEntry ->
            val threadId = backStackEntry.arguments?.getString("threadId") ?: return@composable
            SessionDetailScreen(threadId = threadId, navController = navController)
        }
    }
}
