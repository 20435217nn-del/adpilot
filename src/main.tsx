import "@fontsource-variable/inter";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  Activity, Bell, ChevronDown, ChevronRight, CircleHelp, Database,
  LayoutDashboard, Play, Radio, ScanLine, ShieldCheck, Sparkles,
  Target, Workflow, CheckCircle2, AlertCircle,
} from "lucide-react";
import { api, ORIGIN, query, type Alert, type Bootstrap, type Filters, type Scope } from "./data";
import { Badge, Button, Modal, State } from "./ui";
import { WorkspaceContext, useWorkspace } from "./workspace";
import { Dashboard } from "./overview";
import { AlertPage, DiagnosisDrawer } from "./diagnostics";
import { CreativePage } from "./creatives";
import { StrategyPage } from "./strategy";
import { SourcesPage } from "./sources";
import "./styles.css";

const links = [
  { to: "/", title: "投放总览", icon: LayoutDashboard },
  { to: "/alerts", title: "异常中心", icon: Bell },
  { to: "/creatives", title: "素材中心", icon: ScanLine },
  { to: "/strategy", title: "策略任务", icon: Workflow },
  { to: "/sources", title: "数据接入", icon: Database },
];

function defaultScope(boot: Bootstrap, filters: Filters): Scope {
  if (filters.dataset === boot.live_dataset) return { dataset: filters.dataset };
  const selected = boot.datasets.find(item => item.id === filters.dataset);
  const main = filters.accounts.find(account => account.external_id === "QC-A");
  return {
    dataset: filters.dataset, project: filters.projects.length === 1 ? filters.projects[0].id : undefined,
    platform: selected?.channel === "mock_api" ? "qianchuan" :
      filters.accounts.length ? filters.accounts[0].platform : undefined,
    account: selected?.channel === "mock_api" ? main?.id : undefined,
  };
}

function readScope(boot: Bootstrap): Scope | null {
  try {
    const stored = JSON.parse(sessionStorage.getItem("adpilot-filters") || "null") as Scope | null;
    return stored && boot.datasets.some(item => item.id === stored.dataset) ? stored : null;
  } catch { return null; }
}

