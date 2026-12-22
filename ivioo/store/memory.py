from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from ivioo.agents.schema import AgentConfig
from ivioo.billing.catalog import Usage
from ivioo.store.base import Approval, Job, Role


class MemoryStore:
    def __init__(self) -> None:
        self.members: dict[tuple[str, str], Role] = {}
        self.caps: dict[str, float] = {}
        self.agents: dict[int, tuple[str, list[AgentConfig]]] = {}
        self.jobs: dict[int, Job] = {}
        self.ledger: list[dict[str, Any]] = []
        self.approvals: dict[int, Approval] = {}
        self.outbox: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._ids = 0

    def _id(self) -> int:
        self._ids += 1
        return self._ids

    def add_member(self, org_id: str, user_id: str, role: Role = "owner", cap: float = 100.0) -> None:
        self.members[(org_id, user_id)] = role
        self.caps.setdefault(org_id, cap)

    async def role(self, org_id: str, user_id: str) -> Role | None:
        return self.members.get((org_id, user_id))

    async def save_agent(self, org_id: str, cfg: AgentConfig, user_id: str) -> tuple[int, int]:
        for aid, (org, versions) in self.agents.items():
            if org == org_id and versions[-1].key == cfg.key:
                versions.append(cfg)
                return aid, len(versions)
        aid = self._id()
        self.agents[aid] = (org_id, [cfg])
        return aid, 1

    async def get_agent(self, org_id: str, agent_id: int, version: int | None = None) -> tuple[int, AgentConfig] | None:
        row = self.agents.get(agent_id)
        if not row or row[0] != org_id:
            return None
        versions = row[1]
        v = version or len(versions)
        if not 1 <= v <= len(versions):
            return None
        return v, versions[v - 1]

    async def enqueue(self, org_id: str, agent_id: int, input: str, trigger: str) -> Job:
        got = await self.get_agent(org_id, agent_id)
        if got is None:
            raise LookupError("agent not found")
        job = Job(id=self._id(), org_id=org_id, agent_id=agent_id, agent_version=got[0], input=input, trigger=trigger)
        self.jobs[job.id] = job
        return replace(job)

    async def claim_job(self) -> Job | None:
        async with self._lock:
            for job in sorted(self.jobs.values(), key=lambda j: j.id):
                if job.status == "queued":
                    job.status = "running"
                    return replace(job, state=dict(job.state))
        return None

    async def update_job(self, job: Job) -> None:
        self.jobs[job.id] = replace(job)

    async def get_job(self, org_id: str, job_id: int) -> Job | None:
        j = self.jobs.get(job_id)
        return replace(j) if j and j.org_id == org_id else None

    async def record_usage(self, job: Job, model_id: str, usage: Usage, cost: float) -> None:
        self.ledger.append({"org_id": job.org_id, "agent_id": job.agent_id, "job_id": job.id, "model": model_id,
                            "usage": usage, "cost_usd": cost, "at": datetime.now(timezone.utc)})

    async def spent_usd(self, org_id: str, agent_id: int | None, since: datetime) -> float:
        return sum(r["cost_usd"] for r in self.ledger
                   if r["org_id"] == org_id and r["at"] >= since and (agent_id is None or r["agent_id"] == agent_id))

    async def org_monthly_cap(self, org_id: str) -> float:
        return self.caps.get(org_id, 0.0)

    async def create_approval(self, job: Job, tool: str, input: dict[str, Any]) -> Approval:
        a = Approval(id=self._id(), org_id=job.org_id, job_id=job.id, tool=tool, input=input)
        self.approvals[a.id] = a
        return a

    async def decide_approval(self, org_id: str, approval_id: int, approved: bool, user_id: str) -> Approval | None:
        a = self.approvals.get(approval_id)
        if not a or a.org_id != org_id or a.status != "pending":
            return None
        a.status = "approved" if approved else "rejected"
        job = self.jobs[a.job_id]
        job.state = {**job.state, "decision": {"approval_id": a.id, "approved": approved}}
        job.status = "queued"
        return replace(a)

    async def api_key(self, org_id: str, provider: str) -> str | None:
        return None

    async def save_outbox(self, org_id: str, job_id: int, kind: str, payload: dict[str, Any]) -> None:
        self.outbox.append({"org_id": org_id, "job_id": job_id, "kind": kind, "payload": payload})
