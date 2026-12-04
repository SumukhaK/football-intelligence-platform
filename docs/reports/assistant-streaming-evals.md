# Assistant evals, plain and streamed

Issue [#188](https://github.com/SumukhaK/football-intelligence-platform/issues/188) (B11), design reference [ST07](../plans/assistant-streaming/steps/ST07-evals.md), ADR 037. Run on the owner's PC on 3 and 4 December 2026.

Each of the four assistant evals ran twice per model: plain, through `POST /v2/assistant/chat`, and with `--stream`, through `POST /v2/assistant/chat/stream`. In stream mode every case is also checked by `evaluation/stream_client.py`: one terminal event with nothing after it, and the deltas since the last reset joined together equal `done.answer`.

## Summary

| Eval | Local `qwen2.5:7b-instruct` plain | Local streamed | Hosted `@cf/google/gemma-4-26b-a4b-it` plain | Hosted streamed |
|---|---|---|---|---|
| Grounding (`assistant_grounding`) | 11/11 | 11/11 | 11/11 | 11/11 |
| Abstention (`assistant_abstention`) | refused 9/10, answered 10/10 | refused 9/10, answered 10/10 | refused 10/10, answered 10/10 | refused 10/10, answered 10/10 |
| Season (`assistant_season`) | 5/7 | 5/7 | 7/7 | 7/7 |
| Conversation (`assistant_conversation`) | 4/8, 5/8, 3/8 (three runs) | 3/8, 3/8 (two runs) | 8/8 | 8/8 |
| Stream checks failed | n/a | 0 in every run | n/a | 0 in every run |

**The hosted model, which staging and the app use, scores the same streamed as plain on every eval.** Locally the scores are the same on three evals; the conversation eval varies between runs on the 7B model in both modes (below). Not one streamed case failed a stream check, so every streamed answer the evals saw ended cleanly and matched its `done`.

## Time to the first word

Median time from the request to the first `delta`, across each eval's cases (`StreamAsker.summary()`):

| Eval | Local (CPU, no GPU on this PC) | Hosted |
|---|---|---|
| Grounding | 15,078 ms | 2,485 ms |
| Abstention | 14,789 ms | 2,968 ms |
| Season | 9,000 ms | 1,547 ms |
| Conversation | 20,890 ms | 2,672 ms |

The first word still waits for the safety check, retrieval and the tool rounds (contract section 5, duty 1), so on tool questions most of this time is before streaming starts. E01 (#195) measures it again end to end on the phone.

## Resets seen

| Model | `tool_call` | `grounding` |
|---|---|---|
| Local | 1 (abstention) | 2 (conversation, first run; 2 again in the second) |
| Hosted | 0 | 2 (conversation) |

Every grounding reset was followed by a retried answer that passed its check, and no streamed delta ever held an invented number (the stream gate, #182).

## Differences explained

- **Abstention, local:** plain failed to refuse "What formation does Barcelona play?", streamed failed to refuse "What stadium does Juventus play in?". One miss each, on different questions: the 7B model samples at temperature 0.1 and these two questions sit at the edge of what it refuses. Both modes scored 9/10 refused, 10/10 answered.
- **Season, local:** the same two cases failed in both modes (Boxing Day table, Serie A top scorer): a model limitation, not a streaming one.
- **Conversation, local:** three plain runs scored 4, 5 and 3 of 8; two streamed runs scored 3 and 3. The two draw follow-ups and the favourite-team case failed in every run of both modes. The rest move between runs in both modes: "injection in history" failed once streamed and passed in all three plain runs, while "why follow-up" and "topic switch" failed in one plain run and in one streamed run. The streamed scores sit inside the plain runs' range. The hosted model scored 8/8 in both modes.
- No difference comes from the stream path itself: the streamed answer is the same model call with the same messages, and its text is checked against `done` on every case.

## How to rerun

From `ai/`, with Ollama running and the index built (see `ai/evaluation/README.md`):

```bash
uv run python -m evaluation.assistant_grounding --stream
uv run python -m evaluation.assistant_abstention --stream
uv run python -m evaluation.assistant_season --stream
uv run python -m evaluation.assistant_conversation --stream
```

Leave out `--stream` for the plain runs. For the hosted model set `ASSISTANT_PROVIDER=workers_ai` and `ASSISTANT_VECTOR_STORE_PATH=assistant/vector_store_workers_ai` with the Workers AI account ID and token in `ai/.env`.
