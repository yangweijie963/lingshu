package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.lingshu.ui.theme.lingshuColors

@Composable
fun ConnectionStatusStrip(
    connected: Boolean,
    statusLine: String,
    modelName: String?,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Row(
        modifier = modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .background(colors.surfaceMuted)
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(8.dp)
                .clip(CircleShape)
                .background(
                    if (connected) colors.success else colors.statusError
                )
        )
        Spacer(modifier = Modifier.width(10.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = statusLine,
                style = MaterialTheme.typography.labelMedium,
                color = colors.textPrimary
            )
            if (!modelName.isNullOrBlank()) {
                Text(
                    text = modelName,
                    style = MaterialTheme.typography.bodySmall,
                    color = colors.textSecondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
        Icon(
            imageVector = Icons.Default.Settings,
            contentDescription = null,
            tint = colors.textSecondary,
            modifier = Modifier.size(18.dp)
        )
    }
}

fun threadStatusLabel(status: String): String = when (status) {
    "idle" -> "空闲"
    "running" -> "运行中"
    "waiting_approval" -> "待批准"
    "error" -> "错误"
    else -> status
}

@Composable
fun threadStatusColor(status: String) = when (status) {
    "running" -> lingshuColors().statusRunning
    "waiting_approval" -> lingshuColors().statusWaiting
    "error" -> lingshuColors().statusError
    else -> lingshuColors().textSecondary
}
