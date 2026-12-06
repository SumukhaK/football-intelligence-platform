"""Tests for evaluation.stream_client (issue #188, contract section 3)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from evaluation.stream_client import (
    STREAM_PATH,
    StreamAsker,
    ask_streamed,
    check_stream,
    parse_events,
)

FIXTURES = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "plans"
    / "assistant-streaming"
    / "fixtures"
)


def _read(name: str) -> str:
    return (FIXTURES / f"{name}.sse").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "resets"),
    [
        ("answer", []),
        ("tool_reset", ["tool_call"]),
        ("grounding_reset", ["grounding"]),
        ("refusal", []),
        ("router", []),
    ],
)
def test_every_answered_fixture_passes_the_checks(name: str, resets: list[str]) -> None:
    """Each fixture ending in done parses, and its deltas match done.answer."""
    streamed = check_stream(parse_events(_read(name)))
    assert streamed.problems == []
    assert streamed.response is not None
    assert streamed.shown.strip() == streamed.response["answer"]
    assert streamed.resets == resets


def test_an_error_event_fails_the_case() -> None:
    """error.sse ends with an error, so the case fails."""
    streamed = check_stream(parse_events(_read("error")))
    assert streamed.response is None
    assert streamed.problems == ["error event: Assistant not available"]


def test_a_truncated_stream_has_no_terminal_event() -> None:
    """truncated.sse stops without done or error."""
    streamed = check_stream(parse_events(_read("truncated")))
    assert streamed.problems == ["no terminal event"]


def test_deltas_that_differ_from_done_are_flagged() -> None:
    """Joined deltas since the last reset must equal done.answer."""
    text = _read("answer").replace('chance to win."}', 'chance."}', 1)
    streamed = check_stream(parse_events(text))
    assert streamed.problems == ["deltas differ from done.answer"]


def test_comments_ids_and_unknown_events_are_ignored() -> None:
    """Clients ignore comment, id: and retry: lines and unknown events."""
    text = (
        ": keep-alive\nid: 7\nretry: 1000\n\n"
        "event: ping\ndata: {}\n\n"
        'event: delta\ndata: {"text":"Hi."}\n\n'
        'event: done\ndata: {"answer":"Hi."}\n\n'
    )
    streamed = check_stream(parse_events(text))
    assert streamed.problems == []
    assert streamed.shown == "Hi."


def test_text_after_the_terminal_event_is_flagged() -> None:
    """A stream ends with exactly one terminal event."""
    text = _read("router") + 'event: delta\ndata: {"text":"more"}\n\n'
    streamed = check_stream(parse_events(text))
    assert streamed.problems == ["events after the terminal event"]


def _client(body: str) -> TestClient:
    app = FastAPI()

    @app.post(STREAM_PATH)
    def stream() -> StreamingResponse:
        return StreamingResponse(iter([body]), media_type="text/event-stream")

    return TestClient(app)


def test_time_to_first_delta_is_not_the_whole_answer() -> None:
    """The first delta is timed when it arrives, not when the answer ends."""
    app = FastAPI()

    async def events() -> AsyncIterator[str]:
        yield 'event: delta\ndata: {"text":"Hi."}\n\n'
        await asyncio.sleep(1.0)
        yield 'event: done\ndata: {"answer":"Hi."}\n\n'

    @app.post(STREAM_PATH)
    def stream() -> StreamingResponse:
        return StreamingResponse(events(), media_type="text/event-stream")

    with TestClient(app) as client:
        started = time.monotonic()
        answer = ask_streamed(client, {"message": "Hi?"})
        total_ms = (time.monotonic() - started) * 1000
    assert answer.problems == []
    assert answer.ttft_ms is not None
    assert total_ms >= 1000
    assert answer.ttft_ms < 500


def test_a_failed_check_fails_the_case() -> None:
    """StreamAsker.passed keeps a case's own verdict unless its stream failed."""
    with _client(_read("truncated")) as client:
        asker = StreamAsker(client)
        asker.ask("Arsenal?")
    assert asker.passed("Arsenal?", True) is False
    assert asker.passed("Chelsea?", True) is True
    assert asker.passed("Chelsea?", False) is False


def test_the_asker_keeps_answers_resets_and_failures() -> None:
    """StreamAsker returns done's answer and records what each stream did."""
    with _client(_read("tool_reset")) as client:
        asker = StreamAsker(client)
        answer = asker.ask("Leeds?")
    assert answer == ("The model gives Leeds a 38% chance against Brentford.")
    assert asker.resets == ["tool_call"]
    assert asker.failed == {}
    assert len(asker.ttfts) == 1
    assert "0 failed checks" in asker.summary()


def test_a_failed_stream_marks_its_question() -> None:
    """A stream without done fails its case and still returns the shown text."""
    with _client(_read("truncated")) as client:
        asker = StreamAsker(client)
        answer = asker.ask("Arsenal?")
    assert answer == "Arsenal are favourites"
    assert asker.failed == {"Arsenal?": ["no terminal event"]}
    assert "STREAM-FAIL  Arsenal?: no terminal event" in asker.summary()
