package com.lingshu.notify

import android.content.ActivityNotFoundException
import android.provider.Settings
import com.lingshu.notify.OemKeepAliveHelper.OemFamily
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class OemKeepAliveHelperTest {

    @Test
    fun resolveFamily_oppoOneplusRealme() {
        assertEquals(OemFamily.OPPO_FAMILY, OemKeepAliveHelper.resolveFamily("OPPO", "OPPO"))
        assertEquals(OemFamily.OPPO_FAMILY, OemKeepAliveHelper.resolveFamily("OnePlus", "OnePlus"))
        assertEquals(OemFamily.OPPO_FAMILY, OemKeepAliveHelper.resolveFamily("realme", "realme"))
        assertEquals(OemFamily.OPPO_FAMILY, OemKeepAliveHelper.resolveFamily("oplus", "OPPO"))
    }

    @Test
    fun resolveFamily_xiaomiRedmiPoco() {
        assertEquals(OemFamily.XIAOMI_FAMILY, OemKeepAliveHelper.resolveFamily("Xiaomi", "Redmi"))
        assertEquals(OemFamily.XIAOMI_FAMILY, OemKeepAliveHelper.resolveFamily("xiaomi", "POCO"))
        assertEquals(OemFamily.XIAOMI_FAMILY, OemKeepAliveHelper.resolveFamily("BlackShark", "blackshark"))
    }

    @Test
    fun resolveFamily_huaweiHonorVivoIqoo() {
        assertEquals(OemFamily.HUAWEI_FAMILY, OemKeepAliveHelper.resolveFamily("HUAWEI", "HUAWEI"))
        assertEquals(OemFamily.HUAWEI_FAMILY, OemKeepAliveHelper.resolveFamily("HONOR", "HONOR"))
        assertEquals(OemFamily.VIVO_FAMILY, OemKeepAliveHelper.resolveFamily("vivo", "vivo"))
        assertEquals(OemFamily.VIVO_FAMILY, OemKeepAliveHelper.resolveFamily("iQOO", "iqoo"))
    }

    @Test
    fun resolveFamily_unknownFallsBackToOther() {
        assertEquals(OemFamily.OTHER, OemKeepAliveHelper.resolveFamily("Google", "google"))
        assertEquals(OemFamily.OTHER, OemKeepAliveHelper.resolveFamily("samsung", "samsung"))
        assertEquals(OemFamily.OTHER, OemKeepAliveHelper.resolveFamily(null, null))
        assertEquals(OemFamily.OTHER, OemKeepAliveHelper.resolveFamily("  ", ""))
    }

    @Test
    fun resolveFamily_brandAloneCanMatch() {
        assertEquals(OemFamily.OPPO_FAMILY, OemKeepAliveHelper.resolveFamily("", "OnePlus"))
        assertEquals(OemFamily.XIAOMI_FAMILY, OemKeepAliveHelper.resolveFamily(null, "poco"))
    }

    @Test
    fun guideLine_matchesProductCopy() {
        assertEquals(
            "耗电管理 → 完全允许后台行为",
            OemKeepAliveHelper.guideLine(OemFamily.OPPO_FAMILY)
        )
        assertEquals(
            "省电策略 → 无限制",
            OemKeepAliveHelper.guideLine(OemFamily.XIAOMI_FAMILY)
        )
        assertEquals(
            "应用启动管理 / 后台高耗电 → 允许",
            OemKeepAliveHelper.guideLine(OemFamily.HUAWEI_FAMILY)
        )
        assertEquals(
            "应用启动管理 / 后台高耗电 → 允许",
            OemKeepAliveHelper.guideLine(OemFamily.VIVO_FAMILY)
        )
        assertEquals(
            "耗电管理 / 电池优化 → 允许完全后台行为",
            OemKeepAliveHelper.guideLine(OemFamily.OTHER)
        )
    }

    @Test
    fun oemIntentSpecs_oppoPrefersPowerControlActivity() {
        val specs = OemKeepAliveHelper.oemIntentSpecs(OemFamily.OPPO_FAMILY, "com.lingshu")
        assertTrue(specs.isNotEmpty())
        assertEquals("com.oplus.battery", specs.first().packageName)
        assertEquals(
            "com.oplus.powermanager.fuelgaue.PowerControlActivity",
            specs.first().className
        )
        assertTrue(specs.any { it.packageName == "com.coloros.oppoguardelf" })
    }

    @Test
    fun oemIntentSpecs_xiaomiIncludesPackageExtras() {
        val specs = OemKeepAliveHelper.oemIntentSpecs(OemFamily.XIAOMI_FAMILY, "com.lingshu")
        val hidden = specs.first { it.label == "miui-hidden-apps" }
        assertEquals("com.miui.powerkeeper", hidden.packageName)
        assertEquals(
            "com.miui.powerkeeper.ui.HiddenAppsConfigActivity",
            hidden.className
        )
        assertEquals("com.lingshu", hidden.extras["package_name"])
        assertEquals("灵枢", hidden.extras["package_label"])
    }

    @Test
    fun oemIntentSpecs_huaweiAndVivoNonEmpty() {
        assertTrue(OemKeepAliveHelper.oemIntentSpecs(OemFamily.HUAWEI_FAMILY, "com.lingshu").isNotEmpty())
        assertTrue(OemKeepAliveHelper.oemIntentSpecs(OemFamily.VIVO_FAMILY, "com.lingshu").isNotEmpty())
    }

    @Test
    fun oemIntentSpecs_otherIsEmpty() {
        assertTrue(OemKeepAliveHelper.oemIntentSpecs(OemFamily.OTHER, "com.lingshu").isEmpty())
    }

    @Test
    fun appDetailsSpec_usesApplicationDetailsAction() {
        val spec = OemKeepAliveHelper.appDetailsSpec("com.lingshu")
        assertEquals(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, spec.action)
        assertEquals("package:com.lingshu", spec.dataUri)
        assertEquals("app-details", spec.label)
    }

    @Test
    fun tryOpenSettings_fallsBackToAppDetailsWhenOemFails() {
        val launched = mutableListOf<String>()
        val result = OemKeepAliveHelper.tryOpenSettings(
            appPackage = "com.lingshu",
            family = OemFamily.OPPO_FAMILY,
            launch = { spec ->
                launched.add(spec.label)
                if (spec.label == "app-details") return@tryOpenSettings
                throw ActivityNotFoundException("no oem page")
            }
        )
        assertEquals("app-details", result)
        assertTrue(launched.size >= 2)
        assertEquals("app-details", launched.last())
        assertTrue(launched.first().startsWith("oplus") || launched.first().startsWith("coloros"))
    }

    @Test
    fun tryOpenSettings_returnsFirstSuccessfulOemLabel() {
        val result = OemKeepAliveHelper.tryOpenSettings(
            appPackage = "com.lingshu",
            family = OemFamily.XIAOMI_FAMILY,
            launch = { /* succeed immediately */ }
        )
        assertEquals("miui-hidden-apps", result)
    }

    @Test
    fun tryOpenSettings_otherFamilyGoesStraightToDetails() {
        val labels = mutableListOf<String>()
        val result = OemKeepAliveHelper.tryOpenSettings(
            appPackage = "com.lingshu",
            family = OemFamily.OTHER,
            launch = { spec -> labels.add(spec.label) }
        )
        assertEquals("app-details", result)
        assertEquals(listOf("app-details"), labels)
    }

    @Test
    fun tryOpenSettings_returnsNullWhenEverythingFails() {
        val result = OemKeepAliveHelper.tryOpenSettings(
            appPackage = "com.lingshu",
            family = OemFamily.OTHER,
            launch = { throw SecurityException("blocked") }
        )
        assertNull(result)
    }

    @Test
    fun tryOpenSettings_swallowsSecurityExceptionAndContinues() {
        var attempts = 0
        val result = OemKeepAliveHelper.tryOpenSettings(
            appPackage = "com.lingshu",
            family = OemFamily.VIVO_FAMILY,
            launch = { spec ->
                attempts++
                if (spec.label == "app-details") return@tryOpenSettings
                throw SecurityException("denied")
            }
        )
        assertEquals("app-details", result)
        assertTrue(attempts > 1)
    }

    @Test
    fun candidatesOrder_endsWithAppDetails() {
        for (family in OemFamily.entries) {
            val candidates =
                OemKeepAliveHelper.oemIntentSpecs(family, "com.lingshu") +
                    OemKeepAliveHelper.appDetailsSpec("com.lingshu")
            assertEquals("app-details", candidates.last().label)
            assertEquals(
                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                candidates.last().action
            )
            assertEquals("package:com.lingshu", candidates.last().dataUri)
        }
    }
}
