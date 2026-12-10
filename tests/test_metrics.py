from datetime import date
from decimal import Decimal

from adpilot.alerts import cpa_drivers
from adpilot.content import retrieve_sops, rule_script_tags
from adpilot.ingest import preview_csv, normalized_rows
from adpilot.metrics import kpis
from adpilot.mock import ANCHOR, MockReportAdapter


def total(**change):
    return {
        "row_count": 2, "impressions": 8_000, "clicks": 200, "spend_cents": 42_000,
        "outcomes": 14, "revenue_cents": 126_000, "pending": 0, "outcome_code": "paid_order",
        "missing_revenue": 0, "outcome_profiles": 1, "traffic_profiles": 1, **change,
    }


def test_financial_metrics():
    metrics = kpis(total())
    assert metrics["cpm"]["value"] == 52.5
    assert metrics["cpa"]["value"] == 30
    assert metrics["cpc"]["value"] == 2.1
    assert metrics["ctr"]["value"] == .025
    assert metrics["cvr"]["value"] == .07
    assert metrics["roas"]["value"] == 3


def test_pending_zero_and_profile_are_distinct():
    assert kpis(total(outcomes=None, pending=1))["orders"]["state"] == "pending"
    assert kpis(total(outcomes=0))["orders"]["value"] == 0
    assert kpis(total(outcomes=0))["cpa"] == {"value": None, "state": "zero_denominator"}
    assert kpis(total(outcome_profiles=2))["orders"]["state"] == "incompatible"
    assert kpis(total(traffic_profiles=2))["spend"]["state"] == "incompatible"
    assert kpis(total(revenue_cents=None, missing_revenue=1))["roas"]["state"] == "missing"
    assert kpis({})["orders"]["state"] == "empty"


def test_cpa_drivers_preserve_ratio_identity():
    bumped = total(spend_cents=50_400, outcomes=7)
    drivers = cpa_drivers(bumped, total())
    actual = Decimal(str(kpis(bumped)["cpa"]["value"])) / Decimal(str(kpis(total())["cpa"]["value"]))
    from math import exp
    assert abs(exp(sum(row["log_impact"] for row in drivers)) - float(actual)) < 1e-4


def test_csv_duplicate_and_invalid():
    header = "日期,账户ID,项目ID,计划ID,素材ID,消耗,曝光量,点击量,支付订单数\n"
    row = "2026-12-01,A,P,C,S,99.35,1100,22,2\n"
    result = preview_csv((header + row + row).encode("gb18030"), "qianchuan")
    assert (result["accepted_rows"], result["duplicate_rows"], result["error_count"]) == (1, 1, 0)
    assert result["records"][0]["row"]["spend_cents"] == 9935
    invalid = preview_csv((header + row.replace("99.35", "-1")).encode(), "qianchuan")
    assert invalid["errors"][0]["line"] == 2
    conflict = preview_csv((header + row + row.replace("99.35", "88")).encode(), "qianchuan")
    assert conflict["errors"][0]["line"] == 3


def test_mock_adapters_keep_source_headers_and_status():
    qian = list(MockReportAdapter("qianchuan").fetch_daily(ANCHOR, ANCHOR, ANCHOR))
    juguang = list(MockReportAdapter("juguang").fetch_daily(ANCHOR, ANCHOR, ANCHOR))
    assert "归因支付金额" in qian[0][1] and "engage_count" in juguang[0][1]
    records, _, errors = normalized_rows([(line, row, raw) for line, (row, raw) in enumerate(qian, 1)], "qianchuan")
    assert not errors and any(not row["row"]["settled"] for row in records)


def test_script_evidence_and_sop_ranking():
    script = "洗完脸紧绷吗？温和清洁，点击了解套装。"
    tags = rule_script_tags(script)
    assert len(tags) == 3 and all(tag["quote"] in script for tag in tags)
    assert tags[0]["tag"] == "问题式钩子"
    assert retrieve_sops("报表延迟 水位 到齐 数据质量")[0]["id"] == "SOP-04"
    assert retrieve_sops("素材疲劳 点击率 钩子")[0]["id"] == "SOP-01"
