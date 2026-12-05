# ST10: Chat screen shows the answer as it arrives

Issues: [#193 M06](https://github.com/SumukhaK/football-intelligence-platform/issues/193), [#194 M07](https://github.com/SumukhaK/football-intelligence-platform/issues/194)

**Needs:** ST09 · **Effort:** 1–1.5 days · **Lane:** Android

## Goal

The chat screen renders the growing answer smoothly and accessibly.

Done when: the typing dots show only until the first word (and again after a reset); the bubble grows and the list follows it; TalkBack announces the answer once, when it is done; previews and strings are in place.

## Files you own

`feature-assistant/.../AssistantScreen.kt` (split into `AssistantMessageList.kt` if it would pass 400 lines; it is 316 today), `AnswerFormatting.kt`, `feature-assistant/src/androidMain/.../AssistantPreviews.kt`, `feature-assistant/src/commonMain/composeResources/values/strings.xml`, Compose UI tests if the module has them.

## Read first

`AssistantScreen.kt` (the `isSending` indicator and the `LaunchedEffect(messages.size)` scroll), `AnswerFormatting.kt` (`formatAnswer` shows an unmatched `**` as written), `AssistantPreviews.kt`, ADR 010.

## Design (follow it)

- Typing indicator: show while `isSending` and the last message is not a streaming assistant message with text.
- Scroll: key the scroll effect on both the message count and the last message's text length, and only follow when the user is already at the bottom (do not pull them down while they read older messages).
- Bold while streaming: `formatAnswer` already leaves an unmatched `**` as written; for a streaming message, hide a trailing unmatched `**` so it does not flash. Unit-test this in `AnswerFormattingTest`.
- Accessibility: the streaming bubble has a content description from `strings.xml` (for example "Assistant is answering"); set `liveRegion = Polite` only on the finished message, so TalkBack reads it once.
- New strings only in `composeResources/values/strings.xml`.
- Previews: a bubble mid-answer, a bubble after a reset (typing dots), and the finished answer.

## Tests to write first

- `AnswerFormattingTest`: a streaming message ending in an unmatched `**` hides it; a finished one shows it as today.
- A Compose UI test (or, if the module has none, a test of the state-to-UI helper you extract) for: typing dots before the first delta, no dots while text is arriving, dots after a reset.

## Verify by hand

On the Pixel 6 Pro emulator (never the Pixel 7 API 35 image, its networking is broken) against the local backend: ask a tool question and a follow-up; watch for reset flicker; turn TalkBack on and check it reads the answer once. Record a short screen capture for the PR (not in Firefox; use the emulator's recorder).

## Docs to update

None here; screenshots for the release notes go to ST11.

## Reviewer checklist

- [ ] No hardcoded user-facing text; content descriptions present.
- [ ] Every new Composable has a `@Preview`.
- [ ] The list does not jump when the user has scrolled up.
- [ ] Screen recording attached to the PR.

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
