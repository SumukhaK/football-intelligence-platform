package com.footballintelligence.core.network

import com.footballintelligence.core.model.ChatRequest
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.ResetReason
import io.ktor.client.HttpClient
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.headersOf
import io.ktor.serialization.kotlinx.json.json
import io.ktor.utils.io.ByteReadChannel
import io.ktor.utils.io.writeStringUtf8
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.io.File
import java.io.IOException

/** The app reads the contract's own fixture files (ADR 037), served by MockEngine. */
class ChatStreamFixturesTest {
    private val request = ChatRequest(message = "Will Arsenal win?", conversationId = "conv-1234")
    private val config = NetworkConfig(baseUrl = "http://test", apiVersion = "v2")
    private val requested = mutableListOf<String>()

    private fun fixture(name: String): String =
        File("../../docs/plans/assistant-streaming/fixtures/$name.sse").readText()

    private fun api(status: HttpStatusCode, body: String, type: String = "text/event-stream"): FootballApiService {
        val engine = MockEngine { call ->
            requested += call.url.encodedPath
            requested += call.headers[HttpHeaders.Accept].orEmpty()
            respond(ByteReadChannel(body), status, headersOf(HttpHeaders.ContentType, type))
        }
        return KtorFootballApiService(client(engine), config)
    }

    private fun client(engine: MockEngine) = HttpClient(engine) {
        install(ContentNegotiation) { json(Json { ignoreUnknownKeys = true }) }
        install(HttpTimeout)
    }

    private suspend fun stream(name: String): List<ChatStreamEvent> =
        api(HttpStatusCode.OK, fixture(name)).chatStream(request).toList()

    @Test
    fun `an answer is three deltas and done with its signature`() = runTest {
        val events = stream("answer")
        assertEquals(
            listOf("Arsenal are favourites", " against Chelsea,", " with a 47% chance to win."),
            events.filterIsInstance<ChatStreamEvent.Delta>().map { it.text },
        )
        val done = events.last() as ChatStreamEvent.Done
        assertEquals("a".repeat(64), done.response.signature)
        assertEquals(12, done.response.questionsLeft)
        assertEquals(listOf("/v2/assistant/chat/stream", "text/event-stream"), requested)
    }

    @Test
    fun `a late tool call and a grounding retry give their reset reasons`() = runTest {
        assertEquals(
            listOf<ChatStreamEvent>(ChatStreamEvent.Reset(ResetReason.TOOL_CALL)),
            stream("tool_reset").filterIsInstance<ChatStreamEvent.Reset>(),
        )
        assertEquals(
            listOf<ChatStreamEvent>(ChatStreamEvent.Reset(ResetReason.GROUNDING)),
            stream("grounding_reset").filterIsInstance<ChatStreamEvent.Reset>(),
        )
    }

    @Test
    fun `a refusal is done from the safety model with no signature`() = runTest {
        val done = stream("refusal").last() as ChatStreamEvent.Done
        assertEquals("safety", done.response.model)
        assertNull(done.response.signature)
    }

    @Test
    fun `a router reply is one delta and done`() = runTest {
        val events = stream("router")
        assertEquals(2, events.size)
        assertEquals("router", (events.last() as ChatStreamEvent.Done).response.model)
    }

    @Test
    fun `an error event fails as a busy server with its detail`() = runTest {
        val failed = stream("error").last() as ChatStreamEvent.Failed
        assertEquals(ErrorKind.SERVER_BUSY, failed.error.kind)
        assertEquals(503, failed.error.code)
        assertEquals("The assistant could not answer just now. Try again.", failed.error.message)
    }

    @Test
    fun `a stream without a terminal event fails as offline`() = runTest {
        val events = stream("truncated")
        assertEquals(3, events.size)
        assertEquals(ErrorKind.OFFLINE, (events.last() as ChatStreamEvent.Failed).error.kind)
    }

