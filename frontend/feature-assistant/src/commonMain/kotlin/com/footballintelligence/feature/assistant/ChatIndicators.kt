package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.MessageRole

/**
 * Whether the chat shows the typing dots: while a question is being answered
 * and no answer text is on screen yet, including after a reset (ADR 037).
 */
fun showTypingDots(isSending: Boolean, messages: List<ChatMessage>): Boolean {
    val last = messages.lastOrNull()
    val answerShowing = last != null && last.role == MessageRole.ASSISTANT && last.isStreaming && last.text.isNotEmpty()
    return isSending && !answerShowing
}

/** The messages drawn as bubbles: a streaming answer emptied by a reset is left out. */
fun shownMessages(messages: List<ChatMessage>): List<ChatMessage> =
    messages.filterNot { it.isStreaming && it.text.isEmpty() }

/** How TalkBack treats a chat bubble (issue #230). */
enum class BubbleAccessibility {
    /** A growing answer: one node labelled "Assistant is answering"; the partial text is hidden. */
    LABELLED_ANSWERING,

    /** A finished answer: a polite live region, so it is read once. */
    ANNOUNCED,

    /** A question: read as it is. */
    PLAIN,
}

/** The accessibility treatment of [message]'s bubble. */
fun bubbleAccessibility(message: ChatMessage): BubbleAccessibility = when {
    message.isStreaming -> BubbleAccessibility.LABELLED_ANSWERING
    message.role == MessageRole.ASSISTANT -> BubbleAccessibility.ANNOUNCED
    else -> BubbleAccessibility.PLAIN
}
