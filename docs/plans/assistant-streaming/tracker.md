# Assistant streaming tracker

Created 25 November 2026; split into GitHub issues 30 November 2026.
Design: [plan.md](plan.md). Contract both lanes build to: [contract.md](contract.md). Prompt stack: [worker-prompts.md](worker-prompts.md). Review invariants: [review.md](review.md).

**Each task is a GitHub issue whose body is the full worker prompt**: goal, files the worker may change, acceptance criteria, tests to write first, verification, branch and PR title. **Status lives in GitHub, not here.** An issue is done when its PR into `develop` merges and the issue is closed. This file changes only when the plan changes. All issues carry the labels `streaming` and `task`, plus `backend`, `android`, `contract` or `integration`.

## How to run a task

1. Pick the lowest-numbered [open streaming issue](https://github.com/SumukhaK/football-intelligence-platform/issues?q=is%3Aopen+label%3Astreaming+sort%3Acreated-asc) whose *Depends on* issues are all closed.
2. Give a worker agent prompt 1 ("Start a task") from [worker-prompts.md](worker-prompts.md) with the issue number. It opens one PR into `develop` and stops.
3. Review it with prompt 2, using a different model from the worker. Send changes back with prompt 3, follow the owner checklist, then merge with prompt 4.

Tasks in different lanes can run in parallel once their dependencies are closed, each worker in its own clone. B01, M01 and E01 need the owner's PC (Ollama, the Workers AI token, the Android SDK and emulator).

## Tasks

### Contract (blocks both lanes)

| Task | Issue | What | Depends on | Effort | Design |
|---|---|---|---|---|---|
| C01 | [#177](https://github.com/SumukhaK/football-intelligence-platform/issues/177) | Decide how the assistant streams answers (adr 037) | B01 (#175), M01 (#176) | 0.5 day | [ST01](steps/ST01-adr-and-contract.md) |
| C02 | [#178](https://github.com/SumukhaK/football-intelligence-platform/issues/178) | Bump the telemetry contract to 1.2.0 for streamed answers | C01 (#177) | 0.25 day | [ST01](steps/ST01-adr-and-contract.md) |

### Backend lane

| Task | Issue | What | Depends on | Effort | Design |
|---|---|---|---|---|---|
| B01 | [#175](https://github.com/SumukhaK/football-intelligence-platform/issues/175) | Spike whether ollama, workers ai and cloud run can stream | – | 0.5 day | [ST00](steps/ST00-spike.md) |
| B02 | [#179](https://github.com/SumukhaK/football-intelligence-platform/issues/179) | Move turn preparation and tool running out of assistant_service | C01 (#177) | 0.5 day | [ST02](steps/ST02-split-assistant-service.md) |
| B03 | [#180](https://github.com/SumukhaK/football-intelligence-platform/issues/180) | Stream chat replies from ollama | C01 (#177) | 0.5–1 day | [ST03](steps/ST03-streaming-adapters.md) |
| B04 | [#181](https://github.com/SumukhaK/football-intelligence-platform/issues/181) | Stream chat replies from workers ai | B03 (#180) | 0.5–1 day | [ST03](steps/ST03-streaming-adapters.md) |
| B05 | [#182](https://github.com/SumukhaK/football-intelligence-platform/issues/182) | Hold back citations and ungrounded numbers while streaming | C01 (#177) | 1 day | [ST04](steps/ST04-stream-gate.md) |
| B06 | [#183](https://github.com/SumukhaK/football-intelligence-platform/issues/183) | Stream assistant answers through the tool rounds | B02 (#179), B03 (#180), B05 (#182) | 1 day | [ST05](steps/ST05-assistant-stream.md) |
| B07 | [#184](https://github.com/SumukhaK/football-intelligence-platform/issues/184) | Add grounding retries and streaming telemetry to streamed answers | B06 (#183), C02 (#178) | 0.5–1 day | [ST05](steps/ST05-assistant-stream.md) |
| B08 | [#185](https://github.com/SumukhaK/football-intelligence-platform/issues/185) | Share chat pre-checks and add the sse event formatter | C01 (#177) | 0.5 day | [ST06](steps/ST06-endpoint.md) |
| B09 | [#186](https://github.com/SumukhaK/football-intelligence-platform/issues/186) | Add the chat stream service | B07 (#184), B08 (#185) | 1 day | [ST06](steps/ST06-endpoint.md) |
| B10 | [#187](https://github.com/SumukhaK/football-intelligence-platform/issues/187) | Add the streaming assistant chat endpoint | B09 (#186) | 0.5–1 day | [ST06](steps/ST06-endpoint.md) |
| B11 | [#188](https://github.com/SumukhaK/football-intelligence-platform/issues/188) | Run the assistant evals through the streaming endpoint | B10 (#187) | 0.5–1 day | [ST07](steps/ST07-evals.md) |

### Mobile app lane

| Task | Issue | What | Depends on | Effort | Design |
|---|---|---|---|---|---|
| M01 | [#176](https://github.com/SumukhaK/football-intelligence-platform/issues/176) | Spike whether the android app can read a stream with ktor | – | 0.5 day | [ST00](steps/ST00-spike.md) |
| M02 | [#189](https://github.com/SumukhaK/football-intelligence-platform/issues/189) | Add chat stream events and an sse parser | C01 (#177) | 0.5 day | [ST08](steps/ST08-app-network.md) |
| M03 | [#190](https://github.com/SumukhaK/football-intelligence-platform/issues/190) | Read streamed assistant answers in core-network | M02 (#189), M01 (#176) | 1 day | [ST08](steps/ST08-app-network.md) |
| M04 | [#191](https://github.com/SumukhaK/football-intelligence-platform/issues/191) | Stream answers through the assistant repository with fallback | M03 (#190) | 0.5 day | [ST09](steps/ST09-app-viewmodel.md) |
| M05 | [#192](https://github.com/SumukhaK/football-intelligence-platform/issues/192) | Stream answers in the assistant view model | M04 (#191) | 1 day | [ST09](steps/ST09-app-viewmodel.md) |
| M06 | [#193](https://github.com/SumukhaK/football-intelligence-platform/issues/193) | Show the growing answer and typing dots in the chat | M05 (#192) | 0.5 day | [ST10](steps/ST10-app-chat-screen.md) |
| M07 | [#194](https://github.com/SumukhaK/football-intelligence-platform/issues/194) | Make the streamed answer scroll and read well | M06 (#193) | 0.5–1 day | [ST10](steps/ST10-app-chat-screen.md) |

### Integration

| Task | Issue | What | Depends on | Effort | Design |
|---|---|---|---|---|---|
| E01 | [#195](https://github.com/SumukhaK/football-intelligence-platform/issues/195) | Record streaming end to end and on staging | B04 (#181), B11 (#188), M07 (#194) | 1 day | [ST11](steps/ST11-end-to-end-and-release.md) |

**Total:** about 13–16 days of issue time (backend 7–9.5, app 4.5–5, contract and integration 1.75). This is higher than the plan's first estimate because each small issue carries its own review and merge round; lanes running in parallel bring the calendar time down to roughly 8–10 working days.

## Order

```mermaid
flowchart LR
    B01 & M01 --> C01 --> C02
    C01 --> B02 & B03 & B05 & B08 & M02
    B03 --> B04
    B02 & B03 & B05 --> B06 --> B07
    C02 --> B07
    B07 & B08 --> B09 --> B10 --> B11
    M01 & M02 --> M03 --> M04 --> M05 --> M06 --> M07
    B04 & B11 & M07 --> E01
```

## How the two lanes fit together

Both lanes test against the same files in [`fixtures/`](fixtures/): B10 proves the server writes them byte for byte, M03 proves the app reads them, and B11 checks the evals parse them too. E01 then runs the real app against the real server, locally and on staging.

## File ownership

| Area | Issues |
|---|---|
| `ai/assistant/**` | B02 to B07 (each lists its files) |
| `ai/backend/**`, `ai/.env.example` | B08 to B10 |
| `ai/evaluation/**` | B11 |
| `ai/shared/telemetry/`, `docs/observability/` | C02 |
| `frontend/core-model`, `frontend/core-network` | M02, M03 (M05 only `ChatMessage` in `Chat.kt`) |
| `frontend/feature-assistant` | M04 to M07 |
| `docs/api.md`, `docs/adr/` | C01 |
| `contract.md`, `fixtures/`, `plan.md`, this file | Nobody inside a task: a change is its own docs PR |

## Decisions log

| Date | Decision | Where |
|---|---|---|
| 2026-11-25 | Separate SSE endpoint under `/v2`; old endpoint unchanged; stream gate holds back citations and follow-up numbers; Ktor stays 2.3.13 | [plan.md](plan.md) |
| 2026-11-30 | Work runs as 21 GitHub issues with the worker/reviewer/merger prompt stack; status lives in GitHub | [worker-prompts.md](worker-prompts.md) |
