"""Token and cost tracking with a hard budget.

PRICES are USD per 1M tokens (input, output) for requests under 100K tokens, taken from Anthropic's
public pricing page in Dec 2026. Prices change: verify at https://platform.claude.com/docs/en/about-claude/pricing
and override with  PRICE_<MODEL>=in,out  in .env, e.g.  PRICE_CLAUDE_SONNET_5_5=2.0,10.0
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

from .errors import BudgetExceeded

log = logging.getLogger(__name__)

PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}
_FALLBACK = (2.00, 10.00)  # unknown model: assume Sonnet-level so estimates err on the high side


def price_for(model: str) -> tuple[float, float]:
    env_key = "PRICE_" + model.upper().replace("-", "_").replace(".", "_")
    if env_key in os.environ:
        a, b = os.environ[env_key].split(",")
        return float(a), float(b)
    if model in PRICES:
        return PRICES[model]
    log.warning("No price known for model %r; assuming %s USD/M tokens (set %s to fix)", model, _FALLBACK, env_key)
    return _FALLBACK


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class CostEvent:
    label: str
    model: str
    input_tokens: int
    output_tokens: int
    usd: float


@dataclass
class CostTracker:
    budget_usd: float | None = None
    events: list[CostEvent] = field(default_factory=list)

    def add(self, model: str, usage: Usage, label: str = "") -> float:
        p_in, p_out = price_for(model)
        usd = usage.input_tokens * p_in / 1e6 + usage.output_tokens * p_out / 1e6
        self.events.append(CostEvent(label, model, usage.input_tokens, usage.output_tokens, usd))
        return usd

    @property
    def total_usd(self) -> float:
        return sum(e.usd for e in self.events)

    @property
    def input_tokens(self) -> int:
        return sum(e.input_tokens for e in self.events)

    @property
    def output_tokens(self) -> int:
        return sum(e.output_tokens for e in self.events)

    @property
    def over_budget(self) -> bool:
        return self.budget_usd is not None and self.total_usd >= self.budget_usd

    def check(self) -> None:
        if self.over_budget:
            raise BudgetExceeded(f"cost ${self.total_usd:.3f} reached budget ${self.budget_usd:.2f}")
