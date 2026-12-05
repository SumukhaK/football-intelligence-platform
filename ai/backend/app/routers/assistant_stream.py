"""Router for POST /v2/assistant/chat/stream (ADR 037).

Its own file because ``routers/assistant.py`` is also mounted under ``/v1``,
and the stream exists only under ``/v2`` (ADR 014).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Generator
from typing import Annotated, cast

from anyio import CancelScope
from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from backend.app.dependencies import AccountServiceDep, bearer_token
from backend.app.exceptions import AssistantNotAvailableError
from backend.app.schemas.assistant import ChatRequest
from backend.app.services.chat_stream_service import ChatStreamService
from backend.app.utils.sse import ChatStreamEvent, format_event

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Assistant"])

_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

KEEPALIVE_SECONDS = 10.0
_KEEPALIVE = ": keep-alive\n\n"
_END = object()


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

    def __init__(
        self,
        events: Generator[ChatStreamEvent],
        keepalive_seconds: float = KEEPALIVE_SECONDS,
    ) -> None:
        """Frame ``events`` as the contract's server-sent events."""
        self._events = events
        self._keepalive_seconds = keepalive_seconds
        self._pending: asyncio.Future[object] | None = None
        self._closing = False
        super().__init__(
            self._framed(),
            media_type="text/event-stream; charset=utf-8",
            headers=_HEADERS,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Send the stream; then close the events, even after a disconnect."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            # A read still queued for its thread is skipped. One already
            # inside next(events) must finish first (closing a running
            # generator fails), so the wait is shielded from the disconnect.
            # ponytail: unbounded; the model call's own timeout ends it.
            self._closing = True
            with CancelScope(shield=True):
                if self._pending is not None:
                    await asyncio.wait({self._pending})
                    _log_unread_error(self._pending)
                await run_in_threadpool(self._events.close)

    def _next(self) -> object:
        """The next event, or ``_END``; run in the thread pool."""
        # ponytail: check-then-read race; a read that starts just as the
        # client leaves still runs once, as before keep-alives.
        if self._closing:
            return _END
        return next(self._events, _END)

    async def _framed(self) -> AsyncIterator[str]:
        """Each event in the contract's framing.

        A comment line goes out after every ``keepalive_seconds`` without an
        event, so a client's read timeout and idle proxies do not close a
        stream whose model is still thinking (issue #228).
        """
        while True:
            if self._pending is None:
                self._pending = asyncio.ensure_future(run_in_threadpool(self._next))
            done, _ = await asyncio.wait(
                {self._pending}, timeout=self._keepalive_seconds
            )
            if not done:
                yield _KEEPALIVE
                continue
            event = self._pending.result()
            self._pending = None
            if event is _END:
                return
            yield format_event(cast(ChatStreamEvent, event))


def _log_unread_error(read: asyncio.Future[object]) -> None:
    """Log an error from a read nobody will see, as a disconnect leaves it."""
    error = None if read.cancelled() else read.exception()
    if error is not None:
        logger.warning(
            "Assistant stream failed after the client left: %s",
            type(error).__name__,
            exc_info=error,
        )
