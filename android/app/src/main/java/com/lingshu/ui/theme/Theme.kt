package com.lingshu.ui.theme

import android.app.Activity
import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowInsetsControllerCompat

object AppearanceMode {
    const val SYSTEM = "system"
    const val LIGHT = "light"
    const val DARK = "dark"

    fun normalize(raw: String?): String = when (raw?.lowercase()) {
        LIGHT, DARK -> raw.lowercase()
        else -> SYSTEM
    }

    fun label(mode: String): String = when (normalize(mode)) {
        LIGHT -> "浅色"
        DARK -> "深色"
        else -> "跟随系统"
    }
}

@Composable
fun LingshuTheme(
    appearanceMode: String = AppearanceMode.SYSTEM,
    content: @Composable () -> Unit
) {
    val systemDark = isSystemInDarkTheme()
    val darkTheme = when (AppearanceMode.normalize(appearanceMode)) {
        AppearanceMode.LIGHT -> false
        AppearanceMode.DARK -> true
        else -> systemDark
    }
    val colorScheme = if (darkTheme) LingshuDarkColorScheme else LingshuLightColorScheme
    val extended = if (darkTheme) LingshuDarkExtended else LingshuLightExtended

    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as? Activity)?.window ?: return@SideEffect
            val bg = extended.pageBg.toArgb()
            window.statusBarColor = bg
            window.navigationBarColor = bg
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                window.isNavigationBarContrastEnforced = false
            }
            val insets = WindowInsetsControllerCompat(window, view)
            insets.isAppearanceLightStatusBars = !darkTheme
            insets.isAppearanceLightNavigationBars = !darkTheme
        }
    }

    CompositionLocalProvider(LocalLingshuColors provides extended) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = LingshuTypography,
            content = content
        )
    }
}

@Composable
fun lingshuColors(): LingshuExtendedColors = LocalLingshuColors.current
