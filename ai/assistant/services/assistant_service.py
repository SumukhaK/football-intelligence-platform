"""AssistantService — orchestrates the RAG pipeline end-to-end."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, TypeVar

from assistant.embeddings.embedder import Embedder
from assistant.generation.generator import Generator, ToolCallingGenerator
from assistant.grounding import ungrounded_numbers
from assistant.prompting.templates import DEFAULT_MIN_RELEVANCE, cited_sources
from assistant.retrieval.retriever import RetrievedDoc
from assistant.retrieval.vector_store import VectorStore
from assistant.services.tool_runner import ToolRunner
from assistant.services.turn import TurnPreparer, TurnStats, plus
from assistant.tools.routing import Router
from assistant.tools.tool import Tool
from shared.telemetry.events import EventName, emit
from shared.telemetry.tracing import tracer

logger = logging.getLogger(__name__)
_T = TypeVar("_T")


@dataclass(frozen=True)
class SourceDocument:
    """A retrieved document with its relevance score and a short excerpt."""

    source: str
    excerpt: str
    relevance_score: float


@dataclass(frozen=True)
class AssistantResponse:
    """Full response from the assistant including answer and retrieved sources."""

    answer: str
    sources: list[SourceDocument]
    confidence: float
    model: str
    retrieved_count: int
    # Prompt plus completion tokens, for the daily budget (ADR 036); None when
    # the model did not report them.
    tokens_used: int | None = None


_EXCERPT_LENGTH = 200
_NO_INFO_MARKER = "I don't have enough information"
# A question needs one or two calls (prediction, then explanation); the cap
# stops a model that keeps calling tools from looping forever.
_MAX_TOOL_ROUNDS = 3


class AssistantService:
    """Retrieval-augmented generation service for football questions.

    Composes: embed → retrieve → prompt → generate → structured response.
    When given tools and a tool-calling generator, the model may call them
    before answering, so its numbers come from the platform's own APIs.
    """

    def __init__(
        self,
        embedder: Embedder,
        generator: Generator,
        store: VectorStore,
        model_name: str,
        top_k: int = 5,
        tools: Sequence[Tool] = (),
        today: Callable[[], date] = date.today,
        router: Router | None = None,
        clock: Callable[[], float] = time.monotonic,
        min_relevance: float = DEFAULT_MIN_RELEVANCE,
    ) -> None:
        """Initialise with injected components, optional tools and a router.

        ``min_relevance`` is the index's retrieval cut-off (ADR 025).
        """
        self._embedder = embedder
        self._generator = generator
        self._store = store
        self._model_name = model_name
        self._tools = tuple(tools)
        self._min_relevance = min_relevance
        self._clock = clock
        # Read the clock through self, so a clock swapped in later times every part.
        self._tool_runner = ToolRunner(self._tools, lambda: self._clock())
        self._preparer = TurnPreparer(
            embedder=embedder,
            store=store,
            top_k=top_k,
            router=router,
            today=today,
            min_relevance=min_relevance,
            tool_runner=self._tool_runner,
            clock=lambda: self._clock(),
        )

    def chat(
        self, question: str, history: Sequence[dict[str, str]] = ()
    ) -> AssistantResponse:
        """Answer *question* using RAG over the local knowledge base.

        ``history`` is the chat so far, checked and trimmed by the caller
        (ADR 030); it helps the model read follow-ups but is never a source.

        Raises:
            ValueError: When *question* is empty.
            :exc:`VectorStoreEmptyError`: When the index has not been built.
        """
        question = question.strip()
        if not question:
            raise ValueError("Question must not be empty.")
        if self._store.is_empty():
            raise VectorStoreEmptyError(
                "The knowledge base index is empty. "
                "Run the assistant pipeline to build the index first."
            )

        prepared = self._preparer.prepare(question, history)
        turn, retrieved = prepared.stats, prepared.retrieved
        if prepared.routed_reply is not None:
            response = _routed_reply(prepared.routed_reply)
            self.log_answer(question, response, [], turn, routed=True)
            return response
        answer = self._answer(prepared.messages, turn)
        if history:
            answer = self._recheck(prepared.messages, answer, turn)
        response = replace(
            self._response(answer, retrieved),
            tokens_used=plus(turn.prompt_tokens, turn.completion_tokens),
        )
        self.log_answer(question, response, retrieved, turn, routed=False)
        return response

    def _recheck(
        self, messages: list[dict[str, Any]], answer: str, turn: TurnStats
    ) -> str:
        """Ask once more when a follow-up's numbers came from no tool this turn.

        With history in view the model may reuse or work out an earlier
        number instead of calling the tool again (ADR 030). The sources are
        this turn's user message and tool results, never earlier answers.
        """
        invented = ungrounded_numbers(answer, grounding_sources(messages))
        if not invented:
            return answer
        ask_again(messages, answer, invented)
        return self._answer(messages, turn)

    def log_answer(
        self,
        question: str,
        response: AssistantResponse,
        retrieved: list[RetrievedDoc],
        turn: TurnStats,
        routed: bool,
        ttft_ms: int | None = None,
        streamed: bool = False,
    ) -> None:
        """Log ``assistant.answer``, with ``ttft_ms`` and ``streamed`` (ADR 037)."""
        path = "model_with_tools" if turn.tools_run else "router" if routed else "model"
        emit(
            logger,
            EventName.ASSISTANT_ANSWER,
            f"Chat answered on the {path} path",
            path=path,
            question_chars=len(question),
            retrieved_count=len(retrieved),
            top_score=round(retrieved[0][1], 4) if retrieved else None,
            confidence=response.confidence,
            tool_rounds=turn.rounds,
            model=response.model,
            prompt_tokens=turn.prompt_tokens,
            completion_tokens=turn.completion_tokens,
            cost_usd=None if turn.cost_usd is None else round(turn.cost_usd, 6),
            duration_ms=round((self._clock() - turn.started) * 1000),
            sources=[source.source for source in response.sources],
            cited=cited_sources(response.answer),
            history_turns=turn.history_turns,
            history_tokens=turn.history_chars // 4,
            ttft_ms=ttft_ms,
            streamed=streamed,
        )
        if _NO_INFO_MARKER in response.answer:
            _log_abstain(bool(retrieved or turn.rounds))

    def _response(
        self, answer: str, retrieved: list[RetrievedDoc]
    ) -> AssistantResponse:
        confidence = _compute_confidence(retrieved, answer)
        return AssistantResponse(
            answer=answer,
            sources=_build_sources(retrieved),
            confidence=confidence,
            model=self._model_name,
            retrieved_count=len(retrieved),
        )

    def _generate(self, round_: int, call: Callable[[], _T]) -> _T:
        """Make model call number ``round_`` of this answer, in a span."""
        with tracer().start_as_current_span("assistant.generate") as span:
            span.set_attribute("round", round_)
            span.set_attribute("model", self._model_name)
            return call()

    def _answer(self, messages: list[dict[str, Any]], turn: TurnStats) -> str:
        """Generate the answer, running any tool calls the model makes first."""
        generator = self._generator
        if not self._tools or not isinstance(generator, ToolCallingGenerator):
            return self._generate(1, lambda: generator.generate(messages))
        schemas = [tool.schema() for tool in self._tools]
        for round_ in range(1, _MAX_TOOL_ROUNDS + 1):
            step = self._generate(round_, lambda: generator.chat(messages, schemas))
            turn.add_usage(step)
            if not step.tool_calls:
                return step.content
            self._tool_runner.run_calls(messages, step.tool_calls, turn, step.content)
        emit(
            logger,
            EventName.FALLBACK,
            "Tool round limit reached; answering without tools",
            from_path="tool_calling",
            to_path="answer_without_tools",
            cause="tool_round_limit",
        )
        final = _MAX_TOOL_ROUNDS + 1
        step = self._generate(final, lambda: generator.chat(messages, []))
        turn.add_usage(step)
        return step.content


class VectorStoreEmptyError(RuntimeError):
    """Raised when the vector store has not been populated."""


def _log_abstain(had_material: bool) -> None:
    """Log ``assistant.abstain`` for an answer that says it does not know."""
    emit(
        logger,
        EventName.ASSISTANT_ABSTAIN,
        "The answer says the assistant does not know",
        reason="model_declined" if had_material else "no_retrieval",
    )


def grounding_sources(messages: list[dict[str, Any]]) -> list[str]:
    """What a follow-up's numbers may come from: user messages and tool results."""
    return [m["content"] for m in messages if m["role"] in ("user", "tool")]


