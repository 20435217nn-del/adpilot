import re
from collections import Counter
from dataclasses import replace
from datetime import date

from adpilot.metrics import describe, summary

SOPS = (
    {"id": "SOP-01", "version": "1.1", "title": "短视频 CTR 下降排查", "role": "编导",
     "keywords": "素材疲劳 点击率 CTR 素材 开头 钩子 曝光 频次 创意",
     "steps": ["按计划与素材对比 CTR 和曝光占比，核对是否集中在单条素材。",
               "保留卖点与投放设置，准备两个新开头，确认受众与版位结构。",
               "记录上线日期，比较三个到齐统计日的 CTR 与 CPA。"]},
    {"id": "SOP-02", "version": "1.0", "title": "支付转化与归因回传排查", "role": "投手",
     "keywords": "支付 转化 CVR 订单 落地页 回传 埋点 商品 归因 零订单",
     "steps": ["用平台口径确认支付事件的归因窗口及回传状态。",
               "检查目标商品库存、落地页路径和支付流程，并核对变更日志。",
               "记录异常起止日期与核验结果，回补后复查支付订单和 CPA。"]},
    {"id": "SOP-03", "version": "1.2", "title": "放量后成本与受众结构复盘", "role": "投手",
     "keywords": "预算 放量 变更 消耗 CPM 曝光 受众 新客 竞价 成本",
     "steps": ["定位预算或人群变更时点，观察消耗和 CPM 是否同步迁移。",
               "按计划和素材比较流量结构，同时排查 CTR 与 CVR。",
               "记录拟调整的预算档位，达到预设观察期后核对 CPA 和订单量。"]},
    {"id": "SOP-04", "version": "1.0", "title": "报表延迟与数据到齐", "role": "项目负责人",
     "keywords": "延迟 待回补 到齐 数据质量 水位 版本 完整性 报表",
     "steps": ["检查报表生成时间、到数状态及是否存在缺失字段。",
               "待源报表发布新版本后按同一统计日重跑。",
               "确认指标回补和告警状态后，再决定投放行动。"]},
    {"id": "SOP-05", "version": "1.0", "title": "脚本钩子与卖点测试", "role": "编导",
     "keywords": "脚本 钩子 卖点 创意 素材 对比 温和 清洁 复盘",
     "steps": ["标出开头台词、核心卖点与证据镜头。",
               "在同一品类和营销目标内按标签比较表现，保留样本规模。",
               "一次更换一个关键创意变量，记录版本和投放曝光。"]},
)


def _tokens(text: str) -> list[str]:
    parts = re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.casefold())
    return [token for part in parts for token in (
        [part, *[part[i:i + 2] for i in range(len(part) - 1)]] if re.match(r"[\u3400-\u9fff]", part) else [part]
    )]


def retrieve_sops(query="", limit=3):
    terms = set(_tokens(query))
    scored = []
    for item in SOPS:
        title = set(_tokens(item["title"] + " " + item["keywords"]))
        body = set(_tokens(" ".join(item["steps"])))
        score = 3 * len(terms & title) + len(terms & body)
        if score or not terms:
            scored.append((score, item))
    return [dict(item) for _, item in sorted(scored, key=lambda x: (-x[0], x[1]["id"]))[:limit]]


def rule_script_tags(script):
    lines = [match.group().strip() for match in re.finditer(r"[^。！？!?；;\n]+[。！？!?；;]?", script) if match.group().strip()]
    opening = lines[0][:100]
    if any(char in opening for char in "？?"):
        hook = "问题式钩子"
    elif any(term in opening for term in ("早晨", "通勤", "晚间", "冬天", "洗完", "赶时间")):
        hook = "场景式钩子"
    else:
        hook = "卖点前置"
    selling = (
        ("温和清洁", ("温和", "紧绷", "浮尘")),
        ("便捷起泡", ("一泵", "起泡", "方便")),
        ("泡沫质地", ("绵密", "泡沫")),
        ("套装规格", ("套装", "组合", "旅行装")),
    )
    selling_tag, selling_quote = "产品描述", lines[min(1, len(lines) - 1)][:100]
    for label, terms in selling:
        evidence = next((line for line in lines if any(term in line for term in terms)), None)
        if evidence:
            selling_tag, selling_quote = label, evidence[:100]
            break
    cta = next((line for line in reversed(lines) if any(term in line for term in ("点击", "点开", "下单", "购买"))), None)
    return [
        {"field": "开头钩子", "tag": hook, "quote": opening},
        {"field": "核心卖点", "tag": selling_tag, "quote": selling_quote},
        {"field": "脚本结构", "tag": "开场 → 卖点 → 行动" if cta else "开场 → 卖点", "quote": (cta or selling_quote)[:100]},
    ]


