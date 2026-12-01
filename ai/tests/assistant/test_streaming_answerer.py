"""Tests for StreamingAnswerer (issue #183, ADR 037)."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import numpy as np
import pytest

from assistant.generation.generator import ChatTurn, ToolCall
from assistant.generation.streaming import (
    StreamPiece,
    TextPiece,
    ToolCallsPiece,
    UsagePiece,
)
from assistant.ingestion.document import Document
from assistant.prompting.templates import strip_citations
from assistant.retrieval.vector_store import VectorStore
from assistant.services.answer_events import AnswerEvent, Delta, Final, Reset
from assistant.services.assistant_service import (
    AssistantService,
    VectorStoreEmptyError,
)
from assistant.services.streaming_answerer import StreamingAnswerer
from assistant.tools.routing import Route
from assistant.tools.tool import Tool
from tests.assistant.conftest import FakeGenerator, VariedEmbedder

Round = list[StreamPiece]
_CALL = ToolCall("predict_match", {"home_team": "Arsenal"})


class _Script:
    """Plays back one piece list per model call, streamed or not."""

    def __init__(self, rounds: list[Round], log: list[str]) -> None:
        self._rounds = list(rounds)
        self._log = log
        self.closed = 0
        self.tools_offered: list[int] = []

    def generate(self, messages: list[dict[str, str]]) -> str:
        raise AssertionError("A tool-calling generator is used through chat().")

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatTurn:
        pieces = self._next(tools)
        text = "".join(p.text for p in pieces if isinstance(p, TextPiece))
        calls = [c for p in pieces if isinstance(p, ToolCallsPiece) for c in p.calls]
        usage = next(p for p in pieces if isinstance(p, UsagePiece))
        return ChatTurn(text, calls, usage.prompt_tokens, usage.completion_tokens)

    def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Generator[StreamPiece]:
        pieces = self._next(tools)
        try:
            yield from pieces
        finally:
            self.closed += 1

    def _next(self, tools: list[dict[str, Any]]) -> Round:
        self._log.append("model")
        self.tools_offered.append(len(tools))
        return self._rounds.pop(0)


class _Router:
    def __init__(self, route: Route | None, log: list[str]) -> None:
        self._route = route
        self._log = log

    def route(self, question: str) -> Route | None:
        self._log.append("route")
        return self._route


class _LoggingEmbedder(VariedEmbedder):
    def __init__(self, log: list[str]) -> None:
        super().__init__(dim=8)
        self._log = log

    def embed(self, texts: list[str]) -> np.ndarray:
        self._log.append("embed")
        return super().embed(texts)


def _usage(prompt: int = 10, completion: int = 5) -> UsagePiece:
    return UsagePiece(prompt, completion, None)


def _parts(
    docs: list[Document], rounds: list[Round], route: Route | None = None
) -> tuple[dict[str, Any], _Script, list[str]]:
    log: list[str] = []
    store = VectorStore()
    store.add(docs, VariedEmbedder(dim=8).embed([d.text for d in docs]))
    script = _Script(rounds, log)

    def predict(args: Any) -> dict[str, float]:
        log.append("tool")
        return {"home": 0.4712}

    kwargs: dict[str, Any] = {
        "embedder": _LoggingEmbedder(log),
        "generator": script,
        "store": store,
        "model_name": "qwen2.5",
        "top_k": 2,
        "tools": [Tool("predict_match", "Prediction.", {"type": "object"}, predict)],
        "router": _Router(route, log),
        "min_relevance": 0.0,
    }
    return kwargs, script, log


def _events(answerer: StreamingAnswerer, question: str, log: list[str]) -> list[Any]:
    events: list[AnswerEvent] = []
    for event in answerer.answer(question):
        if isinstance(event, Delta):
            log.append("delta")
        events.append(event)
    return events


def _shown(events: list[AnswerEvent]) -> str:
    """Delta text since the last reset, as the app would show it."""
    text = ""
    for event in events:
        if isinstance(event, Reset):
            text = ""
        elif isinstance(event, Delta):
            text += event.text
    return text


def _final(events: list[AnswerEvent]) -> Final:
    assert isinstance(events[-1], Final)
    return events[-1]


_PLAIN: list[Round] = [
    [TextPiece("Arsenal "), TextPiece("win [source: a.md]."), _usage()]
]
_ONE_ROUND: list[Round] = [
    [ToolCallsPiece([_CALL]), _usage(100, 10)],
    [TextPiece("Arsenal "), TextPiece("47%."), _usage(120, 8)],
]
_TWO_ROUNDS: list[Round] = [
    [ToolCallsPiece([_CALL]), _usage()],
    [ToolCallsPiece([_CALL]), _usage()],
    [TextPiece("Arsenal at 47%."), _usage()],
]
_TOOL_ROUND: Round = [ToolCallsPiece([_CALL]), _usage()]
_ROUND_LIMIT: list[Round] = [
    _TOOL_ROUND,
    _TOOL_ROUND,
    _TOOL_ROUND,
    [TextPiece("Best guess: Arsenal."), _usage()],
]


@pytest.mark.parametrize(
    "rounds",
    [_PLAIN, _ONE_ROUND, _TWO_ROUNDS, _ROUND_LIMIT],
    ids=["plain", "one_round", "two_rounds", "round_limit"],
)
def test_joined_text_equals_the_non_streaming_answer(
    sample_docs: list[Document], rounds: list[Round]
) -> None:
    """The shown text is chat()'s answer without citations, for each case."""
    kwargs, _, log = _parts(sample_docs, rounds)
    events = _events(StreamingAnswerer(**kwargs), "Will Arsenal win?", log)
    expected = AssistantService(**_parts(sample_docs, rounds)[0]).chat(
        "Will Arsenal win?"
    )
    final = _final(events)
    assert final.response == expected
    assert _shown(events) == strip_citations(final.response.answer).strip()


