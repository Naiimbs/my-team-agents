"""Typed tool registry. An agent only gets the tools on its whitelist.

Outbound tools (they leave the platform: send, publish, pay) ALWAYS need a human yes,
whatever the agent config says. In this first version they only write a draft to the outbox.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable
from zoneinfo import ZoneInfo

from ivioo.providers.base import ToolSpec


@dataclass
class ToolContext:
    org_id: str
    job_id: int
    store: Any


Handler = Callable[[dict[str, Any], ToolContext], Awaitable[str]]


@dataclass
class Tool:
    spec: ToolSpec
    handler: Handler
    outbound: bool = False


class ToolError(Exception):
    pass


async def _current_time(inp: dict[str, Any], ctx: ToolContext) -> str:
    tz = inp.get("tz") or "Africa/Tunis"
    try:
        return datetime.now(ZoneInfo(tz)).isoformat(timespec="minutes")
    except Exception as e:  # bad tz name
        raise ToolError(f"unknown time zone {tz!r}") from e


async def _draft_email(inp: dict[str, Any], ctx: ToolContext) -> str:
    to, subject, body = inp.get("to"), inp.get("subject"), inp.get("body")
    if not (isinstance(to, str) and "@" in to and isinstance(subject, str) and isinstance(body, str)):
        raise ToolError("to, subject and body are required")
    if len(body) > 20000 or len(subject) > 200:
        raise ToolError("email too long")
    await ctx.store.save_outbox(ctx.org_id, ctx.job_id, "email", {"to": to, "subject": subject, "body": body})
    return "Email saved to the outbox as an approved draft."


BUILTINS: dict[str, Tool] = {
    "current_time": Tool(
        ToolSpec("current_time", "Current date and time in a time zone (IANA name, default Africa/Tunis).",
                 {"type": "object", "properties": {"tz": {"type": "string"}}, "additionalProperties": False}),
        _current_time,
    ),
    "send_email": Tool(
        ToolSpec("send_email", "Prepare an email to a person. A human must approve it before it goes anywhere.",
                 {"type": "object", "required": ["to", "subject", "body"], "additionalProperties": False,
                  "properties": {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}}),
        _draft_email,
        outbound=True,
    ),
}


def tools_for(names: list[str], registry: dict[str, Tool] | None = None) -> dict[str, Tool]:
    reg = registry or BUILTINS
    unknown = [n for n in names if n not in reg]
    if unknown:
        raise ToolError(f"unknown tools: {', '.join(unknown)}")
    return {n: reg[n] for n in names}
