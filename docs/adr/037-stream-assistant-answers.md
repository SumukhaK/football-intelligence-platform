# ADR 037 — Stream Assistant Answers

**Status:** Accepted (1 December 2026)

Extends ADR 027 (safety check), ADR 029 (sources logged, not shown), ADR 030
(chat memory and grounding of follow-ups), ADR 034 (stored question text) and
ADR 036 (daily token budgets). Keeps ADR 014 (versioned API) and ADR 018 (tool
calling) as they are.

## Context

The assistant writes the whole answer before the app shows anything. On
staging (v2.6.3) the first text appeared after p50 2,835 ms and p95 6,064 ms,
while the model's own time to its first token, streamed, was p50 486 ms and
p95 1,280 ms ([plan](../plans/assistant-streaming/plan.md)). Sending the
answer as it is written lets the user start reading sooner. The answer, and
every guardrail in front of it, must stay the same.

Two spikes checked every link before any code:
[backend](../reports/assistant-streaming-spike.md) (issue #175) and
[Android](../reports/assistant-streaming-spike-android.md) (issue #176).
Ollama and Workers AI both stream with tools, Cloud Run streams chunked
responses unbuffered, and Ktor 2.3.13 on Android reads each line as it
arrives. Two answers were "no": Cloud Run does not pass HTTP/1.1 client
disconnects to the container, and Starlette does not close a sync generator
when the client goes away.

## Decision

- **A separate endpoint.** `POST /v2/assistant/chat/stream` takes exactly the
  `ChatRequest` of `POST /v2/assistant/chat` and answers with server-sent
  events. It is mounted only under `/v2`, behind the same consent guard, in its
  own router file (ADR 014). `POST /v2/assistant/chat` is unchanged; evals,
  scripts and older app versions keep using it.
- **Everything that can fail runs first.** Sign-in, consent, validation, body
  size, rate limit, the history check (ADR 030), the safety check (ADR 027),
  the budget check (ADR 036), the season router (ADR 021) and retrieval all run
  before the response starts, so they keep their normal HTTP errors. Tool
  rounds (ADR 018) run before any text of the answer that uses them.
- **Four events**, each `event: <name>` and one line of compact JSON:
  `delta` (`{"text":"..."}`), `reset` (`{"reason":"tool_call"}` or
  `{"reason":"grounding"}`), `done` (the full `ChatResponse`) and `error`
  (`{"error":"Assistant not available","detail":"..."}`). A stream ends with
  exactly one `done` or `error`. A refusal or a router reply is one `delta`
  and then `done`. [`docs/api/assistant.md`](../api/assistant.md#post-v2assistantchatstream) holds
  the exact contract; the fixtures in
  [`docs/plans/assistant-streaming/fixtures/`](../plans/assistant-streaming/fixtures/)
  are its executable form.
- **The stream gate.** Between the model and the phone, text is held back until
  it is safe: a `[source: ...]` citation is held until it closes and is removed
  (ADR 029); on a follow-up, each number is held until it is complete and is
  checked against this turn's tool results (ADR 030). A failed check sends
  `reset` with reason `grounding` and runs the same single retry. Text sent
  before the model asks for a tool is withdrawn with `reset` reason
  `tool_call`. An invented number or a citation never reaches the screen.
- **Once, at `done`.** The answer is signed (ADR 030), charged to the budgets
  (ADR 036) and stored for an opted-in user (ADR 034) once, when `done` is
  built. Retries use ADR 024's retry helper (`call_with_retry` in
  `ai/shared/telemetry/retry.py`) with ADR 025 point 4 (retry at most once),
  and only before the first piece arrives;
  after that a broken model stream is an `error` event, never a silent retry.
- **Disconnect and the `stopped` outcome.** When the server learns the client
  has gone, it stops the model call, charges the tokens used so far (prompt
  tokens plus completion characters divided by 4 when the model reported
  nothing) and stores the question with a new outcome, `stopped`, added to ADR
  034's list (`answered`, `refused`, `strike`, `banned`). The stream generator
  is wrapped in an async generator that closes it, because Starlette does not
  (backend spike, question 5).
- **Cloud Run: disconnects are not seen (owner's choice, option A).** Over
  HTTP/1.1, Cloud Run does not tell the container that the client left. So on
  Cloud Run a cancelled stream runs to the end, bounded by `max_tokens` and the
  60 s request timeout, and is charged and stored as a normal answer. The
  disconnect duty holds locally and behind any proxy that passes disconnects.
  HTTP/2 end to end was rejected: it needs a new server dependency and
  deployment changes for a small saving.
- **`ASSISTANT_STREAMING`** (`assistant_streaming: bool = True`). When false the
  route is not registered, so it answers `404`, and the app falls back to
  `POST /v2/assistant/chat` for the rest of the session.
- **Ktor 2.3.13 is kept** with the Android engine; no OkHttp engine. The app
  filters the stream URL out of its `BODY` logging (it delays the request by
  about 1 s and writes the answer to logcat) and gives the stream its own
  request timeout, because the app's 30 s request timeout counts the whole
  stream (Android spike).

## Consequences

- The user reads sooner. Tool questions gain less than the 486 ms model figure,
  because the safety check, retrieval and tool rounds still come first; E01
  (#195) measures the real time to the first word.
- A `reset` costs the user a moment: text they started to read disappears and
  the waiting state shows again. It happens only when the model writes before
  calling a tool (not seen in either spike) or when a follow-up uses an
  ungrounded number.
- Question records gain the outcome `stopped`; readers of the `questions`
  collection must accept it. On Cloud Run it will not appear (see above).
- Telemetry contract 1.2.0 (minor): `assistant.answer` gains `ttft_ms` and
  `streamed`. That bump is issue C02 (#178).
- Workers AI streams tool-call arguments in pieces with more than one shape,
  so the adapter joins them by `index` before parsing.
- Contract 1.0.1 (#202) adds the Cloud Run exception to section 5, duty 4 and
  to review invariant I7.
- Contract 1.1.0 (#228) adds a `: keep-alive` comment after every 10 s without
  an event. A cold local model or a tool round with a retried model call can
  stay silent for over 30 s, the app's read timeout, and the app then showed
  "Can't reach the server" while the server went on to finish the answer.
- Two endpoints answer chat. They share the same pre-checks and services, so a
  guardrail added later must be added once, before the response starts.
