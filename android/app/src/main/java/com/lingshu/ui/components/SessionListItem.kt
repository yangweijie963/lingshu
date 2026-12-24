package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lingshu.api.ThreadSummary
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.SessionDateGroup
import com.lingshu.ui.util.SessionTime

@Composable
fun SessionGroupHeader(
    label: String,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Text(
        text = label,
        style = MaterialTheme.typography.labelMedium,
        color = colors.textSecondary,
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 10.dp)
    )
}

@Composable
fun SessionGroupHeader(
    group: SessionDateGroup,
    modifier: Modifier = Modifier
) {
    SessionGroupHeader(label = group.label, modifier = modifier)
}

@Composable
fun SessionListItem(
    thread: ThreadSummary,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    unread: Boolean = false
) {
    val colors = lingshuColors()
    Column(modifier = modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable(onClick = onClick)
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = thread.title.ifBlank { "未命名会话" },
                    style = MaterialTheme.typography.bodyMedium.copy(
                        fontSize = 15.5.sp,
                        lineHeight = 20.sp
                    ),
                    color = colors.textPrimary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Text(
                text = SessionTime.formatListTime(thread.createdAt),
                style = MaterialTheme.typography.labelSmall,
                color = colors.textSecondary,
                modifier = Modifier.padding(horizontal = 10.dp)
            )
            SessionStatusTrailing(status = thread.status, unread = unread)
        }
        HorizontalDivider(
            modifier = Modifier.padding(start = 16.dp),
            color = colors.border,
            thickness = 0.5.dp
        )
    }
}

@Composable
private fun SessionStatusTrailing(
    status: String,
    unread: Boolean
) {
    val colors = lingshuColors()
    when {
        status == "running" -> {
            CircularProgressIndicator(
                modifier = Modifier.size(14.dp),
                strokeWidth = 2.dp,
                color = colors.statusRunning
            )
        }
        status == "waiting_approval" || unread -> {
            StatusDot(color = colors.statusWaiting)
        }
        status == "error" -> {
            Icon(
                imageVector = Icons.Default.ErrorOutline,
                contentDescription = "错误",
                tint = colors.statusError,
                modifier = Modifier.size(16.dp)
            )
        }
        else -> Unit
    }
}

@Composable
private fun StatusDot(color: androidx.compose.ui.graphics.Color) {
    Box(
        modifier = Modifier
            .size(8.dp)
            .clip(CircleShape)
            .background(color)
    )
}