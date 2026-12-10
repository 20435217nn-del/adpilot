import csv
import io
import random
from datetime import date, timedelta
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from adpilot.db import AppError
from adpilot.ingest import normalized_rows, store_records

DEMO_ID = UUID("a6d01000-0000-4000-a000-000000000001")
LIVE_ID = UUID("a6d01000-0000-4000-a000-000000000002")
ANCHOR = date(2026, 12, 7)
PUBLIC_SEED = 1847
PROJECT = "沐序 · 冬季个护"
PHOTO = "/media/muxu-cleanser.webp"
FOAM = "/media/muxu-foam.webp"
KIT = "/media/muxu-kit.webp"
VIDEO = "/media/muxu-motion.mp4"
ASSET_IMAGES = {"mx03": FOAM, "mx05": FOAM, "mx06": KIT, "mx07": KIT}
ASSET_START = {"mx03": -24, "mx04": -42, "mx05": -33, "mx06": -26, "mx07": -12}

ASSETS = {
    "mx01": ("洗完脸还紧绷？", "video", "洗完脸还紧绷？换成绵密泡沫，温和洗去一天的浮尘。看看这层泡沫，清水一冲就净。点击查看洁面套装。", ("问题式钩子", "温和清洁", "痛点 → 演示 → 行动")),
    "mx02": ("一泵完成清洁", "video", "清晨赶时间？一泵绵密泡沫，轻轻按摩，再用清水冲洗。想简化早晨护肤，试试这款洁面。", ("场景式钩子", "便捷起泡", "场景 → 演示 → 行动")),
    "mx03": ("清洁力近景对比", "image", "把清洁前后的画面对照放在首屏。展示泡沫质地与冲洗步骤，最后说明套装规格。", ("对比式钩子", "泡沫质地", "对比 → 卖点")),
    "mx04": ("低刺激配方说明", "image", "容易紧绷的季节，更想要温和的清洁体验。用配方卡展示成分信息，点击查看商品详情。", ("场景式钩子", "温和清洁", "场景 → 卖点 → 行动")),
    "mx05": ("冬季洁面盲测", "video", "两种泡沫你更喜欢哪种？先展示挤出来的状态，再演示冲洗后的肤感，最后分享个人体验。", ("提问式钩子", "泡沫质地", "提问 → 演示 → 体验")),
    "mx06": ("浴室好物清单", "image", "早起五分钟的浴室好物：软毛巾、泡沫洁面、保湿乳。第一步先把洁面动作做简单。", ("清单式钩子", "便捷起泡", "清单 → 场景")),
    "mx07": ("洁面组合上新", "video", "沐序冬季洁面组合上线了。展示按压瓶和旅行装两种规格，再讲怎么选。点开查看组合。", ("结果先行", "套装规格", "结果 → 选择 → 行动")),
}

# Scenario labels are fixture truth. Runtime diagnosis receives the observations and change events.
CAMPAIGNS = {
    "QC01": ("qianchuan", "短视频放量｜温和洁面", ("mx01", "mx02", "mx03"), 4500, "fatigue"),
    "QC02": ("qianchuan", "商品卡承接｜洁面正装", ("mx04", "mx07"), 2850, "conversion"),
    "QC03": ("qianchuan", "冬季上新｜新客拓量", ("mx05", "mx02"), 3650, "multiple"),
    "QC04": ("qianchuan", "清洁套装｜大促增量", ("mx07", "mx06"), 2420, "budget"),
    "QC05": ("qianchuan", "搜索转化｜品牌核心词", ("mx03", "mx04"), 1950, "delay"),
    "QC06": ("qianchuan", "日常转化｜复购人群", ("mx06", "mx02"), 1690, "normal"),
    "JG01": ("juguang", "笔记种草｜早间清洁", ("mx06", "mx01", "mx05"), 1570, "normal"),
    "JG02": ("juguang", "搜索种草｜温和洁面", ("mx03", "mx04"), 1420, "normal"),
}

COMPETITORS = (
    ("CP01","泊雾","洁面","温和清洁","问题演示","冬天清洁太紧绷？","痛点 → 使用演示 → 体验","juguang","2026-12-01"),
    ("CP02","白野","洁面","便捷起泡","日常 Vlog","早八洗脸只要一分钟","场景 → 使用演示 → 行动","juguang","2026-12-02"),
    ("CP03","绵间","洁面","泡沫质地","近景对比","两种泡沫冲洗对比","结果 → 对比 → 卖点","qianchuan","2026-12-03"),
    ("CP04","泊雾","个护套装","套装规格","日常 Vlog","旅行收纳里的三件套","场景 → 清单 → 行动","juguang","2026-12-04"),
    ("CP05","叙白","洁面","温和清洁","问题演示","洗完脸想立刻涂面霜？","痛点 → 解释 → 使用演示","qianchuan","2026-12-05"),
    ("CP06","白野","个护套装","套装规格","近景对比","大瓶和旅行装怎么选","对比 → 场景 → 行动","qianchuan","2026-12-06"),
    ("CP07","叙白","洁面","泡沫质地","近景对比","绵密泡沫的近景镜头","结果 → 演示 → 体验","juguang","2026-11-29"),
)

