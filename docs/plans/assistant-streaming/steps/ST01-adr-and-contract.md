# ST01: ADR 037, API docs and telemetry contract 1.2.0

Issues: [#177 C01](https://github.com/SumukhaK/football-intelligence-platform/issues/177), [#178 C02](https://github.com/SumukhaK/football-intelligence-platform/issues/178)

**Needs:** ST00 · **Effort:** 0.5 day · **Lane:** Contract (blocks both lanes)

## Goal

Turn the agreed contract into the project's official record, so both lanes can start.

Done when: ADR 037 is merged; `docs/api.md` documents `POST /v2/assistant/chat/stream` exactly as `../contract.md`; the telemetry contract is 1.2.0 with `ttft_ms` and `streamed` on `assistant.answer`; the spike's fallbacks are folded in.

## Files you own

`docs/adr/037-stream-assistant-answers.md` (new), `docs/adr/README.md`, `docs/api.md`, `docs/observability/telemetry-contract.md`, `docs/observability/telemetry-events.json`, `ai/shared/telemetry/json_formatter.py` (only `CONTRACT_VERSION`), `../contract.md` (only its header line, to point at `docs/api.md`).

## Read first

`../plan.md`, `../contract.md`, `docs/reports/assistant-streaming-spike.md` (ST00), ADRs 014, 018, 021, 024, 027, 029, 030, 034, 036.

## What to write

- **ADR 037.** Context: the latency numbers in `../plan.md`. Decision: a separate SSE endpoint under `/v2` only, the old endpoint unchanged, the stream gate (held-back citations and follow-up numbers), the four events, budget and signature once at `done`, disconnect behaviour and the `stopped` outcome (extends ADR 034's list), the `ASSISTANT_STREAMING` setting, Ktor 2.3.13 kept. Consequences: what a `reset` costs the user, the new outcome value, telemetry 1.2.0, ST00's fallbacks.
- **`docs/api.md`.** A new section after `POST /v2/assistant/chat` with sections 1 to 6 of `../contract.md`, and one example stream (copy `fixtures/answer.sse`).
- **Telemetry contract.** `assistant.answer` gains optional `ttft_ms` (int or null) and `streamed` (bool); version 1.2.0 in the header, the `contract_version` row and `CONTRACT_VERSION`; add `stopped` wherever question outcomes are listed. Update `telemetry-events.json` to match.

## Tests to write first

Change `ai/tests/shared/telemetry/test_json_formatter.py` to expect `contract_version == "1.2.0"` and add a test in `test_events.py` that `assistant.answer` in `telemetry-events.json` lists `ttft_ms` and `streamed`. Watch both fail, then bump the version and the events file.

## Verify by hand

Render `docs/api.md` and the ADR on GitHub; every link resolves.

## Docs to update

`docs/adr/README.md` index, `docs/README.md` if it lists ADRs.

## Reviewer checklist

- [ ] ADR has all five sections and names every ADR it extends (027, 029, 030, 034, 036).
- [ ] `docs/api.md` matches `../contract.md` word for word on event names, fields, headers and status codes.
- [ ] Telemetry contract, events JSON and `CONTRACT_VERSION` all say 1.2.0.

## How to work

This step is split into small GitHub issues (label `streaming`; see [`../tracker.md`](../tracker.md) for which ones). Each issue sets the branch, the files you may change, the acceptance criteria and the verification. Work one issue at a time with the prompts in [`../worker-prompts.md`](../worker-prompts.md): start, review by a different model, send changes back, merge. This file is the design reference for those issues.

Never: skip, delete, weaken or mark as expected-failure an existing test to get green; change [`../contract.md`](../contract.md) or the fixtures (stop and raise it instead); touch files outside the issue's list; edit `../tracker.md` or write status updates (GitHub tracks status); leave a `TODO` without a linked issue; commit commented-out code; log the user's question or answer text.

## Rules for this step

- ADR format from `.claude/CLAUDE.md` section 17: Title, Status (Accepted), Context, Decision, Consequences. File `docs/adr/037-stream-assistant-answers.md`. Check `docs/adr/` on `develop` and open PRs for the next free number first; if 037 is taken, use the next one and replace "037" in every file of `docs/plans/assistant-streaming/`.
- Copy the contract, do not reword it: ST06 and ST08 test against the exact event names, fields and framing.
- Telemetry contract changes follow its own versioning rule: new optional fields are a minor bump.

## Commands that must pass (from `ai/`)

```bash
uv run pytest tests/shared -q
```

`telemetry-events.json` is loaded by tests (`test_events.py`); they must stay green after the version bump.
