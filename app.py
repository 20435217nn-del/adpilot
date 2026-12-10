import hmac
import json
import logging
import os
from datetime import date, timedelta
from dataclasses import replace
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Depends, FastAPI, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from adpilot.agent import analyze_script, diagnose, get_diagnosis, provider_available
from adpilot.alerts import configured_rule, list_alerts, rules_for
from adpilot.content import assets_for, competitor_brief, competitors_for, retrieve_sops
from adpilot.db import AppError, connect
from adpilot.ingest import CSV_LIMIT, commit_preview, create_preview
from adpilot.jobs import replay, report_for, run_daily
from adpilot.metrics import get_scope, overview, raw_evidence, export_csv, visible_dataset
from adpilot.mock import ANCHOR, DEMO_ID, LIVE_ID, MockReportAdapter, sample_csv, seed_demo
from adpilot.tasks import create_task, list_tasks, update_task

SESSION_COOKIE = "adpilot_session"
Platform = Literal["qianchuan", "juguang"]
Role = Literal["投手", "编导", "项目负责人"]
logger = logging.getLogger("adpilot")
app = FastAPI(title="AdPilot", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
api = APIRouter(prefix="/api")


class Filters(BaseModel):
    dataset: UUID = DEMO_ID
    start: date | None = None
    end: date | None = None
    platform: Platform | None = None
    project: int | None = Field(default=None, gt=0)
    account: int | None = Field(default=None, gt=0)
    campaign: int | None = Field(default=None, gt=0)
    asset: int | None = Field(default=None, gt=0)


class RuleUpdate(BaseModel):
    metric: Literal["cpa", "spend", "ctr", "cvr", "roas"]
    direction: Literal["rise", "fall"]
    threshold: float = Field(gt=0, le=1000, allow_inf_nan=False)
    enabled: bool


class DiagnosisRequest(BaseModel):
    force: bool = False


class CompetitorFilters(BaseModel):
    query: str = Field(default="", max_length=80)
    brand: str = Field(default="", max_length=80)
    category: str = Field(default="", max_length=80)
    selling_point: str = Field(default="", max_length=80)
    creative_type: str = Field(default="", max_length=80)
    start: date | None = None
    end: date | None = None


class ScriptRequest(BaseModel):
    script: str = Field(min_length=1, max_length=8000)
    asset_id: int | None = Field(default=None, gt=0)


class TaskCreate(BaseModel):
    diagnosis_id: UUID
    suggestion_id: str = Field(min_length=1, max_length=40)
    owner: Role | None = None


class TaskChange(BaseModel):
    operation: Literal["start", "execute", "review", "note"]
    action_day: date | None = None
    note: str | None = Field(default=None, max_length=1000)


@app.exception_handler(AppError)
def domain_error(_request, error):
    return JSONResponse({"detail": str(error)}, status_code=error.status)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(psycopg.errors.UndefinedTable)
def database_error(_request, error):
    logger.error("Database unavailable: %s", type(error).__name__)
    return JSONResponse({"detail": "数据库暂不可用。请检查连接设置和数据库初始化。"}, status_code=503)


@app.middleware("http")
async def api_headers(request: Request, call_next):
    is_api = request.url.path.startswith("/api/")
    if is_api and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "请从 AdPilot 页面发起操作。"}, status_code=403)
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "请求体长度无效。"}, status_code=400)
        if length > CSV_LIMIT + 65_536:
            return JSONResponse({"detail": "请求体超过 2 MB 的文件上传额度。"}, status_code=413)
    response = await call_next(request)
    if is_api:
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def database():
    with connect() as conn:
        yield conn


# Commit writes before their response is sent, including a new visitor's session cookie.
Db = Annotated[psycopg.Connection, Depends(database, scope="function")]
ScopeQuery = Annotated[Filters, Query()]


def existing_workspace(request: Request, conn: Db):
    value = request.cookies.get(SESSION_COOKIE)
    try:
        workspace = UUID(value) if value else None
    except ValueError:
        return None
    if workspace:
        row = conn.execute("SELECT id FROM workspaces WHERE id=%s AND expires_at>now()", (workspace,)).fetchone()
        if row:
            return row["id"]
    return None


def require_workspace(request: Request, conn: Db) -> UUID:
    if workspace := existing_workspace(request, conn):
        return workspace
    raise AppError("试用会话已到期，请刷新页面。", 401)


Session = Annotated[UUID, Depends(require_workspace)]


@api.get("/health")
def health(conn: Db):
    seeded = conn.execute("SELECT 1 FROM datasets WHERE id=%s", (DEMO_ID,)).fetchone() is not None
    return {"ok": seeded, "database": "postgresql", "seeded": seeded, "model_configured": provider_available()}


