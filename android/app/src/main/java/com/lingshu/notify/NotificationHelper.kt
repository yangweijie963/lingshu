package com.lingshu.notify

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.lingshu.MainActivity
import com.lingshu.R

object NotificationHelper {
    const val CHANNEL_TASK = "lingshu_task"
    const val CHANNEL_APPROVAL = "lingshu_approval"
    const val EXTRA_THREAD_ID = "thread_id"
    const val EXTRA_FOCUS_APPROVAL = "focus_approval"

    @Volatile
    var foregroundThreadId: String? = null

    fun ensureChannels(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val task = NotificationChannel(
            CHANNEL_TASK,
            "任务状态",
            NotificationManager.IMPORTANCE_DEFAULT
        ).apply {
            description = "任务完成或失败提醒"
        }
        val approval = NotificationChannel(
            CHANNEL_APPROVAL,
            "待批准",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "需要批准的危险命令"
        }
        manager.createNotificationChannel(task)
        manager.createNotificationChannel(approval)
    }

    fun hasPermission(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < 33) return true
        return ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS
        ) == PackageManager.PERMISSION_GRANTED
    }

    fun notifyThreadStatus(
        context: Context,
        threadId: String,
        title: String,
        status: String
    ) {
        if (foregroundThreadId == threadId) return
        if (!hasPermission(context)) return
        ensureChannels(context)

        val focusApproval = status == "waiting_approval"
        val (channel, notifTitle, body, priority) = when (status) {
            "waiting_approval" -> Quad(
                CHANNEL_APPROVAL,
                "需要批准",
                title.ifBlank { "有会话等待批准" },
                NotificationCompat.PRIORITY_HIGH
            )
            "error" -> Quad(
                CHANNEL_TASK,
                "任务失败",
                title.ifBlank { "有会话执行失败" },
                NotificationCompat.PRIORITY_DEFAULT
            )
            "idle", "done" -> Quad(
                CHANNEL_TASK,
                "任务完成",
                title.ifBlank { "有会话已完成" },
                NotificationCompat.PRIORITY_DEFAULT
            )
            else -> return
        }

        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_THREAD_ID, threadId)
            putExtra(EXTRA_FOCUS_APPROVAL, focusApproval)
        }
        val pending = PendingIntent.getActivity(
            context,
            threadId.hashCode(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val notification = NotificationCompat.Builder(context, channel)
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle(notifTitle)
            .setContentText(body)
            .setPriority(priority)
            .setAutoCancel(true)
            .setContentIntent(pending)
            .build()

        NotificationManagerCompat.from(context).notify(threadId.hashCode(), notification)
    }

    private data class Quad<A, B, C, D>(val a: A, val b: B, val c: C, val d: D)
}
