package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class BubbleAccessibilityTest {
    @Test
    fun `a growing answer is only labelled, its partial text hidden`() {
        val growing = ChatMessage(MessageRole.ASSISTANT, "Arsenal are", isStreaming = true)
        assertEquals(BubbleAccessibility.LABELLED_ANSWERING, bubbleAccessibility(growing))
    }

    @Test
    fun `a finished answer is announced once`() {
        val done = ChatMessage(MessageRole.ASSISTANT, "Arsenal are favourites.")
        assertEquals(BubbleAccessibility.ANNOUNCED, bubbleAccessibility(done))
    }

    @Test
    fun `a question is read as it is`() {
        assertEquals(BubbleAccessibility.PLAIN, bubbleAccessibility(ChatMessage(MessageRole.USER, "Arsenal?")))
    }
}
