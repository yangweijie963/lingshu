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
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.min

/**
 * 已配对时的 dataSync 前台服务：
 * - 主通道：GET /v1/threads/stream SSE（服务端下行可触发 ColorOS 网络唤醒）
 * - 兜底：低频 GET /v1/threads 轮询 + 每次 SSE 重连后立即拉一次
 */
class LingshuSyncService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var sseJob: Job? = null
    private var pollJob: Job? = null
    private val repository = LingshuRepository()
    @Volatile private var sseClient: ThreadStatusSseClient? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        NotificationHelper.ensureChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopWorkers()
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
            Log.w(TAG, "startForeground failed: ${e.javaClass.simpleName}: ${e.message}")
            stopSelf()
            return START_NOT_STICKY
        }

        startWorkers()
        return START_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        Log.w(TAG, "onTimeout startId=$startId fgsType=$fgsType")
        stopWorkers()
        stopForegroundCompat()
        stopSelf()
    }

    @Deprecated("Deprecated in Java")
    override fun onTimeout(startId: Int) {
        Log.w(TAG, "onTimeout(startId)=$startId")
        stopWorkers()
        stopForegroundCompat()
        stopSelf()
    }

    override fun onDestroy() {
        stopWorkers()
        scope.cancel()
        super.onDestroy()
    }

    private fun startWorkers() {
        if (sseJob?.isActive != true) {
            sseJob = scope.launch { runSseLoop() }
        }
        if (pollJob?.isActive != true) {
            pollJob = scope.launch { runPollFallback() }
        }
    }

    private fun stopWorkers() {
        sseClient?.stop()
        sseClient = null
        sseJob?.cancel()
        sseJob = null
        pollJob?.cancel()
        pollJob = null
    }

    private suspend fun runSseLoop() {
        var backoffMs = 1_000L
        while (currentCoroutineContext().isActive) {
            val prefs = PreferencesManager(this@LingshuSyncService)
            if (!prefs.isPaired || prefs.deviceToken.isNullOrBlank()) {
                stopForegroundCompat()
                stopSelf()
                return
            }
            ApiClient.setBaseUrl(prefs.host, prefs.port)
            ApiClient.setToken(prefs.deviceToken)
            val baseUrl = "http://${prefs.host}:${prefs.port}"
            val token = prefs.deviceToken!!

            // 重连成功前先拉一次，兜底漏网状态
            syncThreadsOnce()

            var disconnected = false
            val client = ThreadStatusSseClient(
                baseUrl = baseUrl,
                token = token,
                onSnapshot = { threads ->
                    ThreadStatusTracker.process(applicationContext, threads)
                },
                onStatus = { id, title, status ->
                    ThreadStatusTracker.processOne(applicationContext, id, title, status)
                },
                onDisconnected = { disconnected = true }
            )
            sseClient = client
            try {
                // OkHttp execute 阻塞；放在 IO 协程里
                client.runBlocking()
            } finally {
                sseClient = null
            }
            if (!currentCoroutineContext().isActive) return
            if (!disconnected) {
                // 正常 stop
                return
            }
            Log.i(TAG, "SSE reconnect in ${backoffMs}ms")
            delay(backoffMs)
            backoffMs = min(backoffMs * 2, 30_000L)
        }
    }

    private suspend fun runPollFallback() {
        while (currentCoroutineContext().isActive) {
            delay(POLL_FALLBACK_MS)
            val prefs = PreferencesManager(this@LingshuSyncService)
            if (!prefs.isPaired || prefs.deviceToken.isNullOrBlank()) {
                stopForegroundCompat()
                stopSelf()
                return
            }
            ApiClient.setBaseUrl(prefs.host, prefs.port)
            ApiClient.setToken(prefs.deviceToken)
            syncThreadsOnce()
        }
    }

    private suspend fun syncThreadsOnce() {
        repository.getThreads().onSuccess { threads ->
            ThreadStatusTracker.process(applicationContext, threads)
        }
    }

    private fun stopForegroundCompat() {
        try {
            ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        } catch (_: Exception) {
        }
    }

    companion object {
        private const val TAG = "LingshuSyncService"
        /** 兜底轮询：SSE 为主，这里只防漏网，间隔加长 */
        private const val POLL_FALLBACK_MS = 20_000L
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
