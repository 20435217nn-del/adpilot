from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb

from adpilot.metrics import Scope, describe, kpis, summary
from adpilot.mock import ANCHOR, DEMO_ID, LIVE_ID, calendar, seed_demo, sync_mock


def daily_report(conn, scope, day):
    day_scope = replace(scope, start=day, end=day)
    row = summary(conn, day_scope)[0]
    return {
        "day": day.isoformat(), "metrics": kpis(row), "pending": row["pending"],
        "rows": row["row_count"],
        "platforms": [describe(item) for item in summary(conn, day_scope, "platform")],
        "campaigns": [describe(item) for item in summary(conn, day_scope, "campaign")[:5]],
    }


def report_for(conn, scope, day):
    snapshot = None
    if scope.dataset == LIVE_ID and not any((scope.project, scope.account, scope.platform, scope.campaign, scope.asset)):
        snapshot = conn.execute(
            "SELECT result,updated_at FROM report_runs WHERE dataset_id=%s AND day=%s", (scope.dataset, day)
        ).fetchone()
    return (
        {**snapshot["result"], "updated_at": snapshot["updated_at"], "scheduled": True}
        if snapshot else {**daily_report(conn, scope, day), "updated_at": None, "scheduled": False}
    )


def run_daily(conn, target=None):
    business_day = datetime.now(timezone(timedelta(hours=8))).date()
    target = target or (business_day - timedelta(days=1))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(LIVE_ID),))
    data = conn.execute("SELECT watermark FROM datasets WHERE id=%s", (LIVE_ID,)).fetchone()
    if not data:
        seed_demo(conn, datasets=(LIVE_ID,))
        data = {"watermark": ANCHOR}
    watermark = data["watermark"] or ANCHOR
    # Re-read the bridge window for late source revisions. Catch-up work per invocation is bounded.
    finish = min(target, watermark + timedelta(days=14))
    start = min(finish, watermark) - timedelta(days=2)
    key = f"daily:{finish.isoformat()}"
    sync = sync_mock(conn, LIVE_ID, start, finish, "cron", key)
    uploads = [{"day": day, "result": daily_report(conn, Scope(LIVE_ID, day, day), day)}
               for day in calendar(start, finish)]
    for entry in uploads:
        conn.execute(
            """INSERT INTO report_runs (dataset_id,day,result) VALUES (%s,%s,%s)
               ON CONFLICT (dataset_id,day) DO UPDATE SET result=EXCLUDED.result,updated_at=now()
               WHERE report_runs.result IS DISTINCT FROM EXCLUDED.result""",
            (LIVE_ID, entry["day"], Jsonb(jsonable_encoder(entry["result"]))),
        )
    expired = conn.execute("DELETE FROM workspaces WHERE expires_at <= now()").rowcount
    return {"sync": sync, "reports": len(uploads), "expired_sessions": expired, "target": target}


def replay(conn, workspace):
    entry = conn.execute("SELECT replay_step FROM workspaces WHERE id=%s FOR UPDATE", (workspace,)).fetchone()
    end = ANCHOR + timedelta(days=3)
    if entry["replay_step"]:
        return {"day": end, "step": 1, "duplicate": True, "rows": 0}
    run = sync_mock(conn, DEMO_ID, ANCHOR, end, "replay", "replay-1", release_step=1)
    conn.execute("UPDATE workspaces SET replay_step=1,replayed_at=now() WHERE id=%s", (workspace,))
    return {**run, "step": 1, "duplicate": False}
