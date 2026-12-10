from datetime import timedelta
from unittest.mock import Mock

from fastapi.testclient import TestClient

from adpilot import agent
from adpilot.mock import ANCHOR, LIVE_ID
from app import app

EXPECTED = {
    ("QC01", "cpa", "2026-12-07"): ("creative", {"get_freshness", "decompose_cpa", "rank_creatives", "retrieve_sop"}, "SOP-01"),
    ("QC02", "cpa", "2026-12-04"): ("conversion", {"get_change_events", "decompose_cpa", "retrieve_sop"}, "SOP-02"),
    ("QC03", "cpa", "2026-12-05"): ("cost", {"get_change_events", "decompose_cpa", "retrieve_sop"}, "SOP-03"),
    ("QC04", "spend", "2026-12-02"): ("budget", {"get_change_events", "decompose_cpa", "retrieve_sop"}, "SOP-03"),
    ("QC05", "freshness", "2026-12-07"): ("delay", {"get_freshness", "retrieve_sop"}, "SOP-04"),
}


def find_alert(client, code="QC01", metric="cpa", day="2026-12-07"):
    results = client.get("/api/alerts").json()["alerts"]
    return next(alert for alert in results if (alert["campaign_code"], alert["metric"], alert["day"]) == (code, metric, day))


def test_metric_scope_and_daily_export(test_api):
    client = test_api
    accounts = client.get("/api/filters").json()["accounts"]
    account = next(row for row in accounts if row["external_id"] == "QC-A")
    data = client.get("/api/overview", params={"platform": "qianchuan", "account": account["id"]}).json()
    assert len(data["rows"]) == 4
    sums = sum(row["metrics"]["spend"]["value"] for row in data["rows"])
    assert abs(data["metrics"]["spend"]["value"] - sums) < .00001
    orders = sum(row["metrics"]["orders"]["value"] for row in data["rows"])
    assert abs(data["metrics"]["cpa"]["value"] - sums / orders) < .000001
    aggregate = client.get("/api/overview").json()
    assert aggregate["metrics"]["orders"]["state"] == "incompatible"
    assert aggregate["metrics"]["ctr"]["value"] is not None
    report = client.get("/api/reports/daily", params={"day": "2026-12-01", "platform": "juguang"}).json()
    assert report["day"] == "2026-12-01" and report["metrics"]["engagement"]["value"] > 0
    exported = client.get("/api/reports/export", params={"kind": "daily", "end": "2026-12-01"})
    assert exported.status_code == 200 and "adpilot-daily" in exported.headers["content-disposition"]
    assert len(exported.text.splitlines()) == 2


def test_held_out_alerts_and_evidence(test_api):
    client = test_api
    found = client.get("/api/alerts").json()["alerts"]
    assert "QC06" not in {alert["campaign_code"] for alert in found}
    assert all(alert["metric"] == "freshness" for alert in found if alert["campaign_code"] == "QC05")
    for key, (reason, required, sop_id) in EXPECTED.items():
        alert = find_alert(client, *key)
        response = client.post("/api/alerts/" + alert["key"] + "/diagnosis", json={})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["mode"] == "rules"
        assert required <= {step["tool"] for step in result["trace"]}
        assert reason in {item["id"] for item in result["hypotheses"]}
        assert sop_id in {item["id"] for item in result["sops"]}
        evidence_ids = {fact["id"] for fact in result["facts"]}
        assert all(set(item["evidence"]) <= evidence_ids for item in result["hypotheses"] + result["actions"])
        raw = client.get("/api/raw/" + str(alert["raw_id"])).json()
        assert raw["payload"]["统计日期"] == alert["day"]
        if key[0] == "QC03":
            assert {"cost", "conversion"} <= {item["id"] for item in result["hypotheses"]}


