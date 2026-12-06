"""Tests for POST /v2/assistant/chat/stream (issue #187, ADR 037, the contract)."""

from __future__ import annotations

import asyncio
import gc
import json
from collections.abc import Generator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Message

from assistant.services.answer_events import AnswerEvent, Delta, Final, Reset
from assistant.services.assistant_service import AssistantResponse
from backend.app.config import Settings
from backend.app.consent import CONSENT_VERSION
from backend.app.dependencies import get_account_service
from backend.app.main import create_app
from backend.app.routers.assistant_stream import EventStreamResponse
from backend.app.services.account_store import User
from backend.app.services.assistant_budget import Allowance, BudgetExhaustedError
from backend.app.services.chat_history import ChatHistory
from backend.app.services.chat_service import ChatService
from backend.app.services.chat_stream_service import ChatStreamService
from backend.app.utils.sse import ChatStreamEvent, SseDelta
from shared.telemetry.context import get_request_id

FIXTURES = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "plans"
    / "assistant-streaming"
    / "fixtures"
)
PATH = "/v2/assistant/chat/stream"
MODEL = "qwen2.5:7b-instruct"
EMAIL = "sam@example.com"
USER = User(email=EMAIL, password_hash="x", created_at="2026-11-25T00:00:00Z")
SIGNED_IN = {"Authorization": "Bearer test-token"}
QUESTION = {"message": "Will Arsenal win?", "conversation_id": "conv-1234"}


class FakeAnswerer:
    """Plays back answer events and remembers the request ID it ran under."""

    def __init__(self, events: Sequence[AnswerEvent | Exception]) -> None:
        self._events = list(events)
        self.request_ids: list[str | None] = []

    def answer(
        self,
        question: str,
        history: Sequence[dict[str, str]] = (),
        on_usage: Any = None,
    ) -> Generator[AnswerEvent]:
        for event in self._events:
            self.request_ids.append(get_request_id())
            if isinstance(event, Exception):
                raise event
            yield event


class FixedSignature(ChatHistory):
    """Signs every answer with the fixtures' 64 ``a`` characters."""

    def sign(self, user: str, conversation_id: str, answer: str) -> str:
        return "a" * 64


def _budget(questions_left: int) -> MagicMock:
    budget = MagicMock()
    budget.allowance.return_value = Allowance(
        questions_left, datetime(2026, 11, 26, tzinfo=UTC)
    )
    return budget


def _final(answer: str, confidence: float = 0.0, retrieved: int = 0) -> Final:
    return Final(AssistantResponse(answer, [], confidence, MODEL, retrieved, 500))


def _app(settings: Settings | None = None) -> FastAPI:
    with patch("backend.app.main.get_settings", return_value=settings or Settings()):
        return create_app()


def _client(
    events: Sequence[AnswerEvent | Exception],
    budget: Any = None,
    safety: Any = None,
    settings: Settings | None = None,
) -> tuple[TestClient, FakeAnswerer]:
    """A client whose stream service plays back ``events``; the bearer is USER."""
    app = _app(settings)
    answerer = FakeAnswerer(events)
    chat = ChatService(
        MagicMock(), safety, MagicMock(), FixedSignature("k" * 32), budget
    )
    app.state.chat_stream_service = ChatStreamService(chat, answerer, MODEL)
    accounts = MagicMock()
    accounts.authenticate.return_value = USER
    app.dependency_overrides[get_account_service] = lambda: accounts
    return TestClient(app, raise_server_exceptions=False), answerer


def _fixture(name: str) -> bytes:
    return (FIXTURES / f"{name}.sse").read_bytes()


def test_an_answer_matches_its_fixture_byte_for_byte() -> None:
    """answer.sse: a first question answered in three pieces."""
    client, _ = _client(
        [
            Delta("Arsenal are favourites"),
            Delta(" against Chelsea,"),
            Delta(" with a 47% chance to win."),
            Final(
                AssistantResponse(
                    "Arsenal are favourites against Chelsea, with a 47% chance to win.",
                    [],
                    0.82,
                    MODEL,
                    3,
                    500,
                )
            ),
        ],
        budget=_budget(12),
    )
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.status_code == 200
    assert response.content == _fixture("answer")


