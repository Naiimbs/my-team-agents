"""An agent is configuration, not code: one validated row, versioned, read by the runtime at each run."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,23}$")
CRON_RE = re.compile(r"^(\S+\s+){4}\S+$")

ProviderName = Literal["anthropic", "fake"]


class ModelChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: ProviderName = "anthropic"
    id: str = Field(default="claude-opus-5-5", min_length=3, max_length=64)


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cron: str | None = None
    tz: str = "Africa/Tunis"

    @field_validator("cron")
    @classmethod
    def _cron(cls, v: str | None) -> str | None:
        if v is not None and not CRON_RE.match(v.strip()):
            raise ValueError("cron must have 5 fields")
        return v


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_usd: float = Field(default=2.0, gt=0, le=500)
    monthly_usd: float = Field(default=30.0, gt=0, le=5000)


class Limits(BaseModel):
    """Hard limits for one run, whatever the budget says."""
    model_config = ConfigDict(extra="forbid")
    max_turns: int = Field(default=12, ge=1, le=50)
    max_seconds: int = Field(default=600, ge=10, le=3600)
    max_output_tokens: int = Field(default=8000, ge=256, le=64000)


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    name: str = Field(min_length=2, max_length=40)
    role: str = Field(min_length=2, max_length=40)
    instructions: str = Field(min_length=10, max_length=8000)
    model: ModelChoice = ModelChoice()
    model_params: dict[str, object] = Field(default_factory=dict)
    tools: list[str] = Field(default_factory=list, max_length=12)
    approvals: list[str] = Field(default_factory=list, max_length=12)
    schedule: Schedule = Schedule()
    budget: Budget = Budget()
    limits: Limits = Limits()

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        if not KEY_RE.match(v):
            raise ValueError("key: 2-24 chars, lowercase letters, digits and dashes")
        return v

    @field_validator("tools", "approvals")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("duplicate entries")
        return v
