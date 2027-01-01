-- VisionKinetix Lab schema. Works on Neon or any PostgreSQL 14+.
create extension if not exists pgcrypto;

create table users (
  id uuid primary key default gen_random_uuid(),
  email text not null unique check (email = lower(email)),
  name text not null,
  role text not null check (role in ('parent', 'athlete')),
  password_hash text not null,
  created_at timestamptz not null default now()
);

create table sessions (
  token_hash text primary key,                 -- sha256 of the cookie value; the raw token is never stored
  user_id uuid not null references users on delete cascade,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);
create index on sessions (user_id);

create table rate_hits (key text not null, at timestamptz not null default now());
create index on rate_hits (key, at);

-- A parent owns the athlete record. The athlete's own login is optional and joins by invite.
create table athletes (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references users on delete cascade,
  user_id uuid references users on delete set null,
  name text not null,
  sport text not null,
  position text not null,
  level text not null,
  jersey_number text check (jersey_number ~ '^[0-9]{1,2}$'),
  shoe_color text, sleeve text, wristband text, other_cue text,
  consent_at timestamptz not null,             -- parental consent, required before any film is accepted
  consent_version text not null,
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);
create index on athletes (owner_id);
create unique index on athletes (user_id) where user_id is not null;

create table invites (
  code_hash text primary key,
  athlete_id uuid not null references athletes on delete cascade,
  expires_at timestamptz not null,
  used_at timestamptz
);

create table films (
  id uuid primary key default gen_random_uuid(),
  athlete_id uuid not null references athletes on delete cascade,
  title text not null,
  played_on date,
  segment text not null default 'full' check (segment in ('full', 'first_half', 'second_half', 'clip')),
  source text not null check (source in ('upload', 'link', 'inbox', 'demo')),
  source_url text,
  provider text,
  team_color text, opponent_color text,
  status text not null check (status in ('awaiting_file', 'uploading', 'queued', 'processing', 'needs_confirmation', 'ready', 'failed', 'canceled')),
  size_bytes bigint, duration_s real,
  storage_key text,                            -- null once the temporary copy is deleted
  rights_confirmed_at timestamptz not null,
  source_deleted_at timestamptz,
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);
create index on films (athlete_id, created_at desc);

create table uploads (
  id uuid primary key default gen_random_uuid(),
  film_id uuid not null unique references films on delete cascade,
  adapter text not null check (adapter in ('local', 's3')),
  storage_key text not null,
  provider_upload_id text,
  filename text not null,
  fingerprint text not null,                   -- name + size + mtime, so the same file resumes
  size_bytes bigint not null,
  part_size bigint not null,
  completed_at timestamptz,
  updated_at timestamptz not null default now()
);
create table upload_parts (
  upload_id uuid not null references uploads on delete cascade,
  n int not null, size_bytes bigint not null, etag text not null,
  primary key (upload_id, n)
);

create table jobs (
  id uuid primary key default gen_random_uuid(),
  film_id uuid not null unique references films on delete cascade,
  state text not null default 'queued' check (state in ('queued', 'running', 'needs_confirmation', 'done', 'failed', 'canceled')),
  stage text, progress real not null default 0, message text,
  attempts int not null default 0, max_attempts int not null default 3,
  run_after timestamptz not null default now(),
  lease_until timestamptz, worker text,
  error_code text, error text,
  timings jsonb not null default '{}', cleanup jsonb,
  created_at timestamptz not null default now(), started_at timestamptz, finished_at timestamptz
);
create index on jobs (state, run_after);

-- Crops shown once so a person can point at the athlete. Files are deleted with the film.
create table candidates (
  film_id uuid not null references films on delete cascade,
  sid int not null, t real not null, seconds real, number text, p real,
  image_key text not null, verdict int not null default 0,
  primary key (film_id, sid)
);

create table assessments (
  id uuid primary key default gen_random_uuid(),
  film_id uuid not null unique references films on delete cascade,
  athlete_id uuid not null references athletes on delete cascade,
  sport text not null, pipeline text not null,
  coverage jsonb not null, skills jsonb not null, withheld boolean not null,
  created_at timestamptz not null default now()
);
create index on assessments (athlete_id, created_at desc);

create table observations (
  id bigserial primary key,
  assessment_id uuid not null references assessments on delete cascade,
  type text not null, skill text not null, polarity int not null, conf real not null,
  t0 real not null, t1 real not null, outcome text, status text not null,
  note text not null, detail jsonb not null default '{}'
);
create index on observations (assessment_id);

create table content (
  youtube_id text primary key,
  kind text not null check (kind in ('short', 'video')),
  title text not null, channel text, skills text[] not null,
  source text not null,                        -- 'seed' | 'youtube_api'
  embeddable boolean,                          -- null = not checked with YouTube yet
  checked_at timestamptz,
  created_at timestamptz not null default now()
);

create table feed_events (
  id bigserial primary key,
  athlete_id uuid not null references athletes on delete cascade,
  item_key text not null, action text not null check (action in ('view', 'save', 'unsave', 'done', 'hide')),
  at timestamptz not null default now()
);
create index on feed_events (athlete_id, at desc);

create table goals (
  id uuid primary key default gen_random_uuid(),
  athlete_id uuid not null references athletes on delete cascade,
  drill_id text not null, per_week int not null, baseline real, goal real not null, lower_better boolean not null default false,
  created_at timestamptz not null default now(), reached_at timestamptz,
  unique (athlete_id, drill_id)
);
create table drill_logs (
  id bigserial primary key,
  athlete_id uuid not null references athletes on delete cascade,
  drill_id text not null, value real not null, at timestamptz not null default now()
);
create index on drill_logs (athlete_id, drill_id, at);
