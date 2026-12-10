import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity, ArrowDownRight, ArrowRight, Bell, BookOpen, Check, ChevronDown, CircleAlert,
  ClipboardPlus, Code2, Database, GitBranch, ListChecks, RefreshCw, Search, Settings2, Sparkles,
} from "lucide-react";
import {
  api, count, format, METRICS, pct, PLATFORM, query, shortDay, submit, useRead,
  type Action, type Alert, type AlertList, type Diagnosis, type Evidence, type MetricKey, type Role, type Rule, type Scope,
} from "./data";
import { AlertChip } from "./overview";
import { Badge, Button, Modal, PageTitle, PanelTitle, Select, State } from "./ui";
import { Toolbar } from "./toolbar";
import { useWorkspace } from "./workspace";

function RuleEditor({ onClose }: { onClose: () => void }) {
  const { notify, refresh } = useWorkspace();
  const result = useRead<Rule[]>("/api/rules");
  const [selected, setSelected] = useState<MetricKey>("cpa");
  const [draft, setDraft] = useState<{ threshold: string; direction: Rule["direction"]; enabled: boolean }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = result.data?.find(rule => rule.metric === selected);
  const value = draft || (active && { threshold: String(Math.round(active.threshold * 10_000) / 100), direction: active.direction, enabled: active.enabled });
  async function save() {
    if (!value) return;
    setError(""); setBusy(true);
    try {
      await submit("/api/rules", { metric: selected, ...value, threshold: Number(value.threshold) }, "PUT");
      await refresh();
      notify("规则已保存，告警列表已更新。");
      onClose();
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <Modal title="预警规则" onClose={onClose}>
    <div className="dialog-body">
      <p className="muted">计划当日与此前 7 个到齐日比较。每次保存所选指标的规则。</p>
      {!result.data || !value ? <State error={result.error} retry={result.retry} loading={!result.error} /> : <div className="form-grid">
        <label>指标<Select value={selected} onChange={event => { setSelected(event.target.value as MetricKey); setDraft(undefined); }}>
          {result.data.map(rule => <option key={rule.metric} value={rule.metric}>{rule.label}</option>)}
        </Select></label>
        <label>波动方向<Select value={value.direction} onChange={event => setDraft({ ...value, direction: event.target.value as Rule["direction"] })}>
          <option value="rise">升高</option><option value="fall">下滑</option>
        </Select></label>
        <label>相对阈值（%）<input type="number" min="1" max="1000" value={value.threshold} onChange={event => setDraft({ ...value, threshold: event.target.value })} /></label>
        <label className="inline-check"><input type="checkbox" checked={value.enabled} onChange={event => setDraft({ ...value, enabled: event.target.checked })} /> 启用规则</label>
      </div>}
      {error && <div className="inline-error" role="alert">{error}</div>}
    </div>
    <div className="dialog-footer"><Button onClick={onClose}>取消</Button>
      <Button variant="primary" busy={busy} disabled={!value || Number(value.threshold) <= 0 || Number(value.threshold) > 1000} onClick={save}>保存规则</Button>
    </div>
  </Modal>;
}

export function AlertPage() {
  const { scope, version, openDiagnosis } = useWorkspace();
  const output = useRead<AlertList>(query("/api/alerts", scope), version);
  const [category, setCategory] = useState<"all" | "performance" | "data" | "tracked">("all");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState(false);
  const all = output.data?.alerts || [];
  const lists = [
    { label: "全部告警", key: "all", value: all.length, icon: Bell, tone: "violet" },
    { label: "业务异常", key: "performance", value: all.filter(alert => alert.kind === "performance").length, icon: Activity, tone: "orange" },
    { label: "数据质量", key: "data", value: all.filter(alert => alert.kind === "data").length, icon: Database, tone: "blue" },
    { label: "已跟进", key: "tracked", value: all.filter(alert => alert.status === "tracked").length, icon: ListChecks, tone: "green" },
  ] as const;
  const picked = all.filter(alert => {
    if (category === "tracked" && alert.status !== "tracked") return false;
    if ((category === "performance" || category === "data") && alert.kind !== category) return false;
    return !search || (alert.title + alert.campaign_name + alert.campaign_code).toLowerCase().includes(search.trim().toLowerCase());
  });
  return <>
    <PageTitle title="异常中心" detail="排查指标波动与报表到数问题">
      <Button onClick={() => setEditing(true)}><Settings2 size={17} />预警规则</Button>
    </PageTitle>
    <Toolbar />
    <div className="summary-grid">{lists.map(({ label, key, value, icon: Icon, tone }) =>
      <button className={"summary-item panel" + (category === key ? " summary-selected" : "")}
        key={key} aria-pressed={category === key} onClick={() => setCategory(key)}>
        <span className={"kpi-icon kpi-" + tone}><Icon size={17} /></span><span>{label}</span><strong>{value}</strong>
      </button>)}</div>
    <section className="panel">
      <PanelTitle title="告警记录" detail="按计划和统计日排序，点击打开诊断">
        <label className="search-field"><Search size={16} /><input aria-label="搜索告警" placeholder="搜索告警或计划" value={search} onChange={event => setSearch(event.target.value)} /></label>
      </PanelTitle>
      {!output.data ? <State error={output.error} retry={output.retry} loading={!output.error} /> :
        !picked.length ? <State empty="当前筛选没有告警。" /> :
          <div className="table-scroll"><table className="data-table alert-table">
            <thead><tr><th scope="col">预警</th><th scope="col">计划</th><th scope="col">统计日</th>
              <th scope="col">当前值</th><th scope="col">变化</th><th scope="col">状态</th><th scope="col">操作</th></tr></thead>
            <tbody>{picked.map(alert => <tr key={alert.key}>
              <td><strong>{alert.title}</strong><small><AlertChip alert={alert} /></small></td>
              <td><strong>{alert.campaign_name}</strong><small>{PLATFORM[alert.platform]} · {alert.campaign_code}</small></td>
              <td className="tabular">{alert.day}</td>
              <td className="tabular">{alert.metric === "freshness" ? "待回补" : alert.metric === "zero_orders" ? "0 单" : format(alert.metric, alert.current)}</td>
              <td><span className={alert.change == null ? "muted" : "text-danger"}>{pct(alert.change, true)}</span></td>
              <td><Badge tone={alert.status === "tracked" ? "green" : "neutral"}>{alert.status === "tracked" ? "已跟进" : "待处理"}</Badge></td>
              <td><Button variant="ghost" onClick={() => openDiagnosis(alert)}><Sparkles size={15} />查看诊断</Button></td>
            </tr>)}</tbody>
          </table></div>}
    </section>
    {!!output.data?.observations.length && <section className="panel observation-panel">
      <PanelTitle title="观察中" detail="当前基线或样本量尚未达到规则阈值" />
      {output.data.observations.slice(0, 6).map(item => <div className="observation" key={item.campaign_id + item.day}>
        <span>{item.campaign_name}</span><span>{item.day}</span><Badge>{item.reason}</Badge>
      </div>)}
    </section>}
    {editing && <RuleEditor onClose={() => setEditing(false)} />}
  </>;
}

type Raw = { id: number; line: number; payload: Record<string, string>; platform: keyof typeof PLATFORM; name: string };

function EvidenceCard({ evidence, reveal, visitAsset }: { evidence: Evidence; reveal: (id: number) => void; visitAsset: (id: number) => void }) {
  return <article className="evidence-card">
    <div className="evidence-head"><Badge tone="purple">{evidence.id}</Badge><strong>{evidence.title}</strong>
      {evidence.raw_id && <button className="text-button" onClick={() => reveal(evidence.raw_id!)}>原始报表行<ArrowRight size={13} /></button>}</div>
    <p>{evidence.detail}</p>
    {evidence.kind === "freshness" && <div className="compact-values"><span>统计日 <strong>{evidence.day}</strong></span>
      <span>点击 <strong>{count(evidence.clicks || 0)}</strong></span><span>待回补 <strong>{evidence.pending}</strong></span></div>}
    {!!evidence.drivers?.length && <div className="drivers">
      {evidence.drivers.map(driver => <div className="driver" key={driver.metric}>
        <span>{METRICS[driver.metric].short}</span><strong>{format(driver.metric, driver.current)}</strong>
        <small>基线 {format(driver.metric, driver.baseline)}</small><Badge tone={Math.abs(driver.change || 0) > .15 ? "amber" : "neutral"}>{pct(driver.change, true)}</Badge>
      </div>)}</div>}
    {!!evidence.baseline_days?.length && <small className="muted">基线 {shortDay(evidence.baseline_days[0])} – {shortDay(evidence.baseline_days.at(-1)!)}</small>}
    {!!evidence.events?.length && <ul className="quiet-list">{evidence.events.map(event =>
      <li key={event.day + event.event_type}><strong>{shortDay(event.day)}</strong> {event.note}</li>)}</ul>}
    {!!evidence.creatives?.length && <div className="evidence-assets">
      {evidence.creatives.map(asset => <div key={asset.asset_id}>
        <button className="text-button" onClick={() => visitAsset(asset.asset_id)}>{asset.name}<ArrowRight size={13} /></button>
        <small>投放 {asset.lifetime} 天 · 曝光占比 {pct(asset.share)} · CTR {pct(asset.current_ctr)} · 估算点击缺口 {asset.lost_clicks ?? "—"}</small>
        <button className="text-button subtle" onClick={() => reveal(asset.raw_id)}>原始行</button>
      </div>)}</div>}
    {!!evidence.sop_ids?.length && <div className="tag-row">{evidence.sop_ids.map(id => <Badge key={id}>{id}</Badge>)}</div>}
  </article>;
}

export function DiagnosisDrawer({ alert, saved, scope, onClose }: {
  alert?: Alert; saved?: string; scope: Scope; onClose: () => void;
}) {
  const { refresh, notify, boot } = useWorkspace();
  const navigate = useNavigate();
  const [diagnosis, setDiagnosis] = useState<Diagnosis>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [raw, setRaw] = useState<Raw>();
  const rawView = useRef<HTMLDivElement>(null);
  const [rawError, setRawError] = useState("");
  const [selected, setSelected] = useState<Action>();
  const [owner, setOwner] = useState<Role>("投手");
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<string[]>([]);
  const current = diagnosis?.alert || alert;

  async function run(force = false) {
    setBusy(true); setError("");
    try {
      if (saved) setDiagnosis(await api<Diagnosis>("/api/diagnoses/" + saved));
      else if (alert) setDiagnosis(await submit<Diagnosis>(query("/api/alerts/" + encodeURIComponent(alert.key) + "/diagnosis", scope), { force }));
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  useEffect(() => { void run(); }, []);
  useEffect(() => { if (raw) rawView.current?.scrollIntoView({ block: "nearest" }); }, [raw]);
  async function showRaw(id: number) {
    setRawError("");
    try { setRaw(await api<Raw>(query("/api/raw/" + id, { ...scope, dataset: diagnosis?.dataset || scope.dataset }))); }
    catch (failure) { setRawError((failure as Error).message); }
  }
  async function confirm() {
    if (!diagnosis || !selected) return;
    setCreating(true); setError("");
    try {
      await submit("/api/tasks", { diagnosis_id: diagnosis.id, suggestion_id: selected.id, owner });
      setCreated(ids => [...ids, selected.id]); setSelected(undefined); await refresh();
      notify("已创建优化任务。");
    } catch (failure) { setError((failure as Error).message); }
    finally { setCreating(false); }
  }
  function visitAsset(id: number) {
    onClose();
    navigate("/creatives?asset=" + id);
  }
  return <Modal title="AI 异常诊断" onClose={onClose} drawer>
    <div className="drawer-body">
      {current && <div className="diagnosis-focus">
        <div className="diagnosis-focus-top"><span className="diagnosis-icon"><Sparkles size={19} /></span>
          <AlertChip alert={current} /></div>
        <h3>{current.title}</h3><p>{current.campaign_name} · {current.day}</p>
        {current.metric !== "freshness" && current.metric !== "zero_orders" && <div className="focus-numbers">
          <div><span>当前</span><strong>{format(current.metric, current.current)}</strong></div>
          <div><span>七日基线</span><strong>{format(current.metric, current.baseline)}</strong></div>
          <div><span>变化</span><strong className="text-danger">{pct(current.change, true)}</strong></div>
        </div>}
      </div>}
      {busy ? <State loading /> : !diagnosis ? <State error={error} retry={() => run()} /> : <>
        <div className="diagnosis-mode"><Badge tone={diagnosis.mode === "model" ? "purple" : "neutral"}>
          {diagnosis.mode === "model" ? <><Sparkles size={13} />模型诊断 · {diagnosis.model}</> : <><GitBranch size={13} />规则诊断</>}
        </Badge>
          {diagnosis.mode === "rules" && <small>{diagnosis.fallback === "quota" ? "本日模型额度已用完" :
            diagnosis.fallback === "provider_error" ? "模型服务暂不可用" : "当前环境使用本地分析工具"}</small>}
          {boot.model_configured && !saved && <button className="text-button" onClick={() => run(true)}><RefreshCw size={14} />再分析</button>}
        </div>
        <section className="drawer-section"><h3><Activity size={17} />数据证据</h3>
          {diagnosis.facts.map(evidence => <EvidenceCard key={evidence.id} evidence={evidence} reveal={showRaw} visitAsset={visitAsset} />)}
          {rawError && <div className="inline-error" role="alert">{rawError}</div>}
          {raw && <div className="raw-view" ref={rawView}>
            <div className="evidence-head"><Database size={16} /><strong>原始报表 · 第 {raw.line} 行</strong>
              <button className="text-button" onClick={() => setRaw(undefined)}>收起</button></div>
            <p className="muted">{PLATFORM[raw.platform]} · {raw.name}</p>
            <dl>{Object.entries(raw.payload).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || "—"}</dd></div>)}</dl>
          </div>}
        </section>
        <section className="drawer-section"><h3><CircleAlert size={17} />可能原因与待核实事项</h3>
          {diagnosis.hypotheses.map(item => <article key={item.id} className="hypothesis">
            <strong>{item.title}</strong><div className="tag-row">{item.evidence.map(id => <Badge key={id}>{id}</Badge>)}</div><p>{item.check}</p>
          </article>)}
        </section>
        <section className="drawer-section"><h3><ClipboardPlus size={17} />行动建议</h3>
          {diagnosis.actions.map(action => <article className="action-card" key={action.id}>
            <div><strong>{action.title}</strong><small>{action.owner} · {METRICS[action.metric].label} · {action.sop_id}</small></div>
            <Button variant="primary" disabled={created.includes(action.id)} onClick={() => { setSelected(action); setOwner(action.owner); }}>
              {created.includes(action.id) ? <><Check size={15} />已创建</> : "创建任务"}
            </Button>
          </article>)}
          {selected && <div className="task-confirm">
            <strong>{selected.title}</strong>
            <label>负责人<Select value={owner} onChange={event => setOwner(event.target.value as Role)}>{["投手", "编导", "项目负责人"].map(role => <option key={role}>{role}</option>)}</Select></label>
            <div className="control-row"><Button onClick={() => setSelected(undefined)}>取消</Button>
              <Button variant="primary" busy={creating} onClick={confirm}>确认创建</Button></div>
          </div>}
          {created.length > 0 && <button className="text-button" onClick={() => { onClose(); navigate("/strategy"); }}>前往策略任务 <ArrowRight size={15} /></button>}
          {error && <div className="inline-error" role="alert">{error}</div>}
        </section>
        <section className="drawer-section"><h3><BookOpen size={17} />关联 SOP</h3>
          {diagnosis.sops.map(sop => <details className="sop-disclosure" key={sop.id}>
            <summary><strong>{sop.title}</strong><Badge>{sop.id} v{sop.version}</Badge><ChevronDown size={14} /></summary>
            <ol className="quiet-list">{sop.steps.map(step => <li key={step}>{step}</li>)}</ol>
          </details>)}
        </section>
        <details className="trace">
          <summary><Code2 size={17} /><strong>工具调用记录</strong><Badge>{diagnosis.trace.length}</Badge><ChevronDown size={14} /></summary>
          {diagnosis.trace.map((call, index) => <div className="trace-item" key={call.tool + index}>
            <code>{call.tool}</code><small>{call.caller === "model" ? "模型调用" : "工作流调用"} · {call.elapsed_ms} ms</small>
          </div>)}
        </details>
      </>}
    </div>
  </Modal>;
}
