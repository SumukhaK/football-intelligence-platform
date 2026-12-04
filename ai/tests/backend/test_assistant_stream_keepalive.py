"""Keep-alive comments on POST /v2/assistant/chat/stream (issue #228, ADR 037)."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Generator

from starlette.requests import ClientDisconnect
from starlette.types import Message

from backend.app.routers.assistant_stream import EventStreamResponse
from backend.app.utils.sse import ChatStreamEvent, SseDelta

KEEPALIVE = ": keep-alive\n\n"


def _slow_events(
    release: threading.Event, closed: list[bool], entered: threading.Event
) -> Generator[ChatStreamEvent]:
    """Waits for ``release`` before its one event, like a model still thinking."""
    entered.set()
    try:
        release.wait(timeout=5)
        yield SseDelta("Arsenal")
    finally:
        closed.append(True)


def test_a_silent_model_gets_keepalive_comments_then_its_event() -> None:
    """Comment lines fill the silence; the event still follows them."""
    release, closed, entered = threading.Event(), [], threading.Event()
    response = EventStreamResponse(_slow_events(release, closed, entered), 0.01)

    async def run() -> list[str]:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk)
            if chunk == KEEPALIVE:
                release.set()
        return chunks

    chunks = asyncio.run(run())
    delta = 'event: delta\ndata: {"text":"Arsenal"}\n\n'
    assert chunks[0] == KEEPALIVE
    assert chunks.count(delta) == 1
    assert set(chunks) == {KEEPALIVE, delta}
    assert closed == [True]


def test_a_fast_model_gets_no_keepalive() -> None:
    """Events that arrive in time are sent as they are, with no comment."""

    def events() -> Generator[ChatStreamEvent]:
        yield SseDelta("one")

    response = EventStreamResponse(events())

    async def run() -> list[str]:
        return [chunk async for chunk in response.body_iterator]

    assert asyncio.run(run()) == ['event: delta\ndata: {"text":"one"}\n\n']


def test_a_disconnect_on_a_keepalive_waits_for_the_model_then_closes() -> None:
    """Closing while a thread is inside next(events) would fail; it waits."""
    release, closed, entered = threading.Event(), [], threading.Event()
    response = EventStreamResponse(_slow_events(release, closed, entered), 0.01)

    async def receive() -> Message:
        await asyncio.Event().wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message.get("body"):
            # The model must be mid-answer, not still queued for a thread.
            await asyncio.to_thread(entered.wait, 5)
            release.set()
            raise OSError("client went away")

    async def run() -> None:
        scope = {"type": "http", "asgi": {"spec_version": "2.4"}}
        try:
            await response(scope, receive, send)
        except ClientDisconnect:
            pass
        assert closed == [True]

    asyncio.run(run())
