# Usage guide

## 1. Requirements
- Python 3.12+
- Postgres 15+ (a free Supabase project works; the migration uses Supabase's `auth.users` and Vault)
- An API key from a supported model provider (today: Anthropic). Keep it in an environment variable, never in code or in the database.

## 2. Create the database
Open the SQL editor of your Supabase project and run `migrations/0001_ivioo_core.sql` once.
It creates the schema `ivioo` only and touches nothing else.

Create your organisation and make yourself owner (replace the user id with yours from Authentication > Users):
```sql
insert into ivioo.organizations (name, monthly_cap_usd) values ('My company', 50) returning id;
insert into ivioo.members (org_id, user_id, role) values ('<org id>', '<your user id>', 'owner');
```

## 3. Configure
Copy `.env.example` to `.env` and fill it in. `DATABASE_URL` is the **server** connection string
(Supabase: Connect > Session pooler). Never expose it in a browser app.

## 4. Run
```bash
set -a; . ./.env; set +a
uvicorn ivioo.main:app --port 8000        # API
python -m ivioo.main worker               # worker, in another terminal
```
Or with Docker (same image, two containers):
```bash
docker build -t my-team-agents .
docker run --env-file .env -p 8000:8000 my-team-agents
docker run --env-file .env my-team-agents python -m ivioo.main worker
```

## 5. Create an agent and run it
Calls need a Supabase user access token (`Authorization: Bearer <jwt>`) of a member of the organisation.
```bash
curl -X POST localhost:8000/orgs/$ORG/agents -H "Authorization: Bearer $JWT" \
     -H 'Content-Type: application/json' -d @examples/agents/sales.json          # -> {"agent_id": 1, "version": 1}
curl -X POST localhost:8000/orgs/$ORG/agents/1/runs -H "Authorization: Bearer $JWT" \
     -H 'Content-Type: application/json' -d '{"input":"Prepare a first email for a dental clinic in Tunis"}'
curl localhost:8000/orgs/$ORG/runs/<job_id from the answer> -H "Authorization: Bearer $JWT"
```
When the agent wants to send the email, the run pauses and a row with status `pending` appears in `ivioo.approvals`. An owner or admin decides:
```bash
curl -X POST localhost:8000/orgs/$ORG/approvals/<approval id> -H "Authorization: Bearer $JWT" \
     -H 'Content-Type: application/json' -d '{"approved": true}'
```
The approved email is saved in `ivioo.outbox` as a draft. Sending it is up to you.

Spending of the organisation over the last N days against its monthly cap: `GET /orgs/$ORG/costs?days=30` (details per agent and per call are in `ivioo.usage_ledger`). Available models and prices: `GET /models`.

## 6. Write your own agent
Start from a file in `examples/agents/`. Fields:

| Field | Meaning |
|---|---|
| `key`, `name`, `role` | Identity (key: lowercase, digits, dashes) |
| `instructions` | What the agent does and must never do |
| `model` | `{ "provider": "anthropic", "id": "claude-sonnet-5-5" }` (see `GET /models`) |
| `tools` | Allowed tools (`current_time`, `send_email`) |
| `approvals` | Tools that need a human yes (outbound tools always do) |
| `schedule` | Cron + time zone (scheduler on the roadmap) |
| `budget` | `daily_usd`, `monthly_usd` |
| `limits` | `max_turns`, `max_seconds`, `max_output_tokens` per run |

Saving an agent again creates a new version; runs always use the version they started with.

## 7. Tests
`pytest` runs the unit tests with no database. To also run the Postgres tests, point `IVIOO_TEST_DSN`
at an **empty, throwaway** Postgres (never your real project): `IVIOO_TEST_DSN=postgresql://... pytest`.
