# API: The assistant

Part of the [API reference](../api.md). Paths are under `/v2` unless a section says otherwise; `/v1` keeps the frozen v1.0.0 contract (ADR 014).

## POST /assistant/chat

Retrieval-augmented answers about the project's data and models. Returns 503
when the assistant is turned off, its vector store is missing, or its model
provider is unreachable, out of quota or too slow. Predictions keep working.

`ASSISTANT_PROVIDER` chooses who answers (ADR 025): `ollama` (the default),
`workers_ai` (Cloudflare Workers AI, using `WORKERS_AI_ACCOUNT_ID`,
`WORKERS_AI_API_TOKEN`, `WORKERS_AI_CHAT_MODEL` and `WORKERS_AI_EMBED_MODEL`)
or `off`. `model` in the response names the chat model that wrote the answer.
`sources` is always empty and the answer carries no `[source: ...]` markers:
the model still cites, but the server logs its sources and citations in
`assistant.answer` instead of sending them (ADR 029).

**Chat memory (ADR 030).** To ask a follow-up, send the chat so far:

```json
{
  "message": "And the draw?",
  "conversation_id": "a1b2c3d4e5f6",
  "history": [
    {"role": "user", "content": "Who wins Everton v Chelsea?"},
    {"role": "assistant", "content": "Everton are slight favourites at 41%.",
     "signature": "<the signature that answer came with>"}
  ]
}
```

- `conversation_id` (8–64 letters, digits, `_` or `-`) is made by the app and
  is needed whenever `history` is sent. Every answer to a request with one
  carries a `signature`.
- `history` holds at most 8 messages, oldest first, each at most 1,500
  characters. Every `assistant` item must carry the `signature` its answer
  came with, signed for this user and conversation.
- If any signature is missing or wrong, the whole history is ignored, and the
  question is answered on its own; this is logged as a `guardrail.event` with
  kind `history`. History over 1,200 tokens (about 4,800 characters) is trimmed,
  oldest first, never rejected.
- The safety check reads the user's earlier questions with the new one; only the
  new one can add a strike. Numbers in the answer always come from tools called
  for this question, never from the history.
- Without `conversation_id` and `history`, the endpoint behaves as before.

**Favourite team (ADR 031).** `"favourite_team": {"team": "Man United", "competition": "Premier League"}` tells the assistant who "we" and "my team" are. Each field is at most 60 characters of letters, digits, spaces and `.'&()-`. The team is added to the question for the model and the season router, but not to the safety check or the history.

For a match prediction, its SHAP explanation or a league's upcoming fixtures,
the assistant calls tools that run the same services as `/v2/predict`,
`/v2/explain` and `/v2/fixtures`, so it quotes the latest model's numbers
(ADR 018). The chat model must support tool calling.

It can also answer season questions through internal tools: a team's results
and next meetings, and the league table on any date of a season in the data,
projected with the goals model when the date is still ahead (ADR 021). A
rule-based router reads each question first. Questions about individual
players or seasons that have not started get a fixed reply without calling
the model; those responses have `"model": "router"`, `"sources": []` and
`"confidence": 0.0`.

With `ASSISTANT_SAFETY=true` (required on Cloud Run when the assistant is on),
Llama Guard 3 checks every question before anything else (ADR 027). A harmful
question gets a fixed refusal with `"model": "safety"`, `"sources": []` and
`"confidence": 0.0`, and adds a strike to the signed-in user; the answer says
how many strikes they have. The third strike bans the account and ends its
sessions, so the next request gets `403 Account blocked`. Swearing about
football is not harmful. If the safety model can't be reached, chat returns
`503` and no strike is added.

**Daily token budgets (ADR 036).** With `ASSISTANT_DAILY_TOKENS_PER_USER` and
`ASSISTANT_DAILY_TOKENS_TOTAL` set (both required on Cloud Run when the
assistant is on), a signed-in user's question starts only if both today's
budgets still cover a typical answer (`ASSISTANT_TOKENS_PER_ANSWER`, default
3,000 tokens). The answer's actual prompt and completion tokens are charged
afterwards; refusals and router replies are free. Budgets reset at midnight UTC.
Answers then carry `"questions_left"` (about how many typical answers still
fit) and `"resets_at"`; both are `null` when no budget applies. A question that
no longer fits gets:

```json
{"error": "Daily limit reached", "detail": "You've used today's questions. Come back after midnight UTC."}
```

with status `429`. When the shared budget is used up, the detail says so and
that predictions still work.

## POST /v2/assistant/chat/stream

