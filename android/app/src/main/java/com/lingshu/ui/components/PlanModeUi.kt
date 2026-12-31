package com.lingshu.ui.components

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.PlanMode

@Composable
fun PlanModeChip(
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Text(
        text = PlanMode.CHIP_LABEL,
        style = MaterialTheme.typography.labelSmall,
        color = colors.textPrimary,
        modifier = modifier
            .border(1.dp, colors.borderStrong, RoundedCornerShape(999.dp))
            .padding(horizontal = 8.dp, vertical = 3.dp)
    )
}

@Composable
fun PlanActionCard(
    payload: Map<String, Any>,
    showActions: Boolean,
    actionsEnabled: Boolean,
    onApproveExecute: () -> Unit,
    onRevise: () -> Unit,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Column(
        modifier = modifier
            .fillMaxWidth()
            .border(1.dp, colors.borderStrong, MaterialTheme.shapes.medium)
            .padding(14.dp)
    ) {
        Text(
            text = PlanMode.CARD_TITLE,
            style = MaterialTheme.typography.titleSmall,
            color = colors.textPrimary
        )
        Text(
            text = PlanMode.CARD_HINT,
            style = MaterialTheme.typography.bodySmall,
            color = colors.textSecondary,
            modifier = Modifier.padding(top = 6.dp)
        )
        if (showActions) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 14.dp),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                LingshuOutlinedButton(
                    onClick = onRevise,
                    text = PlanMode.reviseLabel(payload),
                    enabled = actionsEnabled
                )
                LingshuPrimaryButton(
                    onClick = onApproveExecute,
                    text = PlanMode.approveLabel(payload),
                    enabled = actionsEnabled,
                    modifier = Modifier.padding(start = 10.dp)
                )
            }
        }
    }
}
