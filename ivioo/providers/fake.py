"""Scripted provider for tests and local demos: replays RunResults in order."""
from __future__ import annotations

from typing import Any

from ivioo.billing.catalog import Usage
from ivioo.providers.base import ProviderError, RunRequest, RunResult, ToolCall


def reply(text: str = "", calls: list[ToolCall] | None = None, usage: Usage | None = None) -> RunResult:
    calls = calls or []
    return RunResult(
        text=text,
        tool_calls=calls,
        stop_reason="tool_use" if calls else "end_turn",
        usage=usage or Usage(input_tokens=1000, output_tokens=200),
        served_by="fake-model",
        assistant_message={"role": "assistant", "content": text or [c.__dict__ for c in calls]},
    )


class FakeProvider:
    name = "fake"

    def __init__(self, script: list[RunResult] | None = None):
        self.script = list(script or [])
        self.requests: list[RunRequest] = []

    def validate_params(self, model_id: str, params: dict[str, Any]) -> dict[str, Any]:
        if "temperature" in params:
            raise ProviderError("fake-model does not accept: temperature")
        return dict(params)

    async def run(self, req: RunRequest) -> RunResult:
        self.validate_params(req.model_id, req.params)
        self.requests.append(req)
        if not self.script:
            return reply("done")
        return self.script.pop(0)

    def tool_results_message(self, results: list[tuple[ToolCall, str, bool]]) -> dict[str, Any]:
        return {"role": "user", "content": [{"tool_use_id": c.id, "content": o, "is_error": e} for c, o, e in results]}
