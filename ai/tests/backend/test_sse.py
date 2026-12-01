"""Tests for backend.app.utils.sse (streaming contract section 3)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from backend.app.schemas.assistant import ChatResponse
from backend.app.utils.sse import (
    ChatStreamEvent,
    SseDelta,
    SseDone,
    SseError,
    SseReset,
    format_event,
)

FIXTURES = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "plans"
    / "assistant-streaming"
    / "fixtures"
)


def _answer_response() -> ChatResponse:
    return ChatResponse(
        answer="Arsenal are favourites against Chelsea, with a 47% chance to win.",
        sources=[],
        confidence=0.82,
        model="qwen2.5:7b-instruct",
        retrieved_count=3,
        signature="a" * 64,
        questions_left=12,
        resets_at=datetime(2026, 11, 26, tzinfo=UTC),
    )


def test_a_delta_is_two_lines_and_a_blank_line() -> None:
    """event: and data: lines, compact JSON, then a blank line."""
    assert format_event(SseDelta("Hi, there")) == (
        'event: delta\ndata: {"text":"Hi, there"}\n\n'
    )


def test_a_reset_names_its_reason() -> None:
    """A reset carries its reason."""
    assert format_event(SseReset("tool_call")) == (
        'event: reset\ndata: {"reason":"tool_call"}\n\n'
    )


def test_an_error_has_the_usual_error_shape() -> None:
    """An error event's data is the usual {"error","detail"} body."""
    event = SseError("Assistant not available", "Try again.")
    assert format_event(event) == (
        'event: error\ndata: {"error":"Assistant not available",'
        '"detail":"Try again."}\n\n'
    )


def test_non_ascii_text_is_kept_as_written() -> None:
    """JSON is UTF-8, not ASCII-escaped."""
    assert format_event(SseDelta("Mbappé — 47%")) == (
        'event: delta\ndata: {"text":"Mbappé — 47%"}\n\n'
    )


def test_done_is_the_chat_response_json() -> None:
    """done's data is exactly ChatResponse.model_dump_json()."""
    response = _answer_response()
    assert format_event(SseDone(response)) == (
        f"event: done\ndata: {response.model_dump_json()}\n\n"
    )


def test_the_answer_fixture_is_rebuilt_byte_for_byte() -> None:
    """The contract's answer.sse comes out of the formatter unchanged."""
    events: list[ChatStreamEvent] = [
        SseDelta("Arsenal are favourites"),
        SseDelta(" against Chelsea,"),
        SseDelta(" with a 47% chance to win."),
        SseDone(_answer_response()),
    ]
    expected = (FIXTURES / "answer.sse").read_bytes()
    assert "".join(format_event(e) for e in events).encode("utf-8") == expected
