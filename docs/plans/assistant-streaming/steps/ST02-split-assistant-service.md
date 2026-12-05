# ST02: Split assistant_service.py before it grows

Issues: [#179 B02](https://github.com/SumukhaK/football-intelligence-platform/issues/179)

**Needs:** ST01 · **Effort:** 0.5 day · **Lane:** Backend

## Goal

`ai/assistant/services/assistant_service.py` is 405 lines, already over the 400-line limit, and streaming must reuse its steps. Move them into small modules with no change in behaviour, so ST05 can build the streaming path from the same parts.

Done when: `assistant_service.py` is under 300 lines; the parts below live in their own modules; every existing test passes unchanged (only import paths may change); no behaviour, log event or span changes.

## Files you own

`ai/assistant/services/assistant_service.py`, new `ai/assistant/services/turn.py` and `ai/assistant/services/tool_runner.py`, their tests.

## Read first

`ai/assistant/services/assistant_service.py`, `ai/tests/assistant/test_assistant_service.py`, `ai/tests/assistant/test_assistant_tracing.py`.

## Design (follow it)

- `turn.py`: the `_Turn` dataclass (rename to `TurnStats`, public, same fields plus nothing new yet), `_plus`, and a `TurnPreparer` that does what `chat()` does before the first model call: route (in its span), retrieve (in its span), build messages, run the router's calls. It returns a `PreparedTurn` (frozen dataclass: `messages`, `retrieved`, `route`, `routed_reply: str | None`, `stats`).
- `tool_runner.py`: `ToolRunner` with `run_calls(messages, calls, stats, content="")` and `run_tool(call)`, moved as they are, spans and `assistant.tool` events unchanged.
- `AssistantService` keeps `chat()`, `_answer`, `_recheck`, `_log_answer`, `_response` and composes the two new classes. Its constructor signature does not change.

## Tests to write first

- `ai/tests/assistant/test_turn.py`: a routed reply comes back as `routed_reply` with no retrieval; an unrouted question retrieves; a routed question with calls has the tool messages appended.
- `ai/tests/assistant/test_tool_runner.py`: a tool error marks the span and emits `assistant.tool` with `status=error`.
These pass once the code is moved. Their Red is "module not found"; that is the one step where that counts as the expected failure.

## Verify by hand

`git diff --stat` shows only moves and imports in `assistant_service.py`. Run one grounding eval question locally if Ollama is available and compare the answer to before.

## Docs to update

None; this changes no behaviour.

## Reviewer checklist

- [ ] No test was edited except for import paths.
- [ ] Same spans, same events, same attribute names (check `test_assistant_tracing.py`).
- [ ] `assistant_service.py` under 300 lines; no new function over 40 lines.

## How to work

This step is split into small GitHub issues (label `streaming`; see [`../tracker.md`](../tracker.md) for which ones). Each issue sets the branch, the files you may change, the acceptance criteria and the verification. Work one issue at a time with the prompts in [`../worker-prompts.md`](../worker-prompts.md): start, review by a different model, send changes back, merge. This file is the design reference for those issues.

Never: skip, delete, weaken or mark as expected-failure an existing test to get green; change [`../contract.md`](../contract.md) or the fixtures (stop and raise it instead); touch files outside the issue's list; edit `../tracker.md` or write status updates (GitHub tracks status); leave a `TODO` without a linked issue; commit commented-out code; log the user's question or answer text.

## Python rules (from `.claude/CLAUDE.md`; apply to every file you write)

- Work in `ai/`. Python 3.12 with `uv`. Black (88 columns), Ruff, mypy strict.
- Type annotations on every function signature. Every public module, class and function has a one-line docstring.
- No file over 400 lines and no function over 40 lines. `ai/assistant/services/assistant_service.py` is already at the limit: add nothing to it unless the step says so.
- One concern per function; if its name needs "and", split it. No wildcard imports, no mutable default arguments, no global mutable state.
- Settings only through `ai/backend/app/config.py` (`Settings`, pydantic-settings) or `ai/assistant/configuration.py`; never read `os.environ` directly. Every new setting goes in `ai/.env.example` with a comment.
- Layering: `shared/` imports nothing from `assistant/` or `backend/`; `assistant/` never imports `backend/`. Routes stay thin; logic lives in services.
- Errors to clients keep the `{"error": ..., "detail": ...}` shape. Provider errors are logged by type only, never returned (they can name local URLs).
- Telemetry goes through `shared.telemetry.events.emit` with an `EventName`; never log question or answer text (ADR 022, ADR 034).
- Tests mirror source: `ai/assistant/x/y.py` is tested in `ai/tests/assistant/test_y.py` (or the matching sub-folder), backend code in `ai/tests/backend/`. Tests are deterministic: inject clocks and sleep functions, no network, no real model. Fakes live next to the tests that use them.
- Coverage stays at or above `fail_under` in `ai/pyproject.toml`.
- A new dependency needs an ADR and a line in the PR description. This feature needs none: `httpx` and `ollama` already stream.
- Conventional Commits: `type(scope): description`, lowercase, imperative, no full stop. Scopes `backend`, `ai`, `docs`.

## Commands that must pass (from `ai/`)

```bash
uv sync --extra dev
uv run ruff check .
uv run black --check .
uv run mypy .
uv run pytest --cov --cov-report=term-missing
```

While fixing a failure, re-run only the failing tests (`uv run pytest path::test_name`), then the full list once at the end. If a command fails, fix the code.
