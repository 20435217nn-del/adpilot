import csv
import io
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from adpilot.db import AppError
from adpilot.mock import ANCHOR, DEMO_ID, calendar

METRICS = {
    "spend": ("消耗", "元"),
    "impressions": ("曝光量", "次"),
    "clicks": ("点击量", "次"),
    "orders": ("支付订单", "单"),
    "engagement": ("种草互动", "次"),
    "revenue": ("归因支付金额", "元"),
    "cpm": ("千次曝光成本", "元"),
    "ctr": ("点击率", "%"),
    "cpc": ("点击成本", "元"),
    "cvr": ("支付转化率", "%"),
    "cpa": ("成交 CPA", "元"),
    "roas": ("ROAS", "倍"),
}


@dataclass(frozen=True)
class Scope:
    dataset: UUID
    start: date
    end: date
    step: int = 0
    platform: str | None = None
    project: int | None = None
    account: int | None = None
    campaign: int | None = None
    asset: int | None = None

    def params(self):
        return vars(self)


def visible_dataset(conn, workspace, dataset=DEMO_ID):
    entry = conn.execute(
        """SELECT d.*, w.replay_step, w.replayed_at FROM datasets d
           JOIN workspaces w ON w.id=%s
           WHERE d.id=%s AND (d.workspace_id IS NULL OR d.workspace_id=w.id)""",
        (workspace, dataset),
    ).fetchone()
    if not entry:
        raise AppError("数据集不存在或会话已到期。", 404)
    if dataset == DEMO_ID:
        entry["watermark"] = ANCHOR + timedelta(days=3 * entry["replay_step"])
    else:
        entry["replay_step"] = 0
    return entry


def get_scope(conn, workspace, filters) -> Scope:
    entry = visible_dataset(conn, workspace, filters.dataset)
    end = filters.end or entry["watermark"] or ANCHOR
    start = filters.start or end - timedelta(days=13)
    if start > end or (end - start).days >= 90:
        raise AppError("请选择有效的统计日期，单次查询最多 90 天。")
    if not date(2000, 1, 1) <= start <= end <= date(2100, 12, 31):
        raise AppError("统计日期超出范围。")
    return Scope(
        filters.dataset, start, end, entry["replay_step"], filters.platform,
        filters.project, filters.account, filters.campaign, filters.asset,
    )


OBSERVED = """
WITH observed AS (
    SELECT DISTINCT ON (f.placement_id, f.day)
        f.*, p.asset_id, c.id AS campaign_id, c.name AS campaign_name,
        c.external_id AS campaign_code, c.project_id, a.id AS account_id, a.name AS account_name,
        a.platform, mp.outcome_code, mp.traffic_definition, s.name AS asset_name, s.external_id AS asset_code
    FROM daily_facts f
    JOIN placements p ON p.id = f.placement_id
    JOIN campaigns c ON c.id = p.campaign_id
    JOIN accounts a ON a.id = c.account_id
    JOIN metric_profiles mp ON mp.platform = a.platform
    JOIN assets s ON s.id = p.asset_id
    WHERE a.dataset_id = %(dataset)s AND f.day BETWEEN %(start)s AND %(end)s
      AND f.release_step <= %(step)s
      AND (%(platform)s::text IS NULL OR a.platform = %(platform)s)
      AND (%(project)s::bigint IS NULL OR c.project_id = %(project)s)
      AND (%(account)s::bigint IS NULL OR a.id = %(account)s)
      AND (%(campaign)s::bigint IS NULL OR c.id = %(campaign)s)
      AND (%(asset)s::bigint IS NULL OR p.asset_id = %(asset)s)
    ORDER BY f.placement_id, f.day, f.source_revision DESC
)
"""
TOTALS = """
    COUNT(*) AS row_count, COUNT(*) FILTER (WHERE NOT settled) AS pending,
    COUNT(DISTINCT traffic_definition) AS traffic_profiles,
    COUNT(DISTINCT outcome_code) AS outcome_profiles, MIN(outcome_code) AS outcome_code,
    SUM(spend_cents) AS spend_cents, SUM(impressions) AS impressions, SUM(clicks) AS clicks,
    SUM(outcomes) AS outcomes, SUM(revenue_cents) AS revenue_cents,
    COUNT(*) FILTER (WHERE revenue_cents IS NULL) AS missing_revenue,
    MIN(raw_id) AS raw_id, MIN(day) AS first_day, MAX(day) AS last_day, COUNT(DISTINCT day) AS days
"""
GROUPS = {
    "total": ("", ""),
    "platform": ("platform, ", "GROUP BY platform ORDER BY platform"),
    "day": ("day, ", "GROUP BY day ORDER BY day"),
    "campaign_day": (
        "day, campaign_id, campaign_name, campaign_code, platform, account_id, ",
        "GROUP BY day,campaign_id,campaign_name,campaign_code,platform,account_id ORDER BY day,campaign_id",
    ),
    "campaign": (
        "campaign_id AS id, campaign_name AS name, campaign_code AS code, account_name, platform, ",
        "GROUP BY campaign_id,campaign_name,campaign_code,account_name,platform ORDER BY SUM(spend_cents) DESC",
    ),
    "asset": (
        "asset_id AS id, asset_name AS name, asset_code AS code, ",
        "GROUP BY asset_id,asset_name,asset_code ORDER BY SUM(spend_cents) DESC",
    ),
}


def summary(conn, scope: Scope, group: str = "total"):
    prefix, suffix = GROUPS[group]
    return list(conn.execute(f"{OBSERVED} SELECT {prefix} {TOTALS} FROM observed {suffix}", scope.params()))


