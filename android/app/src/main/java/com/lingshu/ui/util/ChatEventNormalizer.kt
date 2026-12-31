package com.lingshu.ui.util

import com.lingshu.api.ThreadEvent

/**
 * 将服务端原始事件流规范为可渲染消息列表：
 * - 连续 delta 合并为一条助手消息（保留空白/换行分片）
 * - 最终 assistant 到达时直接替换同段合并 delta 草稿（不并存）
 * - 隐藏 done / completed 等终态控制事件
 * - 丢弃残缺工具 JSON 分片与无参空工具行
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
        /** 当前未关闭的流式草稿是否已写入 out（用于最终 assistant 替换）。 */
        var streamedDraftIndex: Int = -1

        fun clearDeltaState() {
            deltaBuffer.clear()
            deltaId = null
            streamedDraftIndex = -1
        }

        fun upsertStreamedDraft() {
            if (deltaBuffer.isEmpty()) return
            val text = deltaBuffer.toString()
            val draft = DisplayEvent(
                id = deltaId ?: "delta-${out.size}",
                kind = "assistant",
                text = text,
                ts = deltaTs,
                payload = mapOf("text" to text),
                streaming = true
            )
            if (streamedDraftIndex in out.indices && out[streamedDraftIndex].streaming) {
                out[streamedDraftIndex] = draft
            } else {
                streamedDraftIndex = out.size
                out += draft
            }
        }

        fun flushDeltasAsStreamed() {
            if (deltaBuffer.isEmpty()) {
                clearDeltaState()
                return
            }
            upsertStreamedDraft()
            // 保留草稿索引，便于后续最终 assistant 替换；清空 buffer 内容标记段结束
            deltaBuffer.clear()
            deltaId = null
        }

        fun discardStreamedDraft() {
            if (streamedDraftIndex in out.indices && out[streamedDraftIndex].streaming) {
                out.removeAt(streamedDraftIndex)
            }
            clearDeltaState()
        }

        fun replaceOrAppendAssistant(ev: ThreadEvent, body: String) {
            val finalEvent = DisplayEvent(
                id = ev.id.toString(),
                kind = "assistant",
                text = body,
                ts = ev.ts,
                payload = ev.payload,
                streaming = false
            )
            // 优先替换同段流式草稿
            if (streamedDraftIndex in out.indices && out[streamedDraftIndex].streaming) {
                out[streamedDraftIndex] = finalEvent
                clearDeltaState()
                return
            }
            // 回退：替换末尾流式 / 空白归一化重合的助手气泡
            val lastIdx = out.indexOfLast { EventFormatter.isAssistantLike(it.kind) }
            if (lastIdx >= 0) {
                val last = out[lastIdx]
                val sameNormalized =
                    EventFormatter.normalizeAssistantText(last.text) ==
                        EventFormatter.normalizeAssistantText(body)
                if (last.streaming || sameNormalized) {
                    out[lastIdx] = finalEvent
                    clearDeltaState()
                    return
                }
            }
            out += finalEvent
            clearDeltaState()
        }

        for (ev in events) {
            val kind = ev.kind
            if (!EventFormatter.shouldDisplay(kind)) continue

            if (EventFormatter.isDelta(kind)) {
                // 保留空白/换行分片，避免代码块后丢换行
                val piece = EventFormatter.deltaText(ev.payload)
                if (piece.isEmpty()) continue
                if (deltaBuffer.isEmpty() && streamedDraftIndex < 0) {
                    deltaId = ev.id.toString()
                    deltaTs = ev.ts
                } else if (deltaBuffer.isEmpty() && streamedDraftIndex in out.indices) {
                    // 继续往已有草稿追加（中间插过非助手事件后不应走到这里）
                    deltaId = out[streamedDraftIndex].id
                    deltaTs = out[streamedDraftIndex].ts
                    deltaBuffer.append(out[streamedDraftIndex].text)
                }
                deltaBuffer.append(piece)
                upsertStreamedDraft()
                continue
            }

            if (EventFormatter.isAssistantFinal(kind)) {
                val finalText = EventFormatter.messageText(ev.payload)
                // 同段内：最终 assistant 直接替换合并 delta 草稿（忽略空格差异）
                if (deltaBuffer.isNotEmpty() || streamedDraftIndex >= 0) {
                    if (finalText.isBlank()) {
                        // 无正文则丢弃草稿，不留空泡
                        discardStreamedDraft()
                        continue
                    }
                    replaceOrAppendAssistant(ev, finalText)
                    continue
                }
                if (finalText.isBlank()) continue
                replaceOrAppendAssistant(ev, finalText)
                continue
            }

            // 非助手事件：先固化当前流式草稿，再处理
            if (deltaBuffer.isNotEmpty()) {
                flushDeltasAsStreamed()
            }

            if (EventFormatter.isPlan(kind)) {
                out += DisplayEvent(
                    id = ev.id.toString(),
                    kind = kind,
                    text = EventFormatter.displayBody(kind, ev.payload),
                    ts = ev.ts,
                    payload = ev.payload
                )
                continue
            }

            if (EventFormatter.isToolLike(kind)) {
                if (EventFormatter.isEmptyToolRow(kind, ev.payload)) continue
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
                if (last != null && EventFormatter.isAssistantLike(last.kind) &&
                    EventFormatter.normalizeAssistantText(last.text) ==
                    EventFormatter.normalizeAssistantText(body)
                ) {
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
        if (deltaBuffer.isNotEmpty()) {
            upsertStreamedDraft()
        }
        return out
    }
}
