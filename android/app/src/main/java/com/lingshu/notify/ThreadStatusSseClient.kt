package com.lingshu.notify

import android.util.Log
import com.google.gson.Gson
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import com.lingshu.api.ThreadSummary
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.BufferedReader
import java.io.InputStreamReader
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 全局会话状态 SSE 客户端：连接 GET /v1/threads/stream。
 * 使用独立长超时 OkHttpClient（readTimeout=0）。
 */
class ThreadStatusSseClient(
    private val baseUrl: String,
    private val token: String,
    private val onSnapshot: (List<ThreadSummary>) -> Unit,
    private val onStatus: (threadId: String, title: String, status: String) -> Unit,
    private val onDisconnected: () -> Unit = {}
) {
    private val gson = Gson()
    private val stopFlag = AtomicBoolean(false)
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    @Volatile
    private var call: okhttp3.Call? = null

    fun stop() {
        stopFlag.set(true)
        call?.cancel()
    }

    fun runBlocking() {
        stopFlag.set(false)
        val url = baseUrl.trimEnd('/') + "/v1/threads/stream"
        val request = Request.Builder()
            .url(url)
            .header("X-Lingshu-Token", token)
            .header("Accept", "text/event-stream")
            .get()
            .build()
        val c = client.newCall(request)
        call = c
        try {
            c.execute().use { response ->
                if (!response.isSuccessful) {
                    Log.w(TAG, "SSE HTTP ${response.code}")
                    onDisconnected()
                    return
                }
                readLoop(response)
            }
        } catch (e: Exception) {
            if (!stopFlag.get()) {
                Log.w(TAG, "SSE disconnected: ${e.javaClass.simpleName}: ${e.message}")
            }
            onDisconnected()
        } finally {
            call = null
        }
    }

    private fun readLoop(response: Response) {
        val body = response.body ?: return
        val reader = BufferedReader(InputStreamReader(body.byteStream(), Charsets.UTF_8))
        var event: String? = null
        val dataLines = mutableListOf<String>()
        while (!stopFlag.get()) {
            val line = reader.readLine() ?: break
            when {
                line.startsWith(":") -> {
                    // keepalive comment — 网络包本身有助于 ColorOS 解冻
                    event = null
                    dataLines.clear()
                }
                line.startsWith("event:") -> {
                    event = line.substring(6).trim()
                }
                line.startsWith("data:") -> {
                    dataLines.add(line.substring(5).trimStart())
                }
                line.isEmpty() -> {
                    if (dataLines.isNotEmpty()) {
                        val raw = dataLines.joinToString("\n")
                        dispatchFrame(event, raw)
                    }
                    event = null
                    dataLines.clear()
                }
            }
        }
        onDisconnected()
    }

    private fun dispatchFrame(event: String?, raw: String) {
        try {
            when (event) {
                "snapshot" -> {
                    @Suppress("DEPRECATION")
                    val obj = JsonParser().parse(raw).asJsonObject
                    val arr = obj.getAsJsonArray("threads") ?: return
                    val list = mutableListOf<ThreadSummary>()
                    for (el in arr) {
                        try {
                            list.add(gson.fromJson(el, ThreadSummary::class.java))
                        } catch (_: Exception) {
                            // skip malformed entry
                        }
                    }
                    onSnapshot(list)
                }
                "thread_status" -> {
                    @Suppress("DEPRECATION")
                    val obj = JsonParser().parse(raw).asJsonObject
                    val id = obj.getString("thread_id") ?: obj.getString("id") ?: return
                    val title = obj.getString("title") ?: ""
                    val status = obj.getString("status") ?: return
                    onStatus(id, title, status)
                }
            }
        } catch (e: Exception) {
            Log.w(TAG, "SSE frame parse failed: ${e.message}")
        }
    }

    private fun JsonObject.getString(key: String): String? {
        val el = get(key) ?: return null
        return if (el.isJsonNull) null else el.asString
    }

    companion object {
        private const val TAG = "ThreadStatusSse"
    }
}
