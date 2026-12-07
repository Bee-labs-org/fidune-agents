"""Model adapters. An adapter runs one user turn: it may call tools through `run_tool`, which goes
through the capability gateway, and returns the final text. Add a provider by writing a class with
the same `respond` signature; nothing else in the runner depends on a provider.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

RunTool = Callable[[str, dict], "tuple[str, bool]"]
MAX_TOOL_ROUNDS = 6


@dataclass
class Reply:
    text: str
    tool_calls: list[str] = field(default_factory=list)
    refused: bool = False


class Model(Protocol):
    name: str

    def respond(self, system: str, history: list[dict], user_text: str, context: str,
                tools: list, run_tool: RunTool) -> Reply: ...


def get(name: str, **kwargs) -> Model:
    if name == "mock":
        from .mock import MockModel
        return MockModel()
    if name == "anthropic":
        from .anthropic_model import AnthropicModel
        return AnthropicModel(**kwargs)
    raise ValueError(f"unknown model adapter '{name}' (try 'mock' or 'anthropic')")
