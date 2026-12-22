from ivioo.providers.fake import reply
from ivioo.workers.worker import work_once
from tests.conftest import ORG, USER, make_cfg


async def test_worker_runs_queue_and_survives_crash(store, registry, fake):
    aid, _ = await store.save_agent(ORG, make_cfg(), USER)
    await store.enqueue(ORG, aid, "un", "app")
    await store.enqueue(ORG, aid, "deux", "app")

    async def boom(req):
        raise RuntimeError("network down")

    fake.run = boom
    assert await work_once(store, registry) is True
    fake.run = type(fake).run.__get__(fake)
    fake.script = [reply("ok")]
    assert await work_once(store, registry) is True
    assert await work_once(store, registry) is False
    statuses = [j.status for j in sorted(store.jobs.values(), key=lambda j: j.id)]
    assert statuses == ["failed", "done"]
    assert store.jobs[min(store.jobs)].error == "internal error"
