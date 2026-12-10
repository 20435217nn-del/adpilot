import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from adpilot.db import AppError

CSV_LIMIT = 2 * 1024 * 1024
ROW_LIMIT = 10_000
PLATFORMS = {"qianchuan": "巨量千川", "juguang": "小红书聚光"}

FIELDS = {
    "day": ("日期", "统计日期", "report_date", "dt"),
    "account_id": ("账户ID", "广告主ID", "advertiser_id", "account_code"),
    "account_name": ("账户名称", "广告主", "advertiser_name"),
    "project_id": ("项目ID", "project_code"),
    "project_name": ("项目名称",),
    "campaign_id": ("计划ID", "推广计划ID", "promotion_code"),
    "campaign_name": ("计划名称", "推广计划", "promotion_name"),
    "asset_id": ("素材ID", "笔记ID", "material_code", "note_id"),
    "asset_name": ("素材名称", "笔记名称", "material_name", "note_name"),
    "placement_id": ("投放实例ID", "创意ID", "creative_code"),
    "spend": ("消耗", "花费", "cost", "charge"),
    "impressions": ("曝光", "曝光量", "展现", "show_count"),
    "clicks": ("点击", "点击量", "click_count"),
    "outcomes": ("支付订单", "支付订单数", "种草互动", "pay_count", "engage_count"),
    "revenue": ("支付金额", "归因支付金额", "pay_gmv"),
    "settled": ("到数状态", "状态", "is_ready"),
    "revision": ("版本", "revision_no"),
}
REQUIRED = ("day", "account_id", "project_id", "campaign_id", "asset_id", "spend", "impressions", "clicks", "outcomes")
NAMES = {
    "day": "统计日期", "account_id": "账户 ID", "account_name": "账户名称",
    "project_id": "项目 ID", "project_name": "项目名称", "campaign_id": "计划 ID",
    "campaign_name": "计划名称", "asset_id": "素材 ID", "asset_name": "素材名称",
    "placement_id": "投放实例 ID", "spend": "消耗（元）", "impressions": "曝光量",
    "clicks": "点击量", "outcomes": "结果量", "revenue": "归因支付金额（元）",
    "settled": "到数状态", "revision": "来源版本",
}


