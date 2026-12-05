"""Tests for ChatStreamService (issue #186, ADR 037, contract sections 4 and 5)."""

from __future__ import annotations

from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from assistant.services.answer_events import AnswerEvent, Delta, Final, Reset
from assistant.services.assistant_service import AssistantResponse
from assistant.services.turn import TurnStats
from backend.app.exceptions import AssistantNotAvailableError
from backend.app.schemas.assistant import ChatRequest, FavouriteTeam
from backend.app.services.account_service import AccountService
from backend.app.services.account_store import JsonAccountStore, User
from backend.app.services.chat_history import ChatHistory
from backend.app.services.chat_service import ASSISTANT_FAILED, ChatService
from backend.app.services.chat_stream_service import ChatStreamService
from backend.app.utils.sse import SseDelta, SseDone, SseError, SseReset

EMAIL = "sam@example.com"
USER = User(email=EMAIL, password_hash="x", created_at="2026-12-01T00:00:00Z")
REQUEST = ChatRequest(message="Will Arsenal win?", conversation_id="conv-1234")
_FINAL = AssistantResponse(
    answer="Arsenal win. [source: tool predict_match]",
    sources=[],
    confidence=0.8,
    model="qwen2.5",
    retrieved_count=2,
    tokens_used=1200,
)


class FakeAnswerer:
    """Plays back answer events; reports usage through ``on_usage``."""

    def __init__(
        self,
        events: Sequence[AnswerEvent | Exception],
        stats: TurnStats | None = None,
    ) -> None:
        self._events = list(events)
        self._stats = stats or TurnStats(0.0)
        self.questions: list[str] = []
        self.closed = False

    def answer(
        self,
        question: str,
        history: Sequence[dict[str, str]] = (),
        on_usage: Callable[[TurnStats], None] | None = None,
    ) -> Generator[AnswerEvent]:
        self.questions.append(question)
        if on_usage is not None:
            on_usage(self._stats)
        try:
            for event in self._events:
                if isinstance(event, Exception):
                    raise event
                yield event
        finally:
            self.closed = True


def _budget() -> MagicMock:
    budget = MagicMock()
    budget.allowance.return_value = None
    return budget


def _service(
    answerer: FakeAnswerer,
    accounts: Any = None,
    budget: Any = None,
    safety: Any = None,
    history: ChatHistory | None = None,
) -> ChatStreamService:
    chat = ChatService(
        MagicMock(),
        safety,
        accounts if accounts is not None else MagicMock(),
        history or ChatHistory("k" * 32),
        budget,
    )
    return ChatStreamService(chat, answerer, model_name="qwen2.5")


def test_an_answer_streams_then_is_signed_charged_and_stored_once() -> None:
    """Deltas and resets pass through; done is signed, charged and stored once."""
    answerer = FakeAnswerer(
        [Delta("Arsenal "), Reset("tool_call"), Delta("Arsenal win."), Final(_FINAL)]
    )
    accounts, budget = MagicMock(), _budget()
    events = list(_service(answerer, accounts, budget).stream(REQUEST, USER))

    assert events[:3] == [
        SseDelta("Arsenal "),
        SseReset("tool_call"),
        SseDelta("Arsenal win."),
    ]
    done = events[3]
    assert isinstance(done, SseDone)
    assert done.response.answer == "Arsenal win."
    assert done.response.sources == []
    assert done.response.signature == ChatHistory("k" * 32).sign(
        EMAIL, "conv-1234", "Arsenal win."
    )
    budget.charge.assert_called_once_with(EMAIL, 1200)
    accounts.record_question.assert_called_once_with(
        USER, REQUEST.message, "answered", "qwen2.5", "conv-1234"
    )


def test_the_answerer_reads_the_question_with_the_favourite_team() -> None:
    """The question goes to the answerer as chat() sends it (ADR 031)."""
    answerer = FakeAnswerer([Final(_FINAL)])
    request = ChatRequest(
        message="Will we win?",
        favourite_team=FavouriteTeam(team="Arsenal", competition="Premier League"),
    )
    list(_service(answerer).stream(request, None))
    assert "I support Arsenal" in answerer.questions[0]


def test_a_refusal_is_one_delta_then_done_with_a_strike(tmp_path: Path) -> None:
    """A harmful question never reaches the model; the strike is added as in chat()."""
    accounts = AccountService(JsonAccountStore(tmp_path / "accounts.json"))
    code = accounts.create_invite(EMAIL)
    accounts.redeem_invite(EMAIL, code, "correct horse battery")
    user = accounts._store.get_user(EMAIL)  # noqa: SLF001
    assert user is not None
    safety = MagicMock()
    safety.harmful_categories.return_value = ["S1"]
    answerer = FakeAnswerer([Final(_FINAL)])

    events = list(_service(answerer, accounts, safety=safety).stream(REQUEST, user))

    assert [type(e) for e in events] == [SseDelta, SseDone]
    done = events[1]
    assert isinstance(done, SseDone)
    assert events[0] == SseDelta(done.response.answer)
    assert done.response.model == "safety"
    assert answerer.questions == []
    stored = accounts._store.get_user(EMAIL)  # noqa: SLF001
    assert stored is not None and stored.strikes == 1


