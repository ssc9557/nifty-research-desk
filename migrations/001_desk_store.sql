create table if not exists paper_book (
  id integer primary key,
  payload jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists desk_cache (
  path text primary key,
  content bytea not null,
  updated_at timestamptz not null default now()
);
