-- What a public site needs: confirmed emails, password resets, and limits that deleting a film doesn't undo.
alter table users add column email_verified_at timestamptz;

create table email_tokens (
  token_hash text primary key,                 -- sha256; the link itself is never stored
  user_id uuid not null references users on delete cascade,
  kind text not null check (kind in ('verify', 'reset')),
  expires_at timestamptz not null
);
create index on email_tokens (user_id, kind);

-- One row per film sent for analysis. No link to the film, because the count has to outlive it.
create table film_uses (
  film_id uuid primary key,
  owner_id uuid not null references users on delete cascade,
  at timestamptz not null default now()
);
create index on film_uses (owner_id, at);

-- Which analyzers are running, so the site can tell people when none are.
create table workers (name text primary key, version text not null, seen_at timestamptz not null default now());

create index on rate_hits (at);
create index on sessions (expires_at);
