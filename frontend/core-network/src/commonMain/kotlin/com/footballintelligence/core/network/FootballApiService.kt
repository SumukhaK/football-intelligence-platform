package com.footballintelligence.core.network

import com.footballintelligence.core.model.ChatRequest
import com.footballintelligence.core.model.ChatResponse
import com.footballintelligence.core.model.ChatStreamEvent
import com.footballintelligence.core.model.CompetitionsResponse
import com.footballintelligence.core.model.ErrorKind
import com.footballintelligence.core.model.ExplanationResult
import com.footballintelligence.core.model.FixturesResponse
import com.footballintelligence.core.model.HealthStatus
import com.footballintelligence.core.model.Insights
import com.footballintelligence.core.model.ModelInfo
import com.footballintelligence.core.model.NetworkResult
import com.footballintelligence.core.model.PredictionRequest
import com.footballintelligence.core.model.PredictionResult
import com.footballintelligence.core.model.ResetReason
import com.footballintelligence.core.model.TeamOutlook
import com.footballintelligence.core.model.TeamsResponse
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.plugins.timeout
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.post
import io.ktor.client.request.preparePost
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsChannel
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.contentType
import io.ktor.http.encodeURLPathPart
import io.ktor.http.isSuccess
import io.ktor.utils.io.ByteReadChannel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** Typed API service for the Football Intelligence FastAPI backend. */
@Suppress("TooManyFunctions") // One method per API endpoint.
interface FootballApiService {
    suspend fun getHealth(): NetworkResult<HealthStatus>
    suspend fun getModel(): NetworkResult<ModelInfo>
    suspend fun getCompetitions(): NetworkResult<CompetitionsResponse>
    suspend fun getTeams(competition: String): NetworkResult<TeamsResponse>
    suspend fun getFixtures(competition: String): NetworkResult<FixturesResponse>
    suspend fun predict(request: PredictionRequest): NetworkResult<PredictionResult>
    suspend fun explain(request: PredictionRequest): NetworkResult<ExplanationResult>
    suspend fun getInsights(request: PredictionRequest): NetworkResult<Insights>
    suspend fun chat(request: ChatRequest): NetworkResult<ChatResponse>

    /**
     * Streams the answer to [request] (ADR 037). Ends with [ChatStreamEvent.Done],
     * [ChatStreamEvent.Failed] or [ChatStreamEvent.NotSupported]; never retried.
     */
    fun chatStream(request: ChatRequest): Flow<ChatStreamEvent>

    /** [team]'s projected season finish in [competition] (ADR 023). */
    suspend fun getTeamOutlook(team: String, competition: String): NetworkResult<TeamOutlook>
}

/** Ktor-backed implementation of [FootballApiService]. */
@Suppress("TooManyFunctions") // One method per API endpoint.
class KtorFootballApiService(
    private val client: HttpClient,
    private val config: NetworkConfig,
) : FootballApiService {

    private val base get() = "${config.baseUrl}/${config.apiVersion}"

    override suspend fun getHealth(): NetworkResult<HealthStatus> =
        guarded {
            client.get("$base/health").decode()
        }

    override suspend fun getModel(): NetworkResult<ModelInfo> =
        guarded {
            client.get("$base/model").decode()
        }

    override suspend fun getCompetitions(): NetworkResult<CompetitionsResponse> =
        guarded {
            client.get("$base/competitions").decode()
        }

    override suspend fun getTeams(competition: String): NetworkResult<TeamsResponse> =
        guarded {
            client.get("$base/teams") { parameter("competition", competition) }.decode()
        }

    override suspend fun getFixtures(competition: String): NetworkResult<FixturesResponse> =
        guarded {
            client.get("$base/fixtures") { parameter("competition", competition) }.decode()
        }

    override suspend fun predict(request: PredictionRequest): NetworkResult<PredictionResult> =
        guarded {
            client.post("$base/predict") {
                contentType(ContentType.Application.Json)
                setBody(request)
            }.decode()
        }

    override suspend fun explain(request: PredictionRequest): NetworkResult<ExplanationResult> =
        guarded {
            client.post("$base/explain") {
                contentType(ContentType.Application.Json)
                setBody(request)
            }.decode()
        }

    override suspend fun getInsights(request: PredictionRequest): NetworkResult<Insights> =
        guarded {
            client.post("$base/insights") {
                contentType(ContentType.Application.Json)
                setBody(request)
            }.decode()
        }

    override suspend fun getTeamOutlook(team: String, competition: String): NetworkResult<TeamOutlook> =
        guarded {
            client.get("$base/teams/${team.encodeURLPathPart()}/outlook") {
                parameter("competition", competition)
            }.decode()
        }

    override suspend fun chat(request: ChatRequest): NetworkResult<ChatResponse> =
        guarded {
            client.post("$base/assistant/chat") {
                contentType(ContentType.Application.Json)
                setBody(request)
            }.decode()
        }

    @Suppress("TooGenericExceptionCaught") // Same reason as [guarded].
    override fun chatStream(request: ChatRequest): Flow<ChatStreamEvent> = flow {
        try {
            client.preparePost("$base/assistant/chat/stream") {
                contentType(ContentType.Application.Json)
                header(HttpHeaders.Accept, "text/event-stream")
                setBody(request)
                timeout {
                    requestTimeoutMillis = config.chatStreamTimeoutMs
                    socketTimeoutMillis = config.timeoutMs
                }
            }.execute { response -> emitAll(response.chatEvents()) }
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            emit(ChatStreamEvent.Failed(offline(e.message ?: "Unknown network error")))
        }
    }
}

