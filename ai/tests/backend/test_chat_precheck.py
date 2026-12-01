"""Tests for ChatService.precheck, the checks that run before any answer."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.app.schemas.assistant import ChatRequest, HistoryTurn
from backend.app.services.account_service import AccountService
from backend.app.services.account_store import JsonAccountStore, User
from backend.app.services.assistant_budget import AssistantBudget, BudgetExhaustedError
from backend.app.services.chat_history import ChatHistory
from backend.app.services.chat_service import ChatService

EMAIL = "sam@example.com"


@pytest.fixture()
def accounts(tmp_path: Path) -> AccountService:
    service = AccountService(JsonAccountStore(tmp_path / "accounts.json"))
    code = service.create_invite(EMAIL)
    service.redeem_invite(EMAIL, code, "correct horse battery")
    return service


def _user(accounts: AccountService) -> User:
    user = accounts._store.get_user(EMAIL)  # noqa: SLF001
    assert user is not None
    return user


def _safety(categories: list[str]) -> MagicMock:
    safety = MagicMock()
    safety.harmful_categories.return_value = categories
    return safety


def test_a_safe_question_passes_its_checked_history_through(
    accounts: AccountService,
) -> None:
    """No refusal; the history the model may see comes back, signed turns kept."""
    history = ChatHistory("k" * 32)
    answer = "Arsenal at 47%."
    request = ChatRequest(
        message="And the draw?",
        conversation_id="conv-1234",
        history=[
            HistoryTurn(role="user", content="Who wins?"),
            HistoryTurn(
                role="assistant",
                content=answer,
                signature=history.sign(EMAIL, "conv-1234", answer),
            ),
        ],
    )
    assistant = MagicMock()
    service = ChatService(assistant, _safety([]), accounts, history)

    check = service.precheck(request, _user(accounts))

    assert check.refusal is None
    assert [m["content"] for m in check.history.messages] == ["Who wins?", answer]
    assistant.chat.assert_not_called()


def test_a_harmful_question_gives_the_refusal_and_a_strike(
    accounts: AccountService,
) -> None:
    """The refusal and its outcome come back; the strike is added once."""
    service = ChatService(MagicMock(), _safety(["S1"]), accounts)

    check = service.precheck(ChatRequest(message="Hurt the ref?"), _user(accounts))

    assert check.refusal is not None
    assert check.refusal.response.model == "safety"
    assert check.refusal.outcome == "strike"
    assert _user(accounts).strikes == 1


def test_a_used_up_budget_raises_before_any_answer(
    accounts: AccountService, tmp_path: Path
) -> None:
    """The budget check raises the same error chat() raises."""
    budget = AssistantBudget(
        JsonAccountStore(tmp_path / "budget.json"),
        per_user=3_000,
        total=100_000,
        tokens_per_answer=3_000,
        clock=lambda: datetime(2026, 12, 1, tzinfo=UTC),
    )
    budget.charge(EMAIL, 3_000)
    assistant = MagicMock()
    service = ChatService(assistant, _safety([]), accounts, budget=budget)

    with pytest.raises(BudgetExhaustedError):
        service.precheck(ChatRequest(message="Who wins?"), _user(accounts))
    assistant.chat.assert_not_called()
