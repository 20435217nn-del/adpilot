import math
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta

from adpilot.db import AppError
from adpilot.metrics import METRICS, Scope, kpis, merge_totals, rel_change, summary

MIN_CLICKS = 100
MIN_IMPRESSIONS = 1000
MIN_BASELINE_ORDERS = 10
DEFAULT_RULES = (
    ("cpa", "rise", 0.30, True),
    ("spend", "rise", 0.45, True),
    ("ctr", "fall", 0.25, False),
    ("cvr", "fall", 0.30, False),
    ("roas", "fall", 0.30, False),
)
RULE_METRICS = tuple(rule[0] for rule in DEFAULT_RULES)


def rules_for(conn, workspace) -> list:
    custom = {
        row["metric"]: row for row in conn.execute(
            "SELECT metric, direction, threshold, enabled FROM alert_rules WHERE workspace_id=%s", (workspace,)
        )
    }
    return [
        {**custom.get(metric, {"metric": metric, "direction": direction, "threshold": threshold, "enabled": enabled}),
         "label": METRICS[metric][0]}
        for metric, direction, threshold, enabled in DEFAULT_RULES
    ]


def configured_rule(conn, workspace, rule):
    conn.execute(
        """INSERT INTO alert_rules (workspace_id, metric, direction, threshold, enabled)
           VALUES (%s,%s,%s,%s,%s) ON CONFLICT (workspace_id, metric) DO UPDATE SET
               direction=EXCLUDED.direction, threshold=EXCLUDED.threshold, enabled=EXCLUDED.enabled""",
        (workspace, rule.metric, rule.direction, rule.threshold / 100, rule.enabled),
    )


def baseline_rows(rows, target):
    return [
        row for row in rows if target - timedelta(days=35) <= row["day"] < target and not row["pending"]
    ][-7:]


def _alert(row, metric, label, severity, current=None, prior=None, delta=None, kind="performance"):
    return {
        "key": f"{row['campaign_id']}:{row['day'].isoformat()}:{metric}",
        "campaign_id": row["campaign_id"], "campaign_name": row["campaign_name"], "campaign_code": row["campaign_code"],
        "platform": row["platform"], "account_id": row["account_id"], "day": row["day"].isoformat(),
        "metric": metric, "title": label, "kind": kind, "severity": severity, "raw_id": row["raw_id"],
        "current": current, "baseline": prior, "change": delta, "status": "open",
    }


def detect(readings: list[dict], start: date, rules: list[dict]):
    by_plan = defaultdict(list)
    for row in readings:
        by_plan[row["campaign_id"]].append(row)
    alerts, observations = [], []
    for rows in by_plan.values():
        rows.sort(key=lambda row: row["day"])
        for row in rows:
            if row["day"] < start:
                continue
            if row["pending"]:
                alerts.append(_alert(row, "freshness", "转化数据待回补", "notice", kind="data"))
                continue
            history = baseline_rows(rows, row["day"])
            prior = merge_totals(history)
            if len(history) < 7 or row["impressions"] < MIN_IMPRESSIONS or row["clicks"] < MIN_CLICKS:
                observations.append({"day": row["day"].isoformat(), "campaign_id": row["campaign_id"],
                                     "campaign_name": row["campaign_name"], "reason": "观察中 · 历史或样本不足"})
                continue
            current_kpis, baseline_kpis = kpis(row), kpis(prior)
            paid_ok = row["outcome_code"] == "paid_order" and prior["outcomes"] >= MIN_BASELINE_ORDERS
            if paid_ok and int(row["outcomes"] or 0) == 0:
                alerts.append(_alert(row, "zero_orders", "有点击但支付订单为零", "high", 0))
            for rule in rules:
                metric = rule["metric"]
                if not rule["enabled"] or metric in ("cpa", "cvr", "roas") and not paid_ok:
                    continue
                current = current_kpis[metric]["value"]
                baseline = baseline_kpis[metric]["value"]
                if metric == "spend" and baseline is not None:
                    baseline /= len(history)
                change = rel_change(current, baseline)
                if change is None:
                    continue
                signed = change if rule["direction"] == "rise" else -change
                if signed >= float(rule["threshold"]):
                    direction = "升高" if rule["direction"] == "rise" else "下滑"
                    alerts.append(_alert(
                        row, metric, f"{METRICS[metric][0]}{direction}",
                        "high" if metric == "cpa" and signed >= .45 else "medium",
                        current, round(baseline, 6), change,
                    ))
    severity = {"high": 3, "medium": 2, "notice": 1}
    alerts.sort(key=lambda alert: (alert["day"], severity[alert["severity"]], abs(alert["change"] or 0)), reverse=True)
    return alerts, sorted(observations, key=lambda row: row["day"], reverse=True)


def list_alerts(conn, scope: Scope, workspace):
    campaign_scope = replace(scope, asset=None, start=scope.start - timedelta(days=35))
    alerts, observations = detect(summary(conn, campaign_scope, "campaign_day"), scope.start, rules_for(conn, workspace))
    task_keys = {
        row["alert_key"] for row in conn.execute(
            """SELECT d.alert_key FROM tasks t JOIN diagnoses d ON d.id=t.diagnosis_id
               WHERE t.workspace_id=%s AND t.dataset_id=%s""", (workspace, scope.dataset)
        )
    }
    for alert in alerts:
        if alert["key"] in task_keys:
            alert["status"] = "tracked"
    return {"alerts": alerts, "observations": observations}


def context_for(conn, scope, workspace, key):
    try:
        campaign, day, _ = key.split(":")
        target = date.fromisoformat(day)
        campaign_id = int(campaign)
    except (ValueError, AttributeError):
        raise AppError("告警编号无效。", 404) from None
    if not scope.start <= target <= scope.end:
        raise AppError("告警日期超出当前筛选范围。", 404)
    day_scope = replace(scope, start=target, end=target, campaign=campaign_id, asset=None)
    rows = summary(conn, replace(day_scope, start=target - timedelta(days=35)), "campaign_day")
    calculated, _ = detect(rows, target, rules_for(conn, workspace))
    alert = next((item for item in calculated if item["key"] == key), None)
    if not alert:
        raise AppError("告警已更新，请刷新列表。", 409)
    latest = rows[-1]
    baseline = baseline_rows(rows, target)
    return alert, day_scope, latest, baseline


def cpa_drivers(current, baseline):
    now, before = kpis(current), kpis(baseline)
    drivers = []
    for metric, weight in (("cpm", 1), ("ctr", -1), ("cvr", -1)):
        lhs, rhs = now[metric]["value"], before[metric]["value"]
        if lhs is None or rhs is None:
            continue
        drivers.append({
            "metric": metric, "label": METRICS[metric][0], "baseline": rhs,
            "current": lhs, "change": rel_change(lhs, rhs),
            "log_impact": round(weight * math.log(lhs / rhs), 6) if lhs > 0 and rhs > 0 else None,
        })
    return drivers
