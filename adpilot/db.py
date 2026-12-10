import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()
MIGRATIONS = Path(__file__).parent / "migrations"


class AppError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@contextmanager
def connect(url: str | None = None):
    dsn = url or os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
    if not dsn:
        raise AppError("数据库连接尚未配置，请设置 DATABASE_URL。", 503)
    with psycopg.connect(
        dsn, row_factory=dict_row, prepare_threshold=None, connect_timeout=8
    ) as connection:
        yield connection


def migrate(url: str | None = None):
    with connect(url or os.getenv("DATABASE_URL_UNPOOLED")) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(11092386)")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                   version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
               )"""
        )
        versions = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.stem not in versions:
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,))
