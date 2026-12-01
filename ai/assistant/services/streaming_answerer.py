"""Answers a question as a stream of events, through the tool rounds (ADR 037).

It follows the same steps as ``AssistantService.chat()``: route, retrieve,
run the router's calls, then let the model call tools before it answers.
Answer text goes out only through a :class:`StreamGate`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Generator, Sequence
from dataclasses import replace
from datetime import date
from typing import Any

from assistant.embeddings.embedder import Embedder
from assistant.generation.generator import ChatTurn
from assistant.generation.generator import Generator as TextGenerator
from assistant.generation.streaming import (
    StreamingGenerator,
    TextPiece,
    ToolCallsPiece,
    UsagePiece,
)
from assistant.prompting.templates import DEFAULT_MIN_RELEVANCE, strip_citations
from assistant.retrieval.vector_store import VectorStore
from assistant.services.answer_events import AnswerEvent, Delta, Final, Reset
from assistant.services.assistant_service import (
    _MAX_TOOL_ROUNDS,
    AssistantResponse,
    AssistantService,
    VectorStoreEmptyError,
    _build_sources,
    _compute_confidence,
    _routed_reply,
)
from assistant.services.stream_gate import GateStep, StreamGate
from assistant.services.tool_runner import ToolRunner
from assistant.services.turn import PreparedTurn, TurnPreparer, TurnStats, plus
from assistant.tools.routing import Router
from assistant.tools.tool import Tool
from shared.telemetry.events import EventName, emit
from shared.telemetry.tracing import tracer

logger = logging.getLogger(__name__)
# What one streamed model call returns to the round loop.
_Round = Generator[AnswerEvent, None, ChatTurn]


class StreamingAnswerer:
    """Streams an answer built from the same parts as ``AssistantService``."""

    def __init__(
        self,
        embedder: Embedder,
        generator: TextGenerator,
        store: VectorStore,
        model_name: str,
        top_k: int = 5,
        tools: Sequence[Tool] = (),
        today: Callable[[], date] = date.today,
        router: Router | None = None,
        clock: Callable[[], float] = time.monotonic,
        min_relevance: float = DEFAULT_MIN_RELEVANCE,
    ) -> None:
        """Take the same arguments as ``AssistantService``."""
        self._service = AssistantService(
            embedder,
            generator,
            store,
            model_name,
            top_k,
            tools,
            today,
            router,
            clock,
            min_relevance,
        )
        self._generator = generator
        self._store = store
        self._model_name = model_name
        self._tools = tuple(tools)
        self._tool_runner = ToolRunner(self._tools, clock)
        self._preparer = TurnPreparer(
            embedder,
            store,
            top_k,
            router,
            today,
            min_relevance,
            self._tool_runner,
            clock,
        )

    def answer(
        self, question: str, history: Sequence[dict[str, str]] = ()
    ) -> Generator[AnswerEvent]:
        """Yield ``Delta`` and ``Reset`` events, then one ``Final``.

        Raises the same errors as ``AssistantService.chat()``. Closing the
        generator early closes the model's stream.
        """
        generator = self._generator
        if not self._tools or not isinstance(generator, StreamingGenerator):
            # Fakes and providers that cannot stream answer in one piece.
            response = self._service.chat(question, history)
            yield Delta(strip_citations(response.answer))
            yield Final(response)
            return
        prepared = self._preparer.prepare(self._checked(question), history)
        if prepared.routed_reply is not None:
            yield Delta(prepared.routed_reply)
            yield Final(_routed_reply(prepared.routed_reply))
            return
        answer = yield from self._rounds(generator, prepared)
        yield Final(self._response(answer, prepared))

    def _checked(self, question: str) -> str:
        """The question as ``chat()`` accepts it, or ``chat()``'s exception."""
        question = question.strip()
        if not question:
            raise ValueError("Question must not be empty.")
        if self._store.is_empty():
            raise VectorStoreEmptyError(
                "The knowledge base index is empty. "
                "Run the assistant pipeline to build the index first."
            )
        return question

    def _rounds(
        self, generator: StreamingGenerator, prepared: PreparedTurn
    ) -> Generator[AnswerEvent, None, str]:
        """Let the model call tools, round by round, as ``_answer`` does."""
        schemas = [tool.schema() for tool in self._tools]
        for round_ in range(1, _MAX_TOOL_ROUNDS + 1):
            step = yield from self._round(generator, prepared, schemas, round_)
            if not step.tool_calls:
                return step.content
            self._tool_runner.run_calls(
                prepared.messages, step.tool_calls, prepared.stats, step.content
            )
        emit(
            logger,
            EventName.FALLBACK,
            "Tool round limit reached; answering without tools",
            from_path="tool_calling",
            to_path="answer_without_tools",
            cause="tool_round_limit",
        )
        final = _MAX_TOOL_ROUNDS + 1
        step = yield from self._round(generator, prepared, [], final)
        return step.content

    def _round(
        self,
        generator: StreamingGenerator,
        prepared: PreparedTurn,
        schemas: list[dict[str, Any]],
        round_: int,
    ) -> _Round:
        """Stream one model call in its span; reset if text came before a tool."""
        # Not the current span: it stays open across yields to the caller.
        span = tracer().start_span("assistant.generate")
        span.set_attribute("round", round_)
        span.set_attribute("model", self._model_name)
        pieces = generator.chat_stream(prepared.messages, schemas)
        gate, text, calls, shown = StreamGate(None), "", [], False
        try:
            for piece in pieces:
                if isinstance(piece, TextPiece):
                    text += piece.text
                    shown = (yield from _released(gate.feed(piece.text))) or shown
                elif isinstance(piece, ToolCallsPiece):
                    calls += piece.calls
                elif isinstance(piece, UsagePiece):
                    _add_usage(prepared.stats, piece)
        finally:
            pieces.close()
            span.end()
        if calls and shown:
            yield Reset("tool_call")
        elif not calls:
            yield from _released(gate.finish())
        return ChatTurn(text, calls)

    def _response(self, answer: str, prepared: PreparedTurn) -> AssistantResponse:
        """The answer by ``AssistantService._response()``'s rules, with its tokens."""
        stats, retrieved = prepared.stats, prepared.retrieved
        response = AssistantResponse(
            answer=answer,
            sources=_build_sources(retrieved),
            confidence=_compute_confidence(retrieved, answer),
            model=self._model_name,
            retrieved_count=len(retrieved),
        )
        return replace(
            response, tokens_used=plus(stats.prompt_tokens, stats.completion_tokens)
        )


def _released(step: GateStep) -> Generator[AnswerEvent, None, bool]:
    """Yield the gate's release as a ``Delta``; True when something went out."""
    if step.release:
        yield Delta(step.release)
        return True
    return False


def _add_usage(stats: TurnStats, piece: UsagePiece) -> None:
    stats.add_usage(
        ChatTurn("", [], piece.prompt_tokens, piece.completion_tokens, piece.cost_usd)
    )
