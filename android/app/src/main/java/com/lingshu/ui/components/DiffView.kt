package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lingshu.api.DiffFile
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.DiffStats
import com.lingshu.ui.util.LineDiffStats

@Composable
fun DiffSummaryHeader(
    fileCount: Int,
    stats: LineDiffStats,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    Row(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = DiffStats.summarizeLabel(fileCount, stats),
            style = MaterialTheme.typography.titleSmall,
            color = colors.textPrimary,
            modifier = Modifier.weight(1f)
        )
        DiffStatsChip(stats = stats)
    }
}

@Composable
fun DiffFileRow(
    file: DiffFile,
    expanded: Boolean,
    onToggle: () -> Unit,
    modifier: Modifier = Modifier
) {
    val colors = lingshuColors()
    val stats = DiffStats.forFileDiff(file.diff)

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clickable(onClick = onToggle)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(
                imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                contentDescription = null,
                tint = colors.textSecondary,
                modifier = Modifier.padding(end = 4.dp)
            )
            Text(
                text = file.path,
                style = MaterialTheme.typography.bodyMedium,
                color = colors.textPrimary,
                modifier = Modifier.weight(1f)
            )
            DiffStatsChip(stats = stats)
        }
        if (expanded) {
            DiffBody(diff = file.diff)
        }
        HorizontalDivider(color = colors.border, thickness = 0.5.dp)
    }
}

@Composable
private fun DiffStatsChip(stats: LineDiffStats) {
    val colors = lingshuColors()
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (stats.additions > 0) {
            Text(
                text = "+${stats.additions}",
                style = MaterialTheme.typography.labelSmall,
                color = colors.diffAddFg,
                modifier = Modifier.padding(start = 6.dp)
            )
        }
        if (stats.deletions > 0) {
            Text(
                text = "-${stats.deletions}",
                style = MaterialTheme.typography.labelSmall,
                color = colors.diffDelFg,
                modifier = Modifier.padding(start = 4.dp)
            )
        }
    }
}

@Composable
private fun DiffBody(diff: String) {
    val colors = lingshuColors()
    if (diff.isBlank()) {
        Text(
            text = "（无 diff 内容）",
            style = MaterialTheme.typography.bodySmall,
            color = colors.textSecondary,
            modifier = Modifier.padding(bottom = 8.dp)
        )
        return
    }
    Column(modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        var lineNo = 0
        diff.lineSequence().forEach { line ->
            if (line.startsWith("---") || line.startsWith("+++")) return@forEach
            val displayLine = when {
                line.startsWith("@@") -> line
                line.startsWith('+') -> line
                line.startsWith('-') -> line
                line.startsWith(' ') -> line
                else -> line
            }
            if (!line.startsWith("@@")) {
                lineNo++
            }
            val (bg, fg) = when {
                line.startsWith('+') -> colors.diffAddBg to colors.diffAddFg
                line.startsWith('-') -> colors.diffDelBg to colors.diffDelFg
                else -> colors.pageBg to colors.textPrimary
            }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(bg)
                    .padding(vertical = 1.dp)
            ) {
                if (!line.startsWith("@@")) {
                    Text(
                        text = lineNo.toString().padStart(4),
                        style = MaterialTheme.typography.labelSmall.copy(
                            fontFamily = FontFamily.Monospace,
                            fontSize = 11.sp
                        ),
                        color = colors.textSecondary,
                        modifier = Modifier.padding(end = 8.dp, start = 4.dp)
                    )
                }
                Text(
                    text = displayLine,
                    style = MaterialTheme.typography.bodySmall.copy(
                        fontFamily = FontFamily.Monospace,
                        fontSize = 12.sp,
                        lineHeight = 16.sp
                    ),
                    color = fg,
                    modifier = Modifier.weight(1f)
                )
            }
        }
    }
}