package com.footballintelligence.feature.assistant

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.footballintelligence.core.model.ChatFavouriteTeam
import com.footballintelligence.core.model.ChatMessage
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStore
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.FavouriteTeam
import com.footballintelligence.core.model.MemoryChatStore
import com.footballintelligence.core.model.MessageRole
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.model.SavedChat
import com.footballintelligence.core.model.SourceCitation
import com.footballintelligence.feature.assistant.repository.AssistantRepository
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.transformWhile
import kotlinx.coroutines.launch
import kotlin.random.Random

/**
 * ViewModel managing the assistant chat. The conversation it shows is also
 * the memory it sends back with each question (ADR 030): the last 4 signed
 * exchanges, reset by [newChat] or after 30 minutes idle. It is kept in
 * [chatStore] so it survives the app closing (ADR 038).
 */
class AssistantViewModel(
    private val repository: AssistantRepository,
    private val now: () -> Long = System::currentTimeMillis,
    private val newConversationId: () -> String = ::randomConversationId,
    private val favouriteTeam: () -> FavouriteTeam? = { null },
    /** A streamed answer is redrawn at most this often (ADR 037). */
    private val updateIntervalMs: Long = STREAM_UPDATE_INTERVAL_MS,
    private val chatStore: ChatStore = MemoryChatStore(),
) : ViewModel() {

    private val _state = MutableStateFlow<AssistantUiState>(AssistantUiState.Idle)
    val state: StateFlow<AssistantUiState> = _state.asStateFlow()

    private val _isSending = MutableStateFlow(false)
    val isSending: StateFlow<Boolean> = _isSending.asStateFlow()

    /** About how many questions are left today (ADR 036); null until the server says. */
    private val _questionsLeft = MutableStateFlow<Int?>(null)
    val questionsLeft: StateFlow<Int?> = _questionsLeft.asStateFlow()

    private val conversationHistory = mutableListOf<ChatMessage>()
    private var conversationId = newConversationId()
    private var lastActivity = now()

    init {
        // Brings back the saved chat, unless it has been idle past the reset.
        val saved = chatStore.load()
        if (saved != null && now() - saved.lastActivity > IDLE_RESET_MILLIS) {
            chatStore.clear()
        } else if (saved != null) {
            conversationHistory += restoredMessages(saved.messages)
            conversationId = saved.conversationId
            lastActivity = saved.lastActivity
            if (conversationHistory.isNotEmpty()) _state.value = AssistantUiState.Chatting(conversationHistory.toList())
        }
    }

    /** Saves the chat as it stands, including an answer still growing. */
    fun saveNow() {
        if (conversationHistory.isEmpty()) return
        chatStore.save(SavedChat(conversationId, lastActivity, conversationHistory.takeLast(MAX_SAVED_MESSAGES)))
    }

    /** Asks the last interrupted answer's question again, in its place. */
    fun retry() {
        if (_isSending.value || conversationHistory.lastOrNull()?.interrupted != true) return
        val index = conversationHistory.lastIndex
        val question = conversationHistory.getOrNull(index - 1)?.takeIf { it.role == MessageRole.USER } ?: return
        conversationHistory.removeAt(index)
        conversationHistory.removeAt(index - 1)
        send(question.text)
    }

    /** Starts a new conversation unless an answer is still pending. */
    fun newChat() {
        if (_isSending.value) return
        conversationHistory.clear()
        conversationId = newConversationId()
        chatStore.clear()
        _state.value = AssistantUiState.Idle
    }

    fun send(text: String) {
        if (text.isBlank() || _isSending.value) return
        if (now() - lastActivity > IDLE_RESET_MILLIS) newChat()
        lastActivity = now()

        val history = historyWindow(conversationHistory)
        val userMessage = ChatMessage(role = MessageRole.USER, text = text)
        conversationHistory.add(userMessage)
        _state.value = AssistantUiState.Chatting(conversationHistory.toList())
        _isSending.value = true
        saveNow()

        viewModelScope.launch {
            val team = favouriteTeam()?.let { ChatFavouriteTeam(it.team, it.league) }
            val bubble = StreamingBubble()
            try {
                repository.chatStream(text, conversationId, history, team)
                    // Stop at the first terminal event, so the stream is closed at once.
                    .transformWhile { event ->
                        emit(event)
                        event is ChatStreamEvent.Delta || event is ChatStreamEvent.Reset
                    }
                    .collect { event -> onStreamEvent(event, bubble) }
            } finally {
                _isSending.value = false
            }
        }
    }

    /** One event of the streamed answer (ADR 037); [bubble] is the answer so far. */
    private fun onStreamEvent(event: ChatStreamEvent, bubble: StreamingBubble) {
        when (event) {
            is ChatStreamEvent.Delta -> {
                bubble.text += event.text
                if (bubble.index == null) bubble.index = conversationHistory.size.also { addStreamingBubble() }
                val waited = now() - bubble.shownAt
                if (waited >= updateIntervalMs) show(bubble) else showLater(bubble, updateIntervalMs - waited)
            }
            is ChatStreamEvent.Reset -> {
                bubble.text = ""
                if (bubble.index != null) show(bubble)
            }
            is ChatStreamEvent.Done -> finish(bubble, answerMessage(event.response))
                .also { _questionsLeft.value = event.response.questionsLeft }
            is ChatStreamEvent.Failed -> fail(bubble, event.error)
            ChatStreamEvent.NotSupported -> Unit
        }
    }

    private fun addStreamingBubble() {
        conversationHistory.add(ChatMessage(role = MessageRole.ASSISTANT, text = "", isStreaming = true))
    }

    /** Shows the bubble once [waitMs] passes, unless something shows it sooner. */
    private fun showLater(bubble: StreamingBubble, waitMs: Long) {
        if (bubble.pendingRedraw != null) return
        bubble.pendingRedraw = viewModelScope.launch {
            delay(waitMs)
            bubble.pendingRedraw = null
            show(bubble)
        }
    }

    /** Pushes the bubble's text to the screen. */
    private fun show(bubble: StreamingBubble) {
        bubble.cancelPendingRedraw()
        val index = bubble.index ?: return
        conversationHistory[index] = conversationHistory[index].copy(text = bubble.text)
        bubble.shownAt = now()
        _state.value = AssistantUiState.Chatting(conversationHistory.toList())
    }

    /** Replaces the streaming bubble, if any, with [message]. */
    private fun finish(bubble: StreamingBubble, message: ChatMessage) {
        bubble.cancelPendingRedraw()
        bubble.index?.let { conversationHistory.removeAt(it) }
        bubble.index = null
        conversationHistory.add(message)
        _state.value = AssistantUiState.Chatting(conversationHistory.toList())
        saveNow()
    }

    private fun fail(bubble: StreamingBubble, error: NetworkResult.Error) {
        bubble.cancelPendingRedraw()
        if (error.code == HTTP_TOO_MANY_REQUESTS && error.kind == ErrorKind.REJECTED) {
            _questionsLeft.value = 0
        }
        if (error.code == HTTP_SERVICE_UNAVAILABLE) {
            bubble.index?.let { conversationHistory.removeAt(it) }
            bubble.index = null
            _state.value = AssistantUiState.Unavailable(error.message)
            saveNow()
        } else {
            finish(bubble, ChatMessage(role = MessageRole.ASSISTANT, text = error.message, errorKind = error.kind))
        }
    }
}

