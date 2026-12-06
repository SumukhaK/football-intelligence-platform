# ST08: Read the stream in the app's network layer

Issues: [#189 M02](https://github.com/SumukhaK/football-intelligence-platform/issues/189), [#190 M03](https://github.com/SumukhaK/football-intelligence-platform/issues/190)

**Needs:** ST01 · **Effort:** 1 day · **Lane:** Android (can run beside the whole backend lane)

## Goal

The app's network layer can call `POST /v2/assistant/chat/stream` and turn it into a `Flow` of typed events, following `../contract.md` exactly. No backend is needed: the tests read the shared fixtures.

Done when: `FootballApiService.chatStream(request)` emits the right events for every file in `../fixtures/`; errors before the stream map to the same `NetworkResult.Error` as `chat()`; a 404 gives `NotSupported`; cancelling the flow closes the connection; the stream is not logged by the `Logging` plugin.

## Files you own

`frontend/core-model/.../ChatStream.kt` (new), `frontend/core-network/.../SseParser.kt` (new), `FootballApiService.kt`, `CachingFootballApiService.kt`, `HttpClientFactory.kt`, `NetworkConfig.kt`, their tests in `core-network/src/commonTest` and `androidUnitTest`.

## Read first

`../contract.md`, `../fixtures/`, ST00's answer 3, `FootballApiService.kt` (`guarded`, `decode`, `toError`, `errorKindFor`), `HttpClientFactory.kt` (the `Logging` plugin is at `LogLevel.BODY`; the M01 spike showed it delays the request by about 1 s and logs the whole answer after the stream ends, though lines still arrive live), `NetworkConfig.kt`, `core-model/.../Chat.kt`.

## Design (follow it)

`core-model` `ChatStream.kt`:

```kotlin
sealed interface ChatStreamEvent {
    data class Delta(val text: String) : ChatStreamEvent
    data class Reset(val reason: ResetReason) : ChatStreamEvent
    data class Done(val response: ChatResponse) : ChatStreamEvent
    data class Failed(val error: NetworkResult.Error) : ChatStreamEvent
    data object NotSupported : ChatStreamEvent
}
enum class ResetReason { TOOL_CALL, GROUNDING, OTHER }
```

- `SseParser` (commonMain, pure): `feed(line: String): SseEvent?` and `end(): SseEvent?`. Handles `\r\n`, multiple `data:` lines (joined with `\n`), comment lines, `id:` and `retry:`; unknown event names are returned so the caller can skip them.
- `FootballApiService.chatStream(request: ChatRequest): Flow<ChatStreamEvent>` using `client.preparePost("$base/assistant/chat/stream") { ... header(Accept, "text/event-stream"); timeout { requestTimeoutMillis = config.chatStreamTimeoutMs; socketTimeoutMillis = config.timeoutMs } }.execute { ... bodyAsChannel().readUTF8Line() ... }` inside `flow { }`.
  - Non-2xx: 404 → `NotSupported`; otherwise `Failed(response.toError())`, the same error `chat()` gives.
  - `delta` → `Delta`, `reset` → `Reset` (unknown reason → `OTHER`), `done` → `Done` (decode `ChatResponse` with the client's JSON settings), `error` → `Failed(NetworkResult.Error(message = detail, code = 503, kind = ErrorKind.SERVER_BUSY))`, unknown event → skipped.
  - Stream ends without `done` or `error` → `Failed(... kind = ErrorKind.OFFLINE)`. Connection exceptions → `Failed(... OFFLINE)` as `guarded` does; `CancellationException` is rethrown.
  - Nothing is emitted after a terminal event.
- `NetworkConfig.chatStreamTimeoutMs: Long = 90_000L` (an answer with two tool rounds on a cold server can pass 30 s).
- `HttpClientFactory`: extend the `Logging` filter so `/assistant/chat/stream` is not logged (BODY logging delays the request by about 1 s and writes the whole answer to logcat after the stream ends, which breaks I9; see docs/reports/assistant-streaming-spike-android.md).
- `CachingFootballApiService.chatStream` delegates; chat is never cached.
- The stream request is never retried (`installGetRetry` only retries GET; keep it so).

## Tests to write first

- `core-network/src/commonTest/.../SseParserTest.kt`: framing cases, CRLF, multi-line data, comments, unknown events, `end()` with a half event.
- `core-network/src/androidUnitTest/.../ChatStreamFixturesTest.kt`: for each file in `../../docs/plans/assistant-streaming/fixtures/` (read with `java.io.File`, path relative to the module), serve it from Ktor `MockEngine` as the body and assert the emitted events: `answer.sse` → three `Delta`s and `Done` with signature and questions left; `tool_reset.sse` and `grounding_reset.sse` → the right `Reset` reasons; `refusal.sse` → `Done` with `model == "safety"` and null signature; `router.sse`; `error.sse` → `Failed` with `SERVER_BUSY`; `truncated.sse` → `Failed` with `OFFLINE`.
- Same file: 404 → `NotSupported`; 429 with the backend's JSON body → `Failed` with `REJECTED` and code 429 (same as `chat()`); 503 → `Failed` with `SERVER_BUSY`; an `IOException` from the engine → `Failed(OFFLINE)`; cancelling the collector stops reading.
- `HttpClientFactory` test (or `BearerAuthTest`-style): the stream URL is filtered out of logging; `/assistant/chat` still is not filtered.
- `CachingFootballApiServiceTest`: `chatStream` delegates and caches nothing.

## Verify by hand

With the backend from ST06 running if it exists yet (otherwise skip and say so): a throwaway unit test prints events with timestamps against `http://10.0.2.2:8000`. Not committed.

## Docs to update

`frontend/README.md` (network section).

## Reviewer checklist

- [ ] Every fixture file has a test that reads the real file, not a copy.
- [ ] Pre-stream errors map exactly as `chat()` maps them (same `kind`, `code`, `message`).
- [ ] The stream URL is excluded from BODY logging.
- [ ] `CancellationException` rethrown; no emission after a terminal event.

## How to work

This step is split into small GitHub issues (label `streaming`; see [`../tracker.md`](../tracker.md) for which ones). Each issue sets the branch, the files you may change, the acceptance criteria and the verification. Work one issue at a time with the prompts in [`../worker-prompts.md`](../worker-prompts.md): start, review by a different model, send changes back, merge. This file is the design reference for those issues.

Never: skip, delete, weaken or mark as expected-failure an existing test to get green; change [`../contract.md`](../contract.md) or the fixtures (stop and raise it instead); touch files outside the issue's list; edit `../tracker.md` or write status updates (GitHub tracks status); leave a `TODO` without a linked issue; commit commented-out code; log the user's question or answer text.

## Kotlin rules (from `.claude/CLAUDE.md`; apply to every file you write)

- Work in `frontend/`. MVVM: one ViewModel per screen, UI state in `StateFlow`, Composables stateless (state in, events out).
- Network calls go through a repository interface; the ViewModel never calls the API.
- TDD is required for ViewModels and repositories: the test is written and seen failing before the code.
- Prefer `val`; immutable data classes. No nullable type without a reason in its KDoc. Sealed types over nullable returns. `when` is exhaustive.
- Coroutines scoped to the ViewModel; no `GlobalScope`. Cancellation (`CancellationException`) is always rethrown.
- No hardcoded user-facing text: strings go in the module's `composeResources/values/strings.xml` (ADR 010). Content descriptions on every interactive element.
- Every Composable has a `@Preview` in the module's `androidMain` previews file.
- No file over 400 lines, no function over 40 lines. KDoc on every public class and function.
- Tests use JUnit 5, MockK, Turbine and `kotlinx-coroutines-test` (already in the catalogue). No new dependency without an ADR; this feature needs none (Ktor 2.3.13 reads the stream with `bodyAsChannel()`).
- Conventional Commits with scope `frontend`.

## Commands that must pass (from `frontend/`)

```bash
./gradlew spotlessCheck detekt --no-daemon
./gradlew testDebugUnitTest --no-daemon
./gradlew assembleDebug --no-daemon
```

While fixing a failure, re-run only the failing module's tests (for example `./gradlew :feature-assistant:testDebugUnitTest --tests '*AssistantViewModelTest*'`), then the full list once at the end.
