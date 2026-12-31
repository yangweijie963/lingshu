package com.lingshu.ui.util

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GoalModeTest {
    @Test
    fun parseAndVisibility() {
        val goal = GoalMode.parseGoal(
            mapOf(
                "description" to "修好 CI",
                "status" to "running",
                "status_label" to "进行中",
                "round" to 1,
                "max_rounds" to 5,
                "active" to true
            )
        )
        assertTrue(GoalMode.barVisible(goal))
        assertTrue(GoalMode.canPause(goal))
        assertFalse(GoalMode.canResume(goal))
        assertEquals("1/5 轮 · 进行中", GoalMode.metaText(goal!!))
    }

    @Test
    fun pausedAndCleared() {
        val paused = GoalMode.parseGoal(
            mapOf(
                "description" to "目标",
                "status" to "paused",
                "active" to true,
                "round" to 2,
                "max_rounds" to 5
            )
        )
        assertTrue(GoalMode.canResume(paused))
        assertFalse(GoalMode.canPause(paused))
        assertFalse(GoalMode.barVisible(null))
    }

    @Test
    fun statusLabels() {
        assertEquals("进行中", GoalMode.statusLabel("running"))
        assertEquals("已暂停", GoalMode.statusLabel("paused"))
        assertEquals("已达成", GoalMode.statusLabel("achieved"))
        assertEquals("已达上限", GoalMode.statusLabel("limit"))
    }
}
