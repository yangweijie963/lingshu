package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Test
import java.util.Calendar

class SessionTimeTest {

    @Test
    fun groupsTodayYesterdayEarlier() {
        val cal = Calendar.getInstance()
        cal.set(2026, Calendar.DECEMBER, 24, 15, 0, 0)
        cal.set(Calendar.MILLISECOND, 0)
        val now = cal.timeInMillis

        val today = (now / 1000.0)
        cal.add(Calendar.DAY_OF_YEAR, -1)
        val yesterday = cal.timeInMillis / 1000.0
        cal.add(Calendar.DAY_OF_YEAR, -5)
        val earlier = cal.timeInMillis / 1000.0

        assertEquals(SessionDateGroup.TODAY, SessionTime.groupOf(today, now))
        assertEquals(SessionDateGroup.YESTERDAY, SessionTime.groupOf(yesterday, now))
        assertEquals(SessionDateGroup.EARLIER, SessionTime.groupOf(earlier, now))

        val grouped = SessionTime.groupItems(
            listOf("e" to earlier, "t" to today, "y" to yesterday),
            createdAt = { it.second },
            nowMillis = now
        )
        assertEquals(
            listOf(SessionDateGroup.TODAY, SessionDateGroup.YESTERDAY, SessionDateGroup.EARLIER),
            grouped.map { it.group }
        )
        assertEquals(listOf("t"), grouped[0].items.map { it.first })
    }

    @Test
    fun formatListTime_todayUsesHm() {
        val cal = Calendar.getInstance()
        cal.set(2026, Calendar.DECEMBER, 24, 9, 5, 0)
        cal.set(Calendar.MILLISECOND, 0)
        val now = cal.timeInMillis
        val label = SessionTime.formatListTime(now / 1000.0, now)
        assertEquals("09:05", label)
    }
}
