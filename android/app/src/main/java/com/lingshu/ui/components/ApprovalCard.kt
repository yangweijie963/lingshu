package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import com.lingshu.api.ApprovalInfo
import com.lingshu.ui.theme.lingshuColors

@Composable
fun ApprovalCard(
    approval: ApprovalInfo,
    onApprove: () -> Unit,
    onReject: () -> Unit,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    // 审批原因一律纯文本：避免 Markdown 吞掉 Windows 路径反斜杠（\U \A \L 等）
    val useMono = looksLikeCommandOrPath(approval.reason) || approval.reason.contains('\\')

    Column(
        modifier = modifier
            .fillMaxWidth()
            .border(1.dp, colors.borderStrong, MaterialTheme.shapes.medium)
            .padding(14.dp)
    ) {
        Text(
            text = "需要批准",
            style = MaterialTheme.typography.titleSmall,
            color = colors.textPrimary
        )
        if (approval.reason.isNotBlank()) {
            val reasonModifier = Modifier
                .fillMaxWidth()
                .padding(top = 10.dp)
                .border(1.dp, colors.border, MaterialTheme.shapes.small)
                .background(colors.surfaceMuted, MaterialTheme.shapes.small)
                .padding(horizontal = 10.dp, vertical = 8.dp)
            Text(
                text = approval.reason,
                style = if (useMono) {
                    MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace)
                } else {
                    MaterialTheme.typography.bodySmall
                },
                color = colors.textPrimary,
                modifier = reasonModifier
            )
        }
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 14.dp),
            horizontalArrangement = Arrangement.End
        ) {
            LingshuOutlinedButton(
                onClick = onReject,
                text = "拒绝",
                contentColor = colors.danger,
                borderColor = colors.danger.copy(alpha = 0.45f),
                containerColor = colors.dangerSoft
            )
            LingshuPrimaryButton(
                onClick = onApprove,
                text = "批准",
                modifier = Modifier.padding(start = 10.dp)
            )
        }
    }
}

private fun looksLikeCommandOrPath(reason: String): Boolean {
    val t = reason.trim()
    if (t.isEmpty()) return false
    if (t.contains("该命令可能有破坏性")) return true
    if (t.startsWith("/") || t.startsWith("~/") || t.startsWith("./")) return true
    if (Regex("""^[A-Za-z]:\\""").containsMatchIn(t)) return true
    if (t.contains('\\')) return true
    if (t.contains('/') && !t.contains(' ') && t.length < 120) return true
    val first = t.lineSequence().first().trim()
    return Regex(
        """^(npm|pnpm|yarn|git|cd|curl|wget|python|node|bash|sh|sudo|docker)\b""",
        RegexOption.IGNORE_CASE
    ).containsMatchIn(first)
}
