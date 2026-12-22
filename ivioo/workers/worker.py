"""Worker: claims queued jobs one by one and runs them. Run several processes to scale."""
from __future__ import annotations

import asyncio
import logging

from ivioo.providers.registry import ProviderRegistry
from ivioo.runtime.loop import run_job
from ivioo.store.base import Store

log = logging.getLogger("ivioo.worker")


async def work_once(store: Store, providers: ProviderRegistry) -> bool:
    job = await store.claim_job()
    if job is None:
        return False
    try:
        await run_job(job, store, providers)
    except Exception:  # never let one job kill the worker
        log.exception("job %s crashed", job.id)
        job.status, job.error = "failed", "internal error"
        await store.update_job(job)
    return True


async def work_forever(store: Store, providers: ProviderRegistry, idle_seconds: float = 2.0) -> None:
    while True:
        if not await work_once(store, providers):
            await asyncio.sleep(idle_seconds)
