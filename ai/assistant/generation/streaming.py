"""Pieces of a streamed model reply, and the protocol that yields them (ADR 037)."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from assistant.generation.generator import ToolCall


@dataclass(frozen=True)
class TextPiece:
    """Some answer text, possibly only whitespace."""

    text: str


@dataclass(frozen=True)
class ToolCallsPiece:
    """The complete, parsed tool calls of this reply."""

    calls: list[ToolCall]


@dataclass(frozen=True)
class UsagePiece:
    """The last piece of a reply; None means the provider did not report it."""

    prompt_tokens: int | None
    completion_tokens: int | None
    cost_usd: float | None


StreamPiece = TextPiece | ToolCallsPiece | UsagePiece


@runtime_checkable
class StreamingGenerator(Protocol):
    """A chat generator that can hand back its reply piece by piece."""

    def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Generator[StreamPiece]:
        """Yield text pieces in order, at most one tool-calls piece, usage last."""
        ...
