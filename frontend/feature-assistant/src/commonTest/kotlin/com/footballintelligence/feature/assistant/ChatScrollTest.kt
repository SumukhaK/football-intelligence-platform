package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole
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

    private val question = ChatMessage(MessageRole.USER, "Arsenal?")
    private val answer = ChatMessage(MessageRole.ASSISTANT, "Arsenal win.")

    @Test
    fun `an empty chat is one item, the welcome`() {
        assertEquals(1, chatItemCount(emptyList(), isSending = false))
    }

    @Test
    fun `a chat at rest is its messages`() {
        assertEquals(2, chatItemCount(listOf(question, answer), isSending = false))
    }

    @Test
    fun `before the first word the dots count but the empty bubble does not`() {
        val empty = ChatMessage(MessageRole.ASSISTANT, "", isStreaming = true)
        assertEquals(2, chatItemCount(listOf(question, empty), isSending = true))
    }

    @Test
    fun `while text streams there are no dots`() {
        val growing = ChatMessage(MessageRole.ASSISTANT, "Arsenal", isStreaming = true)
        assertEquals(2, chatItemCount(listOf(question, growing), isSending = true))
    }

    @Test
    fun `a chat opens at its newest message the first time it has any`() {
        val moves = scrollsToEnd(openedAtEnd = false, asked = false, lastVisibleIndex = 1, itemCount = 8)
        assertEquals(true, moves)
    }

    @Test
    fun `sending a question scrolls to it even when the reader is scrolled up`() {
        val moves = scrollsToEnd(openedAtEnd = true, asked = true, lastVisibleIndex = 1, itemCount = 8)
        assertEquals(true, moves)
    }

    @Test
    fun `a growing answer is followed from the bottom`() {
        val moves = scrollsToEnd(openedAtEnd = true, asked = false, lastVisibleIndex = 7, itemCount = 8)
        assertEquals(true, moves)
    }

    @Test
    fun `a growing answer leaves a reader who scrolled up where they are`() {
        val moves = scrollsToEnd(openedAtEnd = true, asked = false, lastVisibleIndex = 1, itemCount = 8)
        assertEquals(false, moves)
    }

    @Test
    fun `an unmeasured list after the chat was opened keeps its place`() {
        val moves = scrollsToEnd(openedAtEnd = true, asked = false, lastVisibleIndex = null, itemCount = 8)
        assertEquals(false, moves)
    }
}
