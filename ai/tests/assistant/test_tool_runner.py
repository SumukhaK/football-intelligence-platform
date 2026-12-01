"""Tests for assistant.services.tool_runner."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import StatusCode

from assistant.generation.generator import ToolCall
from assistant.services.tool_runner import ToolRunner
from assistant.services.turn import TurnStats
from assistant.tools.tool import Tool, ToolError

Events = Callable[[str], list[tuple[str, dict[str, Any]]]]


def _failing(args: Any) -> Any:
    raise ToolError("Unknown team: Atlantis")


def test_a_tool_error_marks_the_span_and_emits_an_error_event(
    spans: InMemorySpanExporter, events: Events
) -> None:
    """A failed tool sets the span to ERROR and logs status=error."""
    tool = Tool("predict_match", "Prediction.", {"type": "object"}, _failing)
    runner = ToolRunner([tool], clock=lambda: 0.0)
    messages: list[dict[str, Any]] = []
    stats = TurnStats(0.0)

    runner.run_calls(messages, [ToolCall("predict_match", {})], stats)

    (span,) = [
        s
        for s in spans.get_finished_spans()
        if s.name == "assistant.tool.predict_match"
    ]
    assert span.status.status_code is StatusCode.ERROR
    ((level, attributes),) = events("assistant.tool")
    assert level == "WARNING"
    assert attributes["status"] == "error"
    assert attributes["error"]
    assert stats.rounds == 1
    assert stats.tools_run == ["predict_match"]
    assert [m["role"] for m in messages] == ["assistant", "tool"]
