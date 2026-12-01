"""Runs the tool calls the chat model or the router asks for (ADR 018)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from opentelemetry.trace import StatusCode

from assistant.generation.generator import ToolCall
from assistant.tools.tool import Tool, ToolResult, run_tool_checked
from shared.telemetry.events import EventName, emit
from shared.telemetry.tracing import tracer

if TYPE_CHECKING:
    from assistant.services.turn import TurnStats

logger = logging.getLogger(__name__)


class ToolRunner:
    """Runs tool calls in spans and appends them and their results to a chat."""

    def __init__(self, tools: Sequence[Tool], clock: Callable[[], float]) -> None:
        """Use these tools, timing each call with ``clock``."""
        self._tools = tuple(tools)
        self._clock = clock

    def run_calls(
        self,
        messages: list[dict[str, Any]],
        calls: Sequence[ToolCall],
        stats: TurnStats,
        content: str = "",
    ) -> None:
        """Run tool calls and append them and their results to ``messages``."""
        messages.append(_assistant_message(content, calls))
        stats.rounds += 1
        for call in calls:
            started = self._clock()
            result = self.run_tool(call)
            stats.tools_run.append(call.name)
            status = "error" if result.error else "ok"
            emit(
                logger,
                EventName.ASSISTANT_TOOL,
                f"Tool {call.name} finished: {status}",
                tool=call.name,
                status=status,
                duration_ms=round((self._clock() - started) * 1000),
                error=result.error,
            )
            messages.append(
                {"role": "tool", "tool_name": call.name, "content": result.content}
            )

    def run_tool(self, call: ToolCall) -> ToolResult:
        """Run one tool call in its own span; a tool error marks the span."""
        with tracer().start_as_current_span(f"assistant.tool.{call.name}") as span:
            result = run_tool_checked(self._tools, call.name, call.arguments)
            span.set_attribute("tool", call.name)
            if result.error:
                span.set_status(StatusCode.ERROR)
            return result


def _assistant_message(content: str, calls: Sequence[Any]) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {"function": {"name": c.name, "arguments": c.arguments}} for c in calls
        ],
    }