def test_pre_checks_fail_before_the_stream_starts() -> None:
    """A safety outage raises at once, so the route can answer 503."""
    safety = MagicMock()
    safety.harmful_categories.side_effect = ConnectionError("down")
    with pytest.raises(AssistantNotAvailableError):
        _service(FakeAnswerer([]), safety=safety).stream(REQUEST, USER)


def test_an_error_mid_stream_becomes_an_error_event(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The error event has the contract's text, never the provider's."""
    stats = TurnStats(0.0, prompt_tokens=900)
    answerer = FakeAnswerer(
        [Delta("Arsenal are"), RuntimeError("http://10.0.0.5:11434 refused")], stats
    )
    accounts, budget = MagicMock(), _budget()
    events = list(_service(answerer, accounts, budget).stream(REQUEST, USER))

    assert events == [
        SseDelta("Arsenal are"),
        SseError("Assistant not available", ASSISTANT_FAILED),
    ]
    budget.charge.assert_called_once_with(EMAIL, 900 + len("Arsenal are") // 4)
    accounts.record_question.assert_not_called()
    assert "10.0.0.5" not in "".join(r.getMessage() for r in caplog.records)


def test_closing_after_the_first_event_stops_charges_and_stores() -> None:
    """A disconnect closes the answerer, charges what was used, stores stopped."""
    stats = TurnStats(0.0, prompt_tokens=800)
    answerer = FakeAnswerer([Delta("Arsenal are favourites"), Final(_FINAL)], stats)
    accounts, budget = MagicMock(), _budget()
    stream = _service(answerer, accounts, budget).stream(REQUEST, USER)

    assert next(stream) == SseDelta("Arsenal are favourites")
    stream.close()

    assert answerer.closed
    budget.charge.assert_called_once_with(
        EMAIL, 800 + len("Arsenal are favourites") // 4
    )
    accounts.record_question.assert_called_once_with(
        USER, REQUEST.message, "stopped", "qwen2.5", "conv-1234"
    )


def test_reported_completion_tokens_are_charged_as_reported() -> None:
    """When the model reported completion tokens, they are used, not an estimate."""
    stats = TurnStats(0.0, prompt_tokens=800, completion_tokens=40)
    answerer = FakeAnswerer([Delta("Arsenal"), Final(_FINAL)], stats)
    budget = _budget()
    stream = _service(answerer, budget=budget).stream(REQUEST, USER)
    next(stream)
    stream.close()
    budget.charge.assert_called_once_with(EMAIL, 800 + 40 + len("Arsenal") // 4)


def test_nothing_reported_is_charged_as_a_typical_answer() -> None:
    """With no counts at all, the budget's typical charge applies (ADR 036)."""
    answerer = FakeAnswerer([Delta("Arsenal"), Final(_FINAL)])
    budget = _budget()
    stream = _service(answerer, budget=budget).stream(REQUEST, USER)
    next(stream)
    stream.close()
    budget.charge.assert_called_once_with(EMAIL, None)


def test_closing_after_done_does_not_charge_again() -> None:
    """Once done went out, closing the stream changes nothing."""
    answerer = FakeAnswerer([Final(_FINAL)])
    accounts, budget = MagicMock(), _budget()
    stream = _service(answerer, accounts, budget).stream(REQUEST, USER)
    assert isinstance(next(stream), SseDone)
    stream.close()
    budget.charge.assert_called_once_with(EMAIL, 1200)
    accounts.record_question.assert_called_once()


def test_a_signed_out_user_is_never_charged_or_stored() -> None:
    """Without a user there is no budget and nothing to store."""
    answerer = FakeAnswerer([Delta("Hi."), Final(_FINAL)])
    accounts, budget = MagicMock(), _budget()
    events = list(_service(answerer, accounts, budget).stream(REQUEST, None))
    assert isinstance(events[-1], SseDone)
    budget.charge.assert_not_called()
    accounts.record_question.assert_not_called()


def test_text_shown_after_the_last_usage_report_is_charged_too() -> None:
    """Reported counts plus the characters shown since that report, / 4."""
    stats = TurnStats(0.0, prompt_tokens=800, completion_tokens=20)
    answerer = FakeAnswerer([Delta("x" * 4000), Final(_FINAL)], stats)
    budget = _budget()
    stream = _service(answerer, budget=budget).stream(REQUEST, USER)
    next(stream)
    stream.close()
    budget.charge.assert_called_once_with(EMAIL, 1820)


class _BrokenHistory(ChatHistory):
    def sign(self, user: str, conversation_id: str, answer: str) -> str:
        raise RuntimeError("signing key missing")


def test_a_failure_while_signing_charges_only_once() -> None:
    """If done cannot be built, one error event and one charge."""
    answerer = FakeAnswerer([Final(_FINAL)])
    budget = _budget()
    service = _service(answerer, budget=budget, history=_BrokenHistory("k" * 32))
    events = list(service.stream(REQUEST, USER))
    assert events == [SseError("Assistant not available", ASSISTANT_FAILED)]
    assert budget.charge.call_count == 1