QC_COLUMNS = {
    "day": "统计日期", "account_id": "广告主ID", "account_name": "账户名称",
    "project_id": "项目ID", "project_name": "项目名称", "campaign_id": "推广计划ID",
    "campaign_name": "推广计划", "asset_id": "素材ID", "asset_name": "素材名称",
    "placement_id": "创意ID", "spend": "消耗", "impressions": "展现", "clicks": "点击",
    "outcomes": "支付订单数", "revenue": "归因支付金额", "settled": "到数状态", "revision": "版本",
}
JG_COLUMNS = {
    "day": "dt", "account_id": "account_code", "account_name": "advertiser_name",
    "project_id": "project_code", "project_name": "项目名称", "campaign_id": "promotion_code",
    "campaign_name": "promotion_name", "asset_id": "note_id", "asset_name": "note_name",
    "placement_id": "creative_code", "spend": "charge", "impressions": "show_count", "clicks": "click_count",
    "outcomes": "engage_count", "settled": "is_ready", "revision": "revision_no",
}


def calendar(start: date, end: date):
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def _measures(day, anchor, seed, campaign, index, share, budget, scenario, published_through):
    randomizer = random.Random(f"{seed}/{day.isoformat()}/{campaign}/{index}")
    relative_day = (day - anchor).days
    weekend = 1.11 if day.weekday() >= 5 else 1
    wave = 1 + (day.toordinal() % 5 - 2) * 0.017
    spend = budget * share * weekend * wave * randomizer.uniform(0.91, 1.09)
    cpm = randomizer.uniform(41, 48)
    ctr = randomizer.uniform(0.028, 0.034)
    cvr = randomizer.uniform(0.028, 0.036)
    if scenario == "fatigue" and relative_day in (-1, 0) and index == 0:
        ctr *= 0.43
    if scenario == "conversion" and relative_day == -3:
        cvr *= 0.43
    if scenario == "multiple" and relative_day == -2:
        cpm *= 1.34
        ctr *= 0.87
        cvr *= 0.62
    if scenario == "budget" and relative_day == -5:
        spend *= 1.82
        cpm *= 1.09
    if scenario == "fatigue" and 1 <= relative_day <= 3:
        ctr *= 1.09
    impressions = round(spend * 1000 / cpm)
    clicks = round(impressions * ctr)
    paid = campaign.startswith("QC")
    was_delayed = scenario == "delay" and relative_day == 0
    settled = not was_delayed or published_through > day
    outcomes = round(clicks * (cvr if paid else randomizer.uniform(0.16, 0.21))) if settled else None
    gmv = outcomes * randomizer.uniform(112, 153) if paid and outcomes is not None else None
    return {
        "spend": f"{spend:.2f}", "impressions": str(impressions), "clicks": str(clicks),
        "outcomes": "" if outcomes is None else str(outcomes),
        "revenue": "" if gmv is None else f"{gmv:.2f}", "settled": "1" if settled else "0",
        "revision": "2" if was_delayed and settled else "1",
    }


class MockReportAdapter:
    def __init__(self, platform: str):
        if platform not in ("qianchuan", "juguang"):
            raise ValueError("Unknown mock platform")
        self.platform = platform
        self.columns = QC_COLUMNS if platform == "qianchuan" else JG_COLUMNS

    def fetch_daily(self, start, end, published_through, *, seed=PUBLIC_SEED, anchor=ANCHOR):
        for day in calendar(start, end):
            for code, (platform, name, assets, budget, scenario) in CAMPAIGNS.items():
                if platform != self.platform:
                    continue
                shares = (0.66, 0.22, 0.12) if len(assets) == 3 else (0.57, 0.43)
                account_code = "QC-A" if code < "QC05" else "QC-B"
                account_name = "千川主投账户" if account_code == "QC-A" else "千川品牌账户"
                if platform == "juguang":
                    account_code, account_name = "JG-A", "聚光种草账户"
                relative_day = (day - anchor).days
                active = [(index, asset, shares[index]) for index, asset in enumerate(assets)
                          if index == 0 or relative_day >= ASSET_START.get(asset, -59)]
                total_share = sum(share for _, _, share in active)
                for index, asset, share in active:
                    row = {
                        "day": day.isoformat(), "account_id": account_code, "account_name": account_name,
                        "project_id": "MUXU", "project_name": PROJECT, "campaign_id": code,
                        "campaign_name": name, "asset_id": asset, "asset_name": ASSETS[asset][0],
                        "placement_id": f"{code}-{asset}",
                        **_measures(day, anchor, seed, code, index, share / total_share, budget, scenario, published_through),
                    }
                    yield row, {label: row[key] for key, label in self.columns.items()}


