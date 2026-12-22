from types import SimpleNamespace as NS

import pytest

from ivioo.providers.anthropic_provider import AnthropicProvider
from ivioo.providers.base import ProviderError, RunRequest, ToolSpec


class FakeBlock(NS):
    def model_dump(self, exclude_none=True):
        return {k: v for k, v in vars(self).items() if v is not None}


class FakeMessages:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    async def create(self, **body):
        self.calls.append(body)
        return self.resp


def client(resp):
    msgs = FakeMessages(resp)
    return NS(beta=NS(messages=msgs)), msgs


RESP = NS(
    model="claude-opus-5-5", stop_reason="tool_use",
    content=[FakeBlock(type="text", text="Je regarde."), FakeBlock(type="tool_use", id="tu_1", name="current_time", input={})],
    usage=NS(input_tokens=100, output_tokens=50, cache_creation_input_tokens=2000, cache_read_input_tokens=0,
             server_tool_use=NS(web_search_requests=2)),
)


async def test_request_body_and_parsing():
    c, msgs = client(RESP)
    p = AnthropicProvider(client=c)
    res = await p.run(RunRequest(model_id="claude-opus-5-5", system="sys", messages=[{"role": "user", "content": "hi"}],
                                 tools=[ToolSpec("current_time", "d", {"type": "object"})], params={"effort": "high"}))
    body = msgs.calls[0]
    assert body["output_config"] == {"effort": "high"}
    assert body["fallbacks"] == "default" and body["betas"] == ["server-side-fallback-2026-07-01"]
    assert "thinking" not in body and "temperature" not in body
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert res.stop_reason == "tool_use" and res.tool_calls[0].id == "tu_1"
    assert res.usage.cache_write_tokens == 2000 and res.usage.web_searches == 2
    assert res.assistant_message["content"][1]["type"] == "tool_use"


def test_default_effort_is_sent():
    assert AnthropicProvider(client=NS()).validate_params("claude-opus-5-5", {}) == {"effort": "medium"}


@pytest.mark.parametrize("params", [{"temperature": 0.3}, {"thinking": {"type": "disabled"}}, {"effort": "huge"},
                                    {"max_tokens": 10}, {"foo": 1}])
def test_bad_params(params):
    with pytest.raises(ProviderError):
        AnthropicProvider(client=NS()).validate_params("claude-opus-5-5", params)


def test_unknown_model():
    with pytest.raises(ProviderError):
        AnthropicProvider(client=NS()).validate_params("gpt-x", {})
