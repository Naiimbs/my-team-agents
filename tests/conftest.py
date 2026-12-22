import pytest

from ivioo.agents.schema import AgentConfig
from ivioo.providers.fake import FakeProvider
from ivioo.providers.registry import ProviderRegistry
from ivioo.store.memory import MemoryStore

ORG = "11111111-1111-1111-1111-111111111111"
USER = "22222222-2222-2222-2222-222222222222"


def make_cfg(**kw) -> AgentConfig:
    base = dict(key="lina", name="Lina", role="Community manager",
                instructions="Tu prépares les posts LinkedIn de la semaine.",
                model={"provider": "fake", "id": "fake-model"})
    base.update(kw)
    return AgentConfig.model_validate(base)


@pytest.fixture
def store():
    s = MemoryStore()
    s.add_member(ORG, USER, "owner", cap=100.0)
    return s


@pytest.fixture
def fake():
    return FakeProvider()


@pytest.fixture
def registry(fake):
    r = ProviderRegistry()
    r.register("fake", lambda key: fake)
    return r
