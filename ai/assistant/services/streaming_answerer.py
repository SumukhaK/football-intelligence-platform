"""Answers a question as a stream of events, through the tool rounds (ADR 037).

It follows the same steps as ``AssistantService.chat()``: route, retrieve,
run the router's calls, then let the model call tools before it answers.
Answer text goes out only through a :class:`StreamGate`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from opentelemetry.trace import StatusCode

from assistant.embeddings.embedder import Embedder
from assistant.generation.generator import ChatTurn, ToolCall
from assistant.generation.generator import Generator as TextGenerator
from assistant.generation.streaming import (
    StreamingGenerator,
    StreamPiece,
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
    ask_again,
    grounding_sources,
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
_Round = Generator[AnswerEvent, None, tuple[ChatTurn, list[str]]]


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
        parts = (embedder, generator, store, model_name, top_k, tools, today)
        self._service = AssistantService(*parts, router, clock, min_relevance)
        self._generator = generator
        self._store = store
        self._model_name = model_name
        self._tools = tuple(tools)
        self._clock = clock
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
        self,
        question: str,
        history: Sequence[dict[str, str]] = (),
        on_usage: Callable[[TurnStats], None] | None = None,
    ) -> Generator[AnswerEvent]:
        """Yield ``Delta`` and ``Reset`` events, then one ``Final``.

        Raises the same errors as ``AssistantService.chat()``. Closing the
        generator early closes the model's stream. ``on_usage`` gets the
        turn's live usage counts, so a caller can charge a stopped answer.
        """
        generator = self._generator
        if not self._tools or not isinstance(generator, StreamingGenerator):
            # Fakes and providers that cannot stream answer in one piece.
            response = self._service.chat(question, history)
            yield Delta(strip_citations(response.answer))
            yield Final(response)
            return
        prepared = self._preparer.prepare(self._checked(question), history)
        if on_usage is not None:
            on_usage(prepared.stats)
        first_text: float | None = None
        events = self._events(generator, prepared, checked=bool(history))
        try:
            for event in events:
                if first_text is None and isinstance(event, Delta):
                    first_text = self._clock()
                if isinstance(event, Final):
                    self._log(question, event.response, prepared, first_text)
                yield event
        finally:
            # Closing this generator must close the model stream at once, not at GC.
            events.close()

    def _events(
        self, generator: StreamingGenerator, prepared: PreparedTurn, checked: bool
    ) -> Generator[AnswerEvent]:
        """The answer's events; a follow-up with invented numbers is asked again.

        ``checked`` follows ``_recheck``'s rule: only a follow-up's numbers
        are checked, and only once.
        """
        if prepared.routed_reply is not None:
            yield Delta(prepared.routed_reply)
            yield Final(_routed_reply(prepared.routed_reply))
            return
        answer, invented = yield from self._rounds(generator, prepared, checked)
        if invented:
            ask_again(prepared.messages, answer, invented)
            yield Reset("grounding")
            answer, _ = yield from self._rounds(generator, prepared, False)
        yield Final(self._response(answer, prepared))

    def _log(
        self,
        question: str,
        response: AssistantResponse,
        prepared: PreparedTurn,
        first_text: float | None,
    ) -> None:
        """Log ``assistant.answer`` as ``chat()`` does, plus the stream's timing."""
        ttft_ms = None
        if first_text is not None:
            ttft_ms = round((first_text - prepared.stats.started) * 1000)
        self._service.log_answer(
            question,
            response,
            prepared.retrieved,
            prepared.stats,
            routed=prepared.routed_reply is not None,
            ttft_ms=ttft_ms,
            streamed=True,
        )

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
        self, generator: StreamingGenerator, prepared: PreparedTurn, checked: bool
    ) -> Generator[AnswerEvent, None, tuple[str, list[str]]]:
        """Let the model call tools, round by round, as ``_answer`` does.

        Returns the answer and any invented numbers that stopped it.
        """
        schemas = [tool.schema() for tool in self._tools]
        for round_ in range(1, _MAX_TOOL_ROUNDS + 1):
            step, invented = yield from self._round(
                generator, prepared, schemas, round_, checked
            )
            if invented or not step.tool_calls:
                return step.content, invented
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
        step, invented = yield from self._round(generator, prepared, [], final, checked)
        return step.content, invented

    def _round(
        self,
        generator: StreamingGenerator,
        prepared: PreparedTurn,
        schemas: list[dict[str, Any]],
        round_: int,
        checked: bool,
    ) -> _Round:
        """Stream one model call in its span; reset if text came before a tool.

        Returns the model's turn and any invented numbers that stopped it.
        """
        # Not the current span: it stays open across yields to the caller.
        span = tracer().start_span("assistant.generate")
        span.set_attribute("round", round_)
        span.set_attribute("model", self._model_name)
        sources = grounding_sources(prepared.messages) if checked else None
        gate, reply = StreamGate(sources), _Reply()
        pieces = generator.chat_stream(prepared.messages, schemas)
        try:
            for piece in pieces:
                if not (yield from reply.take(piece, gate, prepared.stats)):
                    break
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(StatusCode.ERROR, type(exc).__name__)
            raise
        finally:
            pieces.close()
            span.end()
        if reply.invented and not reply.reported:
            _add_usage(prepared.stats, _estimated_usage(prepared.messages, reply.text))
        if not reply.invented and reply.calls and reply.shown:
            yield Reset("tool_call")
        elif not reply.invented and not reply.calls:
            yield from reply.finish(gate)
        return ChatTurn(reply.text, reply.calls), reply.invented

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


@dataclass
class _Reply:
    """What one streamed model call has said so far."""

    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    shown: bool = False
    invented: list[str] = field(default_factory=list)
    # Whether the provider reported this reply's usage before it ended.
    reported: bool = False

    def take(
        self, piece: StreamPiece, gate: StreamGate, stats: TurnStats
    ) -> Generator[AnswerEvent, None, bool]:
        """Use one piece; False when invented numbers stop the reply."""
        if isinstance(piece, TextPiece):
            self.text += piece.text
            return (yield from self._release(gate.feed(piece.text)))
        if isinstance(piece, ToolCallsPiece):
            self.calls += piece.calls
        else:
            self.reported = True
            _add_usage(stats, piece)
        return True

    def finish(self, gate: StreamGate) -> Generator[AnswerEvent, None, bool]:
        """Release what the gate still holds at the end of the reply."""
        return (yield from self._release(gate.finish()))

    def _release(self, step: GateStep) -> Generator[AnswerEvent, None, bool]:
        """Yield the gate's release; False when it found invented numbers."""
        if step.ungrounded:
            self.invented = step.ungrounded
            return False
        if step.release:
            self.shown = True
            yield Delta(step.release)
        return True


def _estimated_usage(messages: list[dict[str, Any]], text: str) -> UsagePiece:
    """A stopped round's usage: its messages and its text, characters / 4 (#215).

    The gate closes the stream before the provider reports the round's usage,
    so it is estimated the way an unreported count is elsewhere.
    """
    prompt_chars = sum(len(str(message.get("content") or "")) for message in messages)
    return UsagePiece(prompt_chars // 4, len(text) // 4, None)


def _add_usage(stats: TurnStats, piece: UsagePiece) -> None:
    stats.add_usage(
        ChatTurn("", [], piece.prompt_tokens, piece.completion_tokens, piece.cost_usd)
    )
