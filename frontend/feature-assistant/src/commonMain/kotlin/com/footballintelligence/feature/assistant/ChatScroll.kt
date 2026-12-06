package com.footballintelligence.feature.assistant

import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.lazy.LazyListState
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

/**
 * Whether the chat list moves to the end of its newest message: a saved chat
 * opens there, and a question just sent is always brought into view; past
 * that, a growing answer is followed only from the bottom (issue #237). An
 * unmeasured list after the chat was opened (the phone turned, or the tab
 * came back) keeps the reader's place.
 */
fun scrollsToEnd(
    openedAtEnd: Boolean,
    asked: Boolean,
    lastVisibleIndex: Int?,
    itemCount: Int,
): Boolean =
    !openedAtEnd || asked || (lastVisibleIndex != null && followsNewText(lastVisibleIndex, itemCount))

/**
 * Scrolls to the end of the item at [lastIndex], so a bubble taller than the
 * screen shows its newest lines. The remainder is measured, not passed as a
 * huge offset, which the list's own arithmetic could overflow.
 */
suspend fun LazyListState.scrollToEnd(lastIndex: Int) {
    scrollToItem(lastIndex)
    val info = layoutInfo
    val last = info.visibleItemsInfo.lastOrNull() ?: return
    val hidden = last.offset + last.size + info.afterContentPadding - info.viewportEndOffset
    if (hidden > 0) scrollBy(hidden.toFloat())
}
