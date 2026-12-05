"""Everything that happens before the first model call of an answer."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from assistant.embeddings.embedder import Embedder
from assistant.generation.generator import ChatTurn
from assistant.prompting.templates import build_messages
from assistant.retrieval.retriever import RetrievedDoc, retrieve
from assistant.retrieval.vector_store import VectorStore
from assistant.services.tool_runner import ToolRunner
from assistant.tools.routing import Route, Router
from shared.telemetry.tracing import tracer


@dataclass
class TurnStats:
    """What happened while answering one question, for its telemetry."""

    started: float
    rounds: int = 0
    tools_run: list[str] = field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    history_turns: int = 0
    history_chars: int = 0

    def add_usage(self, step: ChatTurn) -> None:
        """Add one model call's reported usage; unreported stays None."""
        self.prompt_tokens = plus(self.prompt_tokens, step.prompt_tokens)
        self.completion_tokens = plus(self.completion_tokens, step.completion_tokens)
        self.cost_usd = plus(self.cost_usd, step.cost_usd)


def plus[N: (int, float)](total: N | None, part: N | None) -> N | None:
    """Sum two counts where None means not reported."""
    if part is None:
        return total
    return part if total is None else total + part


@dataclass(frozen=True)
class PreparedTurn:
    """A question ready for the model: its messages and what led to them."""

    messages: list[dict[str, Any]]
    retrieved: list[RetrievedDoc]
    route: Route | None
    routed_reply: str | None
    stats: TurnStats


class TurnPreparer:
    """Routes, retrieves and builds the messages for one question."""

    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        top_k: int,
        router: Router | None,
        today: Callable[[], date],
        min_relevance: float,
        tool_runner: ToolRunner,
        clock: Callable[[], float],
    ) -> None:
        """Bind the retrieval parts, the router and the tool runner."""
        self._embedder = embedder
        self._store = store
        self._top_k = top_k
        self._router = router
        self._today = today
        self._min_relevance = min_relevance
        self._tool_runner = tool_runner
        self._clock = clock

    def prepare(self, question: str, history: Sequence[dict[str, str]]) -> PreparedTurn:
        """Do what comes before the first model call for ``question``."""
        stats = TurnStats(self._clock(), history_turns=len(history))
        stats.history_chars = sum(len(message["content"]) for message in history)
        route = self._route(question)
        if route is not None and route.reply is not None:
            return PreparedTurn([], [], route, route.reply, stats)
        # A routed question already has its data; documents would only distract.
        retrieved = self._retrieve(question) if route is None else []
        # Routed season questions need today's date to read their tool results;
        # on other questions it made the 7B model refuse documented answers.
        today = self._today() if route is not None else None
        messages: list[dict[str, Any]] = list(
            build_messages(
                question,
                retrieved,
                min_relevance=self._min_relevance,
                today=today,
                history=history,
            )
        )
        if route is not None:
            self._tool_runner.run_calls(messages, route.calls, stats)
        return PreparedTurn(messages, retrieved, route, None, stats)

    def _route(self, question: str) -> Route | None:
        """Ask the season router whether it answers ``question``, in a span."""
        if self._router is None:
            return None
        with tracer().start_as_current_span("assistant.route") as span:
            route = self._router.route(question)
            span.set_attribute("routed", route is not None)
            return route

    def _retrieve(self, question: str) -> list[RetrievedDoc]:
        with tracer().start_as_current_span("assistant.retrieve") as span:
            with tracer().start_as_current_span("assistant.embed"):
                query_emb = self._embedder.embed([question])[0]
            retrieved = retrieve(query_emb, self._store, self._top_k)
            span.set_attribute("retrieved_count", len(retrieved))
            return retrieved