def _enrich(conn, dataset, include_replay_event):
    with conn.cursor() as cursor:
        cursor.executemany(
            """UPDATE assets SET name=%s, format=%s, script=%s, thumbnail=%s, media_url=%s, tags=%s
               WHERE dataset_id=%s AND external_id=%s AND script IS NULL""",
            [
                (name, form, script, ASSET_IMAGES.get(code, PHOTO), VIDEO if form == "video" else None, Jsonb(list(tags)), dataset, code)
                for code, (name, form, script, tags) in ASSETS.items()
            ],
        )
        events = [
            ("QC04", ANCHOR - timedelta(days=5), "budget", "日预算由 ¥2,600 调整至 ¥4,800，变更已记录。"),
            ("QC03", ANCHOR - timedelta(days=2), "audience", "放宽新客拓量范围，流量结构可能发生变化。"),
            ("QC02", ANCHOR - timedelta(days=3), "landing", "商品详情页更新，需核对支付与归因回传。"),
        ]
        if include_replay_event:
            events.append(("QC01", ANCHOR + timedelta(days=1), "creative", "发布新开头版本，并记录后续观察窗口。"))
        cursor.executemany(
            """INSERT INTO change_events (campaign_id, day, event_type, note)
               SELECT c.id, %s, %s, %s FROM campaigns c JOIN accounts a ON a.id=c.account_id
               WHERE a.dataset_id=%s AND c.external_id=%s ON CONFLICT DO NOTHING""",
            [(day, kind, note, dataset, code) for code, day, kind, note in events],
        )
        cursor.executemany(
            """INSERT INTO competitor_creatives
               (id, brand, category, selling_point, creative_type, title, structure,
                platform, published_day, origin, thumbnail)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'synthetic',%s) ON CONFLICT DO NOTHING""",
            [(*row, {"温和清洁": PHOTO, "泡沫质地": FOAM, "套装规格": KIT}.get(row[3], PHOTO)) for row in COMPETITORS],
        )


def sync_mock(conn, dataset, start, end, kind, run_key, *, release_step=0, seed=PUBLIC_SEED):
    if kind not in ("seed", "replay", "cron", "manual"):
        raise ValueError("Invalid sync type")
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(dataset),))
    prior = conn.execute(
        "SELECT rows, day, finished_at FROM sync_runs WHERE dataset_id=%s AND run_key=%s",
        (dataset, run_key),
    ).fetchone()
    if prior:
        return {**prior, "duplicate": True}
    rows = 0
    for platform in ("qianchuan", "juguang"):
        payload = MockReportAdapter(platform).fetch_daily(start, end, end, seed=seed)
        records, duplicates, errors = normalized_rows(
            [(line, row, raw) for line, (row, raw) in enumerate(payload, 1)], platform
        )
        if errors:
            raise AppError(f"模拟报表校验失败，行 {errors[0]['line']}。", 500)
        batch = uuid4()
        conn.execute(
            """INSERT INTO imports (id, dataset_id, channel, platform, name, status, duplicate_rows)
               VALUES (%s, %s, 'mock_api', %s, %s, 'committed', %s)""",
            (batch, dataset, platform, f"{kind} · {end.isoformat()}", duplicates),
        )
        loaded = store_records(conn, dataset, platform, batch, records, release_step)
        conn.execute(
            "UPDATE imports SET accepted_rows=%s, duplicate_rows=duplicate_rows+%s WHERE id=%s",
            (loaded, len(records) - loaded, batch),
        )
        rows += loaded
    _enrich(conn, dataset, end > ANCHOR)
    conn.execute("UPDATE datasets SET watermark=GREATEST(watermark, %s) WHERE id=%s", (end, dataset))
    run = conn.execute(
        """INSERT INTO sync_runs (dataset_id, run_key, kind, day, rows) VALUES (%s,%s,%s,%s,%s)
           RETURNING rows,day,finished_at""",
        (dataset, run_key, kind, end, rows),
    ).fetchone()
    return {**run, "duplicate": False}


def seed_demo(conn, *, seed=PUBLIC_SEED, datasets=(DEMO_ID, LIVE_ID)):
    results = {}
    for dataset in datasets:
        conn.execute(
            """INSERT INTO datasets (id, name, origin, channel) VALUES (%s, %s, 'synthetic', 'mock_api')
               ON CONFLICT DO NOTHING""",
            (dataset, "沐序个护 · 演示案例" if dataset == DEMO_ID else "沐序个护 · 日更样例"),
        )
        results[str(dataset)] = sync_mock(
            conn, dataset, ANCHOR - timedelta(days=59), ANCHOR, "seed", "baseline", seed=seed
        )
    return results


def sample_csv(platform):
    adapter = MockReportAdapter(platform)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(adapter.columns.values()))
    writer.writeheader()
    for _, raw in adapter.fetch_daily(ANCHOR - timedelta(days=13), ANCHOR, ANCHOR):
        writer.writerow(raw)
    return output.getvalue()
