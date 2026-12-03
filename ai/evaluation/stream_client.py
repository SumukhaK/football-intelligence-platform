"""Asks the assistant through POST /v2/assistant/chat/stream for the evals (ADR 037).

The parser follows the contract's framing (section 3) and its client rules:
comment, ``id:`` and ``retry:`` lines and unknown events are ignored. Each
streamed answer is checked: one terminal event, nothing after it, and the
deltas since the last reset joined together equal ``done.answer``.
"""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

STREAM_PATH = "/v2/assistant/chat/stream"
_TERMINAL = ("done", "error")


@dataclass
class StreamedAnswer:
    """What one streamed answer said, and anything wrong with the stream."""

    response: dict[str, Any] | None = None
    shown: str = ""
    resets: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    ttft_ms: float | None = None


def parse_events(text: str) -> list[tuple[str, dict[str, Any]]]:
    """The ``(event, data)`` pairs in a server-sent events body."""
    events = []
    for block in text.split("\n\n"):
        name, data = "", None
        for line in block.split("\n"):
            if line.startswith("event: "):
                name = line[len("event: ") :]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
        if name and data is not None:
            events.append((name, data))
    return events


def check_stream(events: list[tuple[str, dict[str, Any]]]) -> StreamedAnswer:
    """Follow the events as the app would and record what is wrong."""
    answer = StreamedAnswer()
    known = [(n, d) for n, d in events if n in ("delta", "reset", *_TERMINAL)]
    ends = [i for i, (name, _) in enumerate(known) if name in _TERMINAL]
    if not ends:
        answer.problems.append("no terminal event")
    elif ends[0] != len(known) - 1:
        answer.problems.append("events after the terminal event")
    for name, data in known[: ends[0] + 1 if ends else len(known)]:
        if name == "delta":
            answer.shown += data["text"]
        elif name == "reset":
            answer.resets.append(data["reason"])
            answer.shown = ""
        elif name == "error":
            answer.problems.append(f"error event: {data['error']}")
        else:
            answer.response = data
            if answer.shown.strip() != str(data["answer"]).strip():
                answer.problems.append("deltas differ from done.answer")
    return answer


def ask_streamed(
    client: Any, body: dict[str, Any], clock: Callable[[], float] = time.monotonic
) -> StreamedAnswer:
    """Post ``body`` to the stream endpoint and check what comes back."""
    started, first, lines = clock(), None, []
    with client.stream("POST", STREAM_PATH, json=body) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if first is None and line == "event: delta":
                first = clock()
            lines.append(line)
    answer = check_stream(parse_events("\n".join(lines)))
    answer.ttft_ms = None if first is None else (first - started) * 1000
    return answer


class StreamAsker:
    """Asks questions through the stream and keeps every case's checks."""

    def __init__(self, client: Any) -> None:
        """Ask through ``client`` (a TestClient over the app)."""
        self._client = client
        self.failed: dict[str, list[str]] = {}
        self.resets: list[str] = []
        self.ttfts: list[float] = []

    def reply(self, body: dict[str, Any]) -> dict[str, Any]:
        """The ``done`` response for ``body``; a failed check marks its question."""
        streamed = ask_streamed(self._client, body)
        self.resets += streamed.resets
        if streamed.ttft_ms is not None:
            self.ttfts.append(streamed.ttft_ms)
        if streamed.problems:
            self.failed[body["message"]] = streamed.problems
        return streamed.response or {"answer": streamed.shown, "signature": None}

    def ask(self, question: str) -> str:
        """The streamed answer to ``question``."""
        return str(self.reply({"message": question})["answer"])

    def summary(self) -> str:
        """Failed stream checks, resets seen and the median time to first text."""
        median = statistics.median(self.ttfts) if self.ttfts else None
        ttft = "n/a" if median is None else f"{median:.0f} ms"
        lines = [f"STREAM-FAIL  {q}: {', '.join(p)}" for q, p in self.failed.items()]
        lines.append(
            f"stream: {len(self.failed)} failed checks, resets {self.resets}, "
            f"median time to first delta {ttft}"
        )
        return "\n".join(lines)
