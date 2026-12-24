package com.lingshu.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lingshu.ui.theme.lingshuColors
import com.lingshu.ui.util.MarkdownParser

@Composable
fun MarkdownText(
    text: String,
    modifier: Modifier = Modifier,
    defaultColor: androidx.compose.ui.graphics.Color = lingshuColors().textPrimary
) {
    val colors = lingshuColors()
    val blocks = MarkdownParser.parse(text)
    if (blocks.isEmpty()) return

    Column(modifier = modifier.fillMaxWidth()) {
        blocks.forEach { block ->
            when (block) {
                is MarkdownParser.Block.Heading -> {
                    val style = when (block.level) {
                        1 -> MaterialTheme.typography.titleLarge.copy(
                            fontSize = 22.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                        2 -> MaterialTheme.typography.titleMedium.copy(fontSize = 18.sp)
                        else -> MaterialTheme.typography.titleSmall.copy(fontSize = 16.sp)
                    }
                    Text(
                        text = inlineAnnotated(block.text, colors, defaultColor),
                        style = style,
                        color = defaultColor,
                        modifier = Modifier.padding(vertical = 4.dp)
                    )
                }
                is MarkdownParser.Block.Paragraph -> {
                    Text(
                        text = inlineAnnotated(block.text, colors, defaultColor),
                        style = MaterialTheme.typography.bodyMedium,
                        color = defaultColor,
                        modifier = Modifier.padding(vertical = 2.dp)
                    )
                }
                is MarkdownParser.Block.Bullet -> {
                    Text(
                        text = buildAnnotatedString {
                            append("• ")
                            append(inlineAnnotated(block.text, colors, defaultColor))
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = defaultColor,
                        modifier = Modifier.padding(start = 4.dp, top = 2.dp, bottom = 2.dp)
                    )
                }
                is MarkdownParser.Block.Numbered -> {
                    Text(
                        text = buildAnnotatedString {
                            append("${block.index}. ")
                            append(inlineAnnotated(block.text, colors, defaultColor))
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = defaultColor,
                        modifier = Modifier.padding(start = 4.dp, top = 2.dp, bottom = 2.dp)
                    )
                }
                is MarkdownParser.Block.Code -> {
                    val scroll = rememberScrollState()
                    Text(
                        text = block.code,
                        style = MaterialTheme.typography.bodySmall.copy(
                            fontFamily = FontFamily.Monospace,
                            lineHeight = 18.sp
                        ),
                        color = colors.textPrimary,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 6.dp)
                            .horizontalScroll(scroll)
                            .background(colors.surfaceMuted, MaterialTheme.shapes.small)
                            .border(1.dp, colors.border, MaterialTheme.shapes.small)
                            .padding(horizontal = 12.dp, vertical = 10.dp),
                        softWrap = false
                    )
                }
            }
        }
    }
}

private fun inlineAnnotated(
    text: String,
    colors: com.lingshu.ui.theme.LingshuExtendedColors,
    defaultColor: androidx.compose.ui.graphics.Color
): AnnotatedString = buildAnnotatedString {
    MarkdownParser.parseInline(text).forEach { span ->
        when (span) {
            is MarkdownParser.Span.Text -> withStyle(SpanStyle(color = defaultColor)) {
                append(span.value)
            }
            is MarkdownParser.Span.Bold -> withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) {
                append(span.value)
            }
            is MarkdownParser.Span.Italic -> withStyle(SpanStyle(fontStyle = FontStyle.Italic)) {
                append(span.value)
            }
            is MarkdownParser.Span.Code -> withStyle(
                SpanStyle(
                    fontFamily = FontFamily.Monospace,
                    fontSize = 13.sp,
                    background = colors.surfaceMuted,
                    color = colors.textPrimary
                )
            ) {
                append(span.value)
            }
        }
    }
    if (length == 0) append(text)
}