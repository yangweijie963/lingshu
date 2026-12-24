package com.lingshu.ui.util

import com.lingshu.api.ThreadEvent

/**
 * 将服务端原始事件流规范为可渲染消息列表：
 * - 连续 delta 合并为一条助手消息
 * - 流式分片与最终 assistant 去重（保留最终）
 * - 隐藏 done / completed 等终态控制事件
 * - 丢弃残缺工具 JSON 分片
 * - 连续相同助手正文去重
 */
object ChatEventNormalizer {

    data class DisplayEvent(
        val id: String,
        val kind: String,
        val text: String,
        val ts: Double,
        val payload: Map<String, Any> = emptyMap(),
        val streaming: Boolean = false
    )

    fun normalize(events: List<ThreadEvent>): List<DisplayEvent> {
        val out = ArrayList<DisplayEvent>(events.size)
        val deltaBuffer = StringBuilder()
        var deltaId: String? = null
        var deltaTs: Double = 0.0

        fun flushDeltas() {
            if (deltaBuffer.isEmpty()) {
                deltaId = null
                return
            }
            val text = deltaBuffer.toString()
            out += DisplayEvent(
                id = deltaId ?: "delta-${out.size}",
                kind = "assistant",
                text = text,
                ts = deltaTs,
                payload = mapOf("text" to text),
                streaming = true
            )
            deltaBuffer.clear()
            deltaId = null
        }

        for (ev in events) {
            val kind = ev.kind
            if (!EventFormatter.shouldDisplay(kind)) continue

            if (EventFormatter.isDelta(kind)) {
                val piece = EventFormatter.messageText(ev.payload)
                if (piece.isEmpty()) continue
                if (deltaBuffer.isEmpty()) {
                    deltaId = ev.id.toString()
                    deltaTs = ev.ts
                }
                deltaBuffer.append(piece)
                continue
            }

            if (EventFormatter.isAssistantFinal(kind)) {
                val finalText = EventFormatter.messageText(ev.payload)
                if (deltaBuffer.isNotEmpty()) {
                    val streamed = deltaBuffer.toString()
                    // 最终消息优先；内容相同或最终覆盖流式时丢弃分片
                    if (finalText.isNotBlank() && (
                            streamed == finalText ||
                                finalText.startsWith(streamed) ||
                                streamed.startsWith(finalText) ||
                                streamed.contains(finalText) ||
                                finalText.contains(streamed)
                            )
                    ) {
                        deltaBuffer.clear()
                        deltaId = null
                    } else {
                        flushDeltas()
                    }
                }
                if (finalText.isBlank() && EventFormatter.displayBody(kind, ev.payload).isBlank()) {
                    continue
                }
                val body = finalText.ifBlank { EventFormatter.displayBody(kind, ev.payload) }
                val last = out.lastOrNull()
                if (last != null &&
                    EventFormatter.isAssistantLike(last.kind) &&
                    last.text == body
                ) {
                    out[out.lastIndex] = DisplayEvent(
                        id = ev.id.toString(),
                        kind = "assistant",
                        text = body,
                        ts = ev.ts,
                        payload = ev.payload,
                        streaming = false
                    )
                } else {
                    out += DisplayEvent(
                        id = ev.id.toString(),
                        kind = "assistant",
                        text = body,
                        ts = ev.ts,
                        payload = ev.payload,
                        streaming = false
                    )
                }
                continue
            }

            flushDeltas()

            if (EventFormatter.isToolLike(kind)) {
                if (EventFormatter.isIncompleteToolFragment(ev.payload)) continue
                val summary = EventFormatter.toolSummary(kind, ev.payload)
                if (summary.isBlank()) continue
                val last = out.lastOrNull()
                if (last != null && EventFormatter.isToolLike(last.kind) && last.text == summary) {
                    out[out.lastIndex] = DisplayEvent(
                        id = ev.id.toString(),
                        kind = kind,
                        text = summary,
                        ts = ev.ts,
                        payload = ev.payload
                    )
                } else {
                    out += DisplayEvent(
                        id = ev.id.toString(),
                        kind = kind,
                        text = summary,
                        ts = ev.ts,
                        payload = ev.payload
                    )
                }
                continue
            }

            val body = EventFormatter.displayBody(kind, ev.payload)
            if (body.isBlank() && !EventFormatter.isUser(kind)) continue

            if (EventFormatter.isAssistantLike(kind)) {
                val last = out.lastOrNull()
                if (last != null && EventFormatter.isAssistantLike(last.kind) && last.text == body) {
                    continue
                }
            }

            out += DisplayEvent(
                id = ev.id.toString(),
                kind = kind,
                text = body,
                ts = ev.ts,
                payload = ev.payload
            )
        }
        flushDeltas()
        return out
    }
}
