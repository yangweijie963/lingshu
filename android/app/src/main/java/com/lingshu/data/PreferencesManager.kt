package com.lingshu.data

import android.content.Context
import android.content.SharedPreferences
import com.lingshu.ui.theme.AppearanceMode

class PreferencesManager(context: Context) {
    
    private val prefs: SharedPreferences = context.getSharedPreferences(
        "lingshu_prefs",
        Context.MODE_PRIVATE
    )
    
    var host: String
        get() = prefs.getString(KEY_HOST, "127.0.0.1") ?: "127.0.0.1"
        set(value) = prefs.edit().putString(KEY_HOST, value).apply()
    
    var port: Int
        get() = prefs.getInt(KEY_PORT, 17820)
        set(value) = prefs.edit().putInt(KEY_PORT, value).apply()
    
    var deviceToken: String?
        get() = prefs.getString(KEY_TOKEN, null)
        set(value) = prefs.edit().putString(KEY_TOKEN, value).apply()
    
    var deviceId: String?
        get() = prefs.getString(KEY_DEVICE_ID, null)
        set(value) = prefs.edit().putString(KEY_DEVICE_ID, value).apply()
    
    var deviceName: String?
        get() = prefs.getString(KEY_DEVICE_NAME, null)
        set(value) = prefs.edit().putString(KEY_DEVICE_NAME, value).apply()
    
    val isPaired: Boolean
        get() = !deviceToken.isNullOrBlank()

    var batteryOptPrompted: Boolean
        get() = prefs.getBoolean(KEY_BATTERY_OPT_PROMPTED, false)
        set(value) = prefs.edit().putBoolean(KEY_BATTERY_OPT_PROMPTED, value).apply()

    /** 已配对页「后台通知保活」可关闭提示条；关闭后本地记住，设置页入口仍保留。 */
    var oemKeepAliveTipDismissed: Boolean
        get() = prefs.getBoolean(KEY_OEM_KEEPALIVE_TIP_DISMISSED, false)
        set(value) = prefs.edit().putBoolean(KEY_OEM_KEEPALIVE_TIP_DISMISSED, value).apply()

    /** 外观：system / light / dark */
    var appearanceMode: String
        get() = AppearanceMode.normalize(prefs.getString(KEY_APPEARANCE_MODE, AppearanceMode.SYSTEM))
        set(value) = prefs.edit()
            .putString(KEY_APPEARANCE_MODE, AppearanceMode.normalize(value))
            .apply()
    
    fun clearPairing() {
        prefs.edit()
            .remove(KEY_TOKEN)
            .remove(KEY_DEVICE_ID)
            .remove(KEY_DEVICE_NAME)
            .apply()
    }
    
    companion object {
        private const val KEY_HOST = "host"
        private const val KEY_PORT = "port"
        private const val KEY_TOKEN = "token"
        private const val KEY_DEVICE_ID = "device_id"
        private const val KEY_DEVICE_NAME = "device_name"
        private const val KEY_BATTERY_OPT_PROMPTED = "battery_opt_prompted"
        private const val KEY_OEM_KEEPALIVE_TIP_DISMISSED = "oem_keepalive_tip_dismissed"
        private const val KEY_APPEARANCE_MODE = "appearance_mode"
    }
}
