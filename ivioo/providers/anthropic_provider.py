"""Anthropic adapter (default provider). Uses the official `anthropic` SDK.

- Thinking is always on for Opus 5.5 / Fable 5.2: we never send `thinking: disabled` nor a budget.
- Depth is set with output_config.effort (Opus 5.5 defaults to medium, so we always send it).
- temperature / top_p / top_k are refused before the call: current models reject them.
- Server-side refusal fallback is on by default ("default" routing), as Anthropic recommends.
- System prompt and tools are marked for prompt caching.
"""
from __future__ import annotations

from typing import Any

from ivioo.billing.catalog import CATALOG, Usage
from ivioo.providers.base import ProviderError, RunRequest, RunResult, ToolCall

EFFORTS = {"low", "medium", "high", "xhigh", "max"}
FORBIDDEN = {"temperature", "top_p", "top_k", "thinking", "budget_tokens"}
ALLOWED = {"effort", "max_tokens"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client: Any | None = None, api_key: str | None = None):
        if client is None:
            from anthropic import AsyncAnthropic

            client = AsyncAnthropic(api_key=api_key) if api_key else AsyncAnthropic()
        self._client = client

    def validate_params(self, model_id: str, params: dict[str, Any]) -> dict[str, Any]:
        p = CATALOG.get(model_id)
        if p is None or p.provider != self.name:
            raise ProviderError(f"model {model_id!r} is not an Anthropic model in the catalog")
        bad = set(params) & FORBIDDEN
        if bad:
            raise ProviderError(f"{model_id} does not accept: {', '.join(sorted(bad))}")
        unknown = set(params) - ALLOWED
        if unknown:
            raise ProviderError(f"unknown parameters: {', '.join(sorted(unknown))}")
        effort = params.get("effort", "medium")
        if effort not in EFFORTS:
            raise ProviderError(f"effort must be one of {sorted(EFFORTS)}")
        out: dict[str, Any] = {"effort": effort}
        if "max_tokens" in params:
            mt = params["max_tokens"]
            if not isinstance(mt, int) or not 256 <= mt <= 64000:
                raise ProviderError("max_tokens must be an integer between 256 and 64000")
            out["max_tokens"] = mt
        return out

    def _body(self, req: RunRequest) -> dict[str, Any]:
        params = self.validate_params(req.model_id, req.params)
        tools = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in req.tools
        ]
        if tools:
            tools[-1]["cache_control"] = {"type": "ephemeral"}
        body: dict[str, Any] = {
            "model": req.model_id,
            "max_tokens": params.get("max_tokens", req.max_output_tokens),
            "system": [{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
            "messages": req.messages,
            "output_config": {"effort": params["effort"]},
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if tools:
            body["tools"] = tools
        return body

    async def run(self, req: RunRequest) -> RunResult:
        resp = await self._client.beta.messages.create(**self._body(req))
        return self._parse(resp)

    @staticmethod
    def _parse(resp: Any) -> RunResult:
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        content: list[dict[str, Any]] = []
        for block in resp.content:
            data = block.model_dump(exclude_none=True) if hasattr(block, "model_dump") else dict(block)
            content.append(data)
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input or {})))
        u = resp.usage
        stu = getattr(u, "server_tool_use", None)
        usage = Usage(
            input_tokens=u.input_tokens or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            output_tokens=u.output_tokens or 0,
            web_searches=(getattr(stu, "web_search_requests", 0) or 0) if stu else 0,
        )
        sr = resp.stop_reason if resp.stop_reason in {"end_turn", "tool_use", "max_tokens", "refusal", "pause_turn"} else "other"
        return RunResult(
            text="\n".join(text_parts).strip(),
            tool_calls=calls,
            stop_reason=sr,
            usage=usage,
            served_by=resp.model,
            assistant_message={"role": "assistant", "content": content},
        )

    def tool_results_message(self, results: list[tuple[ToolCall, str, bool]]) -> dict[str, Any]:
        return {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": c.id, "content": out, "is_error": err}
                for c, out, err in results
            ],
        }
