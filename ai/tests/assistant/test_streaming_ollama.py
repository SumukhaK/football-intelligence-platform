"""Tests for OllamaGenerator.chat_stream (issue #180, ADR 037)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from assistant.generation.generator import (
    OllamaGenerationError,
    OllamaGenerator,
    ToolCall,
)
from assistant.generation.streaming import (
    StreamingGenerator,
    TextPiece,
    ToolCallsPiece,
    UsagePiece,
)


def _chunk(
    content: str = "",
    calls: list[tuple[str, dict[str, Any]]] | None = None,
    done: bool = False,
    prompt: int | None = None,
    completion: int | None = None,
) -> SimpleNamespace:
    tool_calls = [
        SimpleNamespace(function=SimpleNamespace(name=name, arguments=args))
        for name, args in calls or []
    ]
    return SimpleNamespace(
        message=SimpleNamespace(content=content, tool_calls=tool_calls or None),
        done=done,
        prompt_eval_count=prompt,
        eval_count=completion,
    )


class _FakeStream:
    """A scripted Ollama stream; only an explicit close() marks it closed."""

    def __init__(self, chunks: list[Any], fail_after: int | None = None) -> None:
        self._chunks = list(chunks)
        self._fail_after = fail_after
        self._index = 0
        self.closed = False

    def __iter__(self) -> _FakeStream:
        return self

    def __next__(self) -> Any:
        if self._fail_after is not None and self._index == self._fail_after:
            raise ConnectionError("connection reset")
        if self._index >= len(self._chunks):
            raise StopIteration
        self._index += 1
        return self._chunks[self._index - 1]

    def close(self) -> None:
        """Close the stream, as Ollama's iterator would."""
        self.closed = True


def _generator() -> OllamaGenerator:
    return OllamaGenerator(model="qwen2.5:7b-instruct", base_url="http://localhost")


def _stream_with(stream: _FakeStream) -> Any:
    return patch("ollama.Client", return_value=SimpleNamespace(chat=lambda **k: stream))


_ANSWER = [
    _chunk("Arsenal "),
    _chunk("are "),
    _chunk("favourites."),
    _chunk(done=True, prompt=1131, completion=67),
]


def test_the_ollama_generator_is_a_streaming_generator() -> None:
    """OllamaGenerator satisfies the StreamingGenerator protocol."""
    assert isinstance(_generator(), StreamingGenerator)


def test_text_pieces_come_in_order_and_usage_comes_last() -> None:
    """Each chunk's text is one piece, then exactly one UsagePiece."""
    with _stream_with(_FakeStream(_ANSWER)):
        pieces = list(_generator().chat_stream([], []))
    assert pieces == [
        TextPiece("Arsenal "),
        TextPiece("are "),
        TextPiece("favourites."),
        UsagePiece(prompt_tokens=1131, completion_tokens=67, cost_usd=None),
    ]


def test_stream_is_requested_with_tools_and_options() -> None:
    """chat_stream asks Ollama for a stream with the tools and options."""
    seen: dict[str, Any] = {}

    def chat(**kwargs: Any) -> _FakeStream:
        seen.update(kwargs)
        return _FakeStream(_ANSWER)

    tools = [{"type": "function", "function": {"name": "predict_match"}}]
    with patch("ollama.Client", return_value=SimpleNamespace(chat=chat)):
        list(_generator().chat_stream([{"role": "user", "content": "Hi"}], tools))
    assert seen["stream"] is True
    assert seen["tools"] == tools
    assert seen["options"] == {"temperature": 0.1, "num_predict": 1024}


def test_tool_calls_become_one_tool_calls_piece() -> None:
    """Tool calls in a chunk are one complete ToolCallsPiece before usage."""
    args = {"home_team": "Arsenal", "away_team": "Chelsea"}
    chunks = [
        _chunk(calls=[("predict_match", args)]),
        _chunk(done=True, prompt=1038, completion=37),
    ]
    with _stream_with(_FakeStream(chunks)):
        pieces = list(_generator().chat_stream([], []))
    assert pieces == [
        ToolCallsPiece([ToolCall("predict_match", args)]),
        UsagePiece(prompt_tokens=1038, completion_tokens=37, cost_usd=None),
    ]


def test_tool_calls_over_several_chunks_still_give_one_piece() -> None:
    """Calls from more than one chunk are gathered into a single piece."""
    chunks = [
        _chunk(calls=[("predict_match", {"home_team": "A"})]),
        _chunk(calls=[("explain_match", {"home_team": "A"})]),
        _chunk(done=True),
    ]
    with _stream_with(_FakeStream(chunks)):
        pieces = list(_generator().chat_stream([], []))
    assert [type(p) for p in pieces] == [ToolCallsPiece, UsagePiece]
    assert [c.name for c in pieces[0].calls] == ["predict_match", "explain_match"]  # type: ignore[union-attr]


def test_an_error_mid_stream_raises_ollama_generation_error() -> None:
    """A failure after some text raises OllamaGenerationError."""
    stream = _FakeStream(_ANSWER, fail_after=2)
    with _stream_with(stream):
        iterator = _generator().chat_stream([], [])
        assert next(iterator) == TextPiece("Arsenal ")
        assert next(iterator) == TextPiece("are ")
        with pytest.raises(OllamaGenerationError):
            next(iterator)
    assert stream.closed


def test_an_error_opening_the_stream_raises_ollama_generation_error() -> None:
    """A failure before the first chunk raises OllamaGenerationError too."""

    def chat(**kwargs: Any) -> Any:
        raise ConnectionError("refused")

    with patch("ollama.Client", return_value=SimpleNamespace(chat=chat)):
        with pytest.raises(OllamaGenerationError):
            list(_generator().chat_stream([], []))


def test_closing_the_iterator_closes_the_ollama_stream() -> None:
    """close() on the iterator early closes the upstream stream."""
    stream = _FakeStream(_ANSWER)
    with _stream_with(stream):
        iterator = _generator().chat_stream([], [])
        next(iterator)
        iterator.close()
    assert stream.closed


def test_joined_text_equals_chat_content_for_the_same_reply() -> None:
    """The streamed text joined together is what chat() returns."""
    with _stream_with(_FakeStream(_ANSWER)):
        streamed = "".join(
            p.text for p in _generator().chat_stream([], []) if isinstance(p, TextPiece)
        )
    reply = SimpleNamespace(
        message=SimpleNamespace(content="Arsenal are favourites.", tool_calls=None),
        prompt_eval_count=1131,
        eval_count=67,
    )
    with patch("ollama.Client", return_value=SimpleNamespace(chat=lambda **k: reply)):
        assert _generator().chat([], []).content == streamed