def ask_again(messages: list[dict[str, Any]], answer: str, invented: list[str]) -> None:
    """Log the grounding retry and ask the model for the tools' numbers only."""
    emit(
        logger,
        EventName.GUARDRAIL_EVENT,
        "A follow-up answer used numbers no tool returned; asking again",
        kind="grounding",
        outcome="retried",
    )
    messages.append({"role": "assistant", "content": answer})
    messages.append(
        {
            "role": "user",
            "content": f"These numbers came from no tool in this turn: "
            f"{', '.join(invented)}. Call the tool again and answer with "
            "its numbers only.",
        }
    )


def _routed_reply(reply: str) -> AssistantResponse:
    """A fixed reply chosen by the router; no model or retrieval was used."""
    return AssistantResponse(
        answer=reply,
        sources=[],
        confidence=0.0,
        model="router",
        retrieved_count=0,
        tokens_used=0,
    )


def _build_sources(retrieved: list[RetrievedDoc]) -> list[SourceDocument]:
    seen: set[str] = set()
    sources: list[SourceDocument] = []
    for doc, score in retrieved:
        if doc.source in seen:
            continue
        seen.add(doc.source)
        excerpt = doc.text.strip()[:_EXCERPT_LENGTH].replace("\n", " ")
        sources.append(
            SourceDocument(
                source=doc.metadata.get("filename", doc.source),
                excerpt=excerpt,
                relevance_score=round(score, 4),
            )
        )
    return sources


def _compute_confidence(retrieved: list[RetrievedDoc], answer: str) -> float:
    if not retrieved:
        return 0.0
    top_score = retrieved[0][1]
    if _NO_INFO_MARKER in answer:
        return round(top_score * 0.3, 4)
    return round(top_score, 4)
