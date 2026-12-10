import { useEffect, useState } from "react";

export type Platform = "qianchuan" | "juguang";
export type Scope = {
  dataset: string; start?: string; end?: string; platform?: Platform;
  project?: number; account?: number; campaign?: number; asset?: number;
};
export type MetricKey = "spend" | "impressions" | "clicks" | "orders" | "engagement" | "revenue"
  | "cpm" | "ctr" | "cpc" | "cvr" | "cpa" | "roas";
export type Measure = { value: number | null; state: string; previous?: number | null; change?: number | null };
export type Metrics = Record<MetricKey, Measure>;
export type Dataset = { id: string; name: string; origin: string; channel: string; watermark: string };
export type Bootstrap = {
  datasets: Dataset[]; default_dataset: string; live_dataset: string; replay_step: number;
  model_configured: boolean; platforms: { code: Platform; label: string }[];
};
export type Profile = { platform: Platform; outcome_label: string; attribution: string; amount_definition: string | null };
export type Filters = {
  dataset: string; watermark: string; origin: string; profiles: Profile[];
  projects: { id: number; name: string }[];
  accounts: { id: number; platform: Platform; name: string; external_id: string }[];
};
export type MetricRow = {
  id: number; name: string; code: string; platform?: Platform; account_name?: string;
  metrics: Metrics; pending: number; rows: number; raw_id?: number; days?: number;
};
export type Overview = {
  metrics: Metrics; scope: { start: string; end: string; campaign?: number };
  previous: { start: string; end: string };
  series: { day: string; metrics: Metrics; previous: Metrics }[];
  rows: MetricRow[]; breakdown: MetricRow[]; profiles: Profile[]; pending: number;
};
export type Alert = {
  key: string; campaign_id: number; campaign_name: string; campaign_code: string; platform: Platform;
  account_id: number; day: string; metric: MetricKey | "freshness" | "zero_orders"; title: string;
  kind: "performance" | "data"; severity: "high" | "medium" | "notice"; raw_id: number;
  current: number | null; baseline: number | null; change: number | null; status: "open" | "tracked";
};
export type AlertList = {
  alerts: Alert[]; observations: { day: string; campaign_id: number; campaign_name: string; reason: string }[];
};
export type Sop = { id: string; version: string; title: string; role: string; steps: string[] };
export type Role = "投手" | "编导" | "项目负责人";
export type Action = { id: string; title: string; owner: Role; metric: MetricKey; evidence: string[]; sop_id: string };
export type Evidence = {
  id: string; kind: string; title: string; detail: string; raw_id?: number; day?: string; pending?: number; clicks?: number;
  drivers?: { metric: MetricKey; label: string; baseline: number; current: number; change: number | null; log_impact: number | null }[];
  baseline_days?: string[];
  events?: { day: string; event_type: string; note: string }[];
  creatives?: { asset_id: number; name: string; lifetime: number; current_ctr: number | null; change: number | null;
    share: number | null; lost_clicks: number | null; raw_id: number }[];
  sop_ids?: string[];
};
export type Diagnosis = {
  id: string; alert: Alert; mode: "model" | "rules"; fallback: string | null; model: string | null;
  facts: Evidence[]; hypotheses: { id: string; title: string; evidence: string[]; check: string }[];
  actions: Action[]; sops: Sop[];
  trace: { tool: string; label: string; caller: string; cached: boolean; elapsed_ms: number; evidence_ids: string[] }[];
  dataset?: string;
};
export type DailyReport = {
  day: string; metrics: Metrics; pending: number; rows: number; platforms: MetricRow[]; campaigns: MetricRow[];
  scheduled: boolean; updated_at: string | null;
};
export type Rule = { metric: MetricKey; direction: "rise" | "fall"; threshold: number; enabled: boolean; label: string };
export type ScriptAnalysis = { id: string; mode: "model" | "rules"; tags: { field: string; tag: string; quote: string }[] };
export type Asset = MetricRow & {
  format: "image" | "video" | "script"; thumbnail: string | null; media_url: string | null; tags: string[];
  script: string | null; lifetime: number; script_analysis: ScriptAnalysis | null;
};
export type Assets = {
  assets: Asset[]; groups: { tag: string; assets: number; ctr: number | null; impressions: number }[];
  insight?: { tag: string; ctr: number; impressions: number; suggestion: string } | null;
};
export type Evaluation = {
  ready: boolean; before_days: string[]; after_days: string[]; metric: MetricKey; metric_label: string;
  before?: number | null; after?: number | null; change?: number | null;
};
export type Task = {
  id: string; diagnosis_id: string; campaign_name: string; title: string; owner_role: Role; metric: MetricKey;
  status: "open" | "in_progress" | "review" | "closed"; action_day: string | null; alert_day: string;
  note: string; evaluation: Evaluation | null; created_at: string;
};
export type Batch = {
  id: string; platform: Platform; name: string; status: "preview" | "invalid" | "committed";
  channel: "mock_api" | "csv"; accepted_rows: number; duplicate_rows: number; created_at: string;
};
export type Sources = {
  batches: Batch[]; watermark: string; step: number;
  last_run: { day: string; kind: string; rows: number; finished_at: string } | null;
};
export type Preview = {
  id: string; status: "preview" | "invalid"; headers: string[]; mapping: Record<string, string>;
  fields: { key: string; label: string; required: boolean }[];
  sample: Record<string, string>[]; row_count: number; duplicate_rows: number;
  accepted_rows: number; error_count: number; errors: { line: number; message: string }[];
};

