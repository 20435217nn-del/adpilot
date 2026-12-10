import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from adpilot.db import connect, migrate
from adpilot.mock import seed_demo
from app import app


@pytest.fixture(scope="session")
def fixture_db():
    url = os.getenv("ADPILOT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set ADPILOT_TEST_DATABASE_URL for PostgreSQL integration tests")
    schema = "adpilot_test_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        isolated = make_conninfo(url, options=f"-c search_path={schema}")
        try:
            migrate(isolated)
            with connect(isolated) as conn:
                seed_demo(conn, seed=4079)
            yield isolated
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def test_api(fixture_db, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", fixture_db)
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.setenv("CRON_SECRET", "local-test-cron-auth")
    with TestClient(app) as client:
        assert client.get("/api/bootstrap").status_code == 200
        yield client