def test_task_replay_and_session_isolation(test_api):
    client = test_api
    alert = find_alert(client)
    result = client.post("/api/alerts/" + alert["key"] + "/diagnosis", json={}).json()
    body = {"diagnosis_id": result["id"], "suggestion_id": "creative"}
    task = client.post("/api/tasks", json=body).json()["id"]
    assert client.post("/api/tasks", json=body).json()["id"] == task
    assert client.patch("/api/tasks/" + task, json={"operation": "start"}).json()["status"] == "in_progress"
    assert client.patch("/api/tasks/" + task, json={"operation": "execute", "action_day": "2026-12-08"}).status_code == 200
    assert client.get("/api/tasks").json()[0]["evaluation"]["ready"] is False
    assert client.patch("/api/tasks/" + task, json={"operation": "review"}).status_code == 409
    assert client.post("/api/replay/advance").json()["day"] == "2026-12-10"
    assert "freshness" not in {alert["metric"] for alert in client.get("/api/alerts").json()["alerts"]}
    completed = client.patch("/api/tasks/" + task, json={"operation": "review", "note": "复查合成案例。"}).json()
    assert completed["status"] == "closed" and completed["evaluation"]["ready"]
    assert completed["evaluation"]["after"] > completed["evaluation"]["before"]
    assert client.post("/api/replay/advance").json()["duplicate"]
    with TestClient(app) as other:
        assert other.get("/api/bootstrap").json()["replay_step"] == 0
        assert other.get("/api/tasks").json() == []
        assert other.get("/api/diagnoses/" + result["id"]).status_code == 404
        assert find_alert(other, "QC05", "freshness")["day"] == ANCHOR.isoformat()


def test_csv_commit_idempotency_and_visibility(test_api):
    client = test_api
    csv = "日期,账户ID,项目ID,计划ID,素材ID,消耗,曝光量,点击量,支付订单数\n2026-11-01,A,P,C,S,80,1700,55,4\n"
    files = {"file": ("input.csv", csv.encode(), "text/csv")}
    preview = client.post("/api/imports/preview", data={"platform": "qianchuan"}, files=files).json()
    batch = "/api/imports/" + preview["id"] + "/commit"
    done = client.post(batch).json()
    assert done["accepted_rows"] == 1
    assert client.post(batch).json()["duplicate"]
    second = client.post("/api/imports/preview", data={"platform": "qianchuan"}, files=files).json()
    assert client.post("/api/imports/" + second["id"] + "/commit").json()["dataset_id"] == done["dataset_id"]
    result = client.get("/api/overview", params={"dataset": done["dataset_id"]}).json()
    assert result["metrics"]["cpa"]["value"] == 20
    with TestClient(app) as other:
        other.get("/api/bootstrap")
        assert other.get("/api/overview", params={"dataset": done["dataset_id"]}).status_code == 404


def test_rule_and_cron_contracts(test_api, monkeypatch):
    client = test_api
    rule = {"metric": "cpa", "direction": "rise", "enabled": True, "threshold": 1000}
    assert client.put("/api/rules", json=rule).status_code == 200
    assert not any(item["metric"] == "cpa" for item in client.get("/api/alerts").json()["alerts"])
    from adpilot import jobs
    import app as app_module
    through = ANCHOR + timedelta(days=3)
    monkeypatch.setattr(app_module, "run_daily", lambda conn: jobs.run_daily(conn, through))
    assert client.get("/api/cron/daily").status_code == 401
    headers = {"Authorization": "Bearer local-test-cron-auth"}
    first = client.get("/api/cron/daily", headers=headers)
    assert first.status_code == 200, first.text
    assert client.get("/api/cron/daily", headers=headers).json()["sync"]["duplicate"]
    report = client.get("/api/reports/daily", params={"dataset": str(LIVE_ID), "day": through.isoformat()}).json()
    assert report["scheduled"] and report["pending"] == 0 and report["rows"] > 0


def test_model_tool_protocol_and_invalid_evidence(test_api, monkeypatch):
    client = test_api
    alert = find_alert(client)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-only")
    first = {"tool_calls": [{"id": "local-call", "function": {"name": "rank_creatives",
             "arguments": '{"alert_key":"' + alert["key"] + '"}'}}]}
    second = {"content": '{"facts":["E1","E2","E4"],"hypotheses":["creative"],"actions":["creative"]}'}
    adapter = Mock(side_effect=[first, second])
    monkeypatch.setattr(agent, "_chat", adapter)
    endpoint = "/api/alerts/" + alert["key"] + "/diagnosis"
    result = client.post(endpoint, json={}).json()
    assert result["mode"] == "model" and adapter.call_count == 2
    assert any(call["caller"] == "model" and call["tool"] == "rank_creatives" for call in result["trace"])
    delayed = find_alert(client, "QC05", "freshness")
    wrong = {"tool_calls": [{"id": "scope", "function": {"name": "decompose_cpa",
             "arguments": '{"alert_key":"' + delayed["key"] + '"}'}}]}
    monkeypatch.setattr(agent, "_chat", Mock(return_value=wrong))
    degraded = client.post("/api/alerts/" + delayed["key"] + "/diagnosis", json={}).json()
    assert degraded["mode"] == "rules" and degraded["fallback"] == "provider_error"
    assert {fact["id"] for fact in degraded["facts"]} == {"E1", "E5"}