function Shell() {
  const { boot, dataset, changeDataset } = useWorkspace();
  const location = useLocation();
  const [guide, setGuide] = useState(false);
  const active = links.find(link => link.to === location.pathname)?.title || "投放总览";
  return <div className="shell">
    <a className="skip-link" href="#main">跳到主要内容</a>
    <aside className="sidebar">
      <NavLink to="/" className="brand" aria-label="AdPilot 投放总览">
        <span className="brand-icon"><Target size={23} strokeWidth={2.15} /></span>
        <span className="brand-word"><strong>AdPilot</strong><small>广告投放工作台</small></span>
      </NavLink>
      <div className="side-section">工作空间</div>
      <nav className="side-nav" aria-label="主导航">
        {links.map(({ to, title, icon: Icon }) => <NavLink key={to} to={to} end={to === "/"} aria-label={title} title={title}
          className={({ isActive }) => "nav-item" + (isActive ? " nav-active" : "")}>
          <Icon size={19} strokeWidth={1.8} /><span>{title}</span>
        </NavLink>)}
      </nav>
      <div className="sidebar-bottom">
        <button className="nav-item guide-link" onClick={() => setGuide(true)}><CircleHelp size={18} /><span>试用指南</span><ChevronRight size={14} /></button>
        <div className="workspace-choice">
          <span className="avatar"><Activity size={18} /></span>
          <div className="workspace-info"><strong>演示工作区</strong>
            <select aria-label="数据集" data-testid="dataset-selector" value={dataset.id}
              onChange={event => { void changeDataset(event.target.value); }}>
              {boot.datasets.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </div>
          <ChevronDown size={13} className="workspace-arrow" />
        </div>
      </div>
    </aside>
    <div className="body">
      <header className="topbar">
        <div className="breadcrumb"><span>工作台</span><ChevronRight size={13} /><strong>{active}</strong></div>
        <div className="top-right"><Badge tone="purple"><Radio size={13} />{ORIGIN[dataset.origin]}</Badge>
          <span className="topline" /><button className="icon-button top-help" title="试用指南" aria-label="试用指南" onClick={() => setGuide(true)}><CircleHelp size={18} /></button>
          <div className="avatar visitor" title="免登录试用">AP</div>
        </div>
      </header>
      <main id="main" className="main">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/alerts" element={<AlertPage />} />
          <Route path="/creatives" element={<CreativePage />} />
          <Route path="/strategy" element={<StrategyPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="*" element={<State empty="页面不存在，请从导航进入工作台。" />} />
        </Routes>
      </main>
    </div>
    {guide && <Modal title="试用指南" onClose={() => setGuide(false)}>
      <div className="dialog-body">
        <p>用沐序个护的模拟投放走完一次 CPA 异常排查。</p>
        <ol className="steps-list">
          <li><Bell size={18} />在投放总览打开「短视频放量」的最新 CPA 异常。</li>
          <li><Sparkles size={18} />核对素材 CTR、点击缺口及原始报表行，创建优化任务。</li>
          <li><Workflow size={18} />在策略任务记录执行，推进回放后复查前后三日的指标。</li>
        </ol>
        <Badge tone="neutral"><ShieldCheck size={14} />试用数据按会话保存 24 小时</Badge>
      </div>
      <div className="dialog-footer"><Button variant="primary" onClick={() => setGuide(false)}><Play size={14} />返回工作台</Button></div>
    </Modal>}
  </div>;
}

function App() {
  const [boot, setBoot] = useState<Bootstrap | null>(null);
  const [filters, setFilters] = useState<Filters | null>(null);
  const [scope, setScope] = useState<Scope | null>(null);
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; danger: boolean } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const [drawer, setDrawer] = useState<{ alert?: Alert; saved?: string; scope: Scope } | null>(null);
  const navigate = useNavigate();

  async function initialize() {
    setError(null);
    try {
      const meta = await api<Bootstrap>("/api/bootstrap");
      const cached = readScope(meta);
      const dimensions = await api<Filters>(query("/api/filters", { dataset: cached?.dataset || meta.default_dataset }));
      setBoot(meta); setFilters(dimensions); setScope(cached || defaultScope(meta, dimensions));
    } catch (failure) { setError((failure as Error).message); }
  }
  useEffect(() => { void initialize(); }, []);
  useEffect(() => { if (scope) sessionStorage.setItem("adpilot-filters", JSON.stringify(scope)); }, [scope]);

  function notify(message: string, danger = false) {
    setToast({ message, danger });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), 4500);
  }
  async function refresh() {
    const meta = await api<Bootstrap>("/api/bootstrap");
    setBoot(meta); setVersion(current => current + 1);
  }
  async function changeDataset(id: string) {
    if (!boot) return;
    try {
      const dimensions = await api<Filters>(query("/api/filters", { dataset: id }));
      setScope(defaultScope(boot, dimensions)); setFilters(dimensions); setDrawer(null);
      navigate(window.location.pathname, { replace: true });
    } catch (failure) { notify((failure as Error).message, true); }
  }
  if (!boot || !scope || !filters) return <div className="startup"><div className="brand-icon"><Target size={26} /></div>
    <State error={error} loading={!error} retry={initialize} /></div>;
  const dataset = boot.datasets.find(item => item.id === scope.dataset) || boot.datasets[0];
  return <WorkspaceContext.Provider value={{
    boot, scope, dataset, filters, version, refresh, changeDataset, notify,
    updateScope: update => setScope(current => current ? { ...current, ...update } : current),
    openDiagnosis: (alert, context) => setDrawer({ alert, scope: context || scope }),
    openSaved: saved => setDrawer({ saved, scope }),
  }}>
    <Shell />
    {drawer && <DiagnosisDrawer key={drawer.saved || drawer.alert?.key} {...drawer} onClose={() => setDrawer(null)} />}
    {toast && <div className={"toast" + (toast.danger ? " toast-error" : "")} role={toast.danger ? "alert" : "status"}>
      {toast.danger ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}{toast.message}
    </div>}
  </WorkspaceContext.Provider>;
}

createRoot(document.getElementById("root")!).render(<BrowserRouter><App /></BrowserRouter>);