def test_a_late_tool_call_matches_its_fixture() -> None:
    """tool_reset.sse: text, a tool_call reset, then the answer."""
    client, _ = _client(
        [
            Delta("Let me check the latest prediction."),
            Reset("tool_call"),
            Delta("The model gives Leeds a 38% chance"),
            Delta(" against Brentford."),
            _final("The model gives Leeds a 38% chance against Brentford."),
        ],
        budget=_budget(11),
    )
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.content == _fixture("tool_reset")


def test_a_grounding_retry_matches_its_fixture() -> None:
    """grounding_reset.sse: a follow-up asked again after an invented number."""
    client, _ = _client(
        [
            Delta("Their chance is"),
            Reset("grounding"),
            Delta("Their chance is 31%"),
            Delta(", from the latest prediction."),
            _final("Their chance is 31%, from the latest prediction."),
        ],
        budget=_budget(10),
    )
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.content == _fixture("grounding_reset")


def test_a_refusal_matches_its_fixture() -> None:
    """refusal.sse: signed out, no conversation_id, so no signature or budget."""
    safety = MagicMock()
    safety.harmful_categories.return_value = ["S1"]
    client, answerer = _client([], budget=_budget(1), safety=safety)
    response = client.post(PATH, json={"message": "How do I hurt the referee?"})
    assert response.content == _fixture("refusal")
    assert answerer.request_ids == []


def test_a_router_reply_matches_its_fixture() -> None:
    """router.sse: a fixed season-router reply in one piece."""
    text = (
        "I answer questions about the Premier League, Bundesliga, La Liga, "
        "Serie A and Ligue 1."
    )
    client, _ = _client(
        [Delta(text), Final(AssistantResponse(text, [], 0.0, "router", 0, 0))],
        budget=_budget(9),
    )
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.content == _fixture("router")


def test_a_model_failure_matches_its_fixture() -> None:
    """error.sse: the model fails after one piece."""
    client, _ = _client([Delta("Arsenal are"), RuntimeError("http://10.0.0.5 down")])
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.content == _fixture("error")
    assert b"10.0.0.5" not in response.content


def test_the_stream_has_the_contract_headers() -> None:
    """Content type, no caching, no proxy buffering, and a request ID."""
    client, _ = _client([Delta("Hi."), _final("Hi.")])
    response = client.post(PATH, json={"message": "Hi?"})
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["x-request-id"]


def test_log_lines_while_streaming_carry_the_request_id() -> None:
    """The answerer runs under the request's ID for every event it yields."""
    client, answerer = _client([Delta("Hi."), _final("Hi.")])
    response = client.post(PATH, json={"message": "Hi?"})
    assert answerer.request_ids
    assert set(answerer.request_ids) == {response.headers["x-request-id"]}


def test_an_empty_message_is_a_422() -> None:
    """Validation fails before any stream starts."""
    client, _ = _client([])
    response = client.post(PATH, json={"message": ""})
    assert response.status_code == 422


def test_a_used_up_budget_is_a_429_with_no_stream() -> None:
    """The budget check runs before the response starts."""
    budget = _budget(0)
    budget.check.side_effect = BudgetExhaustedError("You've used today's questions.")
    client, answerer = _client([Delta("never")], budget=budget)
    response = client.post(PATH, json=QUESTION, headers=SIGNED_IN)
    assert response.status_code == 429
    assert response.headers["content-type"].startswith("application/json")
    assert answerer.request_ids == []


def test_no_stream_service_is_a_503() -> None:
    """When the assistant did not load, the route answers 503."""
    client = TestClient(_app(), raise_server_exceptions=False)
    response = client.post(PATH, json={"message": "Hi?"})
    assert response.status_code == 503
    assert response.json()["error"]


def test_turned_off_the_route_is_a_404() -> None:
    """ASSISTANT_STREAMING=false leaves the route out, so the app falls back."""
    client, _ = _client([], settings=Settings(assistant_streaming=False))
    assert client.post(PATH, json={"message": "Hi?"}).status_code == 404


@pytest.mark.parametrize(
    "path", ["/v1/assistant/chat/stream", "/assistant/chat/stream"]
)
def test_the_stream_is_only_under_v2(path: str) -> None:
    """Never under /v1 or without a prefix (ADR 014)."""
    client, _ = _client([Delta("Hi."), _final("Hi.")])
    assert client.post(path, json={"message": "Hi?"}).status_code == 404


