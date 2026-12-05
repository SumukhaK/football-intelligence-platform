"""What the streaming assistant yields while it answers (ADR 037)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from assistant.services.assistant_service import AssistantResponse


@dataclass(frozen=True)
class Delta:
    """Answer text that passed the stream gate; show it after earlier text."""

    text: str


@dataclass(frozen=True)
class Reset:
    """Throw away the text shown since the last reset."""

    reason: Literal["tool_call", "grounding"]


@dataclass(frozen=True)
class Final:
    """The finished answer, as ``AssistantService.chat()`` would return it."""

    response: AssistantResponse


AnswerEvent = Delta | Reset | Final
