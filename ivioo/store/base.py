"""Persistence boundary. MemoryStore for tests, PostgresStore for Supabase. Every call takes org_id explicitly."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from ivioo.agents.schema import AgentConfig
from ivioo.billing.catalog import Usage

JobStatus = Literal["queued", "running", "awaiting_approval", "done", "failed", "stopped"]
Role = Literal["owner", "admin", "member"]


@dataclass
class Job:
    id: int
    org_id: str
    agent_id: int
    agent_version: int
    input: str
    trigger: str
    status: JobStatus = "queued"
    output: str | None = None
    error: str | None = None
    state: dict[str, Any] = field(default_factory=dict)
    cost_usd: float = 0.0


@dataclass
class Approval:
    id: int
    org_id: str
    job_id: int
    tool: str
    input: dict[str, Any]
    status: Literal["pending", "approved", "rejected"] = "pending"


class Store(Protocol):
    async def role(self, org_id: str, user_id: str) -> Role | None: ...
    async def save_agent(self, org_id: str, cfg: AgentConfig, user_id: str) -> tuple[int, int]: ...
    async def get_agent(self, org_id: str, agent_id: int, version: int | None = None) -> tuple[int, AgentConfig] | None: ...
    async def enqueue(self, org_id: str, agent_id: int, input: str, trigger: str) -> Job: ...
    async def claim_job(self) -> Job | None: ...
    async def update_job(self, job: Job) -> None: ...
    async def get_job(self, org_id: str, job_id: int) -> Job | None: ...
    async def record_usage(self, job: Job, model_id: str, usage: Usage, cost: float) -> None: ...
    async def spent_usd(self, org_id: str, agent_id: int | None, since: datetime) -> float: ...
    async def org_monthly_cap(self, org_id: str) -> float: ...
    async def create_approval(self, job: Job, tool: str, input: dict[str, Any]) -> Approval: ...
    async def decide_approval(self, org_id: str, approval_id: int, approved: bool, user_id: str) -> Approval | None: ...
    async def api_key(self, org_id: str, provider: str) -> str | None: ...
