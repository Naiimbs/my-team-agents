import pytest

from ivioo.billing.catalog import Usage, cost_usd


def test_opus_cost_matches_front_formula():
    u = Usage(input_tokens=5_000, cache_write_tokens=5_000, cache_read_tokens=30_000, output_tokens=2_000)
    # 5000*4 + 5000*5 + 30000*0.2 + 2000*20 = 91,000 / 1e6
    assert cost_usd("claude-opus-5-5", u) == pytest.approx(0.091)


def test_web_searches_cost_one_cent_each():
    assert cost_usd("claude-sonnet-5-5", Usage(web_searches=3)) == pytest.approx(0.03)


def test_haiku_long_prompt_is_five_times():
    short = cost_usd("claude-haiku-5-5", Usage(input_tokens=100_000))
    long = cost_usd("claude-haiku-5-5", Usage(input_tokens=100_001))
    assert long == pytest.approx(short * 5, rel=1e-3)


def test_unknown_model_is_refused():
    with pytest.raises(ValueError):
        cost_usd("gpt-x", Usage())