@api.get("/bootstrap")
def bootstrap(request: Request, response: Response, conn: Db):
    workspace = existing_workspace(request, conn)
    if not workspace:
        workspace = uuid4()
        conn.execute("INSERT INTO workspaces (id) VALUES (%s)", (workspace,))
        response.set_cookie(
            SESSION_COOKIE, str(workspace), max_age=86_400, httponly=True, samesite="lax",
            secure=bool(os.getenv("VERCEL")) or request.url.scheme == "https",
        )
    rows = conn.execute(
        """SELECT id,name,origin,channel,watermark FROM datasets WHERE workspace_id IS NULL OR workspace_id=%s
           ORDER BY (id=%s) DESC,(id=%s) DESC,created_at DESC""", (workspace, DEMO_ID, LIVE_ID),
    ).fetchall()
    if not rows:
        raise AppError("样例库尚未初始化，请运行数据库 seed 命令。", 503)
    active = visible_dataset(conn, workspace, DEMO_ID)
    rows[0]["watermark"] = active["watermark"]
    return {
        "datasets": rows, "default_dataset": DEMO_ID, "live_dataset": LIVE_ID,
        "replay_step": active["replay_step"], "model_configured": provider_available(),
        "platforms": list(conn.execute("SELECT code,label FROM platforms ORDER BY code DESC")),
    }


@api.get("/filters")
def filters(conn: Db, workspace: Session, filters: ScopeQuery):
    scope = get_scope(conn, workspace, filters)
    data = visible_dataset(conn, workspace, scope.dataset)
    return {
        "dataset": scope.dataset, "watermark": data["watermark"], "origin": data["origin"],
        "projects": list(conn.execute("SELECT id,name FROM projects WHERE dataset_id=%s ORDER BY name", (scope.dataset,))),
        "accounts": list(conn.execute(
            "SELECT id,name,platform,external_id FROM accounts WHERE dataset_id=%s ORDER BY platform DESC,name", (scope.dataset,)
        )),
        "profiles": list(conn.execute("SELECT * FROM metric_profiles ORDER BY platform DESC")),
    }


@api.get("/overview")
def dashboard(conn: Db, workspace: Session, filters: ScopeQuery):
    scope = get_scope(conn, workspace, filters)
    return overview(conn, scope)


@api.get("/reports/daily")
def daily(conn: Db, workspace: Session, filters: ScopeQuery, day: date | None = None):
    scope = get_scope(conn, workspace, filters)
    return report_for(conn, scope, day or scope.end)


@api.get("/reports/export")
def download(conn: Db, workspace: Session, filters: ScopeQuery, kind: Literal["detail", "daily"] = "detail"):
    scope = get_scope(conn, workspace, filters)
    if kind == "daily":
        group = "day"
        scope = replace(scope, start=scope.end)
    else:
        group = "asset" if scope.campaign else "campaign"
    return Response(
        export_csv(conn, scope, group), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="adpilot-{kind}-{scope.end.isoformat()}.csv"'},
    )


@api.get("/alerts")
def alerts(conn: Db, workspace: Session, filters: ScopeQuery):
    return list_alerts(conn, get_scope(conn, workspace, filters), workspace)


@api.get("/rules")
def get_rules(conn: Db, workspace: Session):
    return rules_for(conn, workspace)


@api.put("/rules")
def put_rules(payload: RuleUpdate, conn: Db, workspace: Session):
    configured_rule(conn, workspace, payload)
    return rules_for(conn, workspace)


@api.post("/alerts/{key}/diagnosis")
def diagnose_alert(key: str, payload: DiagnosisRequest, conn: Db, workspace: Session, filters: ScopeQuery):
    return diagnose(conn, get_scope(conn, workspace, filters), workspace, key, force=payload.force)


@api.get("/diagnoses/{diagnosis_id}")
def diagnosis_details(diagnosis_id: UUID, conn: Db, workspace: Session):
    row = get_diagnosis(conn, workspace, diagnosis_id)
    return {**row["result"], "dataset": row["dataset_id"], "saved": True}


@api.get("/raw/{row_id}")
def raw(row_id: int, conn: Db, workspace: Session, filters: ScopeQuery):
    return raw_evidence(conn, get_scope(conn, workspace, filters), row_id)


@api.get("/assets")
def assets(conn: Db, workspace: Session, filters: ScopeQuery):
    return assets_for(conn, get_scope(conn, workspace, filters), workspace)


@api.post("/assets/script")
def scripts(payload: ScriptRequest, conn: Db, workspace: Session, filters: ScopeQuery):
    return analyze_script(conn, get_scope(conn, workspace, filters), workspace, payload)


