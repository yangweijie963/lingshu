package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.ChatEventNormalizer
import com.lingshu.ui.util.EventFormatter
import com.lingshu.ui.util.PlanMode

@Composable
fun ChatEventItem(
    event: ChatEventNormalizer.DisplayEvent,
    modifier: Modifier = Modifier,
    pendingPlanEventId: String? = null,
    planActionsEnabled: Boolean = true,
    onApprovePlan: () -> Unit = {},
    onRevisePlan: () -> Unit = {}
) {
    val kind = event.kind
    if (!EventFormatter.shouldDisplay(kind)) return

    val colors = lingshuColors()
    if (kind == "approval") return

    when {
        PlanMode.isPlanEvent(kind) -> {
            PlanActionCard(
                payload = event.payload,
                showActions = pendingPlanEventId != null && event.id == pendingPlanEventId,
                actionsEnabled = planActionsEnabled,
                onApproveExecute = onApprovePlan,
                onRevise = onRevisePlan,
                modifier = modifier.padding(vertical = 6.dp)
            )
        }
        EventFormatter.isUser(kind) -> {
            val body = event.text.ifBlank { EventFormatter.messageText(event.payload) }
            if (body.isBlank()) return
            BoxWithConstraints(
                modifier = modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp)
            ) {
                Column(
                    modifier = Modifier
                        .align(Alignment.CenterEnd)
                        .widthIn(max = maxWidth * USER_BUBBLE_MAX_FRACTION)
                        .clip(RoundedCornerShape(16.dp))
                        .background(colors.userBubble)
                        .padding(horizontal = 14.dp, vertical = 10.dp)
                ) {
                    MarkdownText(
                        text = body,
                        defaultColor = colors.userBubbleText
                    )
                }
            }
        }
        EventFormatter.isAssistantLike(kind) -> {
            val body = event.text.ifBlank { EventFormatter.messageText(event.payload) }
            if (body.isBlank()) return
            Box(
                modifier = modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp)
            ) {
                MarkdownText(text = body)
            }
        }
        EventFormatter.isToolLike(kind) -> {
            ToolEventRow(
                event = event,
                modifier = modifier.padding(vertical = 2.dp)
            )
        }
        EventFormatter.isApprovalResolved(kind) -> {
            val label = event.text.ifBlank {
                EventFormatter.approvalResolvedLabel(event.payload)
            }
            if (label.isBlank()) return
            Text(
                text = label,
                style = MaterialTheme.typography.bodySmall,
                color = colors.textSecondary,
                modifier = modifier.padding(vertical = 4.dp)
            )
        }
        EventFormatter.isTerminal(kind) -> {
            val label = event.text.ifBlank {
                EventFormatter.terminalLabel(kind, event.payload)
            }
            if (label.isBlank()) return
            Text(
                text = label,
                style = MaterialTheme.typography.bodySmall,
                color = colors.textSecondary,
                modifier = modifier.padding(vertical = 4.dp)
            )
        }
        else -> {
            val body = event.text.ifBlank { EventFormatter.messageText(event.payload) }
            if (body.isBlank()) return
            Box(
                modifier = modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp)
            ) {
                MarkdownText(text = body)
            }
        }
    }
}

@Composable
private fun ToolEventRow(
    event: ChatEventNormalizer.DisplayEvent,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    var expanded by remember(event.id) { mutableStateOf(false) }
    val summary = event.text.ifBlank {
        EventFormatter.toolSummary(event.kind, event.payload)
    }
    if (summary.isBlank() || summary.contains('{')) return

    Column(modifier = modifier.fillMaxWidth()) {
        Text(
            text = summary,
            style = MaterialTheme.typography.bodySmall,
            color = colors.toolSummary,
            maxLines = if (expanded) Int.MAX_VALUE else 1,
            modifier = Modifier
                .fillMaxWidth()
                .clickable { expanded = !expanded }
                .padding(vertical = 4.dp)
        )
        if (expanded) {
            val detail = EventFormatter.toolDetail(event.payload)
            Text(
                text = detail,
                style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace),
                color = colors.textSecondary,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 8.dp, bottom = 6.dp)
            )
        }
    }
}

private const val USER_BUBBLE_MAX_FRACTION = 0.82f
