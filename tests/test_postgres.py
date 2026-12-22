"""Runs only with IVIOO_TEST_DSN set to an EMPTY throwaway database (never a Supabase project)."""
import os
import pathlib
import uuid
from datetime import datetime, timezone

import asyncpg
import pytest

from ivioo.billing.catalog import Usage
from ivioo.providers.base import ToolCall
from ivioo.providers.fake import reply
from ivioo.runtime.loop import run_job
from tests.conftest import make_cfg

DSN = os.environ.get("IVIOO_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="IVIOO_TEST_DSN not set")
ROOT = pathlib.Path(__file__).parent.parent


@pytest.fixture
async def pg():
    import asyncpg

    from ivioo.store.postgres import PostgresStore

    c = await asyncpg.connect(DSN)
    await c.execute("drop schema if exists ivioo cascade")
    await c.execute((ROOT / "tests/supabase_stub.sql").read_text())
    await c.execute((ROOT / "migrations/0001_ivioo_core.sql").read_text())
    org, user = str(uuid.uuid4()), str(uuid.uuid4())
    await c.execute("insert into ivioo.organizations (id, name, monthly_cap_usd) values ($1, 'Demo org', 100)", uuid.UUID(org))
    await c.execute("insert into ivioo.members values ($1, $2, 'owner')", uuid.UUID(org), uuid.UUID(user))
    await c.close()
    store = await PostgresStore.connect(DSN)
    yield store, org, user
    await store.pool.close()


async def test_full_cycle_with_approval(pg, registry, fake):
    store, org, user = pg
    assert await store.role(org, user) == "owner"
    assert await store.role(org, "not-a-uuid") is None
    aid, v = await store.save_agent(org, make_cfg(tools=["send_email"]), user)
    assert (await store.save_agent(org, make_cfg(tools=["send_email"]), user)) == (aid, 2)
    await store.enqueue(org, aid, "Écris au client", "app")
    email = {"to": "client@example.com", "subject": "Bonjour", "body": "Texte"}
    fake.script = [reply(calls=[ToolCall("t1", "send_email", email)], usage=Usage(input_tokens=1000)), reply("Fait.")]
    job = await run_job(await store.claim_job(), store, registry)
    assert job.status == "awaiting_approval" and await store.claim_job() is None
    approval_id = job.state["approval_id"]
    a = await store.decide_approval(org, approval_id, True, user)
    assert a.status == "approved" and await store.decide_approval(org, approval_id, True, user) is None
    job = await run_job(await store.claim_job(), store, registry)
    assert job.status == "done" and job.output == "Fait."
    saved = await store.get_job(org, job.id)
    assert saved.status == "done" and saved.cost_usd == pytest.approx(job.cost_usd)
    assert await store.spent_usd(org, aid, datetime(2000, 1, 1, tzinfo=timezone.utc)) > 0
    assert await store.pool.fetchval("select count(*) from ivioo.outbox") == 1


async def test_other_org_cannot_read(pg):
    store, org, user = pg
    aid, _ = await store.save_agent(org, make_cfg(), user)
    other = str(uuid.uuid4())
    assert await store.get_agent(other, aid) is None
    with pytest.raises(LookupError):
        await store.enqueue(other, aid, "x", "app")


async def test_rls_members_only(pg):
    store, org, user = pg
    await store.save_agent(org, make_cfg(), user)
    async with store.pool.acquire() as c, c.transaction():
        await c.execute("set local role authenticated")
        await c.execute(f"select set_config('request.jwt.claim.sub', '{user}', true)")
        assert await c.fetchval("select count(*) from ivioo.agents") == 1
    async with store.pool.acquire() as c, c.transaction():
        await c.execute("set local role authenticated")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await c.fetchval("select count(*) from ivioo.outbox")
    async with store.pool.acquire() as c, c.transaction():
        await c.execute("set local role authenticated")
        await c.execute(f"select set_config('request.jwt.claim.sub', '{uuid.uuid4()}', true)")
        assert await c.fetchval("select count(*) from ivioo.agents") == 0
    async with store.pool.acquire() as c, c.transaction():
        await c.execute("set local role authenticated")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await c.execute("insert into ivioo.organizations (name) values ('hack')")
