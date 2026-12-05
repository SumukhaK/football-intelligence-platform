"""Decides which streamed answer text is safe to send now (ADR 029, ADR 030)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from assistant.grounding import ungrounded_numbers
from assistant.prompting.templates import CITATION

_CITATION_START = "[source:"
# The run of digits and dots at the very end may still grow ("4" -> "47.5",
# "1.6." -> "1.6.2"), so all of it waits until a different character arrives.
_GROWING_NUMBER = re.compile(r"\d[\d.]*$")


@dataclass(frozen=True)
class GateStep:
    """Text safe to send now, and numbers that failed the grounding check."""

    release: str
    # Non-empty means stop: send a reset and ask again (ADR 030).
    ungrounded: list[str]


class StreamGate:
    """Holds back citations, unfinished numbers and, on follow-ups, invented numbers.

    It keeps the whole answer so far and releases the part of
    ``strip_citations(answer)`` that no later text can change. Numbers are
    checked with ``ungrounded_numbers`` on the raw text, as ``_recheck`` does.
    """

    def __init__(self, sources: Sequence[str] | None) -> None:
        """``sources`` is None on a first question, so numbers are not checked."""
        self._sources = sources
        self._text = ""
        self._sent = 0
        self._ungrounded: list[str] = []

    def feed(self, text: str) -> GateStep:
        """Add a piece of the answer; return what may go out now."""
        if self._ungrounded:
            return GateStep("", self._ungrounded)
        self._text += text
        return self._release(self._text[: _settled_end(self._text)], final=False)

    def finish(self) -> GateStep:
        """The answer is complete: release everything still held."""
        if self._ungrounded:
            return GateStep("", self._ungrounded)
        return self._release(self._text, final=True)

    def _release(self, settled: str, final: bool) -> GateStep:
        if self._sources is not None:
            self._ungrounded = ungrounded_numbers(settled, self._sources)
            if self._ungrounded:
                return GateStep("", self._ungrounded)
        shown = CITATION.sub("", settled).lstrip()
        if final:
            shown = shown.rstrip()
        release, self._sent = shown[self._sent :], len(shown)
        return GateStep(release, [])


def _settled_end(text: str) -> int:
    """Where the text that no later piece can change ends."""
    end = len(text)
    growing = _GROWING_NUMBER.search(text)
    if growing is not None:
        end = growing.start()
    end = min(end, _open_citation_start(text))
    while end > 0 and text[end - 1].isspace():
        end -= 1
    return end


def _open_citation_start(text: str) -> int:
    """The first unclosed ``[`` that is, or may still become, a citation."""
    for start, char in enumerate(text):
        if char != "[" or "]" in text[start:]:
            continue
        tail = text[start:]
        if tail.startswith(_CITATION_START) or _CITATION_START.startswith(tail):
            return start
    return len(text)
