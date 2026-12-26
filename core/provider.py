"""Padrão Adapter / Strategy para desacoplar o harness do provedor de LLM."""

from dataclasses import dataclass, field
import os
from typing import Any, Protocol
from openai import OpenAI


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments_raw: str


@dataclass(frozen=True)
class ModelResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    reasoning: str | None = None


class LLMProvider(Protocol):
    """Interface mínima que qualquer provedor de LLM precisa implementar."""

    model: str

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> ModelResponse: ...


class OllamaProvider:
    """Adapter que conecta o harness ao Ollama via API compatível com OpenAI."""

    def __init__(
        self,
        model: str,
        base_url: str | None = None,
        api_key: str = "ollama",
    ) -> None:
        self.model = model
        resolved_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        self._client = OpenAI(base_url=resolved_url, api_key=api_key)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> ModelResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        resposta = self._client.chat.completions.create(**kwargs)
        msg = resposta.choices[0].message

        calls = [
            ToolCall(
                id=c.id,
                name=c.function.name,
                arguments_raw=c.function.arguments or "{}",
            )
            for c in (msg.tool_calls or [])
        ]
        reasoning = getattr(msg, "reasoning", None) or (msg.model_extra or {}).get("reasoning")

        return ModelResponse(
            content=msg.content or "",
            tool_calls=calls,
            reasoning=reasoning,
        )
