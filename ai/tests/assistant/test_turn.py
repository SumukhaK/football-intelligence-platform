"""Tests for assistant.services.turn."""

from __future__ import annotations

from datetime import date
from typing import Any

from assistant.generation.generator import ToolCall
from assistant.ingestion.document import Document
from assistant.retrieval.vector_store import VectorStore
from assistant.services.tool_runner import ToolRunner
from assistant.services.turn import TurnPreparer
from assistant.tools.routing import Route
from assistant.tools.tool import Tool
from tests.assistant.conftest import VariedEmbedder


class _FixedRouter:
    def __init__(self, route: Route | None) -> None:
        self._route = route

    def route(self, question: str) -> Route | None:
        return self._route


class _CountingEmbedder(VariedEmbedder):
    def __init__(self) -> None:
        super().__init__(dim=8)
        self.calls = 0

    def embed(self, texts: list[str]) -> Any:
        self.calls += 1
        return super().embed(texts)


def _preparer(
    docs: list[Document], route: Route | None, embedder: _CountingEmbedder
) -> TurnPreparer:
    store = VectorStore()
    store.add(docs, VariedEmbedder(dim=8).embed([d.text for d in docs]))
    tool = Tool("team_matches", "Results.", {"type": "object"}, lambda a: {"won": 3})
    return TurnPreparer(
        embedder=embedder,
        store=store,
        top_k=2,
        router=_FixedRouter(route),
        today=lambda: date(2026, 12, 1),
        min_relevance=0.0,
        tool_runner=ToolRunner([tool], clock=lambda: 0.0),
        clock=lambda: 0.0,
    )


def test_a_routed_reply_comes_back_without_retrieval(
    sample_docs: list[Document],
) -> None:
    """A fixed router reply is returned as routed_reply; nothing is embedded."""
    embedder = _CountingEmbedder()
    preparer = _preparer(sample_docs, Route(reply="Not covered."), embedder)

    prepared = preparer.prepare("Who scored most goals?", ())

    assert prepared.routed_reply == "Not covered."
    assert prepared.retrieved == []
    assert embedder.calls == 0


def test_an_unrouted_question_retrieves(sample_docs: list[Document]) -> None:
    """With no route the question is embedded and documents are retrieved."""
    embedder = _CountingEmbedder()
    preparer = _preparer(sample_docs, None, embedder)

    prepared = preparer.prepare("What is the model accuracy?", ())

    assert prepared.routed_reply is None
    assert prepared.route is None
    assert len(prepared.retrieved) == 2
    assert embedder.calls == 1
    assert prepared.messages[-1]["role"] == "user"


def test_router_calls_append_tool_messages(sample_docs: list[Document]) -> None:
    """A routed question runs its calls and appends them to the messages."""
    embedder = _CountingEmbedder()
    route = Route(calls=[ToolCall("team_matches", {"team": "Arsenal"})])
    preparer = _preparer(sample_docs, route, embedder)

    prepared = preparer.prepare("How did Arsenal do?", ())

    assert [m["role"] for m in prepared.messages[-2:]] == ["assistant", "tool"]
    assert prepared.retrieved == []
    assert prepared.stats.tools_run == ["team_matches"]
    assert embedder.calls == 0
