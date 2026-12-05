package com.footballintelligence.feature.assistant

import com.footballintelligence.core.model.ChatFavouriteTeam
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.FavouriteTeam
import com.footballintelligence.core.model.HistoryTurn
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.model.ResetReason
import com.footballintelligence.feature.assistant.repository.AssistantRepository
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.slot
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.consumeAsFlow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotEquals
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.params.ParameterizedTest
import org.junit.jupiter.params.provider.ValueSource

@OptIn(ExperimentalCoroutinesApi::class)
class AssistantViewModelTest {

    private val repository = mockk<AssistantRepository>()
    private val dispatcher = UnconfinedTestDispatcher()
    private var clock = 0L
    private var ids = 0
    private val sentHistory = mutableListOf<List<HistoryTurn>>()
    private val sentIds = mutableListOf<String>()
    private val sentTeams = mutableListOf<ChatFavouriteTeam?>()
    private var favourite: FavouriteTeam? = null

    private fun answer(text: String, signature: String? = "sig-$text") = ChatResponse(
        answer = text,
        sources = emptyList(),
        confidence = 0.0,
        model = "gemma",
        retrievedCount = 0,
        signature = signature,
    )

    private fun viewModel(updateIntervalMs: Long = 0L) = AssistantViewModel(
        repository = repository,
        now = { clock },
        newConversationId = { "conv-${++ids}" },
        favouriteTeam = { favourite },
        updateIntervalMs = updateIntervalMs,
    )

