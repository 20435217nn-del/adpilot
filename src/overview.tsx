import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Activity, ArrowDownToLine, ArrowLeft, ArrowRight, ArrowUpRight, Bell, ChartNoAxesCombined,
  ChevronRight, CircleAlert, Eye, FileText, MousePointer2, PackageCheck, Sparkles, Target, WalletCards,
} from "lucide-react";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import { AriaComponent, GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import {
  count, format, METRICS, pct, PLATFORM, query, shortDay, STATES, useRead,
  type Alert, type AlertList, type DailyReport, type Measure, type MetricKey, type MetricRow, type Overview, type Scope,
} from "./data";
import { Badge, Button, Delta, HelpTip, PageTitle, PanelTitle, Select, State, Value } from "./ui";
import { useWorkspace } from "./workspace";
import { Toolbar } from "./toolbar";

echarts.use([LineChart, GridComponent, TooltipComponent, AriaComponent, CanvasRenderer]);

const cards = {
  spend: WalletCards, impressions: Eye, clicks: MousePointer2, orders: PackageCheck, engagement: Sparkles,
  cpa: Target, roas: ChartNoAxesCombined, ctr: Activity, cpc: MousePointer2, cpm: Eye, cvr: Activity, revenue: WalletCards,
};
const cardTone = ["violet", "blue", "teal", "green", "orange", "violet"];

function Sparkline({ values }: { values: (number | null)[] }) {
  const real = values.filter((value): value is number => value !== null);
  if (real.length < 3) return null;
  const min = Math.min(...real), max = Math.max(...real);
  const diff = max - min || 1;
  const points = real.map((value, index) => String(index * 100 / (real.length - 1)) + "% " + String(78 - (value - min) * 64 / diff) + "%");
  return <div className="sparkline" aria-hidden="true" style={{ clipPath: "polygon(0 100%," + points.join(",") + ",100% 100%)" }} />;
}

function KpiCard({ metric, measure, values, index }: { metric: MetricKey; measure: Measure; values: (number | null)[]; index: number }) {
  const Icon = cards[metric];
  return <article className="kpi-card" style={{ "--card-index": index } as CSSProperties}>
    <header><span className={"kpi-icon kpi-" + cardTone[index]}><Icon size={16} strokeWidth={1.85} /></span>
      <span>{METRICS[metric].label}</span></header>
    <div className="kpi-value"><Value metric={metric} measure={measure} compact={metric === "impressions"} /></div>
    <div className="kpi-foot">
      {measure.state === "ok" ? <><Delta change={measure.change} metric={metric} small /><span>较上期</span></>
        : <span>{STATES[measure.state] || "查看统计口径"}</span>}
    </div>
    <Sparkline values={values} />
  </article>;
}

function Trends({ data, scope }: { data: Overview; scope: Scope }) {
  const [metric, setMetric] = useState<MetricKey>("spend");
  const [comparison, compare] = useState(true);
  const canvas = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.EChartsType | null>(null);
  useEffect(() => {
    if (!canvas.current) return;
    const instance = echarts.init(canvas.current);
    chart.current = instance;
    const watch = new ResizeObserver(() => instance.resize());
    watch.observe(canvas.current);
    return () => { watch.disconnect(); instance.dispose(); chart.current = null; };
  }, []);
  useEffect(() => {
    if (!chart.current) return;
    const label = METRICS[metric].label;
    chart.current.setOption({
      animationDuration: 380, textStyle: { fontFamily: "inherit", fontSize: 12, color: "#67738a" },
      aria: { enabled: true, label: { description: label + "，本期及上期趋势图" } },
      grid: { top: 16, right: 22, bottom: 24, left: 16, containLabel: true },
      tooltip: { trigger: "axis", renderMode: "richText", valueFormatter: (value: number) => format(metric, value) },
      xAxis: {
        type: "category", boundaryGap: false, data: data.series.map(point => shortDay(point.day)),
        axisLabel: { hideOverlap: true, color: "#718097", margin: 12 },
        axisTick: { show: false }, axisLine: { show: false },
      },
      yAxis: {
        type: "value", scale: true, splitNumber: 4,
        axisLabel: { color: "#718097", formatter: (value: number) => format(metric, value, true) },
        splitLine: { lineStyle: { color: "#edf0f6", type: "dashed" } },
      },
      series: [
        {
          name: "本期", type: "line", smooth: 0.32, data: data.series.map(point => point.metrics[metric].value),
          showSymbol: false, symbolSize: 7, itemStyle: { color: "#6348e9" }, lineStyle: { width: 2.8 },
          areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [
            { offset: 0, color: "rgba(105,78,236,.20)" }, { offset: 1, color: "rgba(105,78,236,0)" },
          ] } }, z: 3,
        },
        ...(comparison ? [{
          name: "上期", type: "line", smooth: 0.3,
          data: data.series.map(point => point.previous[metric].value), showSymbol: false,
          itemStyle: { color: "#a9b1c9" }, lineStyle: { width: 1.7, type: "dashed" }, z: 2,
        }] : []),
      ],
    }, { notMerge: true });
  }, [data, metric, comparison]);
  const hasValues = data.series.some(point => point.metrics[metric].value !== null);
  return <section className="panel trend-panel">
    <PanelTitle title="投放趋势" detail={scope.campaign ? "当前计划的每日表现" : "按统计日追踪指标变化"}>
      <Select aria-label="趋势指标" value={metric} onChange={event => setMetric(event.target.value as MetricKey)}>
        {Object.keys(METRICS).map(key => <option key={key} value={key}>{METRICS[key as MetricKey].label}</option>)}
      </Select>
    </PanelTitle>
    <div className="chart-keys"><span><i className="chart-key primary-key" />本期</span>
      <button className={!comparison ? "legend-off" : ""} aria-pressed={comparison} onClick={() => compare(!comparison)}>
        <i className="chart-key prior-key" />上期
      </button>
      {comparison && <span className="muted legend-period">{shortDay(data.previous.start)} – {shortDay(data.previous.end)}</span>}
    </div>
    <div className="chart-wrap"><div className="chart" ref={canvas} />
      {!hasValues && <div className="chart-empty">{STATES[data.metrics[metric].state] || "当前指标没有可用数据"}</div>}
    </div>
  </section>;
}

