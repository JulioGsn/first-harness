"""Padrão Observer / Hooks: separa a interface visual (terminal) da lógica do loop."""

import itertools
import sys
import threading
import time
from typing import Any


class Spinner:
    """Loading animado no terminal com cronômetro (sem dependências externas)."""

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._animar, daemon=True)
        self._inicio = 0.0
        self.duracao = 0.0

    def _animar(self) -> None:
        frames = itertools.cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")
        inicio = time.monotonic()
        while not self._parar.is_set():
            self.duracao = time.monotonic() - inicio
            sys.stdout.write(
                f"\r\033[K\033[36m{next(frames)}\033[0m {self.texto} \033[90m({self.duracao:.1f}s)\033[0m"
            )
            sys.stdout.flush()
            time.sleep(0.08)

    def start(self) -> None:
        self._inicio = time.monotonic()
        self._thread.start()

    def stop(self) -> float:
        self._parar.set()
        if self._thread.is_alive():
            self._thread.join()
        self.duracao = time.monotonic() - self._inicio
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()
        return self.duracao


class HarnessObserver:
    """Interface base de eventos do ciclo de vida do agente (padrão Observer)."""

    def on_run_start(self, agent_name: str, model: str, tools: list[str], prompt: str) -> None: ...
    def on_model_start(self, step: int, model: str) -> None: ...
    def on_model_end(self, step: int, duration: float, reasoning: str | None) -> None: ...
    def on_tool_start(self, step: int, tool_name: str, args: dict[str, Any]) -> None: ...
    def on_tool_end(self, step: int, tool_name: str, args: dict[str, Any], result: str, duration: float) -> None: ...
    def on_final_answer(self, step: int, content: str) -> None: ...
    def on_max_steps_reached(self, max_steps: int) -> None: ...


class TerminalObserver(HarnessObserver):
    """Renderizador de terminal com spinner animado, cores ANSI e prévia do raciocínio."""

    def __init__(self, show_reasoning: bool = True) -> None:
        self.show_reasoning = show_reasoning
        self._spinner: Spinner | None = None

    def _stop_spinner(self) -> float:
        if self._spinner is None:
            return 0.0
        dur = self._spinner.stop()
        self._spinner = None
        return dur

    def on_run_start(self, agent_name: str, model: str, tools: list[str], prompt: str) -> None:
        tools_str = ", ".join(tools) if tools else "nenhuma"
        print(f"\n\033[1m=== Agente: {agent_name} | Modelo: {model} ===\033[0m")
        print(f"\033[90mFerramentas: {tools_str}\033[0m")
        print(f"Pedido: {prompt}\n")

    def on_model_start(self, step: int, model: str) -> None:
        self._spinner = Spinner(f"[Passo {step}] Pensando ({model})...")
        self._spinner.start()

    def on_model_end(self, step: int, duration: float, reasoning: str | None) -> None:
        self._stop_spinner()
        print(f"\033[90m✓ [Passo {step}] Pensou por {duration:.1f}s\033[0m")
        if self.show_reasoning and reasoning:
            trecho = " ".join(reasoning.split())
            if len(trecho) > 220:
                trecho = trecho[:220] + "..."
            print(f"\033[90m  💭 {trecho}\033[0m")

    def on_tool_start(self, step: int, tool_name: str, args: dict[str, Any]) -> None:
        self._spinner = Spinner(f"[Passo {step}] Executando {tool_name}({args})...")
        self._spinner.start()

    def on_tool_end(self, step: int, tool_name: str, args: dict[str, Any], result: str, duration: float) -> None:
        self._stop_spinner()
        print(f"\033[33m🔧 [Passo {step}] {tool_name}({args})\033[0m \033[90m({duration:.1f}s)\033[0m")
        previa = " ".join(str(result).split())
        print(f"\033[90m   ↳ Retorno: {previa[:140]}{'...' if len(previa) > 140 else ''}\033[0m\n")

    def on_final_answer(self, step: int, content: str) -> None:
        self._stop_spinner()
        print("\n\033[32m=== RESPOSTA FINAL ===\033[0m")
        print(content)

    def on_max_steps_reached(self, max_steps: int) -> None:
        self._stop_spinner()
        print(f"\n\033[31m⚠️ Limite máximo de {max_steps} passos atingido sem resposta final.\033[0m")