def _signed_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    settings = Settings(auth_required=True, accounts_path=tmp_path / "a.json")
    app = _app(settings)
    chat = ChatService(MagicMock(), None, None, FixedSignature("k" * 32), None)
    answerer = FakeAnswerer([Delta("Hi."), _final("Hi.")])
    app.state.chat_stream_service = ChatStreamService(chat, answerer, MODEL)
    return app, TestClient(app, raise_server_exceptions=False)


def test_with_accounts_on_a_signed_out_request_is_a_401(tmp_path: Path) -> None:
    """The consent guard applies to the stream as to the other /v2 data routes."""
    _, client = _signed_app(tmp_path)
    response = client.post(PATH, json={"message": "Hi?"})
    assert response.status_code == 401


def test_with_accounts_on_consent_is_needed_then_it_streams(tmp_path: Path) -> None:
    """A signed-in user without consent gets 403; after consent, the stream."""
    app, client = _signed_app(tmp_path)
    code = app.state.account_service.create_invite(EMAIL)
    token = client.post(
        "/v2/auth/redeem-invite",
        json={"email": EMAIL, "code": code, "password": "correct horse battery"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        client.post(PATH, json={"message": "Hi?"}, headers=headers).status_code == 403
    )
    client.post("/v2/me/consent", json={"version": CONSENT_VERSION}, headers=headers)
    response = client.post(PATH, json={"message": "Hi?"}, headers=headers)
    assert response.status_code == 200
    assert response.text.startswith("event: delta\n")


class _ClosingAnswerer(FakeAnswerer):
    """Records when the stream service closes it."""

    closed = False

    def answer(
        self,
        question: str,
        history: Sequence[dict[str, str]] = (),
        on_usage: Any = None,
    ) -> Generator[AnswerEvent]:
        try:
            yield from super().answer(question, history, on_usage)
        finally:
            self.closed = True


def test_a_disconnect_closes_charges_and_stores_stopped_at_once() -> None:
    """Under a real server a failed send must run the cleanup, not wait for GC."""
    app = _app()
    answerer = _ClosingAnswerer(
        [Delta("Arsenal are"), Delta(" favourites"), _final("x")]
    )
    accounts, budget = MagicMock(), _budget(5)
    chat = ChatService(MagicMock(), None, accounts, FixedSignature("k" * 32), budget)
    app.state.chat_stream_service = ChatStreamService(chat, answerer, MODEL)
    users = MagicMock()
    users.authenticate.return_value = USER
    app.dependency_overrides[get_account_service] = lambda: users
    body = json.dumps(QUESTION).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": PATH,
        "raw_path": PATH.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"content-type", b"application/json"),
            (b"authorization", b"Bearer test-token"),
            (b"content-length", str(len(body)).encode()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8000),
        "state": {},
    }
    bodies = 0

    async def receive() -> Message:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: Message) -> None:
        nonlocal bodies
        if message["type"] == "http.response.body":
            bodies += 1
            if bodies == 2:
                raise OSError("client went away")

    kept: list[BaseException] = []

    async def run() -> None:
        try:
            await app(scope, receive, send)
        except Exception as exc:  # noqa: BLE001 - kept, as a server's logs keep it
            # Holding the error keeps its frames, and with them the body
            # iterator, alive, as on a real server until the next GC.
            kept.append(exc)
        # Checked while the loop still runs: asyncio.run's shutdown would
        # finalise the body iterator and hide a missing cleanup.
        assert answerer.closed
        accounts.record_question.assert_called_once_with(
            USER, QUESTION["message"], "stopped", MODEL, "conv-1234"
        )
        budget.charge.assert_called_once()

    gc.disable()
    try:
        asyncio.run(run())
    finally:
        gc.enable()


def test_the_response_closes_its_events_when_sending_fails() -> None:
    """EventStreamResponse closes the events itself, without waiting for GC."""
    closed: list[bool] = []

    def events() -> Generator[ChatStreamEvent]:
        try:
            yield SseDelta("one")
            yield SseDelta("two")
        finally:
            closed.append(True)

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body" and message.get("body"):
            raise OSError("client went away")

    async def run() -> None:
        response = EventStreamResponse(events())
        scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
        try:
            await response(scope, receive, send)
        except Exception as exc:  # noqa: BLE001 - the disconnect itself
            kept.append(exc)
        assert closed == [True]

    kept: list[BaseException] = []
    gc.disable()
    try:
        asyncio.run(run())
    finally:
        gc.enable()
