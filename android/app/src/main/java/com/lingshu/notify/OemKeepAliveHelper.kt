package com.lingshu.notify

import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Log

/**
 * 国产机型厂商墓碑 / 耗电管理引导。
 *
 * 与 [BatteryOptimizationHelper] 的原生电池白名单互补：ColorOS 的
 * OplusHansManager 等机制不受 `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` 约束。
 *
 * 纯逻辑（厂商识别、文案、Intent 规格）可单测；真正 startActivity 走 [openSettings]。
 */
object OemKeepAliveHelper {
    private const val TAG = "OemKeepAlive"

    enum class OemFamily {
        OPPO_FAMILY,   // OPPO / 一加 / 真我
        XIAOMI_FAMILY, // 小米 / 红米 / POCO
        HUAWEI_FAMILY, // 华为 / 荣耀
        VIVO_FAMILY,   // vivo / iQOO
        OTHER
    }

    /**
     * 可序列化的 Intent 规格，便于单元测试断言；运行时转为 [Intent]。
     */
    data class IntentSpec(
        val label: String,
        val packageName: String? = null,
        val className: String? = null,
        val action: String? = null,
        val dataUri: String? = null,
        val extras: Map<String, String> = emptyMap()
    ) {
        fun toIntent(): Intent {
            val intent = Intent()
            if (action != null) intent.action = action
            if (packageName != null && className != null) {
                intent.component = ComponentName(packageName, className)
            } else if (packageName != null) {
                intent.setPackage(packageName)
            }
            if (dataUri != null) {
                intent.data = Uri.parse(dataUri)
            }
            for ((k, v) in extras) {
                intent.putExtra(k, v)
            }
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            return intent
        }
    }

    fun resolveFamily(
        manufacturer: String?,
        brand: String? = null
    ): OemFamily {
        val tokens = listOfNotNull(manufacturer, brand)
            .joinToString(" ")
            .lowercase()
            .replace('-', ' ')
            .replace('_', ' ')
        if (tokens.isBlank()) return OemFamily.OTHER
        return when {
            containsAny(tokens, "oppo", "oneplus", "realme", "oplus") -> OemFamily.OPPO_FAMILY
            containsAny(tokens, "xiaomi", "redmi", "poco", "blackshark") -> OemFamily.XIAOMI_FAMILY
            containsAny(tokens, "huawei", "honor") -> OemFamily.HUAWEI_FAMILY
            containsAny(tokens, "vivo", "iqoo") -> OemFamily.VIVO_FAMILY
            else -> OemFamily.OTHER
        }
    }

    fun resolveFamilyFromDevice(): OemFamily =
        resolveFamily(Build.MANUFACTURER, Build.BRAND)

    /** 入口 / 提示条内 1 行简明指引。 */
    fun guideLine(family: OemFamily): String = when (family) {
        OemFamily.OPPO_FAMILY -> "耗电管理 → 完全允许后台行为"
        OemFamily.XIAOMI_FAMILY -> "省电策略 → 无限制"
        OemFamily.HUAWEI_FAMILY, OemFamily.VIVO_FAMILY ->
            "应用启动管理 / 后台高耗电 → 允许"
        OemFamily.OTHER -> "耗电管理 / 电池优化 → 允许完全后台行为"
    }

    fun guideLineForDevice(): String = guideLine(resolveFamilyFromDevice())

