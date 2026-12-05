"""Server-sent events for the streamed assistant answer (ADR 037).

The framing is the streaming contract's section 3: every event is an
``event:`` line, one ``data:`` line of compact JSON and a blank line.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from backend.app.schemas.assistant import ChatResponse


@dataclass(frozen=True)
class SseDelta:
    """Answer text that passed the stream gate; append it."""

    text: str


@dataclass(frozen=True)
class SseReset:
    """Throw away the text since the last reset: ``tool_call`` or ``grounding``."""

    reason: str


@dataclass(frozen=True)
class SseDone:
    """The full answer; ends the stream."""

    response: ChatResponse


@dataclass(frozen=True)
class SseError:
    """The model failed after the stream started; ends the stream."""

    error: str
    detail: str


ChatStreamEvent = SseDelta | SseReset | SseDone | SseError


def format_event(event: ChatStreamEvent) -> str:
    """The event exactly as the contract frames it."""
    match event:
        case SseDelta(text=text):
            return _framed("delta", _compact({"text": text}))
        case SseReset(reason=reason):
            return _framed("reset", _compact({"reason": reason}))
        case SseDone(response=response):
            return _framed("done", response.model_dump_json())
        case SseError(error=error, detail=detail):
            return _framed("error", _compact({"error": error, "detail": detail}))


def _compact(payload: dict[str, Any]) -> str:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _framed(name: str, data: str) -> str:
    return f"event: {name}\ndata: {data}\n\n"