def merge_totals(rows: list[dict]) -> dict:
    if not rows:
        return {"row_count": 0}
    total = {
        key: sum((row.get(key) or 0) for row in rows)
        for key in ("row_count", "pending", "missing_revenue", "spend_cents", "impressions", "clicks", "outcomes", "revenue_cents")
    }
    total["outcome_code"] = rows[0]["outcome_code"]
    total["traffic_profiles"] = max(row["traffic_profiles"] for row in rows)
    total["outcome_profiles"] = max(row["outcome_profiles"] for row in rows)
    return total


def kpis(total: dict) -> dict:
    result = {key: {"value": None, "state": "empty"} for key in METRICS}
    if not total.get("row_count"):
        return result

    def set_value(key, value, state="ok"):
        result[key] = {"value": value, "state": state}

    def ratio(key, numerator, denominator, scale=1):
        if denominator:
            set_value(key, round(float(Decimal(numerator) * scale / Decimal(denominator)), 6))
        else:
            set_value(key, None, "zero_denominator")

    spend = int(total["spend_cents"])
    impressions, clicks = int(total["impressions"]), int(total["clicks"])
    traffic = ("spend", "impressions", "clicks", "cpm", "ctr", "cpc")
    outcomes = ("orders", "engagement", "revenue", "cvr", "cpa", "roas")
    if total["traffic_profiles"] == 1:
        set_value("spend", spend / 100)
        set_value("impressions", impressions)
        set_value("clicks", clicks)
        ratio("cpm", spend, impressions, 10)
        ratio("ctr", clicks, impressions)
        ratio("cpc", spend, clicks, Decimal("0.01"))
    else:
        for key in traffic:
            set_value(key, None, "incompatible")
    for key in outcomes:
        set_value(key, None, "incompatible")
    if total["outcome_profiles"] != 1 or total["traffic_profiles"] != 1:
        return result
    applicable = ("orders", "revenue", "cvr", "cpa", "roas") if total["outcome_code"] == "paid_order" else ("engagement",)
    if total["pending"]:
        for key in applicable:
            set_value(key, None, "pending")
        return result
    count = int(total["outcomes"] or 0)
    if applicable == ("engagement",):
        set_value("engagement", count)
        return result
    set_value("orders", count)
    ratio("cvr", count, clicks)
    ratio("cpa", spend, count, Decimal("0.01"))
    if total["missing_revenue"]:
        set_value("revenue", None, "missing")
        set_value("roas", None, "missing")
    else:
        value = int(total["revenue_cents"])
        set_value("revenue", value / 100)
        ratio("roas", value, spend)
    return result


def rel_change(current: float | None, prior: float | None):
    return round((current - prior) / prior, 6) if current is not None and prior else None


def describe(row):
    fields = ("id", "name", "code", "platform", "account_name", "raw_id", "days")
    return {
        **{field: row[field] for field in fields if field in row},
        "metrics": kpis(row), "pending": row["pending"], "rows": row["row_count"],
    }


def overview(conn, scope: Scope) -> dict:
    span = (scope.end - scope.start).days + 1
    prior_scope = replace(scope, start=scope.start - timedelta(days=span), end=scope.start - timedelta(days=1))
    prior = kpis(summary(conn, prior_scope)[0])
    totals = summary(conn, scope)[0]
    current = kpis(totals)
    points = {row["day"]: kpis(row) for row in summary(conn, scope, "day")}
    previous = {row["day"]: kpis(row) for row in summary(conn, prior_scope, "day")}
    empty = kpis({})
    rows = summary(conn, scope, "asset" if scope.campaign else "campaign")
    profiles = list(conn.execute("SELECT * FROM metric_profiles ORDER BY platform"))
    return {
        "scope": {"start": scope.start, "end": scope.end, "campaign": scope.campaign},
        "previous": {"start": prior_scope.start, "end": prior_scope.end},
        "metrics": {
            key: {**item, "previous": prior[key]["value"], "change": rel_change(item["value"], prior[key]["value"])}
            for key, item in current.items()
        },
        "series": [
            {"day": day, "metrics": points.get(day, empty), "previous": previous.get(day - timedelta(days=span), empty)}
            for day in calendar(scope.start, scope.end)
        ],
        "rows": [describe(row) for row in rows],
        "breakdown": [describe(row) for row in summary(conn, scope, "platform")],
        "profiles": profiles, "pending": totals["pending"],
    }


def raw_evidence(conn, scope, raw_id):
    row = conn.execute(
        """SELECT r.id, r.line, r.payload, b.platform, b.channel, b.name, b.created_at, d.origin
           FROM raw_rows r JOIN imports b ON b.id=r.batch_id JOIN datasets d ON d.id=b.dataset_id
           JOIN daily_facts f ON f.raw_id=r.id
           WHERE r.id=%s AND b.dataset_id=%s AND f.release_step <= %s""",
        (raw_id, scope.dataset, scope.step),
    ).fetchone()
    if not row:
        raise AppError("该统计原始行不可访问。", 404)
    return row


def export_csv(conn, scope, grouped="campaign"):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    keys = tuple(METRICS)
    writer.writerow(["统计起点", "统计终点", "名称", "平台", *[METRICS[key][0] for key in keys], "到数状态"])
    for row in summary(conn, scope, grouped):
        values = kpis(row)
        name = str(row.get("name") or row.get("platform") or row.get("day"))
        if name.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
            name = "'" + name
        writer.writerow([
            scope.start, scope.end, name, row.get("platform"), *[values[key]["value"] for key in keys],
            "待到齐" if row["pending"] else "已到齐",
        ])
    return "\ufeff" + output.getvalue()