    /**
     * 按厂商返回候选 Intent（优先序），不含系统应用详情回退。
     * [appPackage] 用于 MIUI 等需要包名 extra 的页面。
     */
    fun oemIntentSpecs(family: OemFamily, appPackage: String): List<IntentSpec> =
        when (family) {
            OemFamily.OPPO_FAMILY -> listOf(
                // ColorOS 耗电管理入口：优先 PowerControlActivity
                IntentSpec(
                    label = "oplus-battery-power-control",
                    packageName = "com.oplus.battery",
                    className = "com.oplus.powermanager.fuelgaue.PowerControlActivity"
                ),
                IntentSpec(
                    label = "oplus-battery-power-usage",
                    packageName = "com.oplus.battery",
                    className = "com.oplus.powermanager.fuelgaue.PowerUsageModelActivity"
                ),
                IntentSpec(
                    label = "oplus-battery-consumption",
                    packageName = "com.oplus.battery",
                    className = "com.oplus.powermanager.fuelgaue.PowerConsumptionActivity"
                ),
                IntentSpec(
                    label = "coloros-oppoguardelf",
                    packageName = "com.coloros.oppoguardelf",
                    className = "com.coloros.powermanager.fuelgaue.PowerUsageModelActivity"
                ),
                IntentSpec(
                    label = "coloros-safecenter-startup",
                    packageName = "com.coloros.safecenter",
                    className = "com.coloros.safecenter.permission.startup.StartupAppListActivity"
                ),
                IntentSpec(
                    label = "oplus-battery-package",
                    action = Intent.ACTION_MAIN,
                    packageName = "com.oplus.battery"
                )
            )
            OemFamily.XIAOMI_FAMILY -> listOf(
                IntentSpec(
                    label = "miui-hidden-apps",
                    packageName = "com.miui.powerkeeper",
                    className = "com.miui.powerkeeper.ui.HiddenAppsConfigActivity",
                    extras = mapOf(
                        "package_name" to appPackage,
                        "package_label" to "灵枢"
                    )
                ),
                IntentSpec(
                    label = "miui-powerkeeper-main",
                    action = Intent.ACTION_MAIN,
                    packageName = "com.miui.powerkeeper"
                )
            )
            OemFamily.HUAWEI_FAMILY -> listOf(
                IntentSpec(
                    label = "huawei-startup-normal",
                    packageName = "com.huawei.systemmanager",
                    className = "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"
                ),
                IntentSpec(
                    label = "huawei-startup-control",
                    packageName = "com.huawei.systemmanager",
                    className = "com.huawei.systemmanager.appcontrol.activity.StartupAppControlActivity"
                ),
                IntentSpec(
                    label = "honor-startup",
                    packageName = "com.hihonor.systemmanager",
                    className = "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"
                )
            )
            OemFamily.VIVO_FAMILY -> listOf(
                IntentSpec(
                    label = "vivo-bg-startup",
                    packageName = "com.vivo.permissionmanager",
                    className = "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"
                ),
                IntentSpec(
                    label = "iqoo-whitelist",
                    packageName = "com.iqoo.secure",
                    className = "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"
                ),
                IntentSpec(
                    label = "vivo-abnormalpower",
                    packageName = "com.vivo.abe",
                    className = "com.vivo.applicationbehaviorengine.ui.ExcessivePowerManagerActivity"
                )
            )
            OemFamily.OTHER -> emptyList()
        }

    fun appDetailsSpec(appPackage: String): IntentSpec = IntentSpec(
        label = "app-details",
        action = Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
        dataUri = "package:$appPackage"
    )

    /**
     * 先试厂商页，全部失败则回退系统应用详情页。
     * @return 实际成功启动的 [IntentSpec.label]，全部失败返回 null。
     */
    fun openSettings(context: Context, family: OemFamily = resolveFamilyFromDevice()): String? {
        val opened = tryOpenSettings(
            appPackage = context.packageName,
            family = family,
            launch = { spec -> context.startActivity(spec.toIntent()) }
        )
        if (opened != null) {
            Log.i(TAG, "opened $opened")
        } else {
            Log.w(TAG, "all OEM / details intents failed")
        }
        return opened
    }

    /** Settings / 保活入口别名：优先跳 ColorOS 耗电页，失败回退应用详情。 */
    fun openKeepAliveSettings(context: Context): String? = openSettings(context)

    /**
     * 可注入 [launch] 的纯回退逻辑（不触碰 Log/Intent），供 JVM 单元测试。
     */
    fun tryOpenSettings(
        appPackage: String,
        family: OemFamily,
        launch: (IntentSpec) -> Unit
    ): String? {
        val candidates = oemIntentSpecs(family, appPackage) + appDetailsSpec(appPackage)
        for (spec in candidates) {
            try {
                launch(spec)
                return spec.label
            } catch (_: ActivityNotFoundException) {
                // try next candidate
            } catch (_: SecurityException) {
                // try next candidate
            } catch (_: Exception) {
                // try next candidate
            }
        }
        return null
    }

    private fun containsAny(haystack: String, vararg needles: String): Boolean =
        needles.any { haystack.contains(it) }
}