def test_the_round_limit_falls_back_like_the_non_streaming_path(
    sample_docs: list[Document], events: Any
) -> None:
    """After three tool rounds the model answers without tools, logged as a fallback."""
    kwargs, script, log = _parts(sample_docs, _ROUND_LIMIT)
    list(StreamingAnswerer(**kwargs).answer("Will Arsenal win?"))
    assert script.tools_offered == [1, 1, 1, 0]
    ((_, attributes),) = events("fallback")
    assert attributes["cause"] == "tool_round_limit"
    assert len(events("assistant.tool")) == 3


def test_no_delta_before_routing_retrieval_and_router_calls(
    sample_docs: list[Document],
) -> None:
    """The model is first called after route and retrieval; deltas come after."""
    kwargs, _, log = _parts(sample_docs, _PLAIN)
    _events(StreamingAnswerer(**kwargs), "Will Arsenal win?", log)
    assert log.index("route") < log.index("embed") < log.index("model")
    assert log.index("model") < log.index("delta")


def test_router_calls_run_before_any_delta(sample_docs: list[Document]) -> None:
    """A routed question's tool calls finish before the model streams."""
    rounds: list[Round] = [[TextPiece("Arsenal won 3."), _usage()]]
    route = Route(calls=[_CALL])
    kwargs, _, log = _parts(sample_docs, rounds, route)
    _events(StreamingAnswerer(**kwargs), "How did Arsenal do?", log)
    assert log[:3] == ["route", "tool", "model"]
    assert "embed" not in log


def test_a_routed_reply_is_one_delta_then_final(sample_docs: list[Document]) -> None:
    """A fixed router reply needs no model and comes as one piece."""
    kwargs, script, log = _parts(sample_docs, [], Route(reply="Not covered."))
    events = _events(StreamingAnswerer(**kwargs), "Who scored most?", log)
    assert events[:-1] == [Delta("Not covered.")]
    final = _final(events)
    assert final.response.model == "router"
    assert final.response.tokens_used == 0
    assert "model" not in log


def test_a_late_tool_call_resets_the_text_before_the_tool_runs(
    sample_docs: list[Document],
) -> None:
    """Text, then a tool call: reset first, then the tool, then the answer."""
    rounds: list[Round] = [
        [TextPiece("Let me check. "), ToolCallsPiece([_CALL]), _usage()],
        [TextPiece("Arsenal at 47%."), _usage()],
    ]
    kwargs, _, log = _parts(sample_docs, rounds)
    seen: list[str] = []
    for event in StreamingAnswerer(**kwargs).answer("Will Arsenal win?"):
        seen.append(type(event).__name__)
        if isinstance(event, Reset):
            assert event.reason == "tool_call"
            assert "tool" not in log
    assert seen == ["Delta", "Reset", "Delta", "Final"]


def test_no_reset_when_no_text_went_out_before_the_call(
    sample_docs: list[Document],
) -> None:
    """Whitespace before a tool call is never shown, so nothing is reset."""
    rounds: list[Round] = [
        [TextPiece("  "), ToolCallsPiece([_CALL]), _usage()],
        [TextPiece("Arsenal at 47%."), _usage()],
    ]
    kwargs, _, log = _parts(sample_docs, rounds)
    events = _events(StreamingAnswerer(**kwargs), "Will Arsenal win?", log)
    assert not any(isinstance(e, Reset) for e in events)


def test_usage_from_every_round_is_summed(sample_docs: list[Document]) -> None:
    """tokens_used adds the prompt and completion tokens of each round."""
    kwargs, _, log = _parts(sample_docs, _ONE_ROUND)
    final = _final(_events(StreamingAnswerer(**kwargs), "Will Arsenal win?", log))
    assert final.response.tokens_used == 100 + 10 + 120 + 8


def test_closing_after_the_first_delta_closes_the_model_stream(
    sample_docs: list[Document],
) -> None:
    """Closing the answerer early stops the model's stream."""
    kwargs, script, _ = _parts(sample_docs, _ONE_ROUND)
    answer = StreamingAnswerer(**kwargs).answer("Will Arsenal win?")
    assert isinstance(next(answer), Delta)
    closed_before = script.closed
    answer.close()
    assert script.closed == closed_before + 1


def test_without_streaming_the_answer_comes_in_one_piece(
    sample_docs: list[Document],
) -> None:
    """A generator that cannot stream gives one Delta and Final."""
    kwargs, _, _ = _parts(sample_docs, [])
    kwargs["generator"] = FakeGenerator(answer="Plain [source: a.md].")
    kwargs["tools"] = []
    events = list(StreamingAnswerer(**kwargs).answer("Question?"))
    assert events[0] == Delta("Plain.")
    assert _final(events).response.answer == "Plain [source: a.md]."


def test_the_question_and_index_are_checked_like_chat(
    sample_docs: list[Document],
) -> None:
    """An empty question and an empty index raise chat()'s exceptions."""
    kwargs, _, _ = _parts(sample_docs, _PLAIN)
    with pytest.raises(ValueError, match="empty"):
        next(StreamingAnswerer(**kwargs).answer("   "))
    kwargs["store"] = VectorStore()
    with pytest.raises(VectorStoreEmptyError):
        next(StreamingAnswerer(**kwargs).answer("Who wins?"))
