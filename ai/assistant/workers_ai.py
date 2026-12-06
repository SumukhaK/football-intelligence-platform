"""Cloudflare Workers AI embedder and generator (ADR 025).

Both talk to Workers AI's OpenAI-compatible REST endpoints. The assistant
builds its messages in Ollama's shape, so the generator translates tool calls
and tool results on the way out and back. Every call has a deadline and is
retried at most once on a timeout, a connection error, a 429 or a 5xx.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import AbstractContextManager, ExitStack
from typing import Any

import httpx
import numpy as np

from assistant.generation.generator import ChatTurn, ToolCall
from assistant.generation.streaming import (
    StreamPiece,
    TextPiece,
    ToolCallsPiece,
    UsagePiece,
)
from shared.telemetry.retry import RetryPolicy, call_with_retry, classify_httpx_error

API_ROOT = "https://api.cloudflare.com/client/v4/accounts"
# One retry, and never a long wait: the user is waiting for the answer.
RETRY_POLICY = RetryPolicy(max_attempts=2, base_delay_s=0.5, max_delay_s=2.0)
# Workers AI bills neurons beyond the free daily allowance at this price.
USD_PER_1K_NEURONS = 0.011

Post = Callable[..., httpx.Response]
Stream = Callable[..., AbstractContextManager[Any]]
# An open stream: what closes it, its remaining lines and its first event.
_Opened = tuple[ExitStack, Iterator[str], dict[str, Any] | None]


class WorkersAIError(RuntimeError):
    """Raised when Workers AI cannot answer: quota, deadline or server error."""


class WorkersAIClient:
    """Posts JSON to one account's OpenAI-compatible Workers AI endpoints."""

    def __init__(
        self,
        account_id: str,
        api_token: str,
        timeout_s: float,
        post: Post = httpx.post,
        sleep: Callable[[float], None] = time.sleep,
        stream: Stream = httpx.stream,
    ) -> None:
        """Bind the account, its token, the per-attempt deadline and transport."""
        self._base = f"{API_ROOT}/{account_id}/ai/v1"
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._timeout_s = timeout_s
        self._post = post
        self._sleep = sleep
        self._stream = stream

    def post(self, path: str, body: dict[str, Any]) -> Any:
        """POST ``body`` to ``path`` and return the decoded JSON reply."""

        def send() -> Any:
            response = self._post(
                f"{self._base}/{path}",
                json=body,
                headers=self._headers,
                timeout=self._timeout_s,
            )
            response.raise_for_status()
            return response.json()

        return self._with_retry(send, path)

    def stream(self, path: str, body: dict[str, Any]) -> Generator[dict[str, Any]]:
        """POST ``body`` to ``path`` and yield each server-sent JSON event.

        Opening the stream and reading its first event are retried as
        :meth:`post` is; after the first event any error raises
        :class:`WorkersAIError` at once. Closing the generator closes the
        response.
        """

        def open_stream() -> _Opened:
            stack = ExitStack()
            try:
                response = stack.enter_context(
                    self._stream(
                        "POST",
                        f"{self._base}/{path}",
                        json=body,
                        headers=self._headers,
                        timeout=self._timeout_s,
                    )
                )
                response.raise_for_status()
                lines = response.iter_lines()
                return stack, lines, _next_event(lines)
            except BaseException:
                stack.close()
                raise

        stack, lines, event = self._with_retry(open_stream, path)
        with stack:
            try:
                while event is not None:
                    yield event
                    event = _next_event(lines)
            except (httpx.HTTPError, ValueError) as exc:
                raise WorkersAIError(
                    f"Workers AI stream broke: {type(exc).__name__}"
                ) from exc

    def _with_retry[T](self, fn: Callable[[], T], path: str) -> T:
        """Run ``fn`` with the retry policy; errors name only their kind."""
        try:
            return call_with_retry(
                fn,
                dependency="workers_ai",
                operation=path,
                policy=RETRY_POLICY,
                classify=classify_httpx_error,
                sleep=self._sleep,
            )
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            raise WorkersAIError(f"Workers AI answered HTTP {code}") from exc
        except httpx.HTTPError as exc:
            raise WorkersAIError(
                f"Workers AI unreachable: {type(exc).__name__}"
            ) from exc


