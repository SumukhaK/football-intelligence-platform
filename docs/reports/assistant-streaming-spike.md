# Assistant streaming spike: backend

Issue [#175](https://github.com/SumukhaK/football-intelligence-platform/issues/175) (B01), design reference [ST00](../plans/assistant-streaming/steps/ST00-spike.md). Run on the owner's PC on 1 December 2026. Question 3 (Ktor on Android) is issue #176 and has its own report.

## Summary

| # | Question | Answer | Effect on later issues |
|---|---|---|---|
| 1 | Ollama streams with tools | **Yes.** The tool call arrives whole in one chunk; no text came before it; the last chunk has both token counts. | None. B03 as planned. |
| 2 | Workers AI streams with tools | **Yes.** OpenAI-style `delta.tool_calls` pieces; `usage` with `neurons` is in the last event. First text piece after the tool round in 0.5 to 0.7 s (one outlier 9.6 s). | B04: tool-call pieces come in two shapes, so join them by `index` (details below). |
| 4 | Cloud Run streams unbuffered | **Yes** for streaming. Staging's request timeout is **60 s**. **But** Google says client disconnects are not passed to the container over HTTP/1.1. | Contract section 5 duty 4 cannot be met on Cloud Run as written. C01 (ADR 037) must decide; see the fallback. |
| 5 | `finally` runs on disconnect (sync generator) | **No.** Starlette stops pulling the generator but never closes it. | Fallback: wrap the sync generator in an async generator that closes it. B09 and B10 must use it. |

No new dependency is needed. Two points need ADR 037 (C01) to say something before the lanes start: the Cloud Run disconnect gap (question 4) and the closing wrapper (question 5). The contract text itself only changes if the owner picks the HTTP/2 option below.

## 1. Ollama, local model

Setup: `qwen2.5:7b-instruct` on CPU (this PC's GPU was not found by Ollama 0.40.19), the real `SYSTEM_PROMPT` through `build_messages`, the three tool schemas from `AssistantTools._api_tools()`, five eval-style questions ("What does the model predict for Arsenal vs Chelsea in the Premier League?", and the same for Bayern Munich vs Dortmund, Real Madrid vs Barcelona, Inter vs Milan, Paris SG vs Marseille). Round two sent a fixed `predict_match` result back as the tool message.

Command: `cd ai && PYTHONPATH=. .venv/Scripts/python spike_models.py ollama` (script in the appendix). First question's output, trimmed: `round1: chunks 2, calls [[1, "predict_match", {"home_team": "Arsenal", "away_team": "Chelsea", "competition": "Premier League"}]], text_before_call false, prompt_eval_count 1038, eval_count 37, total_s 180.97` (the first call loads the model) and `round2: chunks 67, first_text_s 1.34, prompt_eval_count 1131, eval_count 67, total_s 10.03`.

| Question | Round 1 chunks | Tool call in chunk | Text before call | Round 1 s | Round 2 first text s | Round 2 s | Counts in last chunk |
|---|---|---|---|---|---|---|---|
| Arsenal v Chelsea | 2 | 1 | no | 181.0 (cold) | 1.34 | 10.0 | yes |
| Bayern v Dortmund | 2 | 1 | no | 6.3 | 1.49 | 10.4 | yes |
| Real Madrid v Barcelona | 2 | 1 | no | 5.3 | 1.34 | 8.5 | yes |
| Inter v Milan | 2 | 1 | no | 5.2 | 1.30 | 9.8 | yes |
| Paris SG v Marseille | 2 | 1 | no | 5.5 | 1.33 | 8.7 | yes |

- **Do tool calls arrive in a chunk?** Yes, whole: name and full arguments in one chunk, then a final `done` chunk. Ollama does not stream the call piece by piece.
- **Text before a tool call?** Not in these five. The stream gate's `reset` with reason `tool_call` stays, because a different question or model may still do it; B03 tests should cover it with a fake.
- **Token counts?** Yes. `prompt_eval_count` and `eval_count` are on the last chunk (`done: true`) in every round.

## 2. Workers AI, hosted model

Setup: `@cf/google/gemma-4-26b-a4b-it`, `chat_template_kwargs.enable_thinking=false`, `"stream": true`, `"stream_options": {"include_usage": true}`, the same messages, tools and questions as question 1. Token and account ID were read from `ai/.env` through `Settings`, never printed.

Command: `cd ai && PYTHONPATH=. .venv/Scripts/python spike_models.py workers`. Output, trimmed:

```
round1: content_type text/event-stream, events 6, text_before_call false, tool_call_pieces [[2, {"id": "call_85e3…", "index": 0, "type": "function", "function": {"name": "predict_match", "arguments": ""}}],
                    [3, {"id": null, "index": 0, "type": "function", "function": {"name": null, "arguments": "{\"away_team\": \"Chelsea\", …}"}}]],
  last_event {"choices":[{"index":0,"delta":{},"finish_reason":"tool_calls"}],"usage":{"prompt_tokens":1047,"completion_tokens":32,…,"neurons":10.39}}
round2: events 58, text_chars 193, first_text_s 0.69, usage {"prompt_tokens":1132,"completion_tokens":59,…,"neurons":11.9}, total_s 1.78
```

| Question | Round 1 events | Tool-call pieces | Round 1 s | Round 2 first text s | Round 2 s | Usage and neurons in last event |
|---|---|---|---|---|---|---|
| Arsenal v Chelsea | 6 | 2 | 1.48 | 0.69 | 1.78 | yes |
| Bayern v Dortmund | 6 | 2 | 1.69 | 0.52 | 1.86 | yes |
| Real Madrid v Barcelona | 6 | 2 | 1.03 | 9.56 | 11.12 | yes |
| Inter v Milan | 6 | 2 | 11.70 | 0.50 | 1.72 | yes |
| Paris SG v Marseille | 12 | 8 | 1.31 | 0.64 | 1.80 | yes |

- **Do tool calls stream as `delta.tool_calls` pieces?** Yes, in two shapes. Four times: a first piece with `id`, `name` and empty `arguments`, then one piece with all the arguments and `id: null`, `name: null`. Once: a first piece with `id` and `name`, then seven pieces each holding a slice of the arguments text. B04 must join pieces by `index`, keep the first non-null `id` and `name`, and concatenate `arguments` before parsing the JSON.
- **Is `usage` with `neurons` in the last event?** Yes. It rides on the event that carries `finish_reason`, not a separate usage-only event, and `data: [DONE]` follows. B04 should take `usage` from whichever event has it.
- **Time to first text piece:** 0.50, 0.52, 0.64, 0.69 and 9.56 s after the tool result is sent (median 0.64 s). The one slow round and one slow tool round (11.7 s) look like provider queueing, not streaming.

## 4. Cloud Run

- Streaming: Google's [Invoke with an HTTPS request](https://docs.cloud.google.com/run/docs/triggering/https-request) page, section "Response streaming", says Cloud Run supports streamed HTTP responses with no configuration, as long as the response uses `Transfer-Encoding: chunked`. Starlette's `StreamingResponse` sends no `Content-Length`, so uvicorn uses chunked encoding. The contract's `X-Accel-Buffering: no` is harmless here.
- Timeout: [Configure request timeout](https://docs.cloud.google.com/run/docs/configuring/request-timeout) says the default is 300 s, up to 3600 s, and the connection is closed with a 504 when it runs out. Staging uses **60 s**:
  ```
  $ gcloud run services describe football-api-staging --region asia-south1 --format="value(spec.template.spec.timeoutSeconds)"
  60
  ```
  The timeout counts the whole stream, so a streamed answer has the same 60 s budget as `POST /v2/assistant/chat` today. No change needed.
- **Disconnects:** Google's [Troubleshoot Cloud Run issues](https://docs.cloud.google.com/run/docs/troubleshooting) page, section "Client disconnect does not propagate to Cloud Run", says: "When you use HTTP/1.1 on Cloud Run, client disconnect events are not propagated to the Cloud Run container." Its fix is to "use Websockets or HTTP/2.0, which propagate client disconnects". Staging serves HTTP/1.1 to the container (the default).

**Fallback for the disconnect gap** (C01 decides in ADR 037):
- **A. Accept it (recommended).** On Cloud Run a cancelled stream runs to the end, bounded by `max_tokens` (1024) and the 60 s timeout. The answer is charged and stored as a normal answer, because the server cannot tell. Locally (no proxy) duty 4 still works as written. ADR 037 should say this, and E01 checks it on staging. Contract text stays as it is, with a note in ADR 037.
- **B. HTTP/2 end to end.** Uvicorn cannot serve HTTP/2 cleartext, so this needs a new server dependency (for example Hypercorn) and a Dockerfile and runbook change. Too much for this feature.

## 5. Disconnect in FastAPI

Throwaway app (appendix) on FastAPI 0.138.2, Starlette 1.3.1, uvicorn 0.49.0. A `POST` with `curl --max-time 1` against a sync generator that yields every 0.3 s for 6 s and prints in `except GeneratorExit` and `finally`.

```
$ curl -sN --max-time 1 -X POST localhost:8766/stream > /dev/null; echo "curl exit $?"
curl exit 28
--- server log 12 s after both requests
INFO:     127.0.0.1:60370 - "POST /stream HTTP/1.1" 200 OK
```

The generator neither finished nor ran its `finally`: Starlette stops pulling a sync iterator it runs in a thread pool, but never calls `close()` on it. So a model call inside it would hang open until garbage collection. **Answer: no.**

Fallback tested on the same server: an async generator that pulls the sync one with `iterate_in_threadpool` and calls `gen.close()` in its own `finally`.

```
$ curl -sN --max-time 1 -X POST localhost:8766/stream-closing > /dev/null; echo "curl exit $?"
curl exit 28
INFO:     127.0.0.1:60373 - "POST /stream-closing HTTP/1.1" 200 OK
generator: GeneratorExit after 3 events
generator: finally ran after 3 events
```

This works: the sync generator gets `GeneratorExit` and its `finally` runs at once. B09 (stream service) and B10 (endpoint) should hand `StreamingResponse` this wrapper, not the bare sync generator, and a B10 test should prove the `finally` runs. A slow model piece only delays the stop: `iterate_in_threadpool` does not abandon the thread on cancel, so the wrapper's `finally` waits for the `next()` in progress and `close()` never meets a running generator. With `time.sleep(3)` per event: `curl exit 28 at 11:51:38`, then `generator: finally ran after 1 events at 11:51:40`, no traceback. B09 must test "slow piece, then disconnect: `finally` runs once the piece returns, no exception".

## Appendix: throwaway scripts
Not in Git; condensed from what ran. Save outside the repo and run from `ai/` with `PYTHONPATH=.`. `spike_models.py` (questions 1 and 2):

```python
import json, sys, time
from datetime import date
from types import SimpleNamespace
import httpx
from assistant.prompting.templates import build_messages
from assistant.workers_ai import to_openai_messages
from backend.app.services.assistant_tools import AssistantTools
from backend.app.services.competitions import ServedCompetitions
LEAGUES = ("Premier League", "Bundesliga", "La Liga", "Serie A", "Ligue 1")
PAIRS = [("Arsenal", "Chelsea", 0), ("Bayern Munich", "Dortmund", 1), ("Real Madrid", "Barcelona", 2),
         ("Inter", "Milan", 3), ("Paris SG", "Marseille", 4)]
CANNED = json.dumps({"predicted_result": "H", "probabilities": {"H": 0.52, "D": 0.26, "A": 0.22}, "draw_possible": False})
TOOLS = [t.schema() for t in AssistantTools(SimpleNamespace(), ServedCompetitions(LEAGUES, LEAGUES[0]))._api_tools()]
def ollama_round(client, msgs):
    start, first, n, calls, text, last = time.monotonic(), None, 0, [], "", None
    for c in client.chat(model="qwen2.5:7b-instruct", messages=msgs, tools=TOOLS, stream=True,
                         options={"temperature": 0.1, "num_predict": 1024}):
        n += 1
        if c.message.content:
            first, text = first or time.monotonic() - start, text + c.message.content
        calls += [(n, t.function.name, dict(t.function.arguments)) for t in c.message.tool_calls or []]
        last = c
    return dict(chunks=n, calls=calls, text_before_call=bool(text and calls), first_text_s=first,
                prompt_eval_count=last.prompt_eval_count, eval_count=last.eval_count, total_s=time.monotonic() - start)
def workers_round(base, headers, msgs):
    body = {"model": "@cf/google/gemma-4-26b-a4b-it", "messages": to_openai_messages(msgs), "temperature": 0.1,
            "max_tokens": 1024, "tools": TOOLS, "stream": True, "stream_options": {"include_usage": True},
            "chat_template_kwargs": {"enable_thinking": False}}
    start, first, n, pieces, text, usage = time.monotonic(), None, 0, [], "", None
    with httpx.stream("POST", f"{base}/chat/completions", json=body, headers=headers, timeout=60) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            n, event = n + 1, json.loads(line[6:])
            usage = event.get("usage") or usage
            for ch in event.get("choices") or []:
                d = ch.get("delta") or {}
                if d.get("content"):
                    first, text = first or time.monotonic() - start, text + d["content"]
                pieces += [(n, p) for p in d.get("tool_calls") or []]
    return dict(events=n, pieces=pieces, text_before_call=bool(text and pieces), first_text_s=first,
                usage=usage, total_s=time.monotonic() - start)
def main(kind):
    if kind == "ollama":
        import ollama
        client = ollama.Client(host="http://127.0.0.1:11434")
        run = lambda m: ollama_round(client, m)
    else:
        from backend.app.config import Settings
        s = Settings()
        base = f"https://api.cloudflare.com/client/v4/accounts/{s.workers_ai_account_id}/ai/v1"
        headers = {"Authorization": f"Bearer {s.workers_ai_api_token.get_secret_value()}"}
        run = lambda m: workers_round(base, headers, m)
    for home, away, i in PAIRS:
        q = f"What does the model predict for {home} vs {away} in the {LEAGUES[i]}?"
        msgs = build_messages(q, [], today=date(2026, 12, 1))
        r1 = run(msgs)
        call = {"function": {"name": "predict_match", "arguments": {"home_team": home, "away_team": away}}}
        r2 = run(msgs + [{"role": "assistant", "content": "", "tool_calls": [call]}, {"role": "tool", "content": CANNED}])
        print(json.dumps({"q": q, "round1": r1, "round2": r2}, default=str))
main(sys.argv[1])
```

`spike_disconnect.py` (question 5), run with `python -m uvicorn spike_disconnect:app --port 8766`:
```python
import time
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool
app = FastAPI()
def events():
    sent = 0
    try:
        for _ in range(20):
            yield f'event: delta\ndata: {{"n":{sent}}}\n\n'
            sent += 1
            time.sleep(0.3)
        print("generator: ran to the end", flush=True)
    except GeneratorExit:
        print(f"generator: GeneratorExit after {sent} events", flush=True)
        raise
    finally:
        print(f"generator: finally ran after {sent} events", flush=True)
async def closing(gen):
    try:
        async for item in iterate_in_threadpool(gen):
            yield item
    finally:
        gen.close()
@app.post("/stream")
def stream():
    return StreamingResponse(events(), media_type="text/event-stream")
@app.post("/stream-closing")
def stream_closing():
    return StreamingResponse(closing(events()), media_type="text/event-stream")
```
