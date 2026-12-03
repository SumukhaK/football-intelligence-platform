package com.footballintelligence.core.network

import java.io.File
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class SseParserTest {
    private fun parse(vararg lines: String): List<SseEvent> {
        val parser = SseParser()
        val events = lines.mapNotNull { parser.feed(it) }
        return events + listOfNotNull(parser.end())
    }

    @Test
    fun `an event is its event and data lines then a blank line`() {
        assertEquals(
            listOf(SseEvent("delta", """{"text":"Hi"}""")),
            parse("event: delta", """data: {"text":"Hi"}""", ""),
        )
    }

    @Test
    fun `lines ending in a carriage return are read the same`() {
        assertEquals(
            listOf(SseEvent("delta", """{"text":"Hi"}""")),
            parse("event: delta\r", "data: {\"text\":\"Hi\"}\r", "\r"),
        )
    }

    @Test
    fun `several data lines are joined with a newline`() {
        assertEquals(
            listOf(SseEvent("delta", "one\ntwo")),
            parse("event: delta", "data: one", "data: two", ""),
        )
    }

    @Test
    fun `comments ids and retry lines are ignored`() {
        assertEquals(
            listOf(SseEvent("done", "{}")),
            parse(": keep-alive", "id: 7", "retry: 1000", "event: done", "data: {}", ""),
        )
    }

    @Test
    fun `an unknown event name is returned for the caller to skip`() {
        assertEquals(listOf(SseEvent("ping", "{}")), parse("event: ping", "data: {}", ""))
    }

    @Test
    fun `a blank line with no data gives nothing`() {
        assertEquals(emptyList<SseEvent>(), parse("", "event: delta", ""))
    }

    @Test
    fun `an event without a name is a message`() {
        assertEquals(listOf(SseEvent("message", "x")), parse("data: x", ""))
    }

    @Test
    fun `a half event at the end of the stream is dropped`() {
        val parser = SseParser()
        parser.feed("event: delta")
        parser.feed("""data: {"text":"cut"}""")
        assertNull(parser.end())
    }

    @Test
    fun `every contract fixture parses into its events`() {
        val expected = mapOf(
            "answer" to listOf("delta", "delta", "delta", "done"),
            "tool_reset" to listOf("delta", "reset", "delta", "delta", "done"),
            "grounding_reset" to listOf("delta", "reset", "delta", "delta", "done"),
            "refusal" to listOf("delta", "done"),
            "router" to listOf("delta", "done"),
            "error" to listOf("delta", "error"),
            "truncated" to listOf("delta", "delta"),
        )
        for ((name, events) in expected) {
            val lines = fixture(name).split("\n").dropLast(1)
            val parsed = parse(*lines.toTypedArray())
            assertEquals(events, parsed.map { it.event }, name)
            assertEquals(
                fixture(name).lines().filter { it.startsWith("data: ") }.map { it.removePrefix("data: ") },
                parsed.map { it.data },
                name,
            )
        }
    }

    private fun fixture(name: String): String =
        File("../../docs/plans/assistant-streaming/fixtures/$name.sse").readText()
}
