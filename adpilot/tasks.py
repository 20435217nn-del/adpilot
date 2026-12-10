from datetime import date, timedelta
from uuid import uuid4

from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb

from adpilot.agent import get_diagnosis
from adpilot.db import AppError
from adpilot.metrics import METRICS, Scope, kpis, merge_totals, rel_change, summary, visible_dataset


def create_task(conn, workspace, payload):
    recorded = get_diagnosis(conn, workspace, payload.diagnosis_id)
    suggestion = next((item for item in recorded["result"]["actions"] if item["id"] == payload.suggestion_id), None)
    if not suggestion:
        raise AppError("请选择当前诊断中的行动建议。", 422)
    conn.execute(
        """INSERT INTO tasks (id,workspace_id,dataset_id,diagnosis_id,campaign_id,suggestion_id,title,owner_role,metric)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,diagnosis_id,suggestion_id) DO NOTHING""",
        (uuid4(), workspace, recorded["dataset_id"], payload.diagnosis_id, recorded["campaign_id"],
         suggestion["id"], suggestion["title"], payload.owner or suggestion["owner"], suggestion["metric"]),
    )
    return conn.execute(
        "SELECT id,status FROM tasks WHERE workspace_id=%s AND diagnosis_id=%s AND suggestion_id=%s",
        (workspace, payload.diagnosis_id, payload.suggestion_id),
    ).fetchone()


def evaluate_task(conn, scope, task):
    day = task["action_day"]
    most_recent = min(scope.end, day + timedelta(days=35))
    window = Scope(scope.dataset, day - timedelta(days=35), most_recent, scope.step, campaign=task["campaign_id"])
    rows = [row for row in summary(conn, window, "day") if not row["pending"]]
    before = [row for row in rows if row["day"] < day][-3:]
    after = [row for row in rows if row["day"] >= day][:3]
    result = {"ready": False, "before_days": [row["day"] for row in before], "after_days": [row["day"] for row in after],
              "metric": task["metric"], "metric_label": METRICS[task["metric"]][0]}
    if len(before) < 3 or len(after) < 3:
        return result
    key = task["metric"]
    prior, current = kpis(merge_totals(before))[key], kpis(merge_totals(after))[key]
    return {
        **result, "ready": prior["state"] == current["state"] == "ok", "before": prior["value"],
        "after": current["value"], "change": rel_change(current["value"], prior["value"]),
    }


def list_tasks(conn, scope, workspace):
    tasks = list(conn.execute(
        """SELECT t.*, c.name AS campaign_name, d.result->'alert'->>'day' AS alert_day,
                  a.platform, a.id AS account_id,c.project_id
           FROM tasks t JOIN diagnoses d ON d.id=t.diagnosis_id JOIN campaigns c ON c.id=t.campaign_id
           JOIN accounts a ON a.id=c.account_id
           WHERE t.workspace_id=%s AND t.dataset_id=%s
             AND (%s::text IS NULL OR a.platform=%s) AND (%s::bigint IS NULL OR a.id=%s)
             AND (%s::bigint IS NULL OR c.project_id=%s) ORDER BY t.created_at DESC""",
        (workspace, scope.dataset, scope.platform, scope.platform, scope.account, scope.account, scope.project, scope.project),
    ))
    data = visible_dataset(conn, workspace, scope.dataset)
    full_scope = Scope(scope.dataset, scope.start, data["watermark"], scope.step)
    for task in tasks:
        if task["status"] == "review":
            task["evaluation"] = evaluate_task(conn, full_scope, task)
    return tasks


def update_task(conn, workspace, task_id, payload):
    task = conn.execute(
        """SELECT t.*,d.result->'alert'->>'day' AS alert_day FROM tasks t
           JOIN diagnoses d ON d.id=t.diagnosis_id WHERE t.id=%s AND t.workspace_id=%s FOR UPDATE OF t""",
        (task_id, workspace),
    ).fetchone()
    if not task:
        raise AppError("任务不可访问。", 404)
    status, day, result = task["status"], task["action_day"], task["evaluation"]
    if payload.operation == "start" and status == "open":
        status = "in_progress"
    elif payload.operation == "execute" and status in ("open", "in_progress"):
        if not payload.action_day or not date.fromisoformat(task["alert_day"]) <= payload.action_day <= date(2100, 12, 31):
            raise AppError("请选择告警当天或之后的执行日期。", 422)
        status, day = "review", payload.action_day
    elif payload.operation == "review" and status == "review":
        data = visible_dataset(conn, workspace, task["dataset_id"])
        scope = Scope(task["dataset_id"], day, data["watermark"], data["replay_step"])
        result = evaluate_task(conn, scope, task)
        if not result["ready"]:
            raise AppError("请等待前后各三个统计日的数据到齐后复查。", 409)
        status = "closed"
    elif payload.operation != "note":
        raise AppError("任务状态已更新，请刷新任务。", 409)
    note = task["note"] if payload.note is None else payload.note.strip()
    if "\x00" in note:
        raise AppError("备注含有无效字符。", 422)
    return conn.execute(
        """UPDATE tasks SET status=%s,action_day=%s,note=%s,evaluation=%s WHERE id=%s
           RETURNING id,status,action_day,note,evaluation""",
        (status, day, note, Jsonb(jsonable_encoder(result)) if result else None, task_id),
    ).fetchone()
