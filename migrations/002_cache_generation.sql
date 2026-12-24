alter table desk_cache add column if not exists mtime double precision;

create table if not exists desk_cache_meta (
  id integer primary key,
  generation bigint not null
);
