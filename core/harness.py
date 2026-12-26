"""Motor genérico do Harness: orquestra o loop sem conhecer ferramentas específicas nem UI."""

from dataclasses import dataclass
import json
from pathlib import Path
import time
from typing import Any

from core.events import HarnessObserver
from core.provider import LLMProvider, ModelResponse
from core.registry import ToolRegistry


@dataclass(frozen=True)
class AgentConfig:
    """Configuração declarativa de um agente (carregada de agents/*.json)."""

    name: str
    model: str
    system_prompt: str
    plugins: list[str]
    temperature: float = 0.0
    max_steps: int = 10
    show_reasoning: bool = True
    default_prompt: str = ""

    @classmethod
    def from_json(cls, path: Path) -> "AgentConfig":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            name=data["name"],
            model=data["model"],
            system_prompt=data["system_prompt"],
            plugins=list(data.get("plugins", [])),
            temperature=float(data.get("temperature", 0.0)),
            max_steps=int(data.get("max_steps", 10)),
            show_reasoning=bool(data.get("show_reasoning", True)),
            default_prompt=str(data.get("default_prompt", "")),
        )


class AgentHarness:
    """Executa o ciclo raciocínio -> ferramenta -> observação usando injeção de dependências."""

    def __init__(
        self,
        config: AgentConfig,
        provider: LLMProvider,
        registry: ToolRegistry,
        observers: list[HarnessObserver] | None = None,
    ) -> None:
        self.config = config
        self.provider = provider
        self.registry = registry
        self.observers = observers or []

    def _emit(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        for obs in self.observers:
            handler = getattr(obs, event_name, None)
            if callable(handler):
                handler(*args, **kwargs)

    @staticmethod
    def _serialize_assistant_message(response: ModelResponse) -> dict[str, Any]:
        msg_dict: dict[str, Any] = {"role": "assistant", "content": response.content}
        if response.tool_calls:
            msg_dict["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": tc.arguments_raw},
                }
                for tc in response.tool_calls
            ]
        return msg_dict

    def run(self, user_prompt: str) -> str | None:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.config.system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        tool_schemas = self.registry.schemas()

        self._emit("on_run_start", self.config.name, self.provider.model, self.registry.names(), user_prompt)

        for step in range(1, self.config.max_steps + 1):
            self._emit("on_model_start", step, self.provider.model)
            t0 = time.monotonic()
            try:
                response = self.provider.chat(
                    messages=messages,
                    tools=tool_schemas,
                    temperature=self.config.temperature,
                )
            except Exception:
                self._emit("on_model_end", step, time.monotonic() - t0, None)
                raise
            self._emit("on_model_end", step, time.monotonic() - t0, response.reasoning)

            messages.append(self._serialize_assistant_message(response))

            # Sem chamadas de ferramenta -> modelo concluiu a tarefa
            if not response.tool_calls:
                self._emit("on_final_answer", step, response.content)
                return response.content

            # Executa cada ferramenta solicitada pelo modelo
            for call in response.tool_calls:
                try:
                    args = json.loads(call.arguments_raw or "{}")
                except json.JSONDecodeError as exc:
                    args = {}
                    result = f"Erro ao interpretar argumentos JSON: {exc}"
                    self._emit("on_tool_end", step, call.name, args, result, 0.0)
                else:
                    self._emit("on_tool_start", step, call.name, args)
                    t_tool = time.monotonic()
                    result = self.registry.execute(call.name, args)
                    self._emit("on_tool_end", step, call.name, args, result, time.monotonic() - t_tool)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": result,
                    }
                )

        self._emit("on_max_steps_reached", self.config.max_steps)
        return None