    @Test
    fun `an unknown reset reason is other and unknown events are skipped`() = runTest {
        val body = "event: ping\ndata: {}\n\nevent: reset\ndata: {\"reason\":\"new\"}\n\n" + fixture("router")
        val events = api(HttpStatusCode.OK, body).chatStream(request).toList()
        assertEquals(ChatStreamEvent.Reset(ResetReason.OTHER), events.first())
        assertEquals(3, events.size)
    }

    @Test
    fun `nothing is emitted after a terminal event`() = runTest {
        val body = fixture("router") + "event: delta\ndata: {\"text\":\"late\"}\n\n"
        val events = api(HttpStatusCode.OK, body).chatStream(request).toList()
        assertTrue(events.last() is ChatStreamEvent.Done)
        assertEquals(2, events.size)
    }

    @Test
    fun `a 404 means the server has no stream route`() = runTest {
        val events = api(HttpStatusCode.NotFound, """{"detail":"Not Found"}""", "application/json")
            .chatStream(request).toList()
        assertEquals(listOf<ChatStreamEvent>(ChatStreamEvent.NotSupported), events)
    }

    @Test
    fun `a used up budget fails exactly as chat does`() = runTest {
        val body = """{"error":"Daily limit reached","detail":"Come back after midnight UTC."}"""
        val failed = api(HttpStatusCode.TooManyRequests, body, "application/json")
            .chatStream(request).first() as ChatStreamEvent.Failed
        assertEquals(ErrorKind.REJECTED, failed.error.kind)
        assertEquals(429, failed.error.code)
        assertEquals("Come back after midnight UTC.", failed.error.message)
    }

    @Test
    fun `a 503 before the stream fails as a busy server`() = runTest {
        val body = """{"error":"Assistant not available","detail":"Try again."}"""
        val failed = api(HttpStatusCode.ServiceUnavailable, body, "application/json")
            .chatStream(request).first() as ChatStreamEvent.Failed
        assertEquals(ErrorKind.SERVER_BUSY, failed.error.kind)
    }

    @Test
    fun `a connection failure fails as offline`() = runTest {
        val engine = MockEngine { throw IOException("Connection reset") }
        val events = KtorFootballApiService(client(engine), config).chatStream(request).toList()
        assertEquals(ErrorKind.OFFLINE, (events.single() as ChatStreamEvent.Failed).error.kind)
    }

    @Test
    fun `cancelling the collector stops reading the stream`() = runTest {
        val channel = io.ktor.utils.io.ByteChannel(autoFlush = true)
        channel.writeStringUtf8("event: delta\ndata: {\"text\":\"one\"}\n\n")
        val engine = MockEngine {
            respond(channel, HttpStatusCode.OK, headersOf(HttpHeaders.ContentType, "text/event-stream"))
        }
        val first = KtorFootballApiService(client(engine), config).chatStream(request).first()
        assertEquals(ChatStreamEvent.Delta("one"), first)
        // The writer never finished: the reader let go of the body when cancelled.
        assertTrue(channel.isClosedForRead)
    }

    @Test
    fun `a malformed event is an unexpected error, as in chat`() = runTest {
        val body = "event: delta\ndata: {not json\n\n"
        val failed = api(HttpStatusCode.OK, body).chatStream(request).toList().single() as ChatStreamEvent.Failed
        assertEquals(ErrorKind.UNKNOWN, failed.error.kind)
    }

    @Test
    fun `an error thrown by the collector reaches the collector unchanged`() = runTest {
        val flow = api(HttpStatusCode.OK, fixture("answer")).chatStream(request)
        val thrown = assertThrows(IllegalStateException::class.java) {
            kotlinx.coroutines.runBlocking { flow.collect { error("collector failed") } }
        }
        assertEquals("collector failed", thrown.message)
    }

    @Test
    fun `the stream is kept out of body logging but chat is not`() {
        assertFalse(isLoggedAtBody("http://test/v2/assistant/chat/stream"))
        assertTrue(isLoggedAtBody("http://test/v2/assistant/chat"))
        assertFalse(isLoggedAtBody("http://test/v2/auth/login"))
    }
}