export function AlertChip({ alert }: { alert: Alert }) {
  return <Badge tone={alert.kind === "data" ? "amber" : alert.severity === "high" ? "red" : "amber"}>
    {alert.kind === "data" ? "数据质量" : alert.severity === "high" ? "高优先级" : "业务异常"}
  </Badge>;
}

function AlertRail({ alerts }: { alerts: Alert[] }) {
  const { openDiagnosis } = useWorkspace();
  const untracked = alerts.filter(alert => alert.status === "open");
  return <section className="panel alert-rail">
    <PanelTitle title="待处理异常"><Badge tone="purple">{untracked.length} 条</Badge></PanelTitle>
    {untracked.length ? <div className="rail-list">
      {untracked.slice(0, 3).map(alert => <button className="rail-item" key={alert.key} onClick={() => openDiagnosis(alert)}>
        <span className={"rail-icon " + (alert.kind === "data" ? "icon-amber" : "icon-rose")}><Bell size={16} /></span>
        <span className="rail-content"><strong>{alert.title} {alert.change != null && <span>{pct(alert.change, true)}</span>}</strong>
          <small title={alert.campaign_name}>{alert.campaign_name}</small><time>{shortDay(alert.day)} · {PLATFORM[alert.platform]}</time></span>
        <ChevronRight size={15} className="muted" />
      </button>)}
    </div> : <State empty="当前范围内无待处理异常。" />}
    <Link className="rail-footer" to="/alerts">进入异常中心 <ArrowRight size={15} /></Link>
  </section>;
}