def assets_for(conn, scope, workspace):
    current = summary(conn, scope, "asset")
    if not current:
        return {"assets": [], "groups": []}
    lifetime = {
        row["id"]: row["days"] for row in summary(conn, replace(scope, start=date(2000, 1, 1)), "asset")
    }
    ids = [row["id"] for row in current]
    asset_data = {
        row["id"]: row for row in conn.execute(
            """SELECT a.id,a.name,a.format,a.thumbnail,a.media_url,a.script,a.tags,
                         x.result AS script_analysis
               FROM assets a LEFT JOIN LATERAL (
                    SELECT result FROM script_runs s WHERE s.workspace_id=%s AND s.asset_id=a.id
                    ORDER BY s.created_at DESC LIMIT 1
               ) x ON true WHERE a.dataset_id=%s AND a.id=ANY(%s)""",
            (workspace, scope.dataset, ids),
        )
    }
    for asset in asset_data.values():
        if asset["script_analysis"]:
            asset["tags"] = [item["tag"] for item in asset["script_analysis"]["tags"]]
    result = [{**describe(row), **asset_data[row["id"]], "lifetime": lifetime[row["id"]]} for row in current]
    # Count tags over a selected cohort. CTR still uses the underlying summed clicks and impressions.
    counts: dict[str, list[int]] = {}
    for row in current:
        for tag in asset_data[row["id"]]["tags"]:
            totals = counts.setdefault(tag, [0, 0, 0])
            totals[0] += 1
            totals[1] += int(row["clicks"])
            totals[2] += int(row["impressions"])
    groups = [
        {"tag": tag, "assets": sizes[0], "clicks": sizes[1], "impressions": sizes[2],
         "ctr": sizes[1] / sizes[2] if sizes[2] else None}
        for tag, sizes in sorted(counts.items(), key=lambda item: (-item[1][0], item[0]))
    ]
    eligible = [group for group in groups if group["impressions"] >= 1000 and group["ctr"] is not None]
    insight = None
    if eligible:
        candidate = min(eligible, key=lambda group: group["ctr"])
        insight = {
            "tag": candidate["tag"], "ctr": candidate["ctr"], "impressions": candidate["impressions"],
            "suggestion": "优先为这个方向制作两个不同开头。在同计划、同营销目标下观察 CTR，并记录曝光样本。",
        }
    return {"assets": result, "groups": groups, "insight": insight}


def competitors_for(conn, filters):
    allowed = ("brand", "category", "selling_point", "creative_type")
    clauses, values = [], []
    for key in allowed:
        if value := getattr(filters, key):
            clauses.append(f"{key} = %s")
            values.append(value)
    if filters.query:
        clauses.append("(strpos(title,%s)>0 OR strpos(brand,%s)>0 OR strpos(structure,%s)>0)")
        values.extend([filters.query] * 3)
    if filters.start:
        clauses.append("published_day >= %s")
        values.append(filters.start)
    if filters.end:
        clauses.append("published_day <= %s")
        values.append(filters.end)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = list(conn.execute(
        "SELECT * FROM competitor_creatives" + where + " ORDER BY published_day DESC, id", values
    ))
    all_records = list(conn.execute("SELECT brand,category,selling_point,creative_type FROM competitor_creatives"))
    options = {key: sorted({row[key] for row in all_records}) for key in allowed}
    return rows, options


def competitor_brief(rows):
    points = Counter(row["selling_point"] for row in rows).most_common()
    styles = Counter(row["creative_type"] for row in rows).most_common()
    structures = Counter(row["structure"] for row in rows).most_common()
    timeline = sorted(Counter(row["published_day"].isoformat() for row in rows).items())
    if points:
        lead = f"筛选命中 {len(rows)} 条样例。「{points[0][0]}」出现 {points[0][1]} 次，「{styles[0][0]}」是所选样例中最常见的形式。"
    else:
        lead = "当前筛选没有素材，可调整条件后生成简报。"
    return {
        "summary": lead, "count": len(rows), "selling_points": points, "types": styles,
        "structures": structures, "timeline": timeline, "origin": "synthetic",
        "refs": [{"id": row["id"], "title": row["title"], "origin": row["origin"]} for row in rows],
    }
