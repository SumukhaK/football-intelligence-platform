package com.footballintelligence.feature.assistant

/**
 * Whether the chat scrolls to show new text: only when the reader is already
 * at the bottom, so a growing answer never pulls them away from older messages
 * (ADR 037). One item of slack covers the message or typing dots just added.
 */
fun followsNewText(lastVisibleIndex: Int?, itemCount: Int): Boolean =
    lastVisibleIndex == null || lastVisibleIndex >= itemCount - 2
