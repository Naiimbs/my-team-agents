-- i-vioo SaaS v2, step 2: core tables for the Python service.
-- Apply it once in the SQL editor of your Supabase project (or any Postgres 15+ with the auth schema stub in tests/).
-- Additive: a new schema "ivioo", nothing in public/my_team is touched.
-- Writes go through the API and workers (service role). Signed-in users can only READ their own organisation.

create schema if not exists ivioo;

create table if not exists ivioo.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(btrim(name)) between 2 and 80),
  monthly_cap_usd numeric(10,2) not null default 50 check (monthly_cap_usd >= 0),
  created_at timestamptz not null default now()
);

create table if not exists ivioo.members (
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  user_id uuid not null,
  role text not null check (role in ('owner','admin','member')),
  created_at timestamptz not null default now(),
  primary key (org_id, user_id)
);

create table if not exists ivioo.agents (
  id bigserial primary key,
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  key text not null check (key ~ '^[a-z0-9][a-z0-9-]{1,23}$'),
  current_version int not null default 1,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  unique (org_id, key)
);

create table if not exists ivioo.agent_versions (
  agent_id bigint not null references ivioo.agents(id) on delete cascade,
  version int not null check (version >= 1),
  config jsonb not null,
  created_by uuid,
  created_at timestamptz not null default now(),
  primary key (agent_id, version)
);

create table if not exists ivioo.jobs (
  id bigserial primary key,
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  agent_id bigint not null references ivioo.agents(id) on delete cascade,
  agent_version int not null,
  trigger text not null check (trigger in ('app','schedule','webhook','email')),
  input text not null check (length(input) between 1 and 20000),
  status text not null default 'queued' check (status in ('queued','running','awaiting_approval','done','failed','stopped')),
  output text,
  error text,
  state jsonb not null default '{}'::jsonb,
  cost_usd numeric(12,6) not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists jobs_queued_idx on ivioo.jobs (id) where status = 'queued';
create index if not exists jobs_org_idx on ivioo.jobs (org_id, created_at desc);

create table if not exists ivioo.approvals (
  id bigserial primary key,
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  job_id bigint not null references ivioo.jobs(id) on delete cascade,
  tool text not null,
  input jsonb not null,
  status text not null default 'pending' check (status in ('pending','approved','rejected')),
  decided_by uuid,
  decided_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists ivioo.usage_ledger (
  id bigserial primary key,
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  agent_id bigint not null,
  job_id bigint not null,
  model text not null,
  input_tokens int not null default 0 check (input_tokens >= 0),
  cache_write_tokens int not null default 0 check (cache_write_tokens >= 0),
  cache_read_tokens int not null default 0 check (cache_read_tokens >= 0),
  output_tokens int not null default 0 check (output_tokens >= 0),
  web_searches int not null default 0 check (web_searches >= 0),
  cost_usd numeric(12,6) not null check (cost_usd >= 0),
  created_at timestamptz not null default now()
);
create index if not exists usage_org_time_idx on ivioo.usage_ledger (org_id, created_at);
create index if not exists usage_agent_time_idx on ivioo.usage_ledger (agent_id, created_at);

create table if not exists ivioo.outbox (
  id bigserial primary key,
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  job_id bigint not null,
  kind text not null,
  payload jsonb not null,
  created_at timestamptz not null default now()
);

-- API keys are NOT stored here: credentials point to a Supabase Vault secret id.
create table if not exists ivioo.credentials (
  org_id uuid not null references ivioo.organizations(id) on delete cascade,
  provider text not null,
  vault_secret_id uuid not null,
  primary key (org_id, provider)
);

create or replace function ivioo.is_member(o uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from ivioo.members m where m.org_id = o and m.user_id = auth.uid())
$$;

do $$
declare t text;
begin
  foreach t in array array['organizations','members','agents','agent_versions','jobs','approvals','usage_ledger','outbox','credentials'] loop
    execute format('alter table ivioo.%I enable row level security', t);
    execute format('revoke all on ivioo.%I from anon, authenticated', t);
  end loop;
end $$;

grant usage on schema ivioo to authenticated;
grant select on ivioo.organizations, ivioo.members, ivioo.agents, ivioo.agent_versions,
  ivioo.jobs, ivioo.approvals, ivioo.usage_ledger to authenticated;

create policy org_read on ivioo.organizations for select to authenticated using (ivioo.is_member(id));
create policy members_read on ivioo.members for select to authenticated using (ivioo.is_member(org_id));
create policy agents_read on ivioo.agents for select to authenticated using (ivioo.is_member(org_id));
create policy versions_read on ivioo.agent_versions for select to authenticated
  using (exists (select 1 from ivioo.agents a where a.id = agent_id and ivioo.is_member(a.org_id)));
create policy jobs_read on ivioo.jobs for select to authenticated using (ivioo.is_member(org_id));
create policy approvals_read on ivioo.approvals for select to authenticated using (ivioo.is_member(org_id));
create policy usage_read on ivioo.usage_ledger for select to authenticated using (ivioo.is_member(org_id));
-- outbox and credentials: no policy, so no direct access for signed-in users.
