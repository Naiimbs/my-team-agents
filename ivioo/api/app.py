"""HTTP API. Every route checks that the caller belongs to the organisation in the path."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from ivioo.agents.schema import AgentConfig
from ivioo.billing.catalog import CATALOG
from ivioo.providers.base import ProviderError
from ivioo.providers.registry import ProviderRegistry
from ivioo.runtime.tools import ToolError, tools_for
from ivioo.store.base import Store


class RunIn(BaseModel):
    input: str = Field(min_length=1, max_length=20000)


class DecisionIn(BaseModel):
    approved: bool


ORG_PATTERN = r"^[0-9a-fA-F-]{8,64}$"


def create_app(store: Store, providers: ProviderRegistry, current_user: Callable[..., Any]) -> FastAPI:
    app = FastAPI(title="i-vioo agents API", version="0.1.0")

    async def member(org_id: str, user: str = Depends(current_user)) -> tuple[str, str]:
        role = await store.role(org_id, user)
        if role is None:
            raise HTTPException(404, "organisation not found")  # do not reveal that it exists
        return user, role

    def admin(m: tuple[str, str] = Depends(member)) -> tuple[str, str]:
        if m[1] not in ("owner", "admin"):
            raise HTTPException(403, "admins only")
        return m

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/models")
    async def models() -> list[dict[str, Any]]:
        return [{"provider": m.provider, "id": m.id, "label": m.label, "input": m.input, "output": m.output}
                for m in CATALOG.values() if m.provider != "fake"]

    @app.post("/orgs/{org_id}/agents", status_code=201)
    async def save_agent(org_id: str, cfg: AgentConfig, m=Depends(admin)) -> dict[str, int]:
        if cfg.model.id not in CATALOG or CATALOG[cfg.model.id].provider != cfg.model.provider:
            raise HTTPException(422, f"unknown model {cfg.model.id!r} for {cfg.model.provider!r}")
        try:
            providers.get(cfg.model.provider).validate_params(cfg.model.id, cfg.model_params)
            tools_for(cfg.tools)
        except (ProviderError, ToolError) as e:
            raise HTTPException(422, str(e)) from None
        bad = set(cfg.approvals) - set(cfg.tools)
        if bad:
            raise HTTPException(422, f"approvals name tools the agent does not have: {sorted(bad)}")
        agent_id, version = await store.save_agent(org_id, cfg, m[0])
        return {"agent_id": agent_id, "version": version}

    @app.get("/orgs/{org_id}/agents/{agent_id}")
    async def get_agent(org_id: str, agent_id: int, m=Depends(member)) -> dict[str, Any]:
        got = await store.get_agent(org_id, agent_id)
        if got is None:
            raise HTTPException(404, "agent not found")
        return {"agent_id": agent_id, "version": got[0], "config": got[1].model_dump()}

    @app.post("/orgs/{org_id}/agents/{agent_id}/runs", status_code=202)
    async def start_run(org_id: str, agent_id: int, body: RunIn, m=Depends(member)) -> dict[str, Any]:
        try:
            job = await store.enqueue(org_id, agent_id, body.input, trigger="app")
        except LookupError:
            raise HTTPException(404, "agent not found") from None
        return {"job_id": job.id, "status": job.status}

    @app.get("/orgs/{org_id}/runs/{job_id}")
    async def get_run(org_id: str, job_id: int, m=Depends(member)) -> dict[str, Any]:
        job = await store.get_job(org_id, job_id)
        if job is None:
            raise HTTPException(404, "run not found")
        return {"job_id": job.id, "agent_id": job.agent_id, "agent_version": job.agent_version,
                "status": job.status, "output": job.output, "error": job.error, "cost_usd": job.cost_usd}

    @app.post("/orgs/{org_id}/approvals/{approval_id}")
    async def decide(org_id: str, approval_id: int, body: DecisionIn, m=Depends(admin)) -> dict[str, Any]:
        a = await store.decide_approval(org_id, approval_id, body.approved, m[0])
        if a is None:
            raise HTTPException(404, "no pending approval with this id")
        return {"approval_id": a.id, "status": a.status, "job_id": a.job_id}

    @app.get("/orgs/{org_id}/costs")
    async def costs(org_id: str, days: int = 30, m=Depends(member)) -> dict[str, Any]:
        if not 1 <= days <= 366:
            raise HTTPException(422, "days must be between 1 and 366")
        since = datetime.now(timezone.utc) - timedelta(days=days)
        return {"days": days, "spent_usd": round(await store.spent_usd(org_id, None, since), 4),
                "monthly_cap_usd": await store.org_monthly_cap(org_id)}

    return app
