package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.MemoryChatStore
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.SavedChat
import com.footballintelligence.feature.assistant.repository.AssistantRepository
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.consumeAsFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test

/** The chat kept on the phone across app restarts (issue #232). */
@OptIn(ExperimentalCoroutinesApi::class)
class AssistantChatRestoreTest {

    private val repository = mockk<AssistantRepository>()
    private val store = MemoryChatStore()
    private var clock = 1_000_000L

    private fun viewModel() = AssistantViewModel(
        repository = repository,
        now = { clock },
        newConversationId = { "fresh" },
        updateIntervalMs = 0L,
        chatStore = store,
    )

    private fun user(text: String) = ChatMessage(role = MessageRole.USER, text = text)

    private fun answer(text: String, streaming: Boolean = false) =
        ChatMessage(role = MessageRole.ASSISTANT, text = text, signature = "s", isStreaming = streaming)

    private fun response(text: String) = ChatResponse(
        answer = text,
        sources = emptyList(),
        confidence = 0.0,
        model = "m",
        retrievedCount = 0,
        signature = "sig",
    )

    private fun AssistantViewModel.messages() = (state.value as AssistantUiState.Chatting).messages

    @BeforeEach
    fun setUp() = Dispatchers.setMain(UnconfinedTestDispatcher())

    @AfterEach
    fun tearDown() = Dispatchers.resetMain()

    @Test
    fun `a finished conversation comes back on reopen with its id`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"), answer("A"))))
        every { repository.chatStream("Next?", "conv-1", any(), any()) } returns
            flowOf(ChatStreamEvent.Done(response("B")))

        val vm = viewModel()
        assertEquals(listOf("Q", "A"), vm.messages().map { it.text })

        vm.send("Next?")
        verify { repository.chatStream("Next?", "conv-1", any(), any()) }
    }

    @Test
    fun `a conversation idle for over 30 minutes is not restored`() {
        store.save(SavedChat("conv-1", clock - 31 * 60 * 1000L, listOf(user("Q"), answer("A"))))
        val vm = viewModel()
        assertEquals(AssistantUiState.Idle, vm.state.value)
        assertNull(store.load())
    }

    @Test
    fun `an answer cut off mid-stream comes back as interrupted with its text`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"), answer("Half", streaming = true))))
        val last = viewModel().messages().last()
        assertEquals("Half", last.text)
        assertTrue(last.interrupted)
        assertEquals(false, last.isStreaming)
    }

    @Test
    fun `a question left without an answer gets an interrupted reply`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"))))
        val messages = viewModel().messages()
        assertEquals(listOf(MessageRole.USER, MessageRole.ASSISTANT), messages.map { it.role })
        assertTrue(messages.last().interrupted)
    }

    @Test
    fun `retry asks the interrupted question again in place`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"), answer("Half", streaming = true))))
        every { repository.chatStream("Q", any(), any(), any()) } returns
            flowOf(ChatStreamEvent.Done(response("Whole")))

        val vm = viewModel()
        vm.retry()
        assertEquals(listOf("Q", "Whole"), vm.messages().map { it.text })
        assertEquals(false, vm.messages().last().interrupted)
    }

    @Test
    fun `the question is saved as soon as it is sent`() {
        val events = Channel<ChatStreamEvent>(Channel.UNLIMITED)
        every { repository.chatStream("Q", any(), any(), any()) } returns events.consumeAsFlow()
        viewModel().send("Q")
        assertEquals(listOf("Q"), store.load()?.messages?.map { it.text })
    }

    @Test
    fun `saveNow keeps a growing answer`() {
        val events = Channel<ChatStreamEvent>(Channel.UNLIMITED)
        every { repository.chatStream("Q", any(), any(), any()) } returns events.consumeAsFlow()
        val vm = viewModel()
        vm.send("Q")
        events.trySend(ChatStreamEvent.Delta("Part"))
        vm.saveNow()
        val saved = store.load()?.messages?.last()
        assertEquals("Part", saved?.text)
        assertEquals(true, saved?.isStreaming)
    }

    @Test
    fun `a finished answer is saved`() {
        every { repository.chatStream("Q", any(), any(), any()) } returns
            flowOf(ChatStreamEvent.Done(response("A")))
        viewModel().send("Q")
        assertEquals(listOf("Q", "A"), store.load()?.messages?.map { it.text })
    }

    @Test
    fun `an interrupted answer is never sent as history`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"), answer("Half", streaming = true))))
        every { repository.chatStream("Next", any(), any(), any()) } returns
            flowOf(ChatStreamEvent.Done(response("A")))
        viewModel().send("Next")
        verify { repository.chatStream("Next", any(), emptyList(), any()) }
    }

    @Test
    fun `retry does nothing when the interrupted answer is not the last message`() {
        val saved = listOf(user("Q1"), answer("Half", streaming = true), user("Q2"), answer("A2"))
        store.save(SavedChat("conv-1", clock, saved))
        val vm = viewModel()
        vm.retry()
        assertEquals(listOf("Q1", "Half", "Q2", "A2"), vm.messages().map { it.text })
    }

    @Test
    fun `new chat clears the saved conversation`() {
        store.save(SavedChat("conv-1", clock, listOf(user("Q"), answer("A"))))
        viewModel().newChat()
        assertNull(store.load())
    }
}
