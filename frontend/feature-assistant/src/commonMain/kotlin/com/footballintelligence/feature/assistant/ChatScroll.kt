package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage

/**
 * Whether the chat scrolls to show new text: only when the reader is already
 * at the bottom, so a growing answer never pulls them away from older messages
 * (ADR 037). One item of slack covers the message or typing dots just added.
 */
fun followsNewText(lastVisibleIndex: Int?, itemCount: Int): Boolean =
    lastVisibleIndex == null || lastVisibleIndex >= itemCount - 2

/**
 * How many items the chat list will hold for [messages]: the welcome when
 * empty, every bubble drawn, and the typing dots. The scroll target comes
 * from this, because the list's own layout still describes the last frame
 * when a new message or the dots have just been added.
 */
fun chatItemCount(messages: List<ChatMessage>, isSending: Boolean): Int =
    (if (messages.isEmpty()) 1 else 0) +
        shownMessages(messages).size +
        (if (showTypingDots(isSending, messages)) 1 else 0)

/** How the chat list moves when its messages change. */
enum class ChatScroll {
    /** Straight to the newest item, with no animation. */
    JUMP,

    /** Animate down to the newest item. */
    FOLLOW,

    /** Leave the list where the reader put it. */
    STAY,
}

/**
 * Where the chat list goes when its messages change: a saved chat opens at its
 * newest message, and a question just sent is always brought into view; past
 * that, a growing answer is followed only from the bottom (issue #237).
 */
fun chatScroll(
    openedAtEnd: Boolean,
    asked: Boolean,
    lastVisibleIndex: Int?,
    itemCount: Int,
): ChatScroll =
    when {
        !openedAtEnd -> ChatScroll.JUMP
        asked || followsNewText(lastVisibleIndex, itemCount) -> ChatScroll.FOLLOW
        else -> ChatScroll.STAY
    }
