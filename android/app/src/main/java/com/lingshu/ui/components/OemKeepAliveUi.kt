package com.lingshu.ui.components

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.lingshu.notify.BatteryOptimizationHelper
import com.lingshu.notify.OemKeepAliveHelper
import com.lingshu.ui.theme.lingshuColors

@Composable
fun OemKeepAliveTipBar(
    guideLine: String,
    onOpenSettings: () -> Unit,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Row(
        modifier = modifier
            .fillMaxWidth()
            .border(1.dp, colors.border, MaterialTheme.shapes.small)
            .padding(start = 12.dp, end = 2.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(
            modifier = Modifier
                .weight(1f)
                .clickable(onClick = onOpenSettings)
        ) {
            Text(
                text = "后台通知保活",
                style = MaterialTheme.typography.labelLarge,
                color = colors.textPrimary
            )
            Text(
                text = guideLine,
                style = MaterialTheme.typography.bodySmall,
                color = colors.textSecondary
            )
        }
        TextButton(onClick = onOpenSettings) {
            Text("去设置", color = colors.accent)
        }
        IconButton(onClick = onDismiss) {
            Icon(
                imageVector = Icons.Default.Close,
                contentDescription = "关闭",
                tint = colors.textSecondary
            )
        }
    }
}

@Composable
fun OemKeepAliveSettingsSection(
    modifier: Modifier = Modifier,
    batteryOptimizationIgnored: Boolean? = null,
    onAfterBatteryOptimizationClick: (() -> Unit)? = null
) {
    val context = LocalContext.current
    val colors = lingshuColors()
    val guide = OemKeepAliveHelper.guideLineForDevice()
    val batteryIgnored = batteryOptimizationIgnored
        ?: BatteryOptimizationHelper.isIgnoringBatteryOptimizations(context)

    Column(modifier = modifier.fillMaxWidth()) {
        if (!batteryIgnored) {
            LingshuOutlinedButton(
                onClick = {
                    BatteryOptimizationHelper.openRequest(context)
                    onAfterBatteryOptimizationClick?.invoke()
                },
                text = "允许后台运行（电池优化）",
                modifier = Modifier.fillMaxWidth()
            )
        }
        LingshuOutlinedButton(
            onClick = { OemKeepAliveHelper.openKeepAliveSettings(context) },
            text = "后台通知保活设置",
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 8.dp)
        )
        Text(
            text = guide,
            style = MaterialTheme.typography.bodySmall,
            color = colors.textSecondary,
            modifier = Modifier.padding(top = 8.dp)
        )
    }
}