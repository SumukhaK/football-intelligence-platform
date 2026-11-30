# ST09: Repository and ViewModel

Issues: [#191 M04](https://github.com/SumukhaK/football-intelligence-platform/issues/191), [#192 M05](https://github.com/SumukhaK/football-intelligence-platform/issues/192)

**Needs:** ST08 · **Effort:** 1–1.5 days · **Lane:** Android

## Goal

The assistant ViewModel shows the answer as it arrives, keeps every rule of today's chat (memory, budget, errors, unavailable state), and falls back to the old endpoint when the server has no stream.

Done when: every behaviour in *Tests to write first* passes; the existing `AssistantViewModelTest` cases pass unchanged against the streaming path (adapted only in how the fake repository answers).

## Files you own

`feature-assistant/.../repository/AssistantRepository.kt`, `AssistantViewModel.kt`, `ChatMemory.kt`, `core-model/.../Chat.kt` (`ChatMessage` only), `feature-assistant/src/androidUnitTest/.../AssistantViewModelTest.kt`, `feature-assistant/src/commonTest/.../AssistantRepositoryTest.kt`, `ChatMemoryTest.kt`, the module's DI file.

## Read first

`../contract.md` section 6, `AssistantViewModel.kt` (all of it), `AssistantRepository.kt`, `ChatMemory.kt` (`historyWindow` drops answers without a signature), `AssistantViewModelTest.kt`.

## Design (follow it)

- `ChatMessage` gains `isStreaming: Boolean = false` (KDoc: true while the answer is still arriving).
- `AssistantRepository.chatStream(message, conversationId, history, favouriteTeam): Flow<ChatStreamEvent>`. `DefaultAssistantRepository` remembers a `NotSupported` for the life of the repository and from then on, and for that same question, calls `chat()` and turns its `NetworkResult` into `Done` or `Failed`. So the ViewModel only ever sees the stream shape.
- `AssistantViewModel.send` collects `chatStream` in `viewModelScope`:
  - On the first `Delta`, add an assistant `ChatMessage(isStreaming = true)`; append later deltas to it. Push UI updates at most every 50 ms (inject the interval for tests; the last text before `Done` is always shown).
  - `Reset`: remove the streaming bubble's text (keep the typing indicator).
  - `Done`: replace the streaming bubble (or add one, if no delta came) with the final message built exactly as today (`answer`, sources, `retrievalConfidence`, `signature`), `isStreaming = false`; update `questionsLeft`.
  - `Failed`: the same branches as today's `NetworkResult.Error` (503 → `Unavailable`; 429 `REJECTED` → `questionsLeft = 0`; otherwise an error message with its `errorKind`), replacing any streaming bubble so no partial answer stays.
  - `isSending` stays true until a terminal event or failure; `newChat()` still does nothing while sending.
  - Cancelling (the ViewModel cleared) cancels the collection, which closes the connection.
- `historyWindow` must skip messages with `isStreaming = true` (belt and braces: they have no signature either).

## Tests to write first

In `AssistantViewModelTest` (fake repository returning a `MutableSharedFlow` or `flowOf`, `UnconfinedTestDispatcher`, Turbine on `state`):
- deltas build up one bubble; `isSending` true until `Done`;
- `Done` replaces the bubble with the signed answer and sets `questionsLeft`;
- `Reset` clears the text; the next deltas start again;
- `Done` with no delta adds the answer (router and refusal cases);
- `Failed` 503 → `Unavailable`; `Failed` 429 `REJECTED` → `questionsLeft == 0` and an error bubble; `Failed(OFFLINE)` mid-answer → the partial bubble becomes the error message;
- the next question's history excludes a failed or partial answer and includes the signed one;
- `newChat()` while streaming does nothing; idle reset still works;
- UI updates are throttled but the full text is shown before `Done`.
In `AssistantRepositoryTest`: `NotSupported` falls back to `chat()` for this and later questions; `chat()` success → `Done`, error → `Failed`.

## Verify by hand

Run the app on the Pixel 6 Pro emulator against the local backend (ST06 merged) and against a backend with `ASSISTANT_STREAMING=false`; both answer. Record a short note of what you saw.

## Docs to update

`frontend/feature-assistant/README.md` if it exists.

## Reviewer checklist

- [ ] Tests were written first (Red evidence in the PR).
- [ ] No partial or unsigned answer can reach `historyWindow`.
- [ ] Every old ViewModel test still passes.
- [ ] Throttle is injected; tests use virtual time, no real delays.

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
