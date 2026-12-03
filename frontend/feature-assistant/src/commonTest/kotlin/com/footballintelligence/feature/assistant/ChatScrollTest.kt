package com.footballintelligence.feature.assistant

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class ChatScrollTest {
    @Test
    fun `the list follows a growing answer when the reader is at the bottom`() {
        assertEquals(true, followsNewText(lastVisibleIndex = 5, itemCount = 6))
    }

    @Test
    fun `the list follows when a new message or the typing dots were just added`() {
        assertEquals(true, followsNewText(lastVisibleIndex = 4, itemCount = 6))
    }

    @Test
    fun `the list stays put while the reader is scrolled up`() {
        assertEquals(false, followsNewText(lastVisibleIndex = 2, itemCount = 6))
    }

    @Test
    fun `an empty or unmeasured list follows`() {
        assertEquals(true, followsNewText(lastVisibleIndex = null, itemCount = 0))
    }
}
