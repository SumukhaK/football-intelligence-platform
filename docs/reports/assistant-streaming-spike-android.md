# Assistant streaming spike: Android app

Issue [#176](https://github.com/SumukhaK/football-intelligence-platform/issues/176) (M01), design reference [ST00](../plans/assistant-streaming/steps/ST00-spike.md), question 3. Run on the owner's PC on 1 December 2026. The backend questions are in [the backend spike report](assistant-streaming-spike.md) (issue #175).

## Summary

| Question | Answer | Effect on later issues |
|---|---|---|
| Does Ktor 2.3.13 with the `Android` engine hand over each line as it arrives? | **Yes.** Every SSE line reached `readUTF8Line()` within about 25 ms of the server writing it, 500 ms apart. | None. M03 can use `preparePost(...).execute { bodyAsChannel().readUTF8Line() }` as ST08 plans. |
| Does the `Logging` plugin at `LogLevel.BODY` hold the lines back until the end? | **No, but it still hurts.** Lines still arrive live, 500 ms apart. Two side effects: the request reached the server about **1 s late** in every run, and the whole response body is copied and logged in one piece **after** the stream ends, answer text included. | Keep ST08's plan to filter the stream URL out of logging. The reason is the 1 s delay and keeping answer text out of logcat, not held-back lines. With the filter, the delay is gone. |
| Does the app's `HttpTimeout` cut a stream that runs long? | **Yes.** `requestTimeoutMillis` counts the whole stream, so a live stream is cut mid-way with `HttpRequestTimeoutException`. | Keep ST08's per-request `timeout { requestTimeoutMillis = config.chatStreamTimeoutMs }`; the app's 30 s default would cut a slow answer. |

**Ktor 2.3.13 is enough. No fallback and no new dependency are needed** (the OkHttp engine is not required, so C01 needs no ADR text for it).

One correction for ST08: its *Read first* line says BODY logging "reads the whole body before handing it over", and its `HttpClientFactory` bullet says logging "would hold the stream back until it ends". This spike shows the lines are not held back. The filter is still right, for the reasons in the table. ST08 is outside this issue's files, so it is left unchanged and flagged in the PR.

## Setup

- Ktor `2.3.13` (`frontend/gradle/libs.versions.toml`), engine `io.ktor.client.engine.android.Android`, the same engine `ktor-client-android` gives the app.
- A throwaway JUnit 5 test in `core-network/src/androidUnitTest/` (not committed; source in the appendix). It starts a JDK `HttpServer` on `127.0.0.1` that answers `POST /v2/assistant/chat/stream` with `Content-Type: text/event-stream`, chunked (no `Content-Length`), and writes one SSE event every 500 ms: five `delta` events, then `done`, flushing after each.
- The client reads with `client.preparePost(url) { setBody("{}") }.execute { it.bodyAsChannel().readUTF8Line() }` in a loop and prints the time of each line, counted from the start of the call.
- Five runs: no plugins; the app's `Logging` plugin at `LogLevel.BODY` (logger and level as in `HttpClientFactory`); the same with the stream URL filtered out; `LogLevel.HEADERS`; and `HttpTimeout` with a 2 s request timeout against the 3 s stream.

Command, run three times, all green (the HEADERS run and the `req` timing were added before the third):

```
cd frontend
./gradlew.bat :core-network:testDebugUnitTest --tests "*StreamSpikeTest*" --rerun -i
BUILD SUCCESSFUL in 21s
```

## Results

Times in ms from the start of the call. `req` is when the server finished reading the request body; `hdr` is when the client got the status line. Only the `data:` line of each event is shown; its `event:` line arrived in the same millisecond. Third run shown; in the first two runs the same columns were within 40 ms of these numbers.

| Run | req | hdr | piece 0 | piece 1 | piece 2 | piece 3 | piece 4 | done | Log of response body |
|---|---|---|---|---|---|---|---|---|---|
| No plugins | 3 | 4 | 526 | 1041 | 1556 | 2066 | 2580 | 3079 | none |
| `Logging` BODY | **1024** | **1026** | 1551 | 2049 | 2568 | 3069 | 3572 | 4069 | at 4070, after `done`, whole body |
| `Logging` BODY, stream URL filtered | 161 | 238 | 712 | 1234 | 1748 | 2257 | 2757 | 3265 | none |
| `Logging` HEADERS | 9 | 12 | 530 | 1043 | 1560 | 2070 | 2569 | 3079 | headers only, at 12 |
| `HttpTimeout` 2 s | 5 | 7 | 523 | 1039 | 1551 | cut | cut | cut | none; `HttpRequestTimeoutException` at 2050 |

The filtered run's first 160 ms is the first test of that JVM warming up (it ran first); its gaps are 500 ms like the rest.

Raw output of the BODY run, trimmed:

```
[    6 ms] log: REQUEST: http://127.0.0.1:62893/v2/assistant/chat/stream / METHOD: HttpMethod(value=POST) / BODY Content-Type: text/plain; charset=UTF-8 / BODY START / {} / BODY END
[ 1024 ms] server read request
[ 1026 ms] headers 200 OK
[ 1551 ms] line: data: {"text":"piece 0"}
[ 2049 ms] line: data: {"text":"piece 1"}
…
[ 4069 ms] line: data: {"text":"piece 5"}
[ 4070 ms] end
[ 4070 ms] log: RESPONSE: 200 OK / … / BODY START / event: delta / data: {"text":"piece 0"} / … / event: done / data: {"text":"piece 5"} / / / BODY END
```

## What the numbers mean

1. **The Android engine streams.** In every run, each line arrived 500 ms after the one before, as the server wrote it. Nothing waits for the end of the body.
2. **BODY logging does not hold lines back, but it costs about 1 s at the start.** The client logged the request at 6 ms, yet the server only finished reading the request body at 1024 ms. At `HEADERS` level, or with the URL filtered out, the server had it within 10 ms (161 ms on a cold JVM). So BODY logging of the request delays the upload, and with it the first piece of the answer, by about 1 s. On a phone this adds straight onto the time to the first word.
3. **BODY logging logs the answer.** It keeps a copy of the whole body and writes it to the log after the stream ends. For the assistant that is the full answer text, which the plan's rule says must never be logged.
4. **The request timeout counts the whole stream.** With `requestTimeoutMillis = 2000`, the stream was cut after three pieces. The app's client uses `config.timeoutMs` (30 s) for both request and socket timeouts, so an answer that streams for longer than 30 s would be cut. ST08's per-request override (`chatStreamTimeoutMs`, 90 s) is needed. The socket timeout only counts the gap between bytes, so 30 s is fine for it.

## Limits

- This is a JVM unit test. On the JVM the `Android` engine runs on the JDK's `HttpURLConnection`; on a phone it runs on Android's own `HttpURLConnection` (backed by OkHttp). Both read a chunked body as it arrives, but this spike did not check a phone. E01 (#195) runs the real app against the real server on the emulator, which covers it. There is no Pixel 6 Pro emulator on this PC at the moment, only `RepoRadar_Device_Check` (Pixel 5, API 35).
- The server ran on the same machine, so there is no network delay in these numbers.
- The 1 s delay was the same in all three runs, but this spike did not trace where inside Ktor it comes from. Filtering the stream URL out of logging removes it, which is all M03 needs.

## Appendix: spike test source

Placed at `frontend/core-network/src/androidUnitTest/kotlin/com/footballintelligence/core/network/StreamSpikeTest.kt` for the run, then deleted.

```kotlin
package com.footballintelligence.core.network

import com.sun.net.httpserver.HttpServer
import io.ktor.client.HttpClient
import io.ktor.client.engine.android.Android
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.logging.LogLevel
import io.ktor.client.plugins.logging.Logger
import io.ktor.client.plugins.logging.Logging
import io.ktor.client.request.preparePost
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsChannel
import io.ktor.utils.io.readUTF8Line
import kotlinx.coroutines.runBlocking
import org.junit.jupiter.api.AfterAll
import org.junit.jupiter.api.BeforeAll
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.TestInstance
import java.net.InetSocketAddress

/** Throwaway spike for issue #176: does Ktor's Android engine hand over SSE lines as they arrive? */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class StreamSpikeTest {
    private val events = 6
    private val gapMs = 500L
    private lateinit var server: HttpServer
    private val url get() = "http://127.0.0.1:${server.address.port}/v2/assistant/chat/stream"

    @BeforeAll
    fun start() {
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            ex.requestBody.readBytes()
            println("  [%5d ms] server read request".format(now()))
            ex.responseHeaders.add("Content-Type", "text/event-stream; charset=utf-8")
            ex.sendResponseHeaders(200, 0) // 0 = chunked, no Content-Length
            ex.responseBody.use { out ->
                repeat(events) { i ->
                    Thread.sleep(gapMs)
                    val name = if (i == events - 1) "done" else "delta"
                    out.write("event: $name\ndata: {\"text\":\"piece $i\"}\n\n".toByteArray())
                    out.flush()
                }
            }
        }
        server.start()
    }

    @AfterAll
    fun stop() = server.stop(0)

    @Test
    fun plainClient() = run("plain", HttpClient(Android))

    @Test
    fun appLoggingAtBody() = run("logging BODY", HttpClient(Android) { appLogging { true } })

    @Test
    fun appLoggingWithStreamFiltered() =
        run("logging BODY, stream filtered", HttpClient(Android) { appLogging { !it.url.buildString().endsWith("/stream") } })

    @Test
    fun appTimeoutShorterThanStream() =
        run("HttpTimeout 2 s", HttpClient(Android) { install(HttpTimeout) { requestTimeoutMillis = 2_000; socketTimeoutMillis = 2_000 } })

    @Test
    fun appLoggingAtHeaders() = run("logging HEADERS", HttpClient(Android) { appLogging(LogLevel.HEADERS) { true } })

    private fun io.ktor.client.HttpClientConfig<*>.appLogging(
        logLevel: LogLevel = LogLevel.BODY,
        keep: (io.ktor.client.request.HttpRequestBuilder) -> Boolean,
    ) {
        install(Logging) {
            logger = object : Logger {
                override fun log(message: String) = println("  [%5d ms] log: %s".format(now(), message.replace("\n", " / ")))
            }
            level = logLevel
            filter(keep)
        }
    }

    private var t0 = 0L
    private fun now() = System.currentTimeMillis() - t0

    private fun run(label: String, client: HttpClient) = runBlocking {
        println("  == $label")
        t0 = System.currentTimeMillis()
        try {
            client.preparePost(url) { setBody("{}") }.execute { response ->
                println("  [%5d ms] headers %s".format(now(), response.status))
                val channel = response.bodyAsChannel()
                while (true) {
                    val line = channel.readUTF8Line() ?: break
                    if (line.isNotEmpty()) println("  [%5d ms] line: %s".format(now(), line))
                }
            }
        } catch (e: Exception) {
            println("  [%5d ms] failed: %s".format(now(), e::class.simpleName))
        }
        println("  [%5d ms] end".format(now()))
        client.close()
    }
}
```
