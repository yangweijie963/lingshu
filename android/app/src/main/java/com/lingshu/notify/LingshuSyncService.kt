package com.lingshu.notify

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.lingshu.api.ApiClient
import com.lingshu.data.PreferencesManager
import com.lingshu.repository.LingshuRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * 已配对时的 dataSync 前台服务：常驻低打扰通知 + 后台轮询 /v1/threads，
 * 避免 ColorOS 等系统在切后台数秒后冻结进程导致收不到任务/审批通知。
 */
class LingshuSyncService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var pollJob: Job? = null
    private val repository = LingshuRepository()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        NotificationHelper.ensureChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopPolling()
                stopForegroundCompat()
                stopSelf()
                return START_NOT_STICKY
            }
        }

        val prefs = PreferencesManager(this)
        if (!prefs.isPaired || prefs.deviceToken.isNullOrBlank()) {
            stopSelf()
            return START_NOT_STICKY
        }

        ApiClient.setBaseUrl(prefs.host, prefs.port)
        ApiClient.setToken(prefs.deviceToken)

        try {
            val notification = NotificationHelper.buildSyncOngoingNotification(this)
            ServiceCompat.startForeground(
                this,
                NotificationHelper.SYNC_NOTIFICATION_ID,
                notification,
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
                } else {
                    0
                }
            )
        } catch (e: Exception) {
            // Android 12+ 可能禁止从后台启动 FGS；避免崩溃，留给下次前台入口重试
            Log.w(TAG, "startForeground failed: ${e.javaClass.simpleName}: ${e.message}")
            stopSelf()
            return START_NOT_STICKY
        }

        startPolling()
        return START_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        // Android 15+ dataSync 前台服务超时：停止以免系统杀进程/崩溃
        Log.w(TAG, "onTimeout startId=$startId fgsType=$fgsType")
        stopPolling()
        stopForegroundCompat()
        stopSelf()
    }

    @Deprecated("Deprecated in Java")
    override fun onTimeout(startId: Int) {
        Log.w(TAG, "onTimeout(startId)=$startId")
        stopPolling()
        stopForegroundCompat()
        stopSelf()
    }

    override fun onDestroy() {
        stopPolling()
        scope.cancel()
        super.onDestroy()
    }

    private fun startPolling() {
        if (pollJob?.isActive == true) return
        pollJob = scope.launch {
            while (isActive) {
                val prefs = PreferencesManager(this@LingshuSyncService)
                if (!prefs.isPaired || prefs.deviceToken.isNullOrBlank()) {
                    stopForegroundCompat()
                    stopSelf()
                    return@launch
                }
                ApiClient.setBaseUrl(prefs.host, prefs.port)
                ApiClient.setToken(prefs.deviceToken)
                repository.getThreads().onSuccess { threads ->
                    ThreadStatusTracker.process(applicationContext, threads)
                }
                delay(POLL_INTERVAL_MS)
            }
        }
    }

    private fun stopPolling() {
        pollJob?.cancel()
        pollJob = null
    }

    private fun stopForegroundCompat() {
        try {
            ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        } catch (_: Exception) {
        }
    }

    companion object {
        private const val TAG = "LingshuSyncService"
        private const val POLL_INTERVAL_MS = 3500L
        const val ACTION_STOP = "com.lingshu.action.STOP_SYNC"

        fun startIfPaired(context: Context) {
            val app = context.applicationContext
            val prefs = PreferencesManager(app)
            if (!prefs.isPaired || prefs.deviceToken.isNullOrBlank()) return
            val intent = Intent(app, LingshuSyncService::class.java)
            try {
                ContextCompat.startForegroundService(app, intent)
            } catch (e: Exception) {
                Log.w(TAG, "startIfPaired failed: ${e.javaClass.simpleName}: ${e.message}")
            }
        }

        fun stop(context: Context) {
            val app = context.applicationContext
            val intent = Intent(app, LingshuSyncService::class.java).apply {
                action = ACTION_STOP
            }
            try {
                // 已在跑时 onStartCommand 会处理 STOP；未启动则无害
                app.startService(intent)
            } catch (_: Exception) {
            }
            try {
                app.stopService(Intent(app, LingshuSyncService::class.java))
            } catch (_: Exception) {
            }
            ThreadStatusTracker.clear()
        }
    }
}