    @BeforeEach
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        val history = slot<List<HistoryTurn>>()
        val id = slot<String>()
        coEvery { repository.chat(any(), capture(id), capture(history), any()) } answers {
            sentIds += id.captured
            sentHistory += history.captured
            sentTeams += arg<ChatFavouriteTeam?>(3)
            NetworkResult.Success(answer("A to ${firstArg<String>()}"))
        }
        // The stream answers in one piece from whatever chat() is set to return.
        every { repository.chatStream(any(), any(), any(), any()) } answers {
            val message = arg<String>(0)
            val id = arg<String>(1)
            val history = arg<List<HistoryTurn>>(2)
            val team = arg<ChatFavouriteTeam?>(3)
            flow {
                when (val result = repository.chat(message, id, history, team)) {
                    is NetworkResult.Success -> emit(ChatStreamEvent.Done(result.data))
                    is NetworkResult.Error -> emit(ChatStreamEvent.Failed(result))
                    NetworkResult.Loading -> Unit
                }
            }
        }
    }

    /** Streams the answer to [question] from a channel the test feeds. */
    private fun streamed(question: String): Channel<ChatStreamEvent> {
        val events = Channel<ChatStreamEvent>(Channel.UNLIMITED)
        every { repository.chatStream(question, any(), any(), any()) } returns events.consumeAsFlow()
        return events
    }

    private fun AssistantViewModel.texts() = (state.value as AssistantUiState.Chatting).messages.map { it.text }

    private fun AssistantViewModel.last() = (state.value as AssistantUiState.Chatting).messages.last()

    @Test
    fun `deltas build one streaming bubble until done`() {
        val events = streamed("Arsenal?")
        val vm = viewModel()
        vm.send("Arsenal?")
        events.trySend(ChatStreamEvent.Delta("Arsenal are"))
        events.trySend(ChatStreamEvent.Delta(" favourites."))
        assertEquals(listOf("Arsenal?", "Arsenal are favourites."), vm.texts())
        assertEquals(true, vm.last().isStreaming)
        assertEquals(true, vm.isSending.value)
        events.trySend(ChatStreamEvent.Done(answer("Arsenal are favourites.").copy(questionsLeft = 7)))
        assertEquals(listOf("Arsenal?", "Arsenal are favourites."), vm.texts())
        assertEquals(false, vm.last().isStreaming)
        assertEquals("sig-Arsenal are favourites.", vm.last().signature)
        assertEquals(7, vm.questionsLeft.value)
        assertEquals(false, vm.isSending.value)
    }

    @Test
    fun `a reset clears the bubble and new deltas start again`() {
        val events = streamed("Leeds?")
        val vm = viewModel()
        vm.send("Leeds?")
        events.trySend(ChatStreamEvent.Delta("Let me check."))
        events.trySend(ChatStreamEvent.Reset(ResetReason.TOOL_CALL))
        assertEquals("", vm.last().text)
        assertEquals(true, vm.last().isStreaming)
        events.trySend(ChatStreamEvent.Delta("Leeds at 38%."))
        assertEquals(listOf("Leeds?", "Leeds at 38%."), vm.texts())
    }

    @Test
    fun `done with no delta adds the answer`() {
        val events = streamed("Players?")
        val vm = viewModel()
        vm.send("Players?")
        events.trySend(ChatStreamEvent.Done(answer("I answer about leagues.", signature = null)))
        assertEquals(listOf("Players?", "I answer about leagues."), vm.texts())
    }

    @Test
    fun `a busy server mid answer shows unavailable`() {
        val events = streamed("Busy?")
        val vm = viewModel()
        vm.send("Busy?")
        events.trySend(ChatStreamEvent.Delta("Arsenal"))
        events.trySend(ChatStreamEvent.Failed(NetworkResult.Error("Try again.", 503, ErrorKind.SERVER_BUSY)))
        assertEquals(AssistantUiState.Unavailable("Try again."), vm.state.value)
        assertEquals(false, vm.isSending.value)
    }

    @Test
    fun `a used up budget on the stream leaves no questions`() {
        val events = streamed("More?")
        val vm = viewModel()
        vm.send("More?")
        events.trySend(ChatStreamEvent.Failed(NetworkResult.Error("Midnight.", 429, ErrorKind.REJECTED)))
        assertEquals(0, vm.questionsLeft.value)
        assertEquals(ErrorKind.REJECTED, vm.last().errorKind)
    }

    @Test
    fun `a dropped connection replaces the partial answer with the error`() {
        val events = streamed("Dropped?")
        val vm = viewModel()
        vm.send("Dropped?")
        events.trySend(ChatStreamEvent.Delta("Arsenal are"))
        events.trySend(ChatStreamEvent.Failed(NetworkResult.Error("Gone", kind = ErrorKind.OFFLINE)))
        assertEquals(listOf("Dropped?", "Gone"), vm.texts())
        assertEquals(ErrorKind.OFFLINE, vm.last().errorKind)
        assertEquals(false, vm.last().isStreaming)
        vm.send("Next?")
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
    }

    @Test
    fun `new chat does nothing while an answer streams`() {
        val events = streamed("Streaming?")
        val vm = viewModel()
        vm.send("Streaming?")
        events.trySend(ChatStreamEvent.Delta("Half"))
        vm.newChat()
        assertEquals(listOf("Streaming?", "Half"), vm.texts())
        events.trySend(ChatStreamEvent.Done(answer("Half done.")))
        vm.newChat()
        assertEquals(AssistantUiState.Idle, vm.state.value)
    }

    @Test
    fun `throttled words show at the end of the window when the model pauses`() {
        val events = streamed("Pause?")
        val vm = viewModel(updateIntervalMs = 50L)
        vm.send("Pause?")
        events.trySend(ChatStreamEvent.Delta("One"))
        clock += 10
        events.trySend(ChatStreamEvent.Delta(" two"))
        assertEquals("One", vm.last().text)
        dispatcher.scheduler.advanceTimeBy(39)
        dispatcher.scheduler.runCurrent()
        assertEquals("One", vm.last().text)
        dispatcher.scheduler.advanceTimeBy(1)
        dispatcher.scheduler.runCurrent()
        assertEquals("One two", vm.last().text)
    }

    @Test
    fun `a first word right after a reset shows at the end of the window`() {
        val events = streamed("Reset?")
        val vm = viewModel(updateIntervalMs = 50L)
        vm.send("Reset?")
        events.trySend(ChatStreamEvent.Delta("Let me check."))
        events.trySend(ChatStreamEvent.Reset(ResetReason.TOOL_CALL))
        clock += 5
        events.trySend(ChatStreamEvent.Delta("Leeds"))
        assertEquals("", vm.last().text)
        dispatcher.scheduler.advanceTimeBy(50)
        dispatcher.scheduler.runCurrent()
        assertEquals("Leeds", vm.last().text)
    }

    @Test
    fun `no pending redraw runs after done or a failure`() {
        val done = streamed("Done?")
        val vm = viewModel(updateIntervalMs = 50L)
        vm.send("Done?")
        done.trySend(ChatStreamEvent.Delta("One"))
        clock += 10
        done.trySend(ChatStreamEvent.Delta(" two"))
        done.trySend(ChatStreamEvent.Done(answer("One two.")))
        dispatcher.scheduler.advanceTimeBy(100)
        dispatcher.scheduler.runCurrent()
        assertEquals(listOf("Done?", "One two."), vm.texts())
        assertEquals(false, vm.last().isStreaming)

        val failed = streamed("Fail?")
        vm.send("Fail?")
        failed.trySend(ChatStreamEvent.Delta("Half"))
        clock += 10
        failed.trySend(ChatStreamEvent.Delta(" more"))
        failed.trySend(ChatStreamEvent.Failed(NetworkResult.Error("Gone", kind = ErrorKind.OFFLINE)))
        dispatcher.scheduler.advanceTimeBy(100)
        dispatcher.scheduler.runCurrent()
        assertEquals("Gone", vm.last().text)
        assertEquals(ErrorKind.OFFLINE, vm.last().errorKind)
    }

    @Test
    fun `updates are throttled but the full text shows before done`() {
        val events = streamed("Slow?")
        val vm = viewModel(updateIntervalMs = 50L)
        vm.send("Slow?")
        events.trySend(ChatStreamEvent.Delta("One"))
        assertEquals("One", vm.last().text)
        clock += 10
        events.trySend(ChatStreamEvent.Delta(" two"))
        assertEquals("One", vm.last().text)
        clock += 50
        events.trySend(ChatStreamEvent.Delta(" three"))
        assertEquals("One two three", vm.last().text)
        clock += 10
        events.trySend(ChatStreamEvent.Delta(" four"))
        events.trySend(ChatStreamEvent.Done(answer("One two three four")))
        assertEquals("One two three four", vm.last().text)
    }

    @AfterEach
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `the questions left come from the latest answer`() {
        val vm = viewModel()
        assertEquals(null, vm.questionsLeft.value)
        coEvery { repository.chat(any(), any(), any(), any()) } returns
            NetworkResult.Success(answer("A").copy(questionsLeft = 4))
        vm.send("Everton v Chelsea?")
        assertEquals(4, vm.questionsLeft.value)
    }

    @Test
    fun `a used-up budget leaves no questions`() {
        val vm = viewModel()
        coEvery { repository.chat(any(), any(), any(), any()) } returns
            NetworkResult.Error("Come back after midnight UTC.", 429, ErrorKind.REJECTED)
        vm.send("One more?")
        assertEquals(0, vm.questionsLeft.value)
    }

    @Test
    fun `the first question goes with no history`() {
        viewModel().send("Everton v Chelsea?")
        assertEquals(emptyList<HistoryTurn>(), sentHistory.single())
        assertEquals("conv-1", sentIds.single())
    }

    @Test
    fun `a follow-up carries the earlier exchange and its signature`() {
        val vm = viewModel()
        vm.send("Everton v Chelsea?")
        vm.send("And the draw?")
        assertEquals(
            listOf(
                HistoryTurn("user", "Everton v Chelsea?"),
                HistoryTurn("assistant", "A to Everton v Chelsea?", "sig-A to Everton v Chelsea?"),
            ),
            sentHistory.last(),
        )
        assertEquals(listOf("conv-1", "conv-1"), sentIds)
    }

    @Test
    fun `an unsigned answer and its question are not sent back`() {
        val vm = viewModel()
        coEvery { repository.chat("Broken?", any(), any(), any()) } returns NetworkResult.Error("HTTP 500", 500)
        vm.send("Broken?")
        vm.send("Next?")
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
    }

    @Test
    fun `a failed question shows a plain-language error, not the raw exception`() {
        val vm = viewModel()
        coEvery { repository.chat("Lost?", any(), any(), any()) } returns
            NetworkResult.Error("Connect timeout [url=http://10.0.2.2:8000]", kind = ErrorKind.OFFLINE)
        vm.send("Lost?")
        val reply = (vm.state.value as AssistantUiState.Chatting).messages.last()
        assertEquals(MessageRole.ASSISTANT, reply.role)
        assertEquals(ErrorKind.OFFLINE, reply.errorKind)
    }

    @Test
    fun `only the last four exchanges are sent`() {
        val vm = viewModel()
        repeat(6) { vm.send("Q$it") }
        vm.send("Q6")
        val history = sentHistory.last()
        assertEquals(8, history.size)
        assertEquals(HistoryTurn("user", "Q2"), history.first())
    }

    @Test
    fun `new chat clears the conversation and starts a new one`() {
        val vm = viewModel()
        vm.send("Everton v Chelsea?")
        vm.newChat()
        assertEquals(AssistantUiState.Idle, vm.state.value)
        vm.send("Hello?")
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
        assertNotEquals(sentIds.first(), sentIds.last())
    }

    @Test
    fun `new chat while sending preserves the conversation until the answer arrives`() {
        val vm = viewModel()
        vm.send("First?")
        val pending = CompletableDeferred<NetworkResult<ChatResponse>>()
        coEvery { repository.chat("Pending?", any(), any(), any()) } coAnswers {
            sentIds += arg<String>(1)
            sentHistory += arg<List<HistoryTurn>>(2)
            pending.await()
        }
        vm.send("Pending?")
        val busyState = vm.state.value
        vm.newChat()
        vm.send("Duplicate?")
        assertEquals(busyState, vm.state.value)
        assertEquals(true, vm.isSending.value)
        assertEquals(1, ids)
        assertEquals(listOf("conv-1", "conv-1"), sentIds)
        assertEquals(2, sentHistory.last().size)

        pending.complete(NetworkResult.Success(answer("Pending answer")))
        val messages = (vm.state.value as AssistantUiState.Chatting).messages
        assertEquals(listOf("First?", "A to First?", "Pending?", "Pending answer"), messages.map { it.text })
        assertEquals(false, vm.isSending.value)
        vm.send("Follow-up?")
        assertEquals("conv-1", sentIds.last())
        assertEquals(HistoryTurn("assistant", "Pending answer", "sig-Pending answer"), sentHistory.last().last())
        vm.newChat()
        assertEquals(AssistantUiState.Idle, vm.state.value)
        vm.send("Fresh?")
        assertEquals("conv-2", sentIds.last())
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
    }

    @ParameterizedTest
    @ValueSource(ints = [500, 503])
    fun `new chat works after a pending request fails`(code: Int) {
        val pending = CompletableDeferred<NetworkResult<ChatResponse>>()
        coEvery { repository.chat("Pending?", any(), any(), any()) } coAnswers { pending.await() }
        val vm = viewModel()
        vm.send("Pending?")
        val busyState = vm.state.value
        vm.newChat()
        assertEquals(busyState, vm.state.value)
        assertEquals(1, ids)
        pending.complete(NetworkResult.Error("Unavailable", code))
        assertEquals(false, vm.isSending.value)
        vm.newChat()
        assertEquals(AssistantUiState.Idle, vm.state.value)
        vm.send("Fresh?")
        assertEquals("conv-2", sentIds.last())
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
    }

    @Test
    fun `thirty idle minutes start a new conversation`() {
        val vm = viewModel()
        vm.send("Everton v Chelsea?")
        clock += 31 * 60 * 1000L
        vm.send("And the draw?")
        assertEquals(emptyList<HistoryTurn>(), sentHistory.last())
        assertEquals(listOf("conv-1", "conv-2"), sentIds)
        coVerify(exactly = 2) { repository.chat(any(), any(), any(), any()) }
    }

    @Test
    fun `the saved favourite team goes with each question`() {
        favourite = FavouriteTeam(league = "Premier League", team = "Man United")
        viewModel().send("Where will we finish?")
        assertEquals(ChatFavouriteTeam("Man United", "Premier League"), sentTeams.single())
    }

    @Test
    fun `no favourite team sends none`() {
        viewModel().send("Hello?")
        assertEquals(null, sentTeams.single())
    }
}
