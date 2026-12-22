"""Entry points.  API:  uvicorn ivioo.main:app   Worker:  python -m ivioo.main worker
Env: DATABASE_URL (service role connection), SUPABASE_URL, SUPABASE_ANON_KEY, ANTHROPIC_API_KEY (platform key).
"""
from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ivioo.api.app import create_app
from ivioo.api.auth import supabase_user
from ivioo.providers.registry import default_registry
from ivioo.store.postgres import PostgresStore


def _build_app() -> FastAPI:
    state: dict[str, PostgresStore] = {}

    class LazyStore:
        def __getattr__(self, name: str):
            return getattr(state["store"], name)

    app = create_app(LazyStore(), default_registry(), supabase_user)  # type: ignore[arg-type]

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        state["store"] = await PostgresStore.connect(os.environ["DATABASE_URL"])
        yield
        await state["store"].pool.close()

    app.router.lifespan_context = lifespan

    return app


app = _build_app()


async def _worker() -> None:
    from ivioo.workers.worker import work_forever

    store = await PostgresStore.connect(os.environ["DATABASE_URL"])
    await work_forever(store, default_registry())


if __name__ == "__main__" and sys.argv[1:] == ["worker"]:
    asyncio.run(_worker())
