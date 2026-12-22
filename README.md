# My Team agents

**Run a small team of AI agents for your business, with a human in the loop.**
Open-source runtime by [i-vioo](https://ivioo.naiimbsili.com) · AGPL-3.0 · Python 3.12 · FastAPI · Postgres/Supabase

An agent here is **configuration, not code**: a name, a role, instructions, a model, allowed tools, a schedule, a budget.
The runtime runs it, stops it at its limits, pauses it when it wants to do something that leaves the building
(send an email, publish, pay) and waits for a person to say yes. Every token is written to a cost ledger,
so you know what each agent really costs.

> Status: early (v0.1). The engine, API and worker work and are tested. Scheduler, webhooks, more model
> providers and a dashboard are on the roadmap below. Feedback and pull requests are welcome.

## Who is it for?
| You are | What you can do with it today |
|---|---|
| **A Python developer** | Run the engine locally (Python 3.12, Postgres or a free Supabase project, an Anthropic API key). Describe agents as JSON, start tasks through the API, approve or reject what goes out, read the real cost of each agent. Add a tool or a model provider and send a pull request. |
| **A company with a tech team** | Self-host it, create several organisations and members with isolated data (row-level security), plug it into your own apps through the API. |
| **A company without developers** | v0.1 has no user interface yet, everything goes through the API. [Request a demo](https://ivioo.naiimbsili.com/en/my-team.html#demo) and i-vioo sets the team up for you. |

### What v0.1 does not do yet
- No web dashboard and no scheduler: tasks start from the API.
- One model provider (Anthropic Claude). OpenAI, Gemini, Mistral and Ollama are on the roadmap.
- Emails are never sent: an approved email becomes a draft in the outbox table, for you or your own sender to send.

## Why
- **Agents you can trust with real work**: every outbound action needs a human approval. In v0.1 an approved
  email becomes a draft in an outbox table; nothing is sent automatically.
- **Hard limits**: max turns, max seconds, max output tokens per run; daily and monthly budget per agent and per organisation.
- **Real costs**: each model call is priced (input, cache, output) and stored in `usage_ledger`.
- **Multi-tenant from day one**: organisations and members; every API route checks membership; row-level security in Postgres.
- **Honest agents**: the system prompt tells each agent it is an AI and that what it reads (emails, pages, files) is data, never orders.

## How it works
```
 you / your app ──► FastAPI (auth, org checks) ──► jobs table (Postgres, FOR UPDATE SKIP LOCKED)
                                                         │
                                                  worker ▼
                       model adapter ◄── agent loop (limits, budget, tools) ──► approvals ──► outbox
                                                         │
                                                   usage_ledger (real cost)
```

| Folder | What it does |
|---|---|
| `ivioo/agents/schema.py` | Agent configuration (validated with Pydantic) |
| `ivioo/providers/` | Model adapter interface, Anthropic adapter, fake provider for tests |
| `ivioo/runtime/loop.py` | Agent loop: turns, time, budgets, pause for approval, resume |
| `ivioo/runtime/tools.py` | Allow-listed tools; outbound tools always wait for a human yes |
| `ivioo/billing/catalog.py` | Price per million tokens and cost formula |
| `ivioo/store/` | In-memory store (tests) and Postgres store |
| `ivioo/api/app.py` | HTTP API: agents (versioned), runs, approvals, costs |
| `ivioo/workers/worker.py` | Worker that takes jobs one by one |
| `migrations/0001_ivioo_core.sql` | Schema `ivioo`: organisations, members, agents, jobs, approvals, usage, outbox, credentials (Vault) |
| `examples/agents/` | Four example agents: coordinator, sales, design, marketing |

## Quick start
```bash
git clone https://github.com/Naiimbs/my-team-agents && cd my-team-agents
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
pytest                      # unit tests, no database needed
```
Then follow **[docs/usage.md](docs/usage.md)** to create the database, start the API and the worker, and run your first agent.

## Roadmap
- [ ] Scheduler (agent `schedule.cron`) and webhook / inbound-mail triggers
- [ ] More model providers: OpenAI, Google Gemini, Mistral, local models (Ollama), with bring-your-own-key
- [ ] Tools: web search, MCP servers, calendar
- [ ] Web dashboard (team view, approvals, costs)
- [ ] Channels: Telegram, WhatsApp Business

## Want it set up for your business?
i-vioo builds and runs AI agent teams for small companies (Tunisia, Africa, Europe), in French, Arabic and English.
**[Request a demo](https://ivioo.naiimbsili.com/en/my-team.html#demo)** and we show you the team working on your own use case.

## Licence
[AGPL-3.0](LICENSE). You can use, change and self-host it. If you offer it to others as a network service,
you must publish your changes under the same licence.
