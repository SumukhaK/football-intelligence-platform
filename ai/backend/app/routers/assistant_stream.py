"""Router for POST /v2/assistant/chat/stream (ADR 037).

Its own file because ``routers/assistant.py`` is also mounted under ``/v1``,
and the stream exists only under ``/v2`` (ADR 014).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Generator
from typing import Annotated

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from starlette.types import Receive, Scope, Send

from backend.app.dependencies import AccountServiceDep, bearer_token
from backend.app.exceptions import AssistantNotAvailableError
from backend.app.schemas.assistant import ChatRequest
from backend.app.services.chat_stream_service import ChatStreamService
from backend.app.utils.sse import ChatStreamEvent, format_event

router = APIRouter(tags=["Assistant"])

_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def _get_stream_service(request: Request) -> ChatStreamService:
    """Read the ChatStreamService from app.state; raise 503 if not loaded."""
    service: ChatStreamService | None = getattr(
        request.app.state, "chat_stream_service", None
    )
    if service is None:
        raise AssistantNotAvailableError(
            "Assistant service is not available. "
            "It is turned off, or its index or provider settings are missing.",
            component="assistant",
        )
    return service


@router.post(
    "/assistant/chat/stream",
    response_class=StreamingResponse,
    summary="Chat with the assistant, streamed as server-sent events",
    description=(
        "The same answer as POST /v2/assistant/chat, sent as it is written: "
        "`delta` events with text, `reset` to throw away text shown so far, "
        "then one `done` with the full ChatResponse, or one `error`. "
        "Sign-in, consent, validation, the safety check and the daily budget "
        "run first, so they return their normal JSON errors (ADR 037)."
    ),
    responses={200: {"content": {"text/event-stream": {}}}},
)
def chat_stream(
    request_body: ChatRequest,
    request: Request,
    accounts: AccountServiceDep,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Stream an answer to a football intelligence question.

    A plain ``def`` so FastAPI runs the pre-checks in its thread pool before
    the response starts; the question is never logged (ADR 022).
    """
    service = _get_stream_service(request)
    token = bearer_token(authorization)
    user = accounts.authenticate(token) if token else None
    return EventStreamResponse(service.stream(request_body, user))


class EventStreamResponse(StreamingResponse):
    """Streams the chat events and closes them when the response ends, however.

    On a disconnect Starlette stops sending but never closes the body
    iterator, and the suspended generator waits for garbage collection
    (backend spike, question 5). Closing the events here runs the stream
    service's charge-and-store step at once, in the thread pool because it
    may call the account store.
    """

    def __init__(self, events: Generator[ChatStreamEvent]) -> None:
        """Frame ``events`` as the contract's server-sent events."""
        super().__init__(
            _framed(events),
            media_type="text/event-stream; charset=utf-8",
            headers=_HEADERS,
        )
        self._events = events

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Send the stream; then close the events, even after a disconnect."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            await run_in_threadpool(self._events.close)


async def _framed(events: Generator[ChatStreamEvent]) -> AsyncIterator[str]:
    """Each event in the contract's framing."""
    async for event in iterate_in_threadpool(events):
        yield format_event(event)