export function PerformanceTable({ data, drill, badges = [] }: {
  data: MetricRow[]; drill?: (row: MetricRow) => void; badges?: Alert[];
}) {
  if (!data.length) return <State empty="当前筛选没有投放记录。" />;
  return <div className="table-scroll"><table className="data-table">
    <thead><tr><th scope="col">{data[0].platform ? "广告计划" : "投放素材"}</th>
      {data[0].platform && <th scope="col">平台</th>}
      {(["spend", "impressions", "ctr", "cpc", "orders", "cpa", "roas"] as const).map(metric =>
        <th className="align-right" scope="col" key={metric}>{METRICS[metric].short}</th>)}
      <th scope="col">状态</th>{drill && <th scope="col"><span className="sr-only">操作</span></th>}</tr></thead>
    <tbody>{data.map(row => {
      const watch = badges.some(alert => alert.campaign_id === row.id && alert.status === "open");
      return <tr key={row.id}><td>
        {drill ? <button className="table-title" onClick={() => drill(row)}>{row.name}</button> : <strong>{row.name}</strong>}
        <small>{row.code}{row.account_name && " · " + row.account_name}</small></td>
        {data[0].platform && <td><Badge tone={row.platform === "qianchuan" ? "plum" : "pink"}>{row.platform && PLATFORM[row.platform]}</Badge></td>}
        {(["spend", "impressions", "ctr", "cpc", "orders", "cpa", "roas"] as const).map(metric =>
          <td className="align-right" key={metric}><Value metric={metric} measure={row.metrics[metric]} /></td>)}
        <td>{row.pending ? <Badge tone="amber">待到齐</Badge> : watch ? <Badge tone="red">待排查</Badge> : <Badge tone="green">已到齐</Badge>}</td>
        {drill && <td><button className="icon-button row-arrow" aria-label={"查看 " + row.name} onClick={() => drill(row)}><ChevronRight size={17} /></button></td>}
      </tr>;
    })}</tbody>
  </table></div>;
}

function ReportPanel({ scope }: { scope: Scope }) {
  const { dataset, version } = useWorkspace();
  const [day, setDay] = useState(scope.end || dataset.watermark);
  const report = useRead<DailyReport>(query("/api/reports/daily", { ...scope, day }), version);
  return <section className="panel">
    <PanelTitle title="投放日报" detail="按选定统计日和当前业务范围汇总">
      <div className="control-row"><input type="date" aria-label="日报日期" value={day} max={dataset.watermark} onChange={event => setDay(event.target.value)} />
        <a className="btn" href={query("/api/reports/export", { ...scope, start: day, end: day, kind: "daily" })}><ArrowDownToLine size={16} />导出日报</a></div>
    </PanelTitle>
    {!report.data ? <State error={report.error} retry={report.retry} loading={!report.error} /> : <>
      <div className="report-summary">
        <Badge tone={report.data.scheduled ? "purple" : "neutral"}>{report.data.scheduled ? "定时生成" : "按筛选生成"}</Badge>
        {report.data.pending > 0 && <Badge tone="amber">含待到齐数据</Badge>}
        <span>{report.data.day} · {count(report.data.rows)} 条投放统计</span>
      </div>
      <PerformanceTable data={report.data.campaigns} />
    </>}
  </section>;
}