/**
 * Runs one API call and turns any failure into [NetworkResult.Error].
 *
 * Ktor surfaces connection, timeout and TLS problems as unrelated exception
 * types, and the UI treats every one as "can't reach the server", so a broad
 * catch in this single place is deliberate. A malformed response is reported
 * separately as an unexpected error.
 */
@Suppress("TooGenericExceptionCaught")
internal suspend inline fun <T> guarded(call: () -> NetworkResult<T>): NetworkResult<T> =
    try {
        call()
    } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
    } catch (e: SerializationException) {
        NetworkResult.Error(message = e.message ?: "Malformed response", kind = ErrorKind.UNKNOWN)
    } catch (e: Exception) {
        NetworkResult.Error(message = e.message ?: "Unknown network error", kind = ErrorKind.OFFLINE)
    }

/** The events of a stream response, ending at its first terminal event. */
private suspend fun HttpResponse.chatEvents(): Flow<ChatStreamEvent> = flow {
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

internal suspend inline fun <reified T> HttpResponse.decode(): NetworkResult<T> =
    if (status.isSuccess()) NetworkResult.Success(body()) else toError()

/** This failed response as an error, keeping the server's explanation. */
internal suspend fun HttpResponse.toError(): NetworkResult.Error {
    val detail = serverDetail()
    return NetworkResult.Error(
        message = detail ?: "HTTP ${status.value}: ${status.description}",
        code = status.value,
        kind = errorKindFor(status.value, fromBackend = detail != null),
    )
}

/** The `detail` of the backend's structured error body, if it has one. */
private suspend fun HttpResponse.serverDetail(): String? =
    runCatching { body<ErrorBody>() }.getOrNull()?.detail?.takeIf { it.isNotBlank() }

/** The backend's structured error body: `{"error": ..., "detail": ...}`. */
@Serializable
private data class ErrorBody(val error: String = "", val detail: String = "")

/**
 * Classifies an HTTP error status for the UI.
 *
 * A 429 that isn't the backend's own JSON error comes from the hosting
 * platform while no server instance is free yet (Cloud Run scaling up), so it
 * means "busy", not a sign-in lockout.
 */
internal fun errorKindFor(status: Int, fromBackend: Boolean = true): ErrorKind = when {
    status == HTTP_TOO_MANY_REQUESTS && !fromBackend -> ErrorKind.SERVER_BUSY
    status in SERVER_BUSY_CODES -> ErrorKind.SERVER_BUSY
    status in CLIENT_ERROR_CODES -> ErrorKind.REJECTED
    else -> ErrorKind.UNKNOWN
}

private const val HTTP_TOO_MANY_REQUESTS = 429
private const val HTTP_NOT_FOUND = 404
private const val HTTP_SERVICE_UNAVAILABLE = 503

private val SERVER_BUSY_CODES = 502..504
private val CLIENT_ERROR_CODES = 400..499
