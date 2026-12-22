import pytest

from ivioo.billing.catalog import Usage
from ivioo.providers.base import ToolCall
from ivioo.providers.fake import reply
from ivioo.runtime.loop import run_job
from tests.conftest import ORG, USER, make_cfg


async def _job(store, **cfg):
    aid, _ = await store.save_agent(ORG, make_cfg(**cfg), USER)
    await store.enqueue(ORG, aid, "Prépare le post de lundi", "app")
    return await store.claim_job()


async def test_simple_run_records_usage(store, registry, fake):
    fake.script = [reply("Voici le post.", usage=Usage(input_tokens=1000, output_tokens=200))]
    job = await run_job(await _job(store), store, registry)
    assert job.status == "done" and job.output == "Voici le post."
    # 1000*1 + 200*5 = 2000 / 1e6
    assert job.cost_usd == pytest.approx(0.002)
    assert len(store.ledger) == 1 and store.ledger[0]["model"] == "fake-model"
    assert "never present yourself as a human" in fake.requests[0].system


async def test_tool_loop(store, registry, fake):
    fake.script = [reply(calls=[ToolCall("t1", "current_time", {"tz": "Africa/Tunis"})]), reply("Il est l'heure.")]
    job = await run_job(await _job(store, tools=["current_time"]), store, registry)
    assert job.status == "done"
    results = fake.requests[1].messages[-1]["content"]
    assert results[0]["tool_use_id"] == "t1" and results[0]["is_error"] is False


async def test_tool_not_on_whitelist_is_refused(store, registry, fake):
    fake.script = [reply(calls=[ToolCall("t1", "send_email", {})]), reply("ok")]
    job = await run_job(await _job(store), store, registry)
    assert job.status == "done"
    assert fake.requests[1].messages[-1]["content"][0]["is_error"] is True
    assert store.outbox == []


async def test_outbound_tool_waits_for_a_human_then_runs(store, registry, fake):
    email = {"to": "client@example.com", "subject": "Bonjour", "body": "Texte"}
    fake.script = [reply(calls=[ToolCall("t1", "send_email", email)]), reply("Envoyé en brouillon.")]
    job = await run_job(await _job(store, tools=["send_email"]), store, registry)
    assert job.status == "awaiting_approval" and store.outbox == []
    (approval,) = store.approvals.values()
    assert approval.tool == "send_email"

    await store.decide_approval(ORG, approval.id, True, USER)
    job = await run_job(await store.claim_job(), store, registry)
    assert job.status == "done" and len(store.outbox) == 1


async def test_rejected_action_is_not_run(store, registry, fake):
    email = {"to": "client@example.com", "subject": "Bonjour", "body": "Texte"}
    fake.script = [reply(calls=[ToolCall("t1", "send_email", email)]), reply("Compris.")]
    await run_job(await _job(store, tools=["send_email"]), store, registry)
    (approval,) = store.approvals.values()
    await store.decide_approval(ORG, approval.id, False, USER)
    job = await run_job(await store.claim_job(), store, registry)
    assert job.status == "done" and store.outbox == []
    assert "refused" in fake.requests[-1].messages[-1]["content"][0]["content"]


async def test_turn_limit(store, registry, fake):
    fake.script = [reply(calls=[ToolCall(f"t{i}", "current_time", {})]) for i in range(5)]
    job = await run_job(await _job(store, tools=["current_time"], limits={"max_turns": 2}), store, registry)
    assert job.status == "stopped" and "turn limit" in job.error
    assert len(fake.requests) == 2


async def test_daily_budget_stops_before_calling_the_model(store, registry, fake):
    big = Usage(input_tokens=1_000_000)  # $1 at fake prices
    fake.script = [reply(calls=[ToolCall("t1", "current_time", {})], usage=big), reply("x")]
    job = await run_job(await _job(store, tools=["current_time"], budget={"daily_usd": 1}), store, registry)
    assert job.status == "stopped" and "daily budget" in job.error
    assert len(fake.requests) == 1


async def test_org_cap(store, registry, fake):
    store.caps[ORG] = 0.0
    job = await run_job(await _job(store), store, registry)
    assert job.status == "stopped" and "organisation" in job.error and fake.requests == []


async def test_bad_params_fail_the_job(store, registry, fake):
    job = await run_job(await _job(store, model_params={"temperature": 0.2}), store, registry)
    assert job.status == "failed" and "temperature" in job.error


async def test_refusal_fails_the_job(store, registry, fake):
    r = reply("")
    r.stop_reason = "refusal"
    fake.script = [r]
    job = await run_job(await _job(store), store, registry)
    assert job.status == "failed" and "declined" in job.error


async def test_old_version_is_used_by_queued_job(store, registry, fake):
    job = await _job(store)
    await store.save_agent(ORG, make_cfg(instructions="Nouvelle consigne pour la version deux."), USER)
    await run_job(job, store, registry)
    assert "Tu prépares les posts" in fake.requests[0].system and job.agent_version == 1
