"""
Registry de tools disponíveis para o Jarvis.
Cada tool é registrada com nome, descrição, schema JSON dos args e função Python.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Any


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict           # JSON Schema OpenAI-compatível
    func: Callable[..., Any]
    timeout_s: float = 15.0
    category: str = "misc"     # system | network | web | homelab | memory

    def to_openai_tool(self) -> dict:
        """Converte para o formato tools do OpenAI/Azure."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


# Registro global
_REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    _REGISTRY[spec.name] = spec
    return spec


def get(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)


def all_specs() -> list[ToolSpec]:
    return list(_REGISTRY.values())


def to_openai_tools(enabled_categories: list[str] | None = None) -> list[dict]:
    specs = all_specs()
    if enabled_categories is not None:
        specs = [s for s in specs if s.category in enabled_categories]
    return [s.to_openai_tool() for s in specs]


def load_all():
    """Importa todos os módulos de tools (ignora os que ainda não existem)."""
    import importlib
    for mod in ("system", "network", "web", "homelab", "memory"):
        try:
            importlib.import_module(f"tools.{mod}")
        except ModuleNotFoundError:
            pass
        except Exception as e:
            import sys
            print(f"[tools] falha importando {mod}: {e}", file=sys.stderr)
