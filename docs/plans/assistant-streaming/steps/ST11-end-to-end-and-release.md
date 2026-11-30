# ST11: End-to-end check, staging and release notes

Issues: [#195 E01](https://github.com/SumukhaK/football-intelligence-platform/issues/195)

**Needs:** ST07, ST10 · **Effort:** 1 day · **Lane:** Integration (needs both lanes merged)

## Goal

Prove the app and backend work together, measure the real gain on staging, and update the docs that describe the assistant.

Done when: the end-to-end checklist below passes on the emulator against the local backend and against staging; the README release metrics show time to first word on staging; the roadmap entry is marked done; release notes are drafted.

## Files you own

`README.md` (release metrics and assistant sections), `CHANGELOG.md` (`[Unreleased]`), `docs/roadmap/future-improvements.md`, `docs/plans/assistant-streaming/plan.md` (status line), a new `docs/reports/assistant-streaming-e2e.md`, release-notes draft in `docs/releases/` for the next version.

## End-to-end checklist (local backend with Ollama, then staging)

1. First question with no tools: words appear before the answer finishes.
2. A prediction question (tool round): typing dots, then the answer; note any reset.
3. A follow-up ("and the away side?"): answer streams; history works on the next question.
4. A harmful test question from the safety eval: one-piece refusal, strike counted.
5. Budget used up (set a tiny per-user budget locally): 429 message, no stream.
6. Airplane mode mid-answer: the bubble becomes the offline error; the next question works.
7. Leave the screen mid-answer: the backend logs outcome `stopped` and charges the tokens.
8. Backend with `ASSISTANT_STREAMING=false`: the app still answers through the old endpoint.
9. Older app build (the last release APK) against the new backend: still answers.
10. TalkBack reads the answer once.

## Measure

From staging logs (`assistant.answer`), time to first word (`ttft_ms`) p50 and p95 against total answer time, split by path (`model`, `model_with_tools`, `router`). Compare with v2.6.3's 2,835 / 6,064 ms. Small samples: say how many.

## Verify by hand

The checklist above is the manual check; record each result in the report.

## Docs to update

All files in *Files you own*; mark the roadmap entry and `plan.md` "Done (date)".

## Reviewer checklist

- [ ] All ten end-to-end checks recorded with a result.
- [ ] Staging numbers come from logs, with sample sizes.
- [ ] Roadmap, plan, README and CHANGELOG all agree.

## How to work

This step is split into small GitHub issues (label `streaming`; see [`../tracker.md`](../tracker.md) for which ones). Each issue sets the branch, the files you may change, the acceptance criteria and the verification. Work one issue at a time with the prompts in [`../worker-prompts.md`](../worker-prompts.md): start, review by a different model, send changes back, merge. This file is the design reference for those issues.

Never: skip, delete, weaken or mark as expected-failure an existing test to get green; change [`../contract.md`](../contract.md) or the fixtures (stop and raise it instead); touch files outside the issue's list; edit `../tracker.md` or write status updates (GitHub tracks status); leave a `TODO` without a linked issue; commit commented-out code; log the user's question or answer text.

## Rules for this step

- Follow the project's branch flow: everything is already on `develop`; this step proves it works together and writes it down. The release itself (PR `develop` → `main`, emulator smoke test, tag, debug APK and AAB assets) follows the usual release checklist and needs the owner's go-ahead.
- Deploying to staging follows `docs/plans/hosting-execution-tracker.md` and the staging runbook. Never change production.
- No secrets, tokens or personal data in reports or screenshots.

## Commands that must pass

Both lanes' full command lists on the merged `develop`, once:

```bash
cd ai && uv sync --extra dev && uv run ruff check . && uv run black --check . && uv run mypy . && uv run pytest --cov --cov-report=term-missing
cd ../frontend && ./gradlew spotlessCheck detekt testDebugUnitTest assembleDebug --no-daemon
```
