from fastapi.testclient import TestClient

from ivioo.api.app import create_app
from tests.conftest import ORG, USER

OTHER = "33333333-3333-3333-3333-333333333333"
AGENT = {"key": "lina", "name": "Lina", "role": "Community manager",
         "instructions": "Tu prépares les posts LinkedIn de la semaine.",
         "model": {"provider": "fake", "id": "fake-model"}, "tools": ["send_email"], "approvals": ["send_email"]}


def client(store, registry, user=USER):
    return TestClient(create_app(store, registry, lambda: user))


def test_create_agent_and_run(store, registry):
    c = client(store, registry)
    r = c.post(f"/orgs/{ORG}/agents", json=AGENT)
    assert r.status_code == 201 and r.json() == {"agent_id": 1, "version": 1}
    assert c.post(f"/orgs/{ORG}/agents", json=AGENT).json()["version"] == 2
    r = c.post(f"/orgs/{ORG}/agents/1/runs", json={"input": "Prépare lundi"})
    assert r.status_code == 202
    assert c.get(f"/orgs/{ORG}/runs/{r.json()['job_id']}").json()["status"] == "queued"


def test_other_users_get_404(store, registry):
    client(store, registry).post(f"/orgs/{ORG}/agents", json=AGENT)
    c = client(store, registry, user=OTHER)
    assert c.get(f"/orgs/{ORG}/agents/1").status_code == 404
    assert c.post(f"/orgs/{ORG}/agents/1/runs", json={"input": "x"}).status_code == 404


def test_members_cannot_edit_agents(store, registry):
    store.add_member(ORG, OTHER, "member")
    r = client(store, registry, user=OTHER).post(f"/orgs/{ORG}/agents", json=AGENT)
    assert r.status_code == 403


def test_validation(store, registry):
    c = client(store, registry)
    assert c.post(f"/orgs/{ORG}/agents", json={**AGENT, "model": {"provider": "anthropic", "id": "nope"}}).status_code == 422
    assert c.post(f"/orgs/{ORG}/agents", json={**AGENT, "tools": ["rm_rf"], "approvals": []}).status_code == 422
    assert c.post(f"/orgs/{ORG}/agents", json={**AGENT, "approvals": ["current_time"]}).status_code == 422
    assert c.post(f"/orgs/{ORG}/agents", json={**AGENT, "model_params": {"temperature": 1}}).status_code == 422
    c.post(f"/orgs/{ORG}/agents", json=AGENT)
    assert c.post(f"/orgs/{ORG}/agents/1/runs", json={"input": ""}).status_code == 422


def test_costs(store, registry):
    r = client(store, registry).get(f"/orgs/{ORG}/costs?days=7")
    assert r.json() == {"days": 7, "spent_usd": 0, "monthly_cap_usd": 100.0}
