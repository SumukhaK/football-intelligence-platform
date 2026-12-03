package com.footballintelligence.feature.assistant.repository

import com.footballintelligence.core.model.ChatFavouriteTeam
import com.footballintelligence.core.model.ChatRequest
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.HistoryTurn
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.network.FootballApiService
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow

/** Sends messages to the Football Intelligence Assistant. */
interface AssistantRepository {
    /** Asks [message] in conversation [conversationId], with the signed [history] and the user's team. */
    suspend fun chat(
        message: String,
        conversationId: String,
        history: List<HistoryTurn>,
        favouriteTeam: ChatFavouriteTeam?,
    ): NetworkResult<ChatResponse>

    /**
     * Asks [message] like [chat], streaming the answer as it is written (ADR 037).
     *
     * Ends with [ChatStreamEvent.Done] or [ChatStreamEvent.Failed]; never emits
     * [ChatStreamEvent.NotSupported], because a server without the stream route
     * is asked through [chat] instead.
     */
    fun chatStream(
        message: String,
        conversationId: String,
        history: List<HistoryTurn>,
        favouriteTeam: ChatFavouriteTeam?,
    ): Flow<ChatStreamEvent>
}

/** Production implementation backed by [FootballApiService]. */
class DefaultAssistantRepository(
    private val api: FootballApiService,
) : AssistantRepository {
    /** Set once the server answers 404 to the stream; kept for this repository's life. */
    private var streamUnsupported = false

    override suspend fun chat(
        message: String,
        conversationId: String,
        history: List<HistoryTurn>,
        favouriteTeam: ChatFavouriteTeam?,
    ): NetworkResult<ChatResponse> = api.chat(ChatRequest(message, conversationId, history, favouriteTeam))

    override fun chatStream(
        message: String,
        conversationId: String,
        history: List<HistoryTurn>,
        favouriteTeam: ChatFavouriteTeam?,
    ): Flow<ChatStreamEvent> = flow {
        val request = ChatRequest(message, conversationId, history, favouriteTeam)
        if (!streamUnsupported) {
            api.chatStream(request).collect { event ->
                if (event == ChatStreamEvent.NotSupported) streamUnsupported = true else emit(event)
            }
        }
        if (streamUnsupported) emit(answered(api.chat(request)))
    }

    private fun answered(result: NetworkResult<ChatResponse>): ChatStreamEvent = when (result) {
        is NetworkResult.Success -> ChatStreamEvent.Done(result.data)
        is NetworkResult.Error -> ChatStreamEvent.Failed(result)
        NetworkResult.Loading -> ChatStreamEvent.Failed(NetworkResult.Error("No answer"))
    }
}
