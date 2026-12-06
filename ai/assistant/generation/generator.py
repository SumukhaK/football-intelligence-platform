"""Generator protocol and Ollama implementation."""

from __future__ import annotations

import collections.abc
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from assistant.generation.streaming import StreamPiece


@runtime_checkable
class Generator(Protocol):
    """Generates text from a system prompt and a user message."""

    def generate(self, messages: list[dict[str, str]]) -> str:
        """Return the model's response string."""
        ...


@dataclass(frozen=True)
class ToolCall:
    """One function call the chat model asked for."""

    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ChatTurn:
    """The model's reply: text, or the tool calls it wants run first."""

    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    # What the provider reported for this call; None when it reports nothing.
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None


@runtime_checkable
class ToolCallingGenerator(Protocol):
    """A generator that can also offer the model tools to call."""

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatTurn:
        """Return the model's turn, which may request tool calls."""
        ...


class OllamaGenerator:
    """Generates responses using the Ollama chat API.

    Requires a running Ollama server with the configured model pulled.
    Raises :class:`OllamaGenerationError` on connection or API errors.
    """

    def __init__(
        self,
        model: str,
        base_url: str,
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> None:
        """Initialise with model name, Ollama URL, and generation options."""
        self._model = model
        self._base_url = base_url
        self._temperature = temperature
        self._max_tokens = max_tokens

    def generate(self, messages: list[dict[str, str]]) -> str:
        """Send messages to Ollama chat and return the response content."""
        return self.chat(messages, tools=[]).content

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatTurn:
        """Send messages and tool schemas to Ollama chat and return its turn."""
        try:
            import ollama  # noqa: PLC0415  # type: ignore[import-untyped,no-redef]

            client = ollama.Client(host=self._base_url)
            response = client.chat(
                model=self._model,
                messages=messages,
                tools=tools or None,
                options={
                    "temperature": self._temperature,
                    "num_predict": self._max_tokens,
                },
            )
        except Exception as exc:
            raise OllamaGenerationError(
                f"Ollama generation failed (model={self._model}): {exc}"
            ) from exc
        message = response.message
        calls = [
            ToolCall(call.function.name, dict(call.function.arguments))
            for call in message.tool_calls or []
        ]
        return ChatTurn(
            content=str(message.content or ""),
            tool_calls=calls,
            prompt_tokens=response.prompt_eval_count,
            completion_tokens=response.eval_count,
        )

    def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> collections.abc.Generator[StreamPiece]:
        """Stream the turn: text pieces, at most one tool-calls piece, usage last.

        Closing the iterator early closes the Ollama stream.
        """
        # Imported here: streaming.py imports ToolCall from this module.
        from assistant.generation.streaming import (  # noqa: PLC0415
            TextPiece,
            ToolCallsPiece,
            UsagePiece,
        )

        chunks = iter(self._open_stream(messages, tools))
        calls: list[ToolCall] = []
        last: Any = None
        try:
            for last in chunks:
                if last.message.content:
                    yield TextPiece(str(last.message.content))
                calls += [
                    ToolCall(call.function.name, dict(call.function.arguments))
                    for call in last.message.tool_calls or []
                ]
        except Exception as exc:
            raise OllamaGenerationError(
                f"Ollama stream failed (model={self._model}): {exc}"
            ) from exc
        finally:
            close = getattr(chunks, "close", None)
            if close is not None:
                close()
        if calls:
            yield ToolCallsPiece(calls)
        yield UsagePiece(
            prompt_tokens=getattr(last, "prompt_eval_count", None),
            completion_tokens=getattr(last, "eval_count", None),
            cost_usd=None,
        )

    def _open_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Any:
        """Ask Ollama for a streamed chat reply."""
        try:
            import ollama  # noqa: PLC0415  # type: ignore[import-untyped,no-redef]

            client = ollama.Client(host=self._base_url)
            return client.chat(
                model=self._model,
                messages=messages,
                tools=tools or None,
                stream=True,
                options={
                    "temperature": self._temperature,
                    "num_predict": self._max_tokens,
                },
            )
        except Exception as exc:
            raise OllamaGenerationError(
                f"Ollama generation failed (model={self._model}): {exc}"
            ) from exc


class OllamaGenerationError(RuntimeError):
    """Raised when the Ollama server returns an error during generation."""