def digest(value) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def amount(value: str, label: str, *, optional: bool = False, monetary: bool = False) -> int | None:
    cleaned = value.strip().replace(",", "").removeprefix("¥").removeprefix("￥").strip()
    if not cleaned and optional:
        return None
    try:
        number = Decimal(cleaned)
        if not number.is_finite() or number < 0 or number > 10_000_000_000:
            raise ValueError
        if monetary:
            return int((number * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        if number != number.to_integral_value():
            raise ValueError
        return int(number)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}应为有效的非负{'金额' if monetary else '整数'}。") from None


def parse_row(row: dict, platform: str) -> dict:
    try:
        day = date.fromisoformat(row.get("day", "").strip())
        if not date(2000, 1, 1) <= day <= date(2100, 12, 31):
            raise ValueError
    except ValueError:
        raise ValueError("统计日期应为 YYYY-MM-DD，年份范围为 2000–2100。") from None

    result = {"day": day.isoformat()}
    for field in ("account", "project", "campaign", "asset"):
        key = row.get(field + "_id", "").strip()
        name = row.get(field + "_name", "").strip() or key
        if not key or max(len(key), len(name)) > 100 or "\x00" in key + name:
            raise ValueError(f"{NAMES[field + '_id']}必填，编号和名称最多 100 字。")
        result.update({field + "_id": key, field + "_name": name})
    placement = row.get("placement_id", "").strip() or result["asset_id"]
    if len(placement) > 100 or "\x00" in placement:
        raise ValueError("投放实例 ID 最多 100 字。")
    ready = row.get("settled", "").strip().lower()
    if ready in ("", "true", "1", "ready", "已到齐", "完整"):
        settled = True
    elif ready in ("false", "0", "pending", "待到齐", "延迟"):
        settled = False
    else:
        raise ValueError("到数状态请选择已到齐或待到齐。")
    revision = amount(row.get("revision", "") or "1", NAMES["revision"])
    if not 1 <= revision <= 1_000_000:
        raise ValueError("来源版本应在 1–1000000 之间。")
    spend = amount(row.get("spend", ""), NAMES["spend"], monetary=True)
    impressions = amount(row.get("impressions", ""), NAMES["impressions"])
    clicks = amount(row.get("clicks", ""), NAMES["clicks"])
    # Both mock profiles define clicks as a subset of paid impressions.
    if clicks > impressions:
        raise ValueError("按当前报表口径，点击量不能超过曝光量。")
    outcomes = amount(row.get("outcomes", ""), NAMES["outcomes"], optional=not settled)
    revenue = amount(row.get("revenue", ""), NAMES["revenue"], optional=True, monetary=True)
    if platform == "juguang" and revenue is not None:
        raise ValueError("聚光种草模板请留空支付金额。")
    result.update(
        placement_id=placement, spend_cents=spend, impressions=impressions, clicks=clicks,
        outcomes=outcomes, revenue_cents=revenue, settled=settled, source_revision=revision,
    )
    return result


def normalized_rows(rows: list[tuple[int, dict, dict]], platform: str):
    records, errors = [], []
    seen, placements, campaigns = {}, {}, {}
    duplicates = 0
    for line, translated, raw in rows:
        try:
            row = parse_row(translated, platform)
            campaign = (row["account_id"], row["campaign_id"])
            placement = (*campaign, row["placement_id"])
            grain = (*placement, row["day"])
            if campaigns.setdefault(campaign, row["project_id"]) != row["project_id"]:
                raise ValueError("同一账户计划关联了多个项目。")
            if placements.setdefault(placement, row["asset_id"]) != row["asset_id"]:
                raise ValueError("同一投放实例关联了多个素材。")
            if grain in seen:
                if seen[grain] != row:
                    raise ValueError("相同日期与投放实例出现冲突行。")
                duplicates += 1
                continue
            seen[grain] = row
            records.append({"line": line, "row": row, "raw": raw})
        except ValueError as error:
            errors.append({"line": line, "message": str(error)})
    return records, duplicates, errors


def decode_csv(content: bytes) -> str:
    if not content or len(content) > CSV_LIMIT:
        raise AppError("请选择 2 MB 以内的非空 CSV 文件。", 413)
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            decoded = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in decoded:
            return decoded
    raise AppError("无法读取文件编码，请保存为 UTF-8 或 GB18030 CSV。")


def preview_csv(content: bytes, platform: str, mapping: dict[str, str] | None = None) -> dict:
    if platform not in PLATFORMS:
        raise AppError("请选择报表所属平台。")
    try:
        reader = csv.reader(io.StringIO(decode_csv(content), newline=""), strict=True)
        headers = [header.strip() for header in next(reader, [])]
        if not headers or len(headers) > 60 or len(set(headers)) != len(headers) or max(map(len, headers)) > 100:
            raise AppError("请提供最多 60 个互不重复且长度不超过 100 字的列名。")
        if any(not header for header in headers):
            raise AppError("CSV 首行包含空列名。")
        by_name = {header.casefold(): header for header in headers}
        chosen = {
            key: next(
                (by_name[alias.casefold()] for alias in (key, *aliases) if alias.casefold() in by_name),
                "",
            )
            for key, aliases in FIELDS.items()
        }
        if mapping is not None:
            if any(key not in FIELDS or value not in ("", *headers) for key, value in mapping.items()):
                raise AppError("字段映射引用了无效的列。")
            chosen.update(mapping)
        problems = [
            {"line": 1, "message": f"请选择「{NAMES[field]}」对应的 CSV 列。"}
            for field in REQUIRED if not chosen[field]
        ]
        selected = [header for header in chosen.values() if header]
        if len(set(selected)) != len(selected):
            problems.append({"line": 1, "message": "同一 CSV 列只能映射到一个指标字段。"})
        rows = []
        sample = []
        row_count = 0
        next_line = reader.line_num + 1
        for cells in reader:
            line, next_line = next_line, reader.line_num + 1
            if not any(cell.strip() for cell in cells):
                continue
            row_count += 1
            if row_count > ROW_LIMIT:
                raise AppError("单批次最多处理 10,000 行。")
            if len(cells) != len(headers) or max(map(len, cells)) > 2000:
                problems.append({"line": line, "message": "列数与表头不符，或字段超过 2000 字。"})
                continue
            raw = dict(zip(headers, cells))
            if len(sample) < 4:
                sample.append(raw)
            translated = {field: raw[header] for field, header in chosen.items() if header}
            rows.append((line, translated, raw))
    except csv.Error:
        raise AppError("CSV 格式有误，请检查分隔符和引号。") from None
    if not rows:
        problems.append({"line": 1, "message": "请添加表头下的统计数据。"})
    records, duplicates = [], 0
    if not any(problem["line"] == 1 for problem in problems):
        records, duplicates, row_errors = normalized_rows(rows, platform)
        problems.extend(row_errors)
    return {
        "headers": headers, "mapping": chosen, "fields": [
            {"key": field, "label": label, "required": field in REQUIRED}
            for field, label in NAMES.items() if field != "revenue" or platform == "qianchuan"
        ],
        "sample": sample, "row_count": row_count, "duplicate_rows": duplicates,
        "accepted_rows": len(records), "errors": problems[:100], "error_count": len(problems),
        "records": records,
    }


def _dimension(conn, table, keys, names, values):
    fields = (*keys, *names)
    # Only constant table and column names from store_records reach this function.
    query = (
        f"INSERT INTO {table} ({','.join(fields)}) VALUES "
        f"({','.join('%s' for _ in fields)}) "
        f"ON CONFLICT ({','.join(keys)}) DO NOTHING RETURNING id"
    )
    found = conn.execute(query, values).fetchone()
    if not found:
        where = " AND ".join(f"{field} = %s" for field in keys)
        found = conn.execute(f"SELECT id FROM {table} WHERE {where}", values[:len(keys)]).fetchone()
    return found["id"]


def store_records(conn, dataset: UUID, platform: str, batch: UUID, records: list[dict], release_step: int = 0) -> int:
    if not records:
        return 0
    raw_ids = {
        raw["line"]: raw["id"] for raw in conn.execute(
            """INSERT INTO raw_rows (batch_id, line, payload)
               SELECT %s, line, raw FROM jsonb_to_recordset(%s) AS x(line integer, raw jsonb)
               RETURNING id, line""",
            (batch, Jsonb([{"line": item["line"], "raw": item["raw"]} for item in records])),
        )
    }
    projects, accounts, campaigns, assets, placements = {}, {}, {}, {}, {}
    facts = []
    for item in records:
        row = item["row"]
        project_key, account_key = row["project_id"], row["account_id"]
        campaign_key = (account_key, row["campaign_id"])
        asset_key = row["asset_id"]
        placement_key = (*campaign_key, row["placement_id"])
        if project_key not in projects:
            projects[project_key] = _dimension(
                conn, "projects", ("dataset_id", "external_id"), ("name",),
                (dataset, project_key, row["project_name"]),
            )
        if account_key not in accounts:
            accounts[account_key] = _dimension(
                conn, "accounts", ("dataset_id", "platform", "external_id"), ("name",),
                (dataset, platform, account_key, row["account_name"]),
            )
        if asset_key not in assets:
            assets[asset_key] = _dimension(
                conn, "assets", ("dataset_id", "external_id"), ("name", "format"),
                (dataset, asset_key, row["asset_name"], "script"),
            )
        if campaign_key not in campaigns:
            campaigns[campaign_key] = _dimension(
                conn, "campaigns", ("account_id", "external_id"), ("project_id", "name"),
                (accounts[account_key], row["campaign_id"], projects[project_key], row["campaign_name"]),
            )
        if placement_key not in placements:
            placements[placement_key] = _dimension(
                conn, "placements", ("campaign_id", "external_id"), ("asset_id",),
                (campaigns[campaign_key], row["placement_id"], assets[asset_key]),
            )
        facts.append({**row, "placement_id": placements[placement_key], "raw_id": raw_ids[item["line"]]})
    return conn.execute(
        """INSERT INTO daily_facts
               (placement_id, day, source_revision, release_step, raw_id, spend_cents, impressions, clicks,
                outcomes, revenue_cents, settled)
           SELECT placement_id, day, source_revision, %s, raw_id, spend_cents, impressions, clicks,
                  outcomes, revenue_cents, settled
           FROM jsonb_to_recordset(%s) AS x(
                placement_id bigint, day date, source_revision int, raw_id bigint, spend_cents bigint,
                impressions bigint, clicks bigint, outcomes bigint, revenue_cents bigint, settled bool)
           ON CONFLICT (placement_id, day, source_revision) DO NOTHING""",
        (release_step, Jsonb(facts)),
    ).rowcount


def create_preview(conn, workspace, platform, name, content, mapping):
    result = preview_csv(content, platform, mapping)
    batch = uuid4()
    status = "invalid" if result["error_count"] else "preview"
    records = result.pop("records")
    fingerprint = digest([
        platform, sorted((item["row"] for item in records), key=lambda row: digest(row)),
    ])
    conn.execute(
        """INSERT INTO imports (id, workspace_id, channel, platform, name, status, content_hash,
                               preview, accepted_rows, duplicate_rows)
           VALUES (%s, %s, 'csv', %s, %s, %s, %s, %s, %s, %s)""",
        (
            batch, workspace, platform, name.replace("\x00", "")[:160], status, fingerprint,
            Jsonb({**result, "records": records}), result["accepted_rows"], result["duplicate_rows"],
        ),
    )
    return {**result, "id": batch, "status": status}


def commit_preview(conn, workspace, batch):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(workspace),))
    item = conn.execute("SELECT * FROM imports WHERE id = %s AND workspace_id = %s", (batch, workspace)).fetchone()
    if not item:
        raise AppError("导入批次不存在或已到期。", 404)
    if item["status"] == "invalid":
        raise AppError("请修正预检错误后重新上传。", 422)
    if item["status"] == "committed":
        return {"dataset_id": item["dataset_id"], "accepted_rows": 0, "duplicate": True}
    prior = conn.execute(
        """SELECT dataset_id FROM imports
           WHERE workspace_id = %s AND status = 'committed' AND content_hash = %s LIMIT 1""",
        (workspace, item["content_hash"]),
    ).fetchone()
    records = item["preview"]["records"]
    count = 0
    if prior:
        dataset = prior["dataset_id"]
    else:
        dataset = uuid4()
        last_day = max(row["row"]["day"] for row in records)
        conn.execute(
            """INSERT INTO datasets (id, workspace_id, name, origin, channel, watermark)
               VALUES (%s, %s, %s, 'synthetic', 'csv', %s)""",
            (dataset, workspace, item["name"], last_day),
        )
        count = store_records(conn, dataset, item["platform"], batch, records)
    conn.execute(
        """UPDATE imports SET status = 'committed', dataset_id = %s, preview = NULL,
                              accepted_rows = %s, duplicate_rows = duplicate_rows + %s WHERE id = %s""",
        (dataset, count, len(records) if prior else 0, batch),
    )
    return {"dataset_id": dataset, "accepted_rows": count, "duplicate": bool(prior)}
