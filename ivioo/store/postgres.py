"""Postgres store (Supabase). Workers and API connect with the service role; org_id is always passed explicitly."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import asyncpg

from ivioo.agents.schema import AgentConfig
from ivioo.billing.catalog import Usage
from ivioo.store.base import Approval, Job, Role

JOB_COLS = "id, org_id::text, agent_id, agent_version, input, trigger, status, output, error, state, cost_usd"


def _job(r: asyncpg.Record) -> Job:
    return Job(id=r["id"], org_id=r["org_id"], agent_id=r["agent_id"], agent_version=r["agent_version"],
               input=r["input"], trigger=r["trigger"], status=r["status"], output=r["output"], error=r["error"],
               state=json.loads(r["state"]) if isinstance(r["state"], str) else dict(r["state"]),
               cost_usd=float(r["cost_usd"]))


class PostgresStore:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    @classmethod
    async def connect(cls, dsn: str) -> "PostgresStore":
        # statement_cache_size=0 keeps asyncpg working behind the Supabase pooler (transaction mode).
        return cls(await asyncpg.create_pool(dsn, min_size=1, max_size=5, statement_cache_size=0))

    async def role(self, org_id: str, user_id: str) -> Role | None:
        try:
            return await self.pool.fetchval(
                "select role from ivioo.members where org_id = $1::uuid and user_id = $2::uuid", org_id, user_id)
        except (asyncpg.DataError, asyncpg.InvalidTextRepresentationError):
            return None

    async def save_agent(self, org_id: str, cfg: AgentConfig, user_id: str) -> tuple[int, int]:
        async with self.pool.acquire() as c, c.transaction():
            row = await c.fetchrow(
                """insert into ivioo.agents (org_id, key) values ($1::uuid, $2)
                   on conflict (org_id, key) do update set current_version = ivioo.agents.current_version + 1
                   returning id, current_version""", org_id, cfg.key)
            await c.execute(
                "insert into ivioo.agent_versions (agent_id, version, config, created_by) values ($1, $2, $3::jsonb, $4::uuid)",
                row["id"], row["current_version"], cfg.model_dump_json(), user_id)
            return row["id"], row["current_version"]

    async def get_agent(self, org_id: str, agent_id: int, version: int | None = None) -> tuple[int, AgentConfig] | None:
        r = await self.pool.fetchrow(
            """select v.version, v.config from ivioo.agents a join ivioo.agent_versions v on v.agent_id = a.id
               where a.id = $1 and a.org_id = $2::uuid and v.version = coalesce($3, a.current_version)""",
            agent_id, org_id, version)
        if r is None:
            return None
        cfg = r["config"] if isinstance(r["config"], str) else json.dumps(r["config"])
        return r["version"], AgentConfig.model_validate_json(cfg)

    async def enqueue(self, org_id: str, agent_id: int, input: str, trigger: str) -> Job:
        r = await self.pool.fetchrow(
            f"""insert into ivioo.jobs (org_id, agent_id, agent_version, input, trigger)
                select a.org_id, a.id, a.current_version, $3, $4 from ivioo.agents a
                where a.id = $1 and a.org_id = $2::uuid and a.active
                returning {JOB_COLS}""", agent_id, org_id, input, trigger)
        if r is None:
            raise LookupError("agent not found")
        return _job(r)

    async def claim_job(self) -> Job | None:
        r = await self.pool.fetchrow(
            f"""update ivioo.jobs set status = 'running', updated_at = now()
                where id = (select id from ivioo.jobs where status = 'queued' order by id
                            for update skip locked limit 1)
                returning {JOB_COLS}""")
        return _job(r) if r else None

    async def update_job(self, job: Job) -> None:
        await self.pool.execute(
            """update ivioo.jobs set status = $2, output = $3, error = $4, state = $5::jsonb, cost_usd = $6,
               updated_at = now() where id = $1""",
            job.id, job.status, job.output, job.error, json.dumps(job.state), job.cost_usd)

    async def get_job(self, org_id: str, job_id: int) -> Job | None:
        r = await self.pool.fetchrow(f"select {JOB_COLS} from ivioo.jobs where id = $1 and org_id = $2::uuid",
                                     job_id, org_id)
        return _job(r) if r else None

    async def record_usage(self, job: Job, model_id: str, u: Usage, cost: float) -> None:
        await self.pool.execute(
            """insert into ivioo.usage_ledger (org_id, agent_id, job_id, model, input_tokens, cache_write_tokens,
               cache_read_tokens, output_tokens, web_searches, cost_usd)
               values ($1::uuid, $2, $3, $4, $5, $6, $7, $8, $9, $10)""",
            job.org_id, job.agent_id, job.id, model_id, u.input_tokens, u.cache_write_tokens,
            u.cache_read_tokens, u.output_tokens, u.web_searches, cost)

    async def spent_usd(self, org_id: str, agent_id: int | None, since: datetime) -> float:
        v = await self.pool.fetchval(
            """select coalesce(sum(cost_usd), 0) from ivioo.usage_ledger
               where org_id = $1::uuid and created_at >= $2 and ($3::bigint is null or agent_id = $3)""",
            org_id, since, agent_id)
        return float(v)

    async def org_monthly_cap(self, org_id: str) -> float:
        v = await self.pool.fetchval("select monthly_cap_usd from ivioo.organizations where id = $1::uuid", org_id)
        return float(v or 0)

    async def create_approval(self, job: Job, tool: str, input: dict[str, Any]) -> Approval:
        r = await self.pool.fetchrow(
            "insert into ivioo.approvals (org_id, job_id, tool, input) values ($1::uuid, $2, $3, $4::jsonb) returning id",
            job.org_id, job.id, tool, json.dumps(input))
        return Approval(id=r["id"], org_id=job.org_id, job_id=job.id, tool=tool, input=input)

    async def decide_approval(self, org_id: str, approval_id: int, approved: bool, user_id: str) -> Approval | None:
        async with self.pool.acquire() as c, c.transaction():
            r = await c.fetchrow(
                """update ivioo.approvals set status = $3, decided_by = $4::uuid, decided_at = now()
                   where id = $1 and org_id = $2::uuid and status = 'pending'
                   returning id, job_id, tool, input""",
                approval_id, org_id, "approved" if approved else "rejected", user_id)
            if r is None:
                return None
            decision = json.dumps({"decision": {"approval_id": approval_id, "approved": approved}})
            await c.execute(
                """update ivioo.jobs set status = 'queued', state = state || $2::jsonb, updated_at = now()
                   where id = $1 and status = 'awaiting_approval'""", r["job_id"], decision)
        inp = r["input"] if isinstance(r["input"], dict) else json.loads(r["input"])
        return Approval(id=r["id"], org_id=org_id, job_id=r["job_id"], tool=r["tool"], input=inp,
                        status="approved" if approved else "rejected")

    async def api_key(self, org_id: str, provider: str) -> str | None:
        # Reads the decrypted secret from Supabase Vault. Returns None to use the platform key.
        try:
            return await self.pool.fetchval(
                """select s.decrypted_secret from ivioo.credentials c
                   join vault.decrypted_secrets s on s.id = c.vault_secret_id
                   where c.org_id = $1::uuid and c.provider = $2""", org_id, provider)
        except asyncpg.UndefinedTableError:  # no Vault (local tests)
            return None

    async def save_outbox(self, org_id: str, job_id: int, kind: str, payload: dict[str, Any]) -> None:
        await self.pool.execute(
            "insert into ivioo.outbox (org_id, job_id, kind, payload) values ($1::uuid, $2, $3, $4::jsonb)",
            org_id, job_id, kind, json.dumps(payload))
