package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatRequest
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.network.FootballApiService
import com.footballintelligence.feature.assistant.repository.DefaultAssistantRepository
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.test.runTest
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class AssistantRepositoryTest {

    private val api = mockk<FootballApiService>()
    private val repository = DefaultAssistantRepository(api)

    private val response = ChatResponse(
        answer = "The model achieved 56% accuracy.",
        sources = emptyList(),
        confidence = 0.85,
        model = "llama3.2",
        retrievedCount = 3,
    )

    @Test
    fun `chat sends message to api and returns success`() = runTest {
        coEvery { api.chat(ChatRequest("test question", "conv-1", emptyList(), null)) } returns
            NetworkResult.Success(response)
        val result = repository.chat("test question", "conv-1", emptyList(), null)
        assertTrue(result is NetworkResult.Success)
        assertEquals(response, (result as NetworkResult.Success).data)
        coVerify(exactly = 1) { api.chat(ChatRequest("test question", "conv-1", emptyList(), null)) }
    }

    @Test
    fun `chat returns error on api failure`() = runTest {
        coEvery { api.chat(any()) } returns NetworkResult.Error("503", 503)
        val result = repository.chat("hello", "conv-1", emptyList(), null)
        assertTrue(result is NetworkResult.Error)
        assertEquals(503, (result as NetworkResult.Error).code)
    }

    private fun stream(message: String) = repository.chatStream(message, "conv-1", emptyList(), null)

    @Test
    fun `stream events pass through unchanged`() = runTest {
        val events = listOf(ChatStreamEvent.Delta("Hi"), ChatStreamEvent.Done(response))
        every { api.chatStream(any()) } returns flowOf(*events.toTypedArray())
        assertEquals(events, stream("hello").toList())
        coVerify(exactly = 0) { api.chat(any()) }
    }

    @Test
    fun `no stream route falls back to chat for this and later questions`() = runTest {
        every { api.chatStream(any()) } returns flowOf(ChatStreamEvent.NotSupported)
        coEvery { api.chat(any()) } returns NetworkResult.Success(response)
        assertEquals(listOf<ChatStreamEvent>(ChatStreamEvent.Done(response)), stream("first").toList())
        assertEquals(listOf<ChatStreamEvent>(ChatStreamEvent.Done(response)), stream("second").toList())
        verify(exactly = 1) { api.chatStream(any()) }
        coVerify(exactly = 2) { api.chat(any()) }
    }

    @Test
    fun `a failed fallback answer is a failed event`() = runTest {
        val error = NetworkResult.Error("Busy", 503, ErrorKind.SERVER_BUSY)
        every { api.chatStream(any()) } returns flowOf(ChatStreamEvent.NotSupported)
        coEvery { api.chat(any()) } returns error
        assertEquals(listOf<ChatStreamEvent>(ChatStreamEvent.Failed(error)), stream("hello").toList())
    }
}