export const METRICS: Record<MetricKey, { label: string; short: string; format: "money" | "count" | "percent" | "ratio" }> = {
  spend: { label: "总消耗", short: "消耗", format: "money" },
  impressions: { label: "曝光量", short: "曝光", format: "count" },
  clicks: { label: "点击量", short: "点击", format: "count" },
  orders: { label: "支付订单", short: "订单", format: "count" },
  engagement: { label: "种草互动", short: "互动", format: "count" },
  revenue: { label: "归因支付金额", short: "支付金额", format: "money" },
  cpm: { label: "千次曝光成本", short: "CPM", format: "money" },
  ctr: { label: "点击率", short: "CTR", format: "percent" },
  cpc: { label: "点击成本", short: "CPC", format: "money" },
  cvr: { label: "支付转化率", short: "CVR", format: "percent" },
  cpa: { label: "成交 CPA", short: "CPA", format: "money" },
  roas: { label: "ROAS", short: "ROAS", format: "ratio" },
};
export const PLATFORM = { qianchuan: "巨量千川", juguang: "小红书聚光" };
export const ORIGIN: Record<string, string> = { synthetic: "模拟数据", public: "公开资料", authorized_api: "授权接口" };
export const STATES: Record<string, string> = {
  pending: "待到齐", incompatible: "口径不适用", empty: "暂无数据", zero_denominator: "分母为零", missing: "源报表缺失",
};

const whole = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0 });
const money = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const count = (value: number) => whole.format(value);
export const pct = (value: number | null | undefined, signed = false) =>
  value == null ? "—" : (signed && value > 0 ? "+" : "") + (value * 100).toFixed(1) + "%";
export const shortDay = (day: string) => day.slice(5, 10).replace("-", ".");
export const dayShift = (day: string, days: number) => {
  const date = new Date(day + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
};
export const localTime = (stamp: string) => new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
}).format(new Date(stamp));

export function format(metric: MetricKey, value: number | null | undefined, compact = false) {
  if (value == null) return "—";
  const type = METRICS[metric].format;
  if (type === "percent") return (value * 100).toFixed(2) + "%";
  if (type === "ratio") return value.toFixed(2) + "×";
  const prefix = type === "money" ? "¥" : "";
  if (compact && value >= 10_000) return prefix + (value / 10_000).toFixed(1) + "万";
  return prefix + (type === "money" ? money.format(value) : count(value));
}

export function query(path: string, params: Record<string, string | number | undefined | null> = {}) {
  const entries = Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== "");
  return path + (entries.length ? "?" + new URLSearchParams(entries.map(([key, value]) => [key, String(value)])) : "");
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === "string" ? payload.detail : "操作失败，请核对输入后重试。");
  }
  return response.json() as Promise<T>;
}

export function submit<T>(path: string, payload: unknown = {}, method = "POST") {
  return api<T>(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
}

export function useRead<T>(url: string | null, version = 0) {
  const [state, setState] = useState<{ url: string | null; data: T | null; error: string | null }>({
    url: null, data: null, error: null,
  });
  const [retry, retryWith] = useState(0);
  useEffect(() => {
    if (!url) return;
    const abort = new AbortController();
    api<T>(url, { signal: abort.signal }).then(
      data => setState({ url, data, error: null }),
      error => { if (!abort.signal.aborted) setState({ url, data: null, error: error.message }); },
    );
    return () => abort.abort();
  }, [url, version, retry]);
  return {
    data: state.url === url ? state.data : null,
    error: state.url === url ? state.error : null,
    retry: () => retryWith(value => value + 1),
  };
}
