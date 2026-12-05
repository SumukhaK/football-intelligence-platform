package com.footballintelligence.core.network

import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.model.ResetReason
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsChannel
import io.ktor.http.isSuccess
import io.ktor.utils.io.ByteReadChannel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

// Reading POST /v2/assistant/chat/stream (ADR 037, streaming contract sections 3 and 4).

/** The events of a stream response, ending at its first terminal event. */
internal suspend fun HttpResponse.chatEvents(): Flow<ChatStreamEvent> = flow {
    when {
        status.value == HTTP_NOT_FOUND -> emit(ChatStreamEvent.NotSupported)
        !status.isSuccess() -> emit(ChatStreamEvent.Failed(toError()))
        else -> emitAll(readEvents(bodyAsChannel()))
    }
}

private fun readEvents(channel: ByteReadChannel): Flow<ChatStreamEvent> = flow {
    val parser = SseParser()
    var line = channel.readUTF8Line(Int.MAX_VALUE)
    while (line != null) {
        val event = parser.feed(line)?.let(::toStreamEvent)
        if (event != null) emit(event)
        if (event is ChatStreamEvent.Done || event is ChatStreamEvent.Failed) return@flow
        line = channel.readUTF8Line(Int.MAX_VALUE)
    }
    emit(ChatStreamEvent.Failed(offline("The answer stopped before it finished.")))
}

/** One server-sent event as the app's event; null for an event it skips. */
private fun toStreamEvent(event: SseEvent): ChatStreamEvent? = when (event.event) {
    "delta" -> ChatStreamEvent.Delta(streamJson.decodeFromString<DeltaData>(event.data).text)
    "reset" -> ChatStreamEvent.Reset(resetReason(streamJson.decodeFromString<ResetData>(event.data).reason))
    "done" -> ChatStreamEvent.Done(streamJson.decodeFromString<ChatResponse>(event.data))
    "error" -> ChatStreamEvent.Failed(
        NetworkResult.Error(
            message = streamJson.decodeFromString<ErrorBody>(event.data).detail,
            code = HTTP_SERVICE_UNAVAILABLE,
            kind = ErrorKind.SERVER_BUSY,
        ),
    )
    else -> null
}

private fun resetReason(reason: String): ResetReason = when (reason) {
    "tool_call" -> ResetReason.TOOL_CALL
    "grounding" -> ResetReason.GROUNDING
    else -> ResetReason.OTHER
}

/** A failed stream as [guarded] reports it: a malformed body is unexpected, the rest offline. */
internal fun streamError(e: Throwable): NetworkResult.Error = when (e) {
    is SerializationException ->
        NetworkResult.Error(message = e.message ?: "Malformed response", kind = ErrorKind.UNKNOWN)
    else -> offline(e.message ?: "Unknown network error")
}

private fun offline(message: String) = NetworkResult.Error(message = message, kind = ErrorKind.OFFLINE)

/** The same JSON settings as the client's content negotiation. */
private val streamJson = Json {
    ignoreUnknownKeys = true
    isLenient = true
    coerceInputValues = true
}

@Serializable
private data class DeltaData(val text: String)

@Serializable
private data class ResetData(val reason: String = "")

private const val HTTP_NOT_FOUND = 404
private const val HTTP_SERVICE_UNAVAILABLE = 503
