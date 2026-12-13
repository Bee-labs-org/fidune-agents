"""Model adapters. An adapter runs one user turn: it may call tools through `run_tool`, which goes
through the capability gateway, and returns the final text. Add a provider by writing a class with
the same `respond` signature; nothing else in the runner depends on a provider.

Budgets (SRT-08): the runner passes `budget` (the turn's gateway). An adapter calls `budget.start_model_call()`
before EVERY provider request (it charges `limits.model_calls` and returns the output tokens left, which becomes the
request's max_tokens) and `budget.end_model_call(output_tokens)` after it (charged against `limits.tokens`). Either
may raise BudgetExceeded; the runner stops the turn with a `budget` notice. An adapter whose `respond` has no
`budget` parameter is charged one model call per turn by the runner instead.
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
                tools: list, run_tool: RunTool, budget=None) -> Reply: ...


def get(name: str, **kwargs) -> Model:
    if name == "mock":
        from .mock import MockModel
        return MockModel()
    if name == "anthropic":
        from .anthropic_model import AnthropicModel
        return AnthropicModel(**kwargs)
    raise ValueError(f"unknown model adapter '{name}' (try 'mock' or 'anthropic')")
