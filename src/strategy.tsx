import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, BookOpen, Check, ClipboardCheck, ClipboardList, GitBranch, Play, Search } from "lucide-react";
import { dayShift, format, METRICS, pct, query, shortDay, submit, useRead, type Sop, type Task } from "./data";
import { Badge, Button, Modal, PageTitle, PanelTitle, State } from "./ui";
import { Toolbar } from "./toolbar";
import { useWorkspace } from "./workspace";

const statusLabels = { open: "待执行", in_progress: "执行中", review: "待复查", closed: "已复查" };
const statusTones = { open: "neutral", in_progress: "blue", review: "amber", closed: "green" };

function Sops() {
  const [term, setTerm] = useState("");
  const result = useRead<Sop[]>(query("/api/sop", { q: term }));
  return <section className="panel sop-panel">
    <PanelTitle title="投放与创意 SOP" detail="按关键词检索排查步骤与建议">
      <label className="search-field"><Search size={16} /><input aria-label="检索 SOP" placeholder="如：素材疲劳、预算、延迟" value={term} onChange={event => setTerm(event.target.value)} /></label>
    </PanelTitle>
    {!result.data ? <State error={result.error} retry={result.retry} loading={!result.error} /> : !result.data.length ? <State empty="没有匹配的 SOP。" /> :
      <div className="sop-list">{result.data.map(sop => <article className="sop-card" key={sop.id}>
        <div className="evidence-head"><span className="kpi-icon kpi-violet"><BookOpen size={16} /></span><strong>{sop.title}</strong></div>
        <div className="tag-row"><Badge tone="purple">{sop.id} · v{sop.version}</Badge><Badge>{sop.role}</Badge></div>
        <ol>{sop.steps.map(step => <li key={step}>{step}</li>)}</ol>
      </article>)}</div>}
  </section>;
}