export function Dashboard() {
  const { scope, dataset, openDiagnosis, version } = useWorkspace();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const campaign = Number(params.get("campaign")) || undefined;
  const browseScope = { ...scope, campaign };
  const [tab, setTab] = useState<"overview" | "daily">("overview");
  const result = useRead<Overview>(query("/api/overview", browseScope), version);
  const changes = useRead<AlertList>(query("/api/alerts", browseScope), version);
  const alerts = changes.data?.alerts || [];
  const lead = alerts.find(alert => alert.status === "open" && alert.metric === "cpa") || alerts.find(alert => alert.status === "open");
  const isPaid = scope.platform === "qianchuan";
  const keys: MetricKey[] = isPaid ? ["spend", "impressions", "clicks", "orders", "cpa", "roas"] :
    ["spend", "impressions", "clicks", "ctr", "cpc", scope.platform === "juguang" ? "engagement" : "cpm"];
  const report = tab === "daily";
  return <>
    <PageTitle title="投放总览" detail={<><span>统计至 {dataset.watermark}</span><span className="middle-dot" /><span>上海时间 UTC+8</span></>}>
      <a className="btn btn-primary" href={query("/api/reports/export", { ...browseScope, kind: report ? "daily" : "detail" })}>
        <ArrowDownToLine size={16} />导出报表
      </a>
    </PageTitle>
    <Toolbar right={<div className="tabs tabs-compact" aria-label="投放总览视图">
      <button aria-pressed={!report} onClick={() => setTab("overview")}><Activity size={15} />投放看板</button>
      <button aria-pressed={report} onClick={() => setTab("daily")}><FileText size={15} />日报</button>
    </div>} />
    {campaign && <div className="drill-strip"><Button variant="ghost" onClick={() => setParams({})}><ArrowLeft size={16} />返回计划</Button>
      <ChevronRight size={14} /><strong>{params.get("name") || "素材明细"}</strong></div>}
    {report ? <ReportPanel key={dataset.id + dataset.watermark} scope={browseScope} /> : <>
      {!result.data && <div className="panel"><State error={result.error} retry={result.retry} loading={!result.error} /></div>}
      {result.data && <>
        <div className="kpi-grid">{keys.map((metric, index) => <KpiCard key={metric} index={index} metric={metric}
          measure={result.data!.metrics[metric]} values={result.data!.series.map(point => point.metrics[metric].value)} />)}</div>
        {lead && <section className="alert-banner" aria-label="最新异常">
          <span className="banner-icon"><CircleAlert size={21} strokeWidth={1.9} /></span>
          <div className="banner-text"><div><strong>{lead.title}</strong><Badge tone={lead.kind === "data" ? "amber" : "red"}>{lead.kind === "data" ? "待回补" : "待诊断"}</Badge></div>
            <p>{lead.campaign_name} · {shortDay(lead.day)}{lead.change != null && " · 较前 7 个到齐日 " + pct(lead.change, true)}</p></div>
          <Button className="analysis-button" onClick={() => openDiagnosis(lead, browseScope)}><Sparkles size={16} />查看诊断<ArrowUpRight size={15} /></Button>
        </section>}
        <div className="dashboard-split">
          <Trends data={result.data} scope={browseScope} />
          <AlertRail alerts={alerts} />
        </div>
        {!scope.platform && result.data.breakdown.length > 1 && <section className="panel breakdown">
          <PanelTitle title="分平台结果" detail="每个平台按各自营销目标展示" />
          <div className="breakdown-grid">{result.data.breakdown.map(row => row.platform && <div key={row.platform}>
            <Badge tone="plum">{PLATFORM[row.platform]}</Badge>
            <strong><Value metric={row.platform === "qianchuan" ? "orders" : "engagement"}
              measure={row.metrics[row.platform === "qianchuan" ? "orders" : "engagement"]} /></strong>
            <span>{row.platform === "qianchuan" ? "支付订单" : "种草互动"}</span></div>)}</div>
        </section>}
        <section className="panel table-panel">
          <PanelTitle title={campaign ? "素材表现" : "计划表现"} detail={campaign ? "当前计划下的投放素材" : "点击计划查看素材层表现"}>
            <span className="table-count">{result.data.rows.length} 条记录</span>
          </PanelTitle>
          <PerformanceTable data={result.data.rows} badges={alerts} drill={row => campaign ?
            navigate("/creatives?asset=" + row.id) : setParams({ campaign: String(row.id), name: row.name })} />
        </section>
        <p className="data-note"><HelpTip>比率按当前筛选汇总基础量计算。不同转化事件分别展示。待到齐期间仅展示可用的流量指标。</HelpTip>
          {isPaid ? "归因口径 · 模拟点击后 7 天" : scope.platform ? "归因口径 · 模拟点击后 1 天" : "合并定义一致的流量指标"}
        </p>
      </>}
    </>}
  </>;
}
