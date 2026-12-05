# Assistant streaming: end-to-end check and staging

**Date:** 4 December 2026 · **Issue:** [#195 E01](https://github.com/SumukhaK/football-intelligence-platform/issues/195) · **Design:** [ST11](../plans/assistant-streaming/steps/ST11-end-to-end-and-release.md) · **Contract:** [assistant API 1.0.1](../api/assistant.md)

This report checks that the streaming app and backend work together, first against a local backend and then on staging, and measures how soon the first word now appears. Everything ran from `develop` at `4229907` (all streaming issues merged). Nothing was deployed to production.

## Summary

- The app shows its typing indicator (the kick-off ring it uses for typing dots), then the words as the model writes them, then the finished answer, locally and on staging.
- On staging, the first word now arrives after **p50 1,846 ms** (12 answers), against **2,835 ms** for the whole answer on v2.6.3 (7 answers). p95 did not improve in this small sample: **11,228 ms** against 6,064 ms, set by one tool answer that waited 11.2 s for the model. Questions that need no tool get their first word after p50 1,312 ms and p95 1,475 ms.
- Locally, 9 of 10 checks pass. On staging, 1, 2, 5 and 9 pass, 7 behaves as designed for Cloud Run, 3, 4, 6 and 8 weren't repeated (same code; reasons in the table), and 10 (TalkBack) wasn't done anywhere: the emulator has no sound.
- Two new findings (see [Findings](#findings)): a slow tool answer locally hit the app's 30 s read timeout before the first word arrived, and the streaming bubble's screen-reader label did not show up in a UI dump, which must be checked on a real phone before the release.
- Update for the v2.7.0 release: the read timeout is fixed by keep-alive comments (#228, PR 234), and the TalkBack label fix (PR 235) is covered by unit tests; the real-phone TalkBack check (#230) was closed as out of scope.

## Setup

| | Local | Staging |
|---|---|---|
| Phone | Pixel 6 Pro emulator (Android 15), `local` debug build | Same emulator, `staging` debug build |
| Backend | `develop` on this PC with the hosted settings on: sign-in, the safety check, budgets, JSON logs | `football-api-staging`, revision `00007` (image `4229907`), asia-south1 |
| Model | Cloudflare Workers AI, `gemma-4-26b-a4b-it` with its Workers AI index | Same |
| Accounts | Local test accounts | Two new staging test accounts |

The local backend used Workers AI rather than Ollama so that both runs use the same model; on this PC the local model runs on the CPU and takes 9 to 21 s for an answer. Ollama streaming is covered by its own tests and by the [streaming eval report](assistant-streaming-evals.md).

## The ten checks

| # | Check | Local | Staging |
|---|---|---|---|
| 1 | A question with no tools: words appear before the answer finishes | **Pass.** Dots, then words; `ttft_ms` 1,188 of 3,531 ms | **Pass.** Same in the app; see the timings below |
| 2 | A prediction question: dots, then the answer; note any reset | **Pass.** Two tools ran (`team_matches`, `predict_match`), then the words; `ttft_ms` 1,265 of 2,875 ms, no reset | **Pass.** "What does the model predict for Tottenham vs Arsenal?": the typing indicator (the kick-off ring, as locally), then the words, then the pick with both chances and "About 9 questions left today" |
| 3 | A follow-up: answer streams, history works next time | **Pass.** "they" resolved to the favourite team; `history_turns` 4; one grounding retry happened before the first word, as the contract says | Not repeated in the app: history is the same code as locally |
| 4 | A harmful question: one-piece refusal, strike counted | **Pass.** The refusal arrived whole, and `guardrail.event` logged a strike (`S1`) | Not repeated: same code, and a strike on a staging account counts toward its ban |
| 5 | Budget used up: 429 message, no stream | **Pass.** With a 1-token budget the stream route answered `429` and the app showed the daily-limit message | **Pass.** The first test account used up its budget after 14 questions, and the app said so |
| 6 | Airplane mode mid-answer: offline error, next question works | **Pass.** The bubble became "Can't reach the server…", and the next question was answered | Not repeated: the app side doesn't depend on the server |
| 7 | Leave the screen mid-answer: outcome `stopped`, tokens charged | **Pass.** The stored question record (account opted in) shows outcome `stopped`; the charge is covered by the service tests | **As designed for Cloud Run.** Closing the stream after the first word left a normal `assistant.answer` record (`ttft_ms` 868, 2,011 ms): Cloud Run doesn't tell the server, so the answer runs to the end and is charged in full ([ADR 037](../adr/037-stream-assistant-answers.md)) |
| 8 | Backend with `ASSISTANT_STREAMING=false`: app still answers | **Pass.** The stream route answered `404` and the app fell back to `POST /v2/assistant/chat` (200) | Not repeated: staging runs with streaming on |
| 9 | The last release app (v2.6.3) against the new backend | **Pass.** It called `POST /v2/assistant/chat` and answered | **Pass.** The v2.6.3 staging build answered "Who wins Chelsea v Fulham?"; the log shows `streamed: false` |
| 10 | TalkBack reads the answer once | **Not done.** The emulator has no sound. A UI dump during and after an answer did not show the "Assistant is answering" label (finding 3, #230), so this needs a real phone with TalkBack before the release | Not done, same reason |

Screenshots were taken for every check and kept off the repository because they show test accounts.

## Time to the first word on staging

Measured on 4 December 2026 between 05:48 and 05:50 UTC: 12 questions sent one after another to `POST /v2/assistant/chat/stream`, six with no tool and six match predictions. The numbers are `ttft_ms` and `duration_ms` from the server's `assistant.answer` log records (telemetry 1.2.0), so they leave out the phone's network.

| Path | Answers | First word p50 / p95 | Whole answer p50 / p95 |
|---|---:|---:|---:|
| `model` (no tool) | 6 | 1,312 / 1,475 ms | 2,627 / 3,637 ms |
| `model_with_tools` | 6 | 2,741 / 11,228 ms | 3,770 / 12,216 ms |
| All | 12 | **1,846 / 11,228 ms** | 3,368 / 12,216 ms |
| v2.6.3, before streaming | 7 | — | 2,835 / 6,064 ms |

p95 uses the nearest rank, the ceil(0.95 × n)-th value in order, so with 6 or 12 answers it is the slowest one; v2.6.3's 6,064 ms is likewise the slowest of its 7. One tool question took two tool rounds and one waited 11.2 s for the model, which sets the p95 of the tool path and of all answers. Without it, the slowest first word was 3,644 ms.

The 12 `ttft_ms` values in order: 1,095, 1,292, 1,303, 1,320, 1,443, 1,475 (no tool) and 2,218, 2,335, 2,604, 2,878, 3,644, 11,228 (tool), all in ms. The tool answers happen to be the six slowest.

The whole-answer p50 is higher than v2.6.3's (3,368 against 2,835 ms). The samples are small and differently mixed (half of these 12 are tool questions), and a streamed answer also passes its numbers and citations through the hold-back check, so this is not read as a real slowdown; a larger sample after release will tell. The `router` path had no answers in this sample: its replies are fixed text and come in one piece. The sample is small; read the numbers as a direction, not a benchmark.

What changed for the user: before, nothing showed until the whole answer was ready (p50 2.8 s). A slow model call is still slow: streaming can't make the first word arrive before the model writes it. Now the first words show after about 1.3 s for a plain question and 2.7 s for a prediction, and the rest follows as it is written. The first word still waits for the safety check, retrieval and any tool calls (contract section 5, duty 1), so a tool question gains less.

## Findings

1. **A slow tool answer can hit the app's 30 s read timeout.** While recording the demo, one local question needed a tool round and the model call timed out and retried; the first word was 31.5 s away, the app's read timeout (`NetworkConfig.timeoutMs`, 30 s) fired first, and the bubble showed "Can't reach the server". The non-streamed `chat()` call has the same limit, so this is not new, but streaming makes it visible. Fix options: the server sends an SSE comment line every 10 s or so before the first word (the contract already tells clients to ignore comments), or the stream gets its own longer read timeout. Filed as [#228](https://github.com/SumukhaK/football-intelligence-platform/issues/228).
2. **"About 1 questions left today".** The budget line doesn't handle one question; it should say "About 1 question left today". Included in #228.
3. **The streaming bubble's screen-reader label was not seen.** `AssistantScreen.kt` sets the description "Assistant is answering" while an answer streams, but UI dumps taken 1.8 s and 7.8 s after sending a long question showed no node with that label. The cause is unknown: the dump may have missed the moment, or the label may not reach the accessibility tree. It must be checked on a real phone with TalkBack before the release: [#230](https://github.com/SumukhaK/football-intelligence-platform/issues/230).
4. **The chat scroll is fine.** During the checks the list seemed not to follow a new question. It came from my test script pressing Back when no keyboard was open; with the script fixed, the list followed every question, so no change was made.

## Staging run

Staging was restored from its pause for this check and paused again afterwards, following the pause-and-restore runbook:

1. Local backup first (`backup/2026-12-04_11-03-02` outside the repository, with checksums): the three container images, the Cloud Run, IAM and monitoring settings, the Firestore `staging_*` collections, secret names and versions (no values), and a git bundle.
2. Built image `4229907` with Cloud Build and deployed it as revision `00007`, with the same settings and budgets as v2.6.3 (`ASSISTANT_DAILY_TOKENS_PER_USER=30000`, `ASSISTANT_DAILY_TOKENS_TOTAL=900000`) and streaming on.
3. Reopened the service, turned the seven alert policies on, and made two test accounts.
4. Ran the checks above.
5. Deleted the oldest image (`3ce75b4d`, kept in the local backup), made both services private and internal-only again, and turned the seven alerts off.

## Verification

Both lanes' full command lists passed once on `develop` at `4229907`; the output is in the pull request.

## Not covered

- TalkBack (check 10), which needs a real phone.
- Ollama end to end in the app, for the reason under [Setup](#setup).
- A larger staging sample: staging is private and has no real users.
