"""Postgres helpers for the published desk. Local runs keep using files."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIGRATIONS = ROOT.parent / "migrations"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def published() -> bool:
    return os.environ.get("CURSOR_APP_ID", "").strip() != ""


def require_store() -> None:
    if published() and database_url() == "":
        raise RuntimeError("DATABASE_URL is not set: declare the database in cursor-app.json and publish again")


def connect():
    require_store()
    url = database_url()
    if url == "":
        return None
    import psycopg2

    return psycopg2.connect(url)


def ensure_schema() -> None:
    conn = connect()
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "create table if not exists schema_migrations (name text primary key, applied_at timestamptz not null default now())"
                )
                cur.execute("select name from schema_migrations")
                done = {row[0] for row in cur.fetchall()}
                files = sorted(MIGRATIONS.glob("*.sql")) if MIGRATIONS.exists() else []
                for path in files:
                    if path.name in done:
                        continue
                    cur.execute(path.read_text(encoding="utf-8"))
                    cur.execute("insert into schema_migrations (name) values (%s)", (path.name,))
    finally:
        conn.close()


def load_paper() -> dict | None:
    conn = connect()
    if conn is None:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("select payload from paper_book where id = 1")
                row = cur.fetchone()
                if not row:
                    return None
                payload = row[0]
                return payload if isinstance(payload, dict) else json.loads(payload)
    finally:
        conn.close()


def save_paper(payload: dict) -> None:
    conn = connect()
    if conn is None:
        raise RuntimeError("DATABASE_URL is not set")
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into paper_book (id, payload, updated_at)
                    values (1, %s::jsonb, now())
                    on conflict (id) do update set payload = excluded.payload, updated_at = now()
                    """,
                    (json.dumps(payload),),
                )
    finally:
        conn.close()


def load_cache() -> dict[str, tuple[bytes, float | None]]:
    conn = connect()
    if conn is None:
        return {}
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("select path, content, mtime from desk_cache")
                out: dict[str, tuple[bytes, float | None]] = {}
                for path, content, mtime in cur.fetchall():
                    out[path] = (bytes(content), float(mtime) if mtime is not None else None)
                return out
    finally:
        conn.close()


def save_cache(files: dict[str, tuple[bytes, float]], generation: int) -> None:
    conn = connect()
    if conn is None:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    insert into desk_cache_meta (id, generation)
                    values (1, %s)
                    on conflict (id) do nothing
                    """,
                    (generation,),
                )
                cur.execute("select generation from desk_cache_meta where id = 1 for update")
                current = cur.fetchone()
                if current and int(current[0]) > generation:
                    return
                cur.execute(
                    "update desk_cache_meta set generation = %s where id = 1",
                    (generation,),
                )
                for path, (content, mtime) in files.items():
                    cur.execute(
                        """
                        insert into desk_cache (path, content, mtime, updated_at)
                        values (%s, %s, %s, now())
                        on conflict (path) do update
                        set content = excluded.content, mtime = excluded.mtime, updated_at = now()
                        """,
                        (path, content, mtime),
                    )
    finally:
        conn.close()