@api.get("/competitors")
def competitors(conn: Db, _workspace: Session, filters: Annotated[CompetitorFilters, Query()]):
    rows, options = competitors_for(conn, filters)
    return {"rows": rows, "options": options}


@api.get("/competitors/brief")
def brief(conn: Db, _workspace: Session, filters: Annotated[CompetitorFilters, Query()]):
    rows, _ = competitors_for(conn, filters)
    return competitor_brief(rows)


@api.get("/sop")
def sop(_workspace: Session, q: str = Query("", max_length=150)):
    return retrieve_sops(q, limit=5)


@api.get("/tasks")
def tasks(conn: Db, workspace: Session, filters: ScopeQuery):
    return list_tasks(conn, get_scope(conn, workspace, filters), workspace)


@api.post("/tasks")
def new_task(payload: TaskCreate, conn: Db, workspace: Session):
    return create_task(conn, workspace, payload)


@api.patch("/tasks/{task_id}")
def change_task(task_id: UUID, payload: TaskChange, conn: Db, workspace: Session):
    return update_task(conn, workspace, task_id, payload)


@api.get("/sources")
def sources(conn: Db, workspace: Session, filters: ScopeQuery):
    data = visible_dataset(conn, workspace, filters.dataset)
    batches = list(conn.execute(
        """SELECT id,platform,name,status,channel,accepted_rows,duplicate_rows,created_at
           FROM imports WHERE (workspace_id=%s OR workspace_id IS NULL AND dataset_id=%s)
             AND (name NOT LIKE 'replay%%' OR %s>0) ORDER BY created_at DESC LIMIT 30""",
        (workspace, filters.dataset, data["replay_step"]),
    ))
    run = conn.execute(
        """SELECT day,kind,rows,finished_at FROM sync_runs WHERE dataset_id=%s
           AND (kind <> 'replay' OR %s>0) ORDER BY finished_at DESC LIMIT 1""",
        (filters.dataset, data["replay_step"]),
    ).fetchone()
    return {"batches": batches, "last_run": run, "watermark": data["watermark"], "step": data["replay_step"]}


@api.get("/sources/sample/{platform}")
def csv_sample(platform: Platform):
    return Response(
        "\ufeff" + sample_csv(platform), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{platform}-sample.csv"'},
    )


@api.get("/mock/{platform}/daily")
def mock_report(platform: Platform, start: date = ANCHOR, end: date = ANCHOR, as_of: date = ANCHOR):
    if not ANCHOR - timedelta(days=59) <= start <= end <= as_of <= ANCHOR + timedelta(days=3):
        raise AppError("请选择案例可见范围内的日期。")
    if (end - start).days >= 31:
        raise AppError("单次模拟报表查询最多 31 天。")
    return {"origin": "synthetic", "platform": platform, "as_of": as_of,
            "rows": [raw for _, raw in MockReportAdapter(platform).fetch_daily(start, end, as_of)]}


@api.post("/imports/preview")
def preview(
    conn: Db, workspace: Session, file: Annotated[UploadFile, File()],
    platform: Annotated[Platform, Form()], mapping: Annotated[str | None, Form()] = None,
):
    try:
        parsed = json.loads(mapping) if mapping else None
        if parsed is not None and (
            not isinstance(parsed, dict) or not all(isinstance(value, str) for value in parsed.values())
        ):
            raise ValueError
    except ValueError:
        raise AppError("无效的字段映射。", 422) from None
    return create_preview(
        conn, workspace, platform, file.filename or "测试报表.csv", file.file.read(CSV_LIMIT + 1), parsed,
    )


@api.post("/imports/{batch}/commit")
def commit(batch: UUID, conn: Db, workspace: Session):
    return commit_preview(conn, workspace, batch)


@api.post("/sources/sync")
def manual_sync(conn: Db, _workspace: Session):
    return seed_demo(conn, datasets=(DEMO_ID,))[str(DEMO_ID)]


@api.post("/replay/advance")
def advance(conn: Db, workspace: Session):
    return replay(conn, workspace)


@api.get("/cron/daily")
def cron(request: Request, conn: Db):
    secret = os.getenv("CRON_SECRET")
    token = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(token.encode(), f"Bearer {secret}".encode()):
        raise AppError("调度身份校验失败。", 401)
    return run_daily(conn)


app.include_router(api)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown_api(path: str):
    raise AppError("接口不存在。", 404)


# Vercel discovers the frontend during analysis, before Vite has created dist.
app.frontend("/", directory="dist", fallback="index.html", check_dir=False)
