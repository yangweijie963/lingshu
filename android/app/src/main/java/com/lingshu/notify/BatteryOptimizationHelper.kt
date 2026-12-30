package com.lingshu.notify

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import android.util.Log
import com.lingshu.data.PreferencesManager

object BatteryOptimizationHelper {
    private const val TAG = "BatteryOpt"

    fun isIgnoringBatteryOptimizations(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return true
        return try {
            val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
                ?: return true
            pm.isIgnoringBatteryOptimizations(context.packageName)
        } catch (e: Exception) {
            Log.w(TAG, "isIgnoringBatteryOptimizations: ${e.message}")
            true
        }
    }

    /**
     * 已配对且尚未忽略电池优化时，弹出系统白名单申请。
     * 非标准 ROM 上 Intent 可能失败，全部包在 try/catch。
     */
    @SuppressLint("BatteryLife")
    fun requestIgnoreIfNeeded(context: Context, prefs: PreferencesManager) {
        if (!prefs.isPaired) return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return
        if (prefs.batteryOptPrompted && isIgnoringBatteryOptimizations(context)) return
        if (isIgnoringBatteryOptimizations(context)) {
            prefs.batteryOptPrompted = true
            return
        }
        // 只自动弹一次，避免骚扰；用户也可在会话页状态卡再次点击
        if (prefs.batteryOptPrompted) return
        prefs.batteryOptPrompted = true
        try {
            val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                data = Uri.parse("package:${context.packageName}")
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        } catch (e: Exception) {
            Log.w(TAG, "request ignore battery failed: ${e.message}")
            try {
                val fallback = Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(fallback)
            } catch (e2: Exception) {
                Log.w(TAG, "open battery settings failed: ${e2.message}")
            }
        }
    }

    @SuppressLint("BatteryLife")
    fun openRequest(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) return
        try {
            val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                data = Uri.parse("package:${context.packageName}")
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        } catch (e: Exception) {
            Log.w(TAG, "openRequest failed: ${e.message}")
        }
    }
}
