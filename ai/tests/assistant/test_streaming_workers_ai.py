"""Tests for WorkersAIGenerator.chat_stream (issue #181, ADR 037), no network."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest

from assistant.generation.generator import ToolCall
from assistant.generation.streaming import (
    StreamingGenerator,
    TextPiece,
    ToolCallsPiece,
    UsagePiece,
)
from assistant.workers_ai import WorkersAIClient, WorkersAIError, WorkersAIGenerator

URL = "https://api.cloudflare.com/client/v4/accounts/acc/ai/v1/chat/completions"
Events = Callable[[str], list[tuple[str, dict[str, Any]]]]


def _data(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}"


def _text(content: str) -> str:
    return _data({"choices": [{"index": 0, "delta": {"content": content}}]})


def _tool(piece: dict[str, Any]) -> str:
    return _data({"choices": [{"index": 0, "delta": {"tool_calls": [piece]}}]})


def _last(usage: dict[str, Any] | None) -> str:
    event: dict[str, Any] = {
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]
    }
    if usage is not None:
        event["usage"] = usage
    return _data(event)


_USAGE = {"prompt_tokens": 1132, "completion_tokens": 59, "neurons": 11.9}
_ANSWER = [
    _text("Arsenal "),
    "",
    _text("are favourites."),
    _last(_USAGE),
    "data: [DONE]",
]


class _Reply:
    """One scripted streamed HTTP response."""

    def __init__(
        self, status: int = 200, lines: list[str | Exception] | None = None
    ) -> None:
        self.status_code = status
        self._lines = lines or []
        self.closed = False

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("POST", URL)
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("error", request=request, response=response)

    def iter_lines(self) -> Iterator[str]:
        for line in self._lines:
            if isinstance(line, Exception):
                raise line
            yield line


class FakeStream:
    """Plays back streamed replies like ``httpx.stream`` and records requests."""

    def __init__(self, *replies: _Reply | Exception) -> None:
        self._replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.opened: list[_Reply] = []

    @contextmanager
    def __call__(self, method: str, url: str, **kwargs: Any) -> Iterator[_Reply]:
        self.requests.append({"method": method, "url": url, **kwargs})
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        self.opened.append(reply)
        try:
            yield reply
        finally:
            reply.closed = True


def _generator(stream: FakeStream, post: Any = None) -> WorkersAIGenerator:
    client = WorkersAIClient(
        "acc",
        "secret-token",
        5.0,
        post=post or httpx.post,
        sleep=lambda _: None,
        stream=stream,
    )
    return WorkersAIGenerator(client, "@cf/google/gemma-4-26b-a4b-it", thinking=False)


def test_the_workers_ai_generator_is_a_streaming_generator() -> None:
    """WorkersAIGenerator satisfies the StreamingGenerator protocol."""
    assert isinstance(_generator(FakeStream()), StreamingGenerator)


def test_text_pieces_then_usage_with_cost() -> None:
    """Text comes in order; usage with neurons gives cost_usd, last."""
    pieces = list(_generator(FakeStream(_Reply(lines=_ANSWER))).chat_stream([], []))
    assert pieces == [
        TextPiece("Arsenal "),
        TextPiece("are favourites."),
        UsagePiece(
            prompt_tokens=1132,
            completion_tokens=59,
            cost_usd=pytest.approx(11.9 * 0.011 / 1000),  # type: ignore[arg-type]
        ),
    ]


def test_the_request_asks_for_a_stream_with_usage() -> None:
    """The body sends stream and stream_options with the usual options."""
    stream = FakeStream(_Reply(lines=_ANSWER))
    tools = [{"type": "function", "function": {"name": "predict_match"}}]
    list(_generator(stream).chat_stream([{"role": "user", "content": "Hi"}], tools))
    (request,) = stream.requests
    assert request["method"] == "POST"
    assert request["url"] == URL
    body = request["json"]
    assert body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}
    assert body["tools"] == tools
    assert body["chat_template_kwargs"] == {"enable_thinking": False}


def test_tool_call_fragments_are_joined_by_index() -> None:
    """Fragments over three events become one call with parsed arguments."""
    lines = [
        _tool({"id": "c1", "index": 0, "function": {"name": "predict_match"}}),
        _tool({"index": 0, "function": {"arguments": '{"home_team": "'}}),
        _tool({"index": 0, "function": {"arguments": 'Arsenal"}'}}),
        _last(None),
        "data: [DONE]",
    ]
    pieces = list(_generator(FakeStream(_Reply(lines=lines))).chat_stream([], []))
    assert pieces == [
        ToolCallsPiece([ToolCall("predict_match", {"home_team": "Arsenal"})]),
        UsagePiece(None, None, None),
    ]


def test_unreadable_tool_arguments_become_empty() -> None:
    """Bad argument JSON gives {}, as the non-streaming path does."""
    lines = [
        _tool({"id": "c1", "index": 0, "function": {"name": "x", "arguments": "{"}}),
        "data: [DONE]",
    ]
    pieces = list(_generator(FakeStream(_Reply(lines=lines))).chat_stream([], []))
    assert pieces[0] == ToolCallsPiece([ToolCall("x", {})])


def test_usage_without_neurons_has_no_cost() -> None:
    """Token counts without neurons leave cost unreported."""
    lines = [_text("Hi."), _last({"prompt_tokens": 5, "completion_tokens": 2})]
    pieces = list(_generator(FakeStream(_Reply(lines=lines))).chat_stream([], []))
    assert pieces[-1] == UsagePiece(5, 2, None)


def test_a_server_error_before_the_first_piece_is_retried_once(
    events: Events,
) -> None:
    """A 503 on opening is retried; each attempt is a dependency.call."""
    stream = FakeStream(_Reply(503), _Reply(lines=_ANSWER))
    pieces = list(_generator(stream).chat_stream([], []))
    assert pieces[0] == TextPiece("Arsenal ")
    assert len(stream.requests) == 2
    statuses = [a["status"] for _, a in events("dependency.call")]
    assert statuses == ["http_error", "ok"]


def test_a_break_after_the_first_piece_raises_without_retry() -> None:
    """Once text went out, a broken stream is an error, never a retry."""
    broken = _Reply(lines=[_text("Arsenal "), httpx.ReadError("reset")])
    stream = FakeStream(broken, _Reply(lines=_ANSWER))
    iterator = _generator(stream).chat_stream([], [])
    assert next(iterator) == TextPiece("Arsenal ")
    with pytest.raises(WorkersAIError) as raised:
        next(iterator)
    assert len(stream.requests) == 1
    assert broken.closed
    message = str(raised.value)
    assert "secret-token" not in message
    assert "acc" not in message.split()
    assert "cloudflare" not in message


def test_a_failed_open_never_leaks_the_token_or_url() -> None:
    """After the retries, the error names only the kind of failure."""
    stream = FakeStream(httpx.ConnectError("down"), httpx.ConnectError("down"))
    with pytest.raises(WorkersAIError) as raised:
        list(_generator(stream).chat_stream([], []))
    assert "secret-token" not in str(raised.value)
    assert "cloudflare" not in str(raised.value)


def test_closing_the_iterator_closes_the_response() -> None:
    """close() on the iterator early closes the HTTP response."""
    reply = _Reply(lines=_ANSWER)
    iterator = _generator(FakeStream(reply)).chat_stream([], [])
    next(iterator)
    iterator.close()
    assert reply.closed


class _Post:
    def __init__(self, content: str) -> None:
        self._content = content

    def __call__(self, url: str, **kwargs: Any) -> httpx.Response:
        body = {"choices": [{"message": {"content": self._content}}], "usage": {}}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))


def test_joined_text_equals_chat_content_for_the_same_reply() -> None:
    """The streamed text joined together is what chat() returns."""
    generator = _generator(
        FakeStream(_Reply(lines=_ANSWER)), _Post("Arsenal are favourites.")
    )
    streamed = "".join(
        p.text for p in generator.chat_stream([], []) if isinstance(p, TextPiece)
    )
    assert generator.chat([], []).content == streamed
