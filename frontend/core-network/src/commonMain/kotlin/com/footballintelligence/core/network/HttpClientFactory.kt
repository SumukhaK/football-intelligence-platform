package com.footballintelligence.core.network

import io.github.aakira.napier.Napier
import io.ktor.client.HttpClient
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.plugins.logging.LogLevel
import io.ktor.client.plugins.logging.Logger
import io.ktor.client.plugins.logging.Logging
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json

/**
 * Creates a configured Ktor [HttpClient] for the Football Intelligence API.
 * Every request carries [session]'s token (ADR 022).
 */
object HttpClientFactory {
    fun create(config: NetworkConfig, session: AuthSession): HttpClient =
        HttpClient {
            install(bearerAuth(session))
            installGetRetry()
            install(ContentNegotiation) {
                json(
                    Json {
                        ignoreUnknownKeys = true
                        isLenient = true
                        coerceInputValues = true
                    },
                )
            }
            install(Logging) {
                logger = object : Logger {
                    override fun log(message: String) {
                        Napier.d(message, tag = "Ktor")
                    }
                }
                level = LogLevel.BODY
                filter { isLoggedAtBody(it.url.buildString()) }
            }
            install(HttpTimeout) {
                requestTimeoutMillis = config.timeoutMs
                connectTimeoutMillis = config.connectTimeoutMs
                socketTimeoutMillis = config.timeoutMs
            }
        }
}

/**
 * Whether a request to [url] is logged with its body.
 *
 * Sign-in bodies hold passwords and session tokens. A streamed answer would be
 * held up about a second and written whole to logcat after it ends, with the
 * answer text (ADR 037, Android spike).
 */
internal fun isLoggedAtBody(url: String): Boolean =
    !url.contains("/auth/") && !url.contains("/assistant/chat/stream")
