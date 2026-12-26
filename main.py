"""Ponto de entrada (CLI): monta as dependências (AgentConfig + Provider + Registry + Observer) e executa o Harness."""

import argparse
from pathlib import Path
import sys
from dotenv import load_dotenv

from core.events import TerminalObserver
from core.harness import AgentConfig, AgentHarness
from core.provider import OllamaProvider
from core.registry import ToolRegistry

BASE_DIR = Path(__file__).resolve().parent
AGENTS_DIR = BASE_DIR / "agents"


def listar_agentes_disponiveis() -> list[str]:
    if not AGENTS_DIR.exists():
        return []
    return sorted(p.stem for p in AGENTS_DIR.glob("*.json"))


def carregar_config(agent_name: str) -> AgentConfig:
    caminho = AGENTS_DIR / f"{agent_name}.json"
    if not caminho.exists():
        disponiveis = ", ".join(listar_agentes_disponiveis()) or "nenhum"
        raise SystemExit(f"Erro: agente '{agent_name}' não encontrado em agents/. Disponíveis: {disponiveis}")
    return AgentConfig.from_json(caminho)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Executa um agente local usando o first-harness.",
    )
    parser.add_argument(
        "prompt",
        nargs="*",
        help="Pedido para o agente (se omitido, usa o default_prompt do perfil escolhido).",
    )
    parser.add_argument(
        "-a",
        "--agent",
        default="assistente",
        help="Nome do perfil de agente em agents/<nome>.json (padrão: assistente).",
    )
    parser.add_argument(
        "-m",
        "--model",
        default=None,
        help="Sobrescreve o modelo definido no perfil do agente (ex: qwen2.5:7b).",
    )
    parser.add_argument(
        "--no-reasoning",
        action="store_true",
        help="Oculta a prévia do raciocínio interno (💭) no terminal.",
    )
    parser.add_argument(
        "--list-agents",
        action="store_true",
        help="Lista os perfis de agentes disponíveis em agents/ e sai.",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    args = parse_args()

    if args.list_agents:
        print("Perfis disponíveis em agents/:")
        for nome in listar_agentes_disponiveis():
            cfg = carregar_config(nome)
            print(f"  - {nome} (modelo: {cfg.model} | plugins: {', '.join(cfg.plugins)})")
        return

    config = carregar_config(args.agent)
    modelo = args.model or config.model
    pedido = " ".join(args.prompt).strip() or config.default_prompt
    if not pedido:
        raise SystemExit("Informe um pedido na linha de comando ou defina 'default_prompt' no perfil do agente.")

    # Composição das peças via Injeção de Dependências
    registry = ToolRegistry()
    registry.load_plugins(config.plugins)

    provider = OllamaProvider(model=modelo)
    observer = TerminalObserver(show_reasoning=config.show_reasoning and not args.no_reasoning)

    harness = AgentHarness(
        config=config,
        provider=provider,
        registry=registry,
        observers=[observer],
    )
    harness.run(pedido)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
        sys.exit(130)
