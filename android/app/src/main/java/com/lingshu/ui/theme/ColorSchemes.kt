package com.lingshu.ui.theme

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color

/** Material3 schemes mapped to 灵枢中性色；杜绝默认紫色。 */
val LingshuLightColorScheme = lightColorScheme(
    primary = Color(0xFF2563EB),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFDBEAFE),
    onPrimaryContainer = Color(0xFF1E3A5F),
    secondary = Color(0xFF111827),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFF7F7F8),
    onSecondaryContainer = Color(0xFF111827),
    tertiary = Color(0xFF2563EB),
    onTertiary = Color(0xFFFFFFFF),
    tertiaryContainer = Color(0xFFEAF2FF),
    onTertiaryContainer = Color(0xFF1E3A5F),
    background = Color(0xFFFFFFFF),
    onBackground = Color(0xFF111827),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF111827),
    surfaceVariant = Color(0xFFF7F7F8),
    onSurfaceVariant = Color(0xFF6B7280),
    outline = Color(0xFFECECEF),
    outlineVariant = Color(0xFFE5E7EB),
    error = Color(0xFFDC2626),
    onError = Color(0xFFFFFFFF),
    errorContainer = Color(0xFFFEE2E2),
    onErrorContainer = Color(0xFF991B1B),
    inverseSurface = Color(0xFF111827),
    inverseOnSurface = Color(0xFFF7F7F8),
    inversePrimary = Color(0xFF3B82F6),
    scrim = Color(0x99000000)
)

val LingshuDarkColorScheme = darkColorScheme(
    primary = Color(0xFF3B82F6),
    onPrimary = Color(0xFF0B1B33),
    primaryContainer = Color(0xFF1E3A5F),
    onPrimaryContainer = Color(0xFFDBEAFE),
    secondary = Color(0xFFECECEC),
    onSecondary = Color(0xFF181818),
    secondaryContainer = Color(0xFF1F1F1F),
    onSecondaryContainer = Color(0xFFECECEC),
    tertiary = Color(0xFF3B82F6),
    onTertiary = Color(0xFF0B1B33),
    tertiaryContainer = Color(0xFF1E3A5F),
    onTertiaryContainer = Color(0xFFDBEAFE),
    background = Color(0xFF181818),
    onBackground = Color(0xFFECECEC),
    surface = Color(0xFF181818),
    onSurface = Color(0xFFECECEC),
    surfaceVariant = Color(0xFF1F1F1F),
    onSurfaceVariant = Color(0xFF9CA3AF),
    outline = Color(0xFF2A2A2A),
    outlineVariant = Color(0xFF3A3A3A),
    error = Color(0xFFF87171),
    onError = Color(0xFF450A0A),
    errorContainer = Color(0xFF450A0A),
    onErrorContainer = Color(0xFFFCA5A5),
    inverseSurface = Color(0xFFECECEC),
    inverseOnSurface = Color(0xFF181818),
    inversePrimary = Color(0xFF2563EB),
    scrim = Color(0x99000000)
)
