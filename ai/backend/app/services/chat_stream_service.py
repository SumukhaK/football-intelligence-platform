"""ChatStreamService: the assistant's answer as server-sent events (ADR 037).

The pre-checks run before the stream starts, so they keep their HTTP errors.
The answer is signed, charged and stored once, when ``done`` is built; an
error or a disconnect charges what was used, and a disconnect is stored as
``stopped`` (contract section 5).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Protocol

from assistant.prompting.templates import strip_citations
from assistant.services.answer_events import AnswerEvent, Delta, Final, Reset
from assistant.services.assistant_service import AssistantResponse
from assistant.services.turn import TurnStats
from backend.app.schemas.assistant import ChatRequest, ChatResponse
from backend.app.services.account_store import User
from backend.app.services.chat_service import (
    ASSISTANT_FAILED,
    ChatService,
    Precheck,
    Refusal,
    with_favourite,
)
from backend.app.utils.sse import (
    ChatStreamEvent,
    SseDelta,
    SseDone,
    SseError,
    SseReset,
)

logger = logging.getLogger(__name__)
ASSISTANT_NOT_AVAILABLE = "Assistant not available"


class Answerer(Protocol):
    """What the stream needs from ``StreamingAnswerer``."""

    def answer(
        self,
        question: str,
        history: list[dict[str, str]],
        on_usage: Callable[[TurnStats], None] | None = None,
    ) -> Generator[AnswerEvent]:
        """Yield the answer's events."""
        ...


@dataclass
class _Usage:
    """What a stream has used so far, to charge it when it stops early."""

    stats: TurnStats | None = None
    # Characters shown since the model last reported its completion tokens.
    unreported_chars: int = 0
    _seen_completion: int | None = None

    def track(self, stats: TurnStats) -> None:
        """Keep the answerer's live usage counts."""
        self.stats = stats

    def shown(self, text: str) -> None:
        """Count text sent to the user."""
        self._sync()
        self.unreported_chars += len(text)

    def tokens(self) -> int | None:
        """Reported tokens plus characters shown since the last report, / 4.

        None when the model reported nothing at all, which the budget charges
        as a typical answer (ADR 036).
        """
        self._sync()
        prompt = self.stats.prompt_tokens if self.stats else None
        completion = self.stats.completion_tokens if self.stats else None
        if prompt is None and completion is None:
            return None
        return (prompt or 0) + (completion or 0) + self.unreported_chars // 4

    def _sync(self) -> None:
        """A new completion report covers the text shown before it."""
        completion = self.stats.completion_tokens if self.stats else None
        if completion != self._seen_completion:
            self._seen_completion = completion
            self.unreported_chars = 0


class ChatStreamService:
    """Streams the assistant's answer, with ``ChatService``'s checks and records."""

    def __init__(self, chat: ChatService, answerer: Answerer, model_name: str) -> None:
        """Use ``chat``'s checks, budget and records around ``answerer``."""
        self._chat = chat
        self._answerer = answerer
        self._model_name = model_name

    def stream(
        self, request: ChatRequest, user: User | None
    ) -> Generator[ChatStreamEvent]:
        """Run the pre-checks now, then return the answer's events.

        Raises:
            The same errors as :meth:`ChatService.chat` before the stream starts.
        """
        check = self._chat.precheck(request, user)
        if check.refusal is not None:
            return self._refused(request, user, check.refusal)
        return self._answered(request, user, check)

    def _refused(
        self, request: ChatRequest, user: User | None, refusal: Refusal
    ) -> Generator[ChatStreamEvent]:
        """A refusal as one delta and done, recorded as ``chat()`` records it."""
        self._chat.save_question(user, request, refusal.outcome, refusal.response.model)
        response = self._chat.signed(refusal.response, _who(user), request)
        yield SseDelta(response.answer)
        yield SseDone(response)

    def _answered(
        self, request: ChatRequest, user: User | None, check: Precheck
    ) -> Generator[ChatStreamEvent]:
        """The model's answer; ``finally`` charges and stores a stopped one."""
        usage, finished = _Usage(), False
        events = self._answerer.answer(
            with_favourite(request), check.history.messages, on_usage=usage.track
        )
        try:
            for event in events:
                if isinstance(event, Final):
                    finished = True
                    yield SseDone(self._done(request, user, event.response))
                elif isinstance(event, Reset):
                    yield SseReset(event.reason)
                elif isinstance(event, Delta):
                    usage.shown(event.text)
                    yield SseDelta(event.text)
        except Exception as exc:
            finished = True
            # Provider errors can name local URLs; log the type, never return it.
            logger.warning(
                "Assistant stream failed: %s", type(exc).__name__, exc_info=exc
            )
            self._chat.charge(user, usage.tokens())
            yield SseError(ASSISTANT_NOT_AVAILABLE, ASSISTANT_FAILED)
        finally:
            events.close()
            if not finished:
                self._chat.charge(user, usage.tokens())
                self._chat.save_question(user, request, "stopped", self._model_name)

    def _done(
        self, request: ChatRequest, user: User | None, result: AssistantResponse
    ) -> ChatResponse:
        """The response ``chat()`` would return: charged, stored and signed."""
        # Sources and citations go to the logs, not to users (ADR 029).
        response = ChatResponse(
            answer=strip_citations(result.answer),
            sources=[],
            confidence=result.confidence,
            model=result.model,
            retrieved_count=result.retrieved_count,
        )
        # Signed first: if signing fails, the error path charges, and only once.
        signed = self._chat.signed(response, _who(user), request)
        self._chat.charge(user, result.tokens_used, signed)
        self._chat.save_question(user, request, "answered", signed.model)
        return signed


def _who(user: User | None) -> str:
    return user.email if user is not None else "anonymous"
