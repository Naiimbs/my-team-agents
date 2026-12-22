import pytest
from pydantic import ValidationError

from tests.conftest import make_cfg


def test_valid_config():
    cfg = make_cfg(tools=["current_time"], schedule={"cron": "0 9 * * 1"})
    assert cfg.limits.max_turns == 12 and cfg.budget.daily_usd == 2


@pytest.mark.parametrize("bad", [
    {"key": "Lina!"},
    {"instructions": "short"},
    {"tools": ["a", "a"]},
    {"schedule": {"cron": "every monday"}},
    {"budget": {"daily_usd": 0}},
    {"limits": {"max_turns": 500}},
    {"unexpected": 1},
])
def test_invalid_config(bad):
    with pytest.raises(ValidationError):
        make_cfg(**bad)
