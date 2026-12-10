import argparse
import json
import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from adpilot.agent import diagnose, provider_available
from adpilot.alerts import list_alerts
from adpilot.db import connect, migrate
from adpilot.metrics import Scope
from adpilot.mock import ANCHOR, DEMO_ID, seed_demo

# Fixed labels for an independent set of seeds. This module is an evaluation entry point.
LABELS = (
    ("QC01", 0, "cpa", {"creative"}, {"get_freshness", "decompose_cpa", "rank_creatives", "retrieve_sop"}, "SOP-01"),
    ("QC02", -3, "cpa", {"conversion"}, {"decompose_cpa", "get_change_events", "retrieve_sop"}, "SOP-02"),
    ("QC03", -2, "cpa", {"cost", "conversion"}, {"decompose_cpa", "get_change_events", "retrieve_sop"}, "SOP-03"),
    ("QC04", -5, "spend", {"budget"}, {"decompose_cpa", "get_change_events", "retrieve_sop"}, "SOP-03"),
    ("QC05", 0, "freshness", {"delay"}, {"get_freshness", "retrieve_sop"}, "SOP-04"),
)


def evaluate(conn, seed, use_provider):
    seed_demo(conn, seed=seed, datasets=(DEMO_ID,))
    workspace = uuid4()
    conn.execute("INSERT INTO workspaces (id) VALUES (%s)", (workspace,))
    scope = Scope(DEMO_ID, ANCHOR - timedelta(days=13), ANCHOR)
    detected = {
        (alert["campaign_code"], alert["day"], alert["metric"]): alert
        for alert in list_alerts(conn, scope, workspace)["alerts"]
    }
    expected = {(code, (ANCHOR + timedelta(days=offset)).isoformat(), metric)
                for code, offset, metric, *_ in LABELS}
    expected.add(("QC01", (ANCHOR - timedelta(days=1)).isoformat(), "cpa"))
    rows = []
    for code, offset, metric, causes, tools, sop in LABELS:
        key = (code, (ANCHOR + timedelta(days=offset)).isoformat(), metric)
        alert = detected.get(key)
        row = {"case": "/".join(key), "detected": bool(alert)}
        if alert:
            result = diagnose(conn, scope, workspace, alert["key"], use_provider=use_provider)
            evidence_ids = {fact["id"] for fact in result["facts"]}
            row.update(
                mode=result["mode"], fallback=result["fallback"], model=result["model"],
                baseline=alert["baseline"], current=alert["current"], change=alert["change"],
                expected_causes=sorted(causes), hypotheses=[item["id"] for item in result["hypotheses"]],
                cause_check=causes <= {item["id"] for item in result["hypotheses"]},
                tools_check=tools <= {item["tool"] for item in result["trace"]},
                tool_trace=result["trace"],
                sop_check=sop in {item["id"] for item in result["sops"]},
                unsupported_references=sum(
                    len(set(item["evidence"]) - evidence_ids)
                    for item in result["hypotheses"] + result["actions"]
                ),
            )
        rows.append(row)
    true_positives, false_positives, missed = expected & detected.keys(), detected.keys() - expected, expected - detected.keys()
    return {
        "seed": seed, "precision": len(true_positives) / len(detected) if detected else 0,
        "recall": len(true_positives) / len(expected), "normal_control_alerts": sum(key[0] == "QC06" for key in detected),
        "false_positives": sorted(false_positives), "missed": sorted(missed), "cases": rows,
    }


def run_seed(url, seed, use_provider):
    schema = "adpilot_eval_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin:
        identifier = sql.Identifier(schema)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        test_url = make_conninfo(url, options=f"-c search_path={schema}")
        try:
            migrate(test_url)
            with connect(test_url) as conn:
                return evaluate(conn, seed, use_provider)
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


def main():
    parser = argparse.ArgumentParser(description="Evaluate AdPilot with held-out synthetic cases")
    parser.add_argument("--seed", action="append", type=int)
    parser.add_argument("--live", action="store_true", help="Call the configured model provider")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not (url := os.getenv("ADPILOT_TEST_DATABASE_URL")):
        parser.error("Set ADPILOT_TEST_DATABASE_URL")
    if args.live and not provider_available():
        parser.error("Set DASHSCOPE_API_KEY for live evaluation")
    result = [run_seed(url, seed, args.live) for seed in args.seed or [4079, 6251, 12331]]
    payload = json.dumps({"synthetic": True, "live_requested": args.live, "runs": result}, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    passed = all(
        not run["missed"] and not run["false_positives"]
        and all(
            case.get("cause_check") and case.get("tools_check") and case.get("sop_check")
            and not case.get("unsupported_references")
            and (not args.live or case.get("mode") == "model")
            for case in run["cases"]
        ) for run in result
    )
    print(f"{len(result)} seeds, {sum(len(run['cases']) for run in result)} cases, {'pass' if passed else 'review results'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
