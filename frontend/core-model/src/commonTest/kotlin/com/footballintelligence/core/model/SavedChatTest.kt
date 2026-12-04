package com.footballintelligence.core.model

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class SavedChatTest {
    @Test
    fun `a saved chat survives the round trip to text`() {
        val chat = SavedChat(
            conversationId = "c",
            lastActivity = 42L,
            messages = listOf(
                ChatMessage(role = MessageRole.USER, text = "Q"),
                ChatMessage(
                    role = MessageRole.ASSISTANT,
                    text = "A",
                    sources = listOf(SourceCitation("s.md", "x", 0.5)),
                    confidence = 0.7,
                    signature = "sig",
                    errorKind = ErrorKind.OFFLINE,
                    isStreaming = true,
                ),
                ChatMessage(role = MessageRole.ASSISTANT, text = "", interrupted = true),
            ),
        )
        assertEquals(chat, savedChatFromJson(chat.toJson()))
    }

    @Test
    fun `unreadable text gives no chat`() {
        assertNull(savedChatFromJson("not json"))
    }
}
