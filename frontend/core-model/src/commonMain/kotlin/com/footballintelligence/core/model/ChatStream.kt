package com.footballintelligence.core.model

/** One event of a streamed assistant answer (ADR 037, streaming contract section 4). */
sealed interface ChatStreamEvent {
    /** Answer text that passed the server's stream gate; append it to the text shown. */
    data class Delta(val text: String) : ChatStreamEvent

    /** Throw away the text shown since the last reset and show the waiting state again. */
    data class Reset(val reason: ResetReason) : ChatStreamEvent

    /** The finished answer, exactly what POST /assistant/chat would return; ends the stream. */
    data class Done(val response: ChatResponse) : ChatStreamEvent

    /** The stream failed: a server error, a dropped connection or no terminal event; ends it. */
    data class Failed(val error: NetworkResult.Error) : ChatStreamEvent

    /** The server has no stream route (404); use POST /assistant/chat instead. */
    data object NotSupported : ChatStreamEvent
}

/** Why a [ChatStreamEvent.Reset] came; an unknown reason is [OTHER]. */
enum class ResetReason {
    /** The model called a tool after it started to write. */
    TOOL_CALL,

    /** A follow-up used a number no tool returned and is asked again (ADR 030). */
    GROUNDING,

    /** A reason this app version does not know; treated like any reset. */
    OTHER,
}
