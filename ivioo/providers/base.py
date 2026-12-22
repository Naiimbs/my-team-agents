"""Common interface: the runtime never talks to a vendor SDK directly."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ivioo.billing.catalog import Usage


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class RunRequest:
    model_id: str
    system: str
    messages: list[dict[str, Any]]
    tools: list[ToolSpec] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    max_output_tokens: int = 8000


StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal", "pause_turn", "other"]


@dataclass
class RunResult:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: StopReason
    usage: Usage
    served_by: str
    # The assistant turn exactly as the provider wants it echoed back on the next request.
    assistant_message: dict[str, Any]


class ProviderError(Exception):
    """Bad config or a refused request; the run fails with this message."""


class ModelProvider(Protocol):
    name: str

    def validate_params(self, model_id: str, params: dict[str, Any]) -> dict[str, Any]: ...

    async def run(self, req: RunRequest) -> RunResult: ...

    def tool_results_message(self, results: list[tuple[ToolCall, str, bool]]) -> dict[str, Any]:
        """Build the next user turn from (call, output, is_error) tuples."""
        ...
