package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class ChatIndicatorsTest {
    private val question = ChatMessage(MessageRole.USER, "Arsenal?")
    private fun streaming(text: String) = ChatMessage(MessageRole.ASSISTANT, text, isStreaming = true)

    @Test
    fun `typing dots show before the first word arrives`() {
        assertEquals(true, showTypingDots(isSending = true, messages = listOf(question)))
    }

    @Test
    fun `no typing dots while the answer text arrives`() {
        assertEquals(false, showTypingDots(true, listOf(question, streaming("Arsenal are"))))
    }

    @Test
    fun `typing dots come back after a reset empties the answer`() {
        assertEquals(true, showTypingDots(true, listOf(question, streaming(""))))
    }

    @Test
    fun `no typing dots when nothing is being sent`() {
        assertEquals(false, showTypingDots(false, listOf(question)))
    }

    @Test
    fun `an emptied streaming answer is not drawn as a bubble`() {
        assertEquals(listOf(question), shownMessages(listOf(question, streaming(""))))
        val growing = streaming("Arsenal")
        assertEquals(listOf(question, growing), shownMessages(listOf(question, growing)))
    }
}
