package com.footballintelligence.core.network

/** One server-sent event: its name and its data lines joined with newlines. */
data class SseEvent(val event: String, val data: String)

/**
 * Turns server-sent event lines into events (streaming contract section 3).
 *
 * Feed it one line at a time, without its line break. Comment, `id:` and
 * `retry:` lines are ignored; unknown event names are returned so the caller
 * can skip them. An event cut off before its blank line is dropped.
 */
class SseParser {
    private var event: String? = null
    private val data = mutableListOf<String>()

    /** Reads [line]; returns an event when the line ends one. */
    fun feed(line: String): SseEvent? {
        val text = line.removeSuffix("\r")
        if (text.isEmpty()) return dispatch()
        if (!text.startsWith(":")) read(text)
        return null
    }

    /** The stream ended; a half event is dropped, as the contract says. */
    fun end(): SseEvent? {
        event = null
        data.clear()
        return null
    }

    private fun read(field: String) {
        val value = field.substringAfter(":", "").removePrefix(" ")
        when (field.substringBefore(":")) {
            "event" -> event = value
            "data" -> data += value
        }
    }

    private fun dispatch(): SseEvent? {
        val result = if (data.isEmpty()) null else SseEvent(event ?: "message", data.joinToString("\n"))
        event = null
        data.clear()
        return result
    }
}
