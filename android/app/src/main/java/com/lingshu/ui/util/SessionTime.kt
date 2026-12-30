package com.lingshu.ui.util

import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

enum class SessionDateGroup(val label: String) {
    TODAY("今天"),
    YESTERDAY("昨天"),
    EARLIER("更早")
}

data class GroupedSessions<T>(
    val group: SessionDateGroup,
    val items: List<T>
)

object SessionTime {

    fun groupOf(epochSeconds: Double, nowMillis: Long = System.currentTimeMillis()): SessionDateGroup {
        val cal = Calendar.getInstance()
        cal.timeInMillis = nowMillis
        startOfDay(cal)
        val todayStart = cal.timeInMillis
        cal.add(Calendar.DAY_OF_YEAR, -1)
        val yesterdayStart = cal.timeInMillis
        val ts = (epochSeconds * 1000.0).toLong()
        return when {
            ts >= todayStart -> SessionDateGroup.TODAY
            ts >= yesterdayStart -> SessionDateGroup.YESTERDAY
            else -> SessionDateGroup.EARLIER
        }
    }

    fun formatListTime(epochSeconds: Double, nowMillis: Long = System.currentTimeMillis()): String {
        val group = groupOf(epochSeconds, nowMillis)
        val date = Date((epochSeconds * 1000.0).toLong())
        return when (group) {
            SessionDateGroup.TODAY, SessionDateGroup.YESTERDAY ->
                SimpleDateFormat("HH:mm", Locale.getDefault()).format(date)
            SessionDateGroup.EARLIER ->
                SimpleDateFormat("MM-dd", Locale.getDefault()).format(date)
        }
    }

    fun <T> groupItems(
        items: List<T>,
        createdAt: (T) -> Double,
        nowMillis: Long = System.currentTimeMillis()
    ): List<GroupedSessions<T>> {
        val buckets = linkedMapOf(
            SessionDateGroup.TODAY to mutableListOf<T>(),
            SessionDateGroup.YESTERDAY to mutableListOf(),
            SessionDateGroup.EARLIER to mutableListOf()
        )
        items.forEach { item ->
            buckets.getValue(groupOf(createdAt(item), nowMillis)).add(item)
        }
        return buckets
            .filterValues { it.isNotEmpty() }
            .map { (g, list) -> GroupedSessions(g, list) }
    }

    private fun startOfDay(cal: Calendar) {
        cal.set(Calendar.HOUR_OF_DAY, 0)
        cal.set(Calendar.MINUTE, 0)
        cal.set(Calendar.SECOND, 0)
        cal.set(Calendar.MILLISECOND, 0)
    }
}