class WorkersAIEmbedder:
    """Embeds text with a Workers AI embedding model."""

    def __init__(self, client: WorkersAIClient, model: str) -> None:
        """Use ``model`` through ``client``."""
        self._client = client
        self._model = model

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, embed_dim) float32 array for the given texts."""
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        reply = self._client.post("embeddings", {"model": self._model, "input": texts})
        rows = sorted(reply["data"], key=lambda row: row["index"])
        return np.array([row["embedding"] for row in rows], dtype=np.float32)


class WorkersAIGenerator:
    """Chats with a Workers AI model that supports function calling (ADR 018)."""

    def __init__(
        self,
        client: WorkersAIClient,
        model: str,
        temperature: float = 0.1,
        max_tokens: int = 1024,
        thinking: bool = True,
    ) -> None:
        """Use ``model`` through ``client`` with these generation options.

        ``thinking=False`` asks a reasoning model to answer directly; its
        hidden reasoning otherwise costs tokens and seconds on every call.
        """
        self._client = client
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._thinking = thinking

    def generate(self, messages: list[dict[str, str]]) -> str:
        """Return the model's answer to ``messages``, offering no tools."""
        return self.chat(messages, tools=[]).content

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> ChatTurn:
        """Return the model's turn, which may request tool calls."""
        reply = self._client.post("chat/completions", self._body(messages, tools))
        return parse_turn(reply)

    def chat_stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> Generator[StreamPiece]:
        """Stream the turn: text pieces, at most one tool-calls piece, usage last.

        Closing the iterator early closes the HTTP response.
        """
        body = self._body(messages, tools)
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
        events = self._client.stream("chat/completions", body)
        calls: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        try:
            for event in events:
                usage = event.get("usage") or usage
                for choice in event.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        yield TextPiece(str(delta["content"]))
                    for piece in delta.get("tool_calls") or []:
                        _join_fragment(calls, piece)
        finally:
            events.close()
        if calls:
            yield ToolCallsPiece([_tool_call(calls[i]) for i in sorted(calls)])
        yield UsagePiece(
            usage.get("prompt_tokens"), usage.get("completion_tokens"), _cost(usage)
        )

    def _body(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """The chat/completions request for these messages and tools."""
        body: dict[str, Any] = {
            "model": self._model,
            "messages": to_openai_messages(messages),
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
        }
        if tools:
            body["tools"] = tools
        if not self._thinking:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate Ollama-shaped messages into the OpenAI chat format.

    OpenAI pairs each tool result with its call by ID, and wants arguments as
    a JSON string. The assistant runs calls in order, so each tool message
    answers the next unanswered call of the assistant message before it.
    """
    out: list[dict[str, Any]] = []
    pending: list[str] = []
    for message in messages:
        if message.get("role") == "assistant" and message.get("tool_calls"):
            calls = [
                _openai_call(i, len(out), c)
                for i, c in enumerate(message["tool_calls"])
            ]
            pending = [call["id"] for call in calls]
            out.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": calls,
                }
            )
        elif message.get("role") == "tool":
            call_id = pending.pop(0) if pending else "call_unmatched"
            out.append(
                {"role": "tool", "tool_call_id": call_id, "content": message["content"]}
            )
        else:
            out.append({"role": message["role"], "content": message["content"]})
    return out


def _openai_call(index: int, position: int, call: dict[str, Any]) -> dict[str, Any]:
    function = call["function"]
    return {
        "id": f"call_{position}_{index}",
        "type": "function",
        "function": {
            "name": function["name"],
            "arguments": json.dumps(function.get("arguments") or {}),
        },
    }


def parse_turn(reply: dict[str, Any]) -> ChatTurn:
    """Read the model's turn and its token usage from a chat completion."""
    try:
        message = reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise WorkersAIError("Workers AI returned no message") from exc
    calls = [_tool_call(call) for call in message.get("tool_calls") or []]
    usage = reply.get("usage") or {}
    return ChatTurn(
        content=str(message.get("content") or "").strip(),
        tool_calls=calls,
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
        cost_usd=_cost(usage),
    )


def _cost(usage: dict[str, Any]) -> float | None:
    """US dollars for the reported neurons; None when none were reported."""
    neurons = usage.get("neurons")
    return None if neurons is None else float(neurons) * USD_PER_1K_NEURONS / 1000


def _next_event(lines: Iterator[str]) -> dict[str, Any] | None:
    """The next ``data:`` event as JSON, or None at ``data: [DONE]`` or the end."""
    for line in lines:
        if not line.startswith("data: "):
            continue
        if line == "data: [DONE]":
            return None
        event: dict[str, Any] = json.loads(line[len("data: ") :])
        return event
    return None


def _join_fragment(calls: dict[int, dict[str, Any]], piece: dict[str, Any]) -> None:
    """Add one streamed tool-call fragment to the call with the same index."""
    call = calls.setdefault(
        piece.get("index", 0), {"function": {"name": "", "arguments": ""}}
    )
    function = piece.get("function") or {}
    if function.get("name") and not call["function"]["name"]:
        call["function"]["name"] = function["name"]
    call["function"]["arguments"] += function.get("arguments") or ""


def _tool_call(call: dict[str, Any]) -> ToolCall:
    function = call["function"]
    raw = function.get("arguments") or {}
    try:
        arguments = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        # The tool rejects the empty arguments and the model sees why.
        arguments = {}
    return ToolCall(function["name"], arguments if isinstance(arguments, dict) else {})