export function ReplayButton({ variant = "" }: { variant?: "" | "primary" | "ghost" }) {
  const { boot, dataset, refresh, notify } = useWorkspace();
  const [busy, setBusy] = useState(false);
  if (dataset.id !== boot.default_dataset) return null;
  async function advance() {
    setBusy(true);
    try {
      const result = await submit<{ day: string; duplicate: boolean }>("/api/replay/advance");
      await refresh();
      notify(result.duplicate ? "案例已推进至 " + result.day : "转化数据已回补，案例推进至 " + result.day + "。");
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  return <Button variant={variant} busy={busy} disabled={boot.replay_step > 0} onClick={advance}>
    {boot.replay_step > 0 ? <Check size={16} /> : <Play size={15} />}{boot.replay_step > 0 ? "回放已推进" : "推进回放 3 天"}
  </Button>;
}

function TaskCard({ task, change, showEvidence }: {
  task: Task; change: (task: Task, operation: string) => void; showEvidence: (id: string) => void;
}) {
  const result = task.evaluation;
  return <article className="panel task-card">
    <div className="task-head"><div className="task-mark"><ClipboardList size={18} /></div>
      <div className="task-main"><h3>{task.title}</h3><p>{task.campaign_name}</p></div>
      <Badge tone={statusTones[task.status]}>{statusLabels[task.status]}</Badge></div>
    <div className="task-meta"><span>负责人 <strong>{task.owner_role}</strong></span><span>观察 <strong>{METRICS[task.metric].label}</strong></span>
      {task.action_day && <span>执行日 <strong>{task.action_day}</strong></span>}</div>
    {task.note && <p className="task-note">{task.note}</p>}
    {result && <div className="task-evaluation">
      {result.ready ? <>
        <div><span>行动前 · {result.before_days.map(shortDay).join("、")}</span><strong>{format(task.metric, result.before)}</strong></div>
        <ArrowRight size={17} /><div><span>行动后 · {result.after_days.map(shortDay).join("、")}</span><strong>{format(task.metric, result.after)}</strong></div>
        <Badge tone="purple">{pct(result.change, true)}</Badge>
      </> : <><GitBranch size={17} /><span>待到齐 · 行动前 {result.before_days.length}/3 天，行动后 {result.after_days.length}/3 天</span></>}
    </div>}
    <div className="task-footer">
      <Button variant="ghost" onClick={() => showEvidence(task.diagnosis_id)}>查看诊断 <ArrowRight size={14} /></Button>
      <div className="control-row">
        {task.status === "open" && <Button onClick={() => change(task, "start")}>开始执行</Button>}
        {(task.status === "open" || task.status === "in_progress") && <Button variant="primary" onClick={() => change(task, "execute")}>记录已执行</Button>}
        {task.status === "review" && <Button variant="primary" disabled={!result?.ready} onClick={() => change(task, "review")}><ClipboardCheck size={16} />完成复查</Button>}
        {task.status === "closed" && <Button onClick={() => change(task, "note")}>更新备注</Button>}
      </div>
    </div>
  </article>;
}

function TaskEdit({ task, operation, close }: { task: Task; operation: string; close: () => void }) {
  const { refresh, notify } = useWorkspace();
  const [date, setDate] = useState(task.action_day || dayShift(task.alert_day, 1));
  const [note, setNote] = useState(task.note || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const title = { start: "开始执行", execute: "记录已执行", note: "更新任务备注", review: "完成复查" }[operation] || "更新任务";
  async function save() {
    setBusy(true); setError("");
    try {
      await submit("/api/tasks/" + task.id, { operation, action_day: operation === "execute" ? date : undefined, note }, "PATCH");
      await refresh();
      notify(operation === "review" ? "前后三日的复查结果已保存。" : "任务已更新。");
      close();
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <Modal title={title} onClose={close}>
    <div className="dialog-body">
      <strong>{task.title}</strong>
      {operation === "execute" && <label>执行日期<input aria-label="任务执行日期" type="date" min={task.alert_day} value={date} onChange={event => setDate(event.target.value)} />
        <small>执行日计入行动后的第一个统计日。</small></label>}
      <label>处理记录<textarea value={note} maxLength={1000} rows={4}
        onChange={event => setNote(event.target.value)} placeholder="记录执行动作、核实结果或影响其他指标的操作…" /></label>
      {error && <div className="inline-error" role="alert">{error}</div>}
    </div>
    <div className="dialog-footer"><Button onClick={close}>取消</Button><Button variant="primary" busy={busy}
      disabled={operation === "execute" && !date} onClick={save}>{title === "完成复查" ? "保存复查结果" : "保存记录"}</Button></div>
  </Modal>;
}

export function StrategyPage() {
  const { version, scope, openSaved } = useWorkspace();
  const [tab, setTab] = useState<"tasks" | "sop">("tasks");
  const [type, setType] = useState<"all" | Task["status"]>("all");
  const [editing, setEditing] = useState<{ task: Task; operation: string }>();
  const data = useRead<Task[]>(query("/api/tasks", scope), version);
  const tasks = data.data?.filter(task => type === "all" || task.status === type) || [];
  return <>
    <PageTitle title="策略任务" detail="跟进优化行动与效果复查">
      {tab === "tasks" && <ReplayButton />}
    </PageTitle>
    <div className="tabs navigation-tabs" aria-label="策略任务视图">
      <button aria-pressed={tab === "tasks"} onClick={() => setTab("tasks")}><ClipboardList size={16} />任务看板</button>
      <button aria-pressed={tab === "sop"} onClick={() => setTab("sop")}><BookOpen size={16} />策略与 SOP</button>
    </div>
    {tab === "sop" ? <Sops /> : <>
      <Toolbar />
      <div className="task-filters">
        <Button variant={type === "all" ? "primary" : "ghost"} onClick={() => setType("all")}>全部任务 {data.data?.length ?? 0}</Button>
        {Object.entries(statusLabels).map(([status, label]) => <Button key={status} variant={type === status ? "primary" : "ghost"}
          onClick={() => setType(status as Task["status"])}>{label}</Button>)}
      </div>
      {!data.data ? <State error={data.error} retry={data.retry} loading={!data.error} /> :
        !tasks.length ? <section className="panel empty-task"><State empty="当前范围没有任务。可从诊断结果确认一条行动建议。" />
          <Link className="btn" to="/alerts">前往异常中心<ArrowRight size={16} /></Link></section> :
          <div className="tasks-grid">{tasks.map(task => <TaskCard key={task.id} task={task} showEvidence={openSaved}
            change={(task, operation) => setEditing({ task, operation })} />)}</div>}
    </>}
    {editing && <TaskEdit {...editing} close={() => setEditing(undefined)} />}
  </>;
}
