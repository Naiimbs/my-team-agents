"""Model prices and the cost formula. Same figures as src/lib/cost.ts (front) and the usage_ledger.

cost = (T_in*P_in + T_cw*P_cw + T_cr*P_cr + T_out*P_out) / 1e6 + searches * 0.01
Prices: USD per million tokens, Claude API list prices read on PRICES_CHECKED.
"""
from __future__ import annotations

from dataclasses import dataclass

PRICES_CHECKED = "2026-12-21"
PRICES_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
WEB_SEARCH_USD = 0.01
HAIKU_LONG_PROMPT = 100_000


@dataclass(frozen=True)
class ModelPrice:
    provider: str
    id: str
    label: str
    input: float
    cache_write: float
    cache_read: float
    output: float


CATALOG: dict[str, ModelPrice] = {
    m.id: m
    for m in (
        ModelPrice("anthropic", "claude-haiku-5-5", "Claude Haiku 5.5", 0.10, 0.125, 0.01, 0.50),
        ModelPrice("anthropic", "claude-sonnet-5-5", "Claude Sonnet 5.5", 2.0, 2.5, 0.10, 10.0),
        ModelPrice("anthropic", "claude-opus-5-5", "Claude Opus 5.5", 4.0, 5.0, 0.20, 20.0),
        ModelPrice("anthropic", "claude-fable-5-2", "Claude Fable 5.2", 8.0, 10.0, 0.20, 40.0),
        ModelPrice("fake", "fake-model", "Fake (tests)", 1.0, 1.25, 0.1, 5.0),
    )
}
DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class Usage:
    input_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0

    def __add__(self, o: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + o.input_tokens,
            self.cache_write_tokens + o.cache_write_tokens,
            self.cache_read_tokens + o.cache_read_tokens,
            self.output_tokens + o.output_tokens,
            self.web_searches + o.web_searches,
        )


def price(model_id: str) -> ModelPrice:
    try:
        return CATALOG[model_id]
    except KeyError:
        raise ValueError(f"unknown model {model_id!r}: add it to the catalog first") from None


def cost_usd(model_id: str, u: Usage) -> float:
    p = price(model_id)
    prompt = u.input_tokens + u.cache_write_tokens + u.cache_read_tokens
    k = 5 if p.id == "claude-haiku-5-5" and prompt > HAIKU_LONG_PROMPT else 1
    tokens = (
        u.input_tokens * p.input
        + u.cache_write_tokens * p.cache_write
        + u.cache_read_tokens * p.cache_read
        + u.output_tokens * p.output
    ) * k / 1e6
    return round(tokens + u.web_searches * WEB_SEARCH_USD, 6)
