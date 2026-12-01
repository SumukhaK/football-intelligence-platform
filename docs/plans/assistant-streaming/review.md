# Reviewing a streaming step

The reviewer prompt (prompt 2 in [worker-prompts.md](worker-prompts.md)) applies this checklist to every streaming PR. The issue the PR closes names its step file under "Design reference".

## 1. Read

1. `.claude/CLAUDE.md` (sections 10, 12, 14, 16).
2. The issue the PR closes, and the step file it names, in full.
3. [contract.md](contract.md) and [tracker.md](tracker.md).
4. The PR: description, every commit, and the full diff.

## 2. Check the work against the step

- [ ] **Depends on:** every issue it depends on was closed before this PR branched.
- [ ] **Scope:** every changed file is in the issue's *Files you may change*. Anything else is either removed or explained and agreed.
- [ ] **Acceptance criteria:** each criterion in the issue is true, and you can point to the test or evidence that shows it.
- [ ] **Tests first:** the PR has a Red run that failed for the right reason, and the test commit comes before the code commit (or the PR explains why not).
- [ ] **Every listed test exists:** go down the issue's *Tests to write first* and find each one by name. A missing one is a finding.
- [ ] **Design followed:** class names, signatures, event names and file names match the step. A deviation needs a reason in the PR.
- [ ] **Step checklist:** every box in the step's *Reviewer checklist* is truly met, not just ticked.
- [ ] **Docs:** the docs the issue lists are updated; `tracker.md`, `contract.md` and `fixtures/` are untouched.

## 3. Run it yourself

Check out the PR branch in a clean clone and run the issue's *Verification* commands. Then run the cross-lane contract tests, whichever exist yet:

```bash
cd ai && uv run pytest tests/backend/test_assistant_stream_endpoint.py tests/evaluation/test_stream_client.py -q
cd frontend && ./gradlew :core-network:testDebugUnitTest --tests '*ChatStreamFixturesTest*' --no-daemon
```

Do the issue's manual check if you can run it; otherwise say so.

## 4. Invariants (none may break, in any step)

| # | Invariant |
|---|---|
| I1 | No answer text leaves the server before the history check, safety check, budget check, season router, and retrieval with its relevance cut-off have finished. |
| I2 | Text from a reply that turns into a tool call is followed by a `reset` before the tool runs. |
| I3 | On a follow-up, no number that no tool returned this turn appears in any `delta`. |
| I4 | No `[source: ...]` citation appears in any `delta` or in `done.answer`. |
| I5 | The `delta` texts since the last `reset`, joined, equal `done.answer` apart from leading and trailing whitespace. |
| I6 | Per question: budget charged once, signature only on `done`, question stored once. |
| I7 | A client disconnect (locally, and behind any proxy that passes disconnects; on Cloud Run see ADR 037) stops the model call, runs the `finally`, charges what was used and stores `stopped`. |
| I8 | `POST /v2/assistant/chat` and everything under `/v1` behave exactly as before. The stream route exists only under `/v2`, with the consent guard. |
| I9 | No question or answer text in any log line, span or metric. |
| I10 | The app never sends a partial or unsigned answer back as history, and keeps Send and New chat disabled until the stream ends. |
| I11 | Every event name, field, header and status code matches [contract.md](contract.md) and the [fixtures](fixtures/). |
| I12 | Old app builds still work against the new backend; the new app still works against a backend with streaming off. |

## 5. Code quality

- [ ] CLAUDE.md limits: files under 400 lines, functions under 40, docstrings or KDoc, types on every signature.
- [ ] No placeholder code, no commented-out code, no `TODO` without an issue, no new dependency without an ADR.
- [ ] Errors to clients use `{"error": ..., "detail": ...}`; provider error text never reaches the client.
- [ ] Tests are deterministic: injected clocks, sleeps and throttles; no network; no real model in unit tests.
- [ ] Kotlin: strings in `composeResources`, content descriptions, a `@Preview` per Composable, `CancellationException` rethrown.

## 6. Finish

Write the review in the format prompt 2 sets: worker fixes, then "For the owner", then exactly one `VERDICT:` block. Never merge from the review; merging is prompt 4, and never into `main`.