/** The assistant's answer as the chat keeps it, built from the server's response. */
private fun answerMessage(response: ChatResponse) = ChatMessage(
    role = MessageRole.ASSISTANT,
    text = response.answer,
    sources = response.sources.map { src ->
        SourceCitation(source = src.source, excerpt = src.excerpt, relevanceScore = src.relevanceScore)
    },
    confidence = retrievalConfidence(response.confidence, response.sources.size),
    signature = response.signature,
)

/** The answer still arriving: its text, its place in the chat and when it was last shown. */
private class StreamingBubble {
    var text: String = ""
    var index: Int? = null
    var shownAt: Long = Long.MIN_VALUE / 2

    /** A redraw waiting for the end of the throttle window, if any. */
    var pendingRedraw: Job? = null

    fun cancelPendingRedraw() {
        pendingRedraw?.cancel()
        pendingRedraw = null
    }
}

/** The backend returns 503 when the assistant (Ollama or its index) is down. */
private const val HTTP_SERVICE_UNAVAILABLE = 503

/** The backend's own 429 here means today's assistant budget is used up (ADR 036). */
private const val HTTP_TOO_MANY_REQUESTS = 429

/** Redraw a growing answer at most every 50 ms: smooth enough, and cheap. */
private const val STREAM_UPDATE_INTERVAL_MS = 50L

/** After this long without a question the next one starts a new conversation. */
private const val IDLE_RESET_MILLIS = 30 * 60 * 1000L

/** Messages kept on the phone: well past the 4 exchanges sent as history, so the file stays small. */
private const val MAX_SAVED_MESSAGES = 100

private const val ID_LENGTH = 16
private const val ID_RADIX = 36

private fun randomConversationId(): String =
    (1..ID_LENGTH).joinToString("") { Random.nextInt(ID_RADIX).toString(ID_RADIX) }
