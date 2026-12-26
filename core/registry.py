"""Padrão Registry + Decorator (@tool) com geração automática de JSON Schema."""

import importlib
import inspect
from typing import Any, Callable, get_type_hints

_PYTHON_TO_JSON_TYPE: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}


class ToolRegistry:
    """Registra funções Python como ferramentas e gera seu JSON Schema automaticamente."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}
        self._schemas: dict[str, dict[str, Any]] = {}

    def tool(
        self,
        func: Callable[..., Any] | None = None,
        *,
        name: str | None = None,
        description: str | None = None,
        param_descriptions: dict[str, str] | None = None,
    ) -> Callable[..., Any]:
        """Decorator que registra a função e deriva o JSON Schema via type hints e docstring."""

        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = name or fn.__name__
            tool_desc = (description or inspect.getdoc(fn) or f"Executa {tool_name}.").strip()
            schema = self._build_schema(fn, tool_name, tool_desc, param_descriptions or {})
            self._tools[tool_name] = fn
            self._schemas[tool_name] = schema
            return fn

        return decorator(func) if func is not None else decorator

    def _build_schema(
        self,
        fn: Callable[..., Any],
        tool_name: str,
        tool_desc: str,
        param_descriptions: dict[str, str],
    ) -> dict[str, Any]:
        sig = inspect.signature(fn)
        try:
            hints = get_type_hints(fn)
        except Exception:
            hints = {}

        properties: dict[str, dict[str, Any]] = {}
        required: list[str] = []

        for param_name, param in sig.parameters.items():
            py_type = hints.get(param_name, str)
            json_type = _PYTHON_TO_JSON_TYPE.get(py_type, "string")
            prop: dict[str, Any] = {"type": json_type}

            if param_name in param_descriptions:
                prop["description"] = param_descriptions[param_name]
            elif param.default is not inspect.Parameter.empty:
                prop["description"] = f"Opcional (padrão: {param.default})."

            properties[param_name] = prop
            if param.default is inspect.Parameter.empty:
                required.append(param_name)

        return {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": tool_desc,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    def load_plugins(self, plugin_names: list[str]) -> None:
        """Carrega dinamicamente módulos em tools/<nome>.py que definem register(registry)."""
        for plugin in plugin_names:
            module = importlib.import_module(f"tools.{plugin}")
            register_fn = getattr(module, "register", None)
            if not callable(register_fn):
                raise RuntimeError(f"Plugin 'tools.{plugin}' precisa definir uma função register(registry).")
            register_fn(self)

    def schemas(self) -> list[dict[str, Any]]:
        """Retorna o cardápio de ferramentas no formato esperado pela API de chat."""
        return list(self._schemas.values())

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def execute(self, name: str, args: dict[str, Any]) -> str:
        """Executa uma ferramenta registrada, devolvendo erros em texto para autocorreção do modelo."""
        fn = self._tools.get(name)
        if fn is None:
            disponiveis = ", ".join(self._tools.keys()) or "nenhuma"
            return f"Erro: ferramenta '{name}' não existe. Disponíveis: {disponiveis}."
        try:
            return str(fn(**args))
        except Exception as exc:
            return f"Erro ao executar {name}: {exc}"