Not live until B10 (#187); until then the server answers 404 and the app uses `POST /v2/assistant/chat`.

The same answer as `POST /v2/assistant/chat`, sent as it is written (ADR 037).
This section is the contract both the server and the app build to (contract
version 1.1.0). The files in
[`docs/plans/assistant-streaming/fixtures/`](../plans/assistant-streaming/fixtures/)
are its executable form.

**On Cloud Run (ADR 037).** Cloud Run does not tell the server that a client
disconnected over HTTP/1.1, so there duty 4 of section 5 does not apply: a
cancelled stream runs to the end, bounded by the model's token limit and the
request timeout, and is charged and stored as a normal answer. Clients see no
difference.

### 1. Endpoint

| Item | Value |
|---|---|
| Method and path | `POST /v2/assistant/chat/stream` |
| Mounted | Only under `/v2`, with the same consent guard as the other `/v2` data routes. Never under `/v1` or without a prefix (ADR 014). It needs its own router file, because `routers/assistant.py` is also mounted under `/v1`. |
| Request body | Exactly `ChatRequest` from `ai/backend/app/schemas/assistant.py`. No new fields. |
| Request headers | `Authorization: Bearer <token>` as today (optional when accounts are off). `Accept: text/event-stream` is sent by the app but not required. |
| Turned off | Setting `assistant_streaming: bool = True` (env `ASSISTANT_STREAMING`). When false the route is not registered, so the server answers `404`. The app treats `404` as "use `POST /v2/assistant/chat` instead". |

### 2. Errors before the stream starts

Everything that can fail before the first event is a normal HTTP error with the usual `{"error": "...", "detail": "..."}` body and the same status as `POST /v2/assistant/chat` gives today: `401`/`403` from sign-in and consent, `422` from validation, `413` from the body limit, `429` from the rate limiter or the daily budget (ADR 036), `503` when the assistant is not loaded. The safety check, the history check and the budget check all run before the response starts, so they can still return these codes.

### 3. The stream

Status `200`. Headers:

```
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
X-Request-ID: <as for every response>
```

Framing follows the server-sent events format. Every event is exactly two lines and a blank line:

```
event: <name>
data: <one line of compact JSON>

```

- Lines end with `\n`. JSON is compact (no spaces after `,` or `:`), UTF-8, not ASCII-escaped. In Python: `json.dumps(payload, separators=(",", ":"), ensure_ascii=False)`; for `done`, `ChatResponse.model_dump_json()`.
- Since 1.1.0 the server sends the comment line `: keep-alive` and a blank line after every 10 s with no event, so a client's read timeout and idle proxies do not close a stream whose model is still thinking (#228). It sends no `id:` and no `retry:`. Clients must ignore comment lines (starting with `:`), `id:` and `retry:` lines, and events with unknown names, so the server can add more of them later as a minor version.
- A stream ends with exactly one terminal event, `done` or `error`, and then the server closes it. A stream that closes without a terminal event is a network failure for the client.

### 4. Events

| Event | Data | Rules |
|---|---|---|
| `delta` | `{"text":"..."}` | `text` is never empty. It has already passed the stream gate: no `[source: ...]` citation, and on a follow-up no number that no tool returned this turn. Append it to the text shown since the last `reset`. |
| `reset` | `{"reason":"tool_call"}` or `{"reason":"grounding"}` | Throw away all text shown since the start or the last `reset`, and show the waiting state again. `tool_call`: the model decided to call a tool after starting to write. `grounding`: a follow-up answer used a number no tool returned (ADR 030) and is being asked again. Clients must treat an unknown `reason` like any other reset. |
| `done` | The full `ChatResponse` JSON, exactly what `POST /v2/assistant/chat` would return: `answer`, `sources` (always `[]`, ADR 029), `confidence`, `model`, `retrieved_count`, `signature`, `questions_left`, `resets_at` | Terminal. `answer` is the text the app keeps, shows and later sends back as history with `signature`. It equals the `delta` texts since the last `reset` joined together, apart from leading and trailing whitespace. |
| `error` | `{"error":"Assistant not available","detail":"The assistant could not answer just now. Try again."}` | Terminal. The model failed after the stream started. The app shows the same message it shows for a `503` today. |

A refused question (safety, ADR 027) and a fixed router reply (ADR 021) are sent as one `delta` holding the whole text, then `done` (with `model` `safety` or `router`).

### 5. Server duties that clients rely on

1. No `delta` is sent before the history check, the safety check, the budget check, the season router and retrieval with its relevance cut-off have finished.
2. Tool calls run before any `delta` of the answer that uses them. If text was sent before the model asked for a tool, a `reset` comes first.
3. The answer is signed, charged to the budget and stored for an opted-in user (ADR 034) once, when `done` is built.
4. If the client disconnects (locally, and behind any proxy that passes disconnects; on Cloud Run see ADR 037), the server stops the model call, charges the tokens used so far (prompt tokens plus completion characters divided by 4 when the model reported nothing) and stores the question with outcome `stopped`.
5. `assistant.answer` gains `ttft_ms` (milliseconds from the request to the first `delta`, null when none was sent) and `streamed` (bool). This is telemetry contract 1.2.0 (minor).

### 6. Client duties

1. Show the waiting state until the first `delta`, and again after a `reset`.
2. Never keep text from a stream without a `done`: on `error`, a dropped connection or cancel, replace the partial bubble with the error message.
3. Never send a partial or unsigned answer back as history (the existing `historyWindow` rule).
4. Keep New chat and Send disabled until a terminal event arrives or the stream fails.
5. On `404` from the stream route, call `POST /v2/assistant/chat` for this and later questions in the session.
6. Do not retry a failed stream automatically. It is a POST.

### Example

A first question answered in three pieces (`fixtures/answer.sse`):

```text
event: delta
data: {"text":"Arsenal are favourites"}

event: delta
data: {"text":" against Chelsea,"}

event: delta
data: {"text":" with a 47% chance to win."}

event: done
data: {"answer":"Arsenal are favourites against Chelsea, with a 47% chance to win.","sources":[],"confidence":0.82,"model":"qwen2.5:7b-instruct","retrieved_count":3,"signature":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","questions_left":12,"resets_at":"2026-11-26T00:00:00Z"}
```
