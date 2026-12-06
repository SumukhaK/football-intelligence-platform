# ST04: The stream gate

Issues: [#182 B05](https://github.com/SumukhaK/football-intelligence-platform/issues/182)

**Needs:** ST01 · **Effort:** 1 day · **Lane:** Backend (can run beside ST02 and ST03)

## Goal

A small, pure class that decides which streamed text may go to the phone now, so streaming keeps today's guardrails: citations are never shown (ADR 029) and a follow-up never shows a number no tool returned (ADR 030).

Done when: for every way of splitting an answer into pieces, the gate releases exactly `strip_citations(answer)` (ignoring leading and trailing whitespace) when the answer is grounded, and reports "ungrounded" exactly when `ungrounded_numbers(answer, sources)` is non-empty, before releasing that number.

## Files you own

New `ai/assistant/services/stream_gate.py`, new `ai/tests/assistant/test_stream_gate.py`. `ai/assistant/grounding.py` and `ai/assistant/prompting/templates.py` only to make an existing private helper public (for example `_NAMES_WITH_DIGITS`); no behaviour change there.

## Read first

`ai/assistant/grounding.py`, `_CITATION` and `strip_citations` in `ai/assistant/prompting/templates.py`, `_recheck` in `ai/assistant/services/assistant_service.py`, ADR 029, ADR 030.

## Design (follow it)

```python
class StreamGate:
    def __init__(self, sources: Sequence[str] | None) -> None: ...
    def feed(self, text: str) -> GateStep: ...
    def finish(self) -> GateStep: ...

@dataclass(frozen=True)
class GateStep:
    release: str          # text safe to send now; may be ""
    ungrounded: list[str] # numbers that failed; non-empty means stop and reset
```

- `sources=None` means a first question: no number check (today's rule: the recheck runs only when there is history). A list means a follow-up: the user message and this turn's tool results, as `_recheck` builds them.
- Hold back: leading whitespace before the first visible character; any text from a `[` until the citation closes or it is clearly not a citation (the text after `[` stops matching `source:`); a number until the next character is neither a digit nor a `.` followed by a digit; trailing whitespace (released with the next visible text). "Ligue 1" is a name, not a number: reuse `_NAMES_WITH_DIGITS`.
- Decide with the existing functions (`numbers_in`, `matches`, `ungrounded_numbers`, the citation regex) so the gate and the non-streaming path can never disagree. Do not write a second number parser.
- Once `ungrounded` is non-empty, later `feed` calls release nothing.
- `finish()` releases what is held: an unclosed `[` is released as written, as `strip_citations` would leave it.

## Tests to write first

- Table tests: plain text; a citation split across three pieces; a citation at the very end; `[` that is not a citation (`[1]`, `[note]`); `47.` at a sentence end; `0.47`; `Ligue 1`; a grounded percentage (`47` against source `0.4712`); an ungrounded number on a follow-up returns it in `ungrounded` and releases none of it; the same number with `sources=None` is released.
- Property test, no new dependency: for 12 sample answers (with citations, decimals, percentages, Ligue 1, grounded and ungrounded numbers) and every split point, plus every split into single characters, check the released text and the verdict against `strip_citations` and `ungrounded_numbers`.

## Verify by hand

None: this class is pure, and the property test is the check.

## Docs to update

None.

## Reviewer checklist

- [ ] No second number or citation parser: the gate calls `grounding.py` and the template regex.
- [ ] Property test covers every split point of every sample.
- [ ] No ungrounded number is ever in `release` (look for a test that asserts it).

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
