package com.lingshu.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

@Immutable
data class LingshuExtendedColors(
    val pageBg: Color,
    val surfaceMuted: Color,
    val surfaceElevated: Color,
    val textPrimary: Color,
    val textSecondary: Color,
    val border: Color,
    val borderStrong: Color,
    val accent: Color,
    val accentSoft: Color,
    val userBubble: Color,
    val userBubbleText: Color,
    val primaryButtonBg: Color,
    val primaryButtonFg: Color,
    val danger: Color,
    val dangerSoft: Color,
    val success: Color,
    val diffAddBg: Color,
    val diffAddFg: Color,
    val diffDelBg: Color,
    val diffDelFg: Color,
    val toolSummary: Color,
    val statusRunning: Color,
    val statusWaiting: Color,
    val statusError: Color
)

val LingshuLightExtended = LingshuExtendedColors(
    pageBg = Color(0xFFFFFFFF),
    surfaceMuted = Color(0xFFF7F7F8),
    surfaceElevated = Color(0xFFFFFFFF),
    textPrimary = Color(0xFF111827),
    textSecondary = Color(0xFF6B7280),
    border = Color(0xFFECECEF),
    borderStrong = Color(0xFFE5E7EB),
    accent = Color(0xFF2563EB),
    accentSoft = Color(0xFFDBEAFE),
    userBubble = Color(0xFFEAF2FF),
    userBubbleText = Color(0xFF1E3A5F),
    primaryButtonBg = Color(0xFF111827),
    primaryButtonFg = Color(0xFFFFFFFF),
    danger = Color(0xFFDC2626),
    dangerSoft = Color(0xFFFEE2E2),
    success = Color(0xFF16A34A),
    diffAddBg = Color(0xFFECFDF5),
    diffAddFg = Color(0xFF166534),
    diffDelBg = Color(0xFFFEF2F2),
    diffDelFg = Color(0xFF991B1B),
    toolSummary = Color(0xFF6B7280),
    statusRunning = Color(0xFF2563EB),
    statusWaiting = Color(0xFFF59E0B),
    statusError = Color(0xFFDC2626)
)

val LingshuDarkExtended = LingshuExtendedColors(
    pageBg = Color(0xFF181818),
    surfaceMuted = Color(0xFF1F1F1F),
    surfaceElevated = Color(0xFF1F1F1F),
    textPrimary = Color(0xFFECECEC),
    textSecondary = Color(0xFF9CA3AF),
    border = Color(0xFF2A2A2A),
    borderStrong = Color(0xFF3A3A3A),
    accent = Color(0xFF3B82F6),
    accentSoft = Color(0xFF1E3A5F),
    userBubble = Color(0xFF1E3A5F),
    userBubbleText = Color(0xFFDBEAFE),
    primaryButtonBg = Color(0xFFECECEC),
    primaryButtonFg = Color(0xFF181818),
    danger = Color(0xFFF87171),
    dangerSoft = Color(0xFF450A0A),
    success = Color(0xFF4ADE80),
    diffAddBg = Color(0xFF052E16),
    diffAddFg = Color(0xFF86EFAC),
    diffDelBg = Color(0xFF450A0A),
    diffDelFg = Color(0xFFFCA5A5),
    toolSummary = Color(0xFF9CA3AF),
    statusRunning = Color(0xFF3B82F6),
    statusWaiting = Color(0xFFFBBF24),
    statusError = Color(0xFFF87171)
)

val LocalLingshuColors = staticCompositionLocalOf { LingshuLightExtended }
