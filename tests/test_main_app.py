"""Smoke test of the real entry point: startup connects to Postgres and /health answers."""
import os

import pytest
from fastapi.testclient import TestClient

DSN = os.environ.get("IVIOO_TEST_DSN")


@pytest.mark.skipif(not DSN, reason="needs IVIOO_TEST_DSN")
def test_main_app_starts_and_health(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DSN)
    from ivioo.main import app

    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert any(m["provider"] == "anthropic" for m in client.get("/models").json())
