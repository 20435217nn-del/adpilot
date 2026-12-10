import { useEffect, useRef, type ReactNode } from "react";
import { AlertCircle, ArrowDownRight, ArrowUpRight, ChevronDown, CircleHelp, Inbox, LoaderCircle, X } from "lucide-react";
import { format, pct, STATES, type Measure, type MetricKey } from "./data";

export function Button({ children, variant = "", busy = false, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> &
  { variant?: "primary" | "ghost" | "danger" | ""; busy?: boolean }) {
  return <button {...props} className={["btn", variant && "btn-" + variant, props.className].filter(Boolean).join(" ")}
    disabled={props.disabled || busy}>{busy && <LoaderCircle size={15} className="spin" />} {children}</button>;
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: string }) {
  return <span className={"badge badge-" + tone}>{children}</span>;
}

export function PanelTitle({ title, detail, children }: { title: string; detail?: string; children?: ReactNode }) {
  return <div className="panel-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{children}</div>;
}

export function PageTitle({ title, detail, children }: { title: string; detail?: ReactNode; children?: ReactNode }) {
  return <div className="page-title"><div><h1>{title}</h1>{detail && <div className="page-detail">{detail}</div>}</div>
    {children && <div className="page-actions">{children}</div>}</div>;
}

export function State({ error, retry, empty, loading = false }: { error?: string | null; retry?: () => void; empty?: string; loading?: boolean }) {
  return <div className={"state" + (error ? " state-error" : "")} role={error ? "alert" : "status"}>
    {error ? <AlertCircle size={20} /> : loading ? <LoaderCircle size={20} className="spin" /> : <Inbox size={22} />}
    <span>{error || (loading ? "读取工作区数据…" : empty || "当前筛选没有数据。")}</span>
    {error && retry && <Button onClick={retry}>重试</Button>}
  </div>;
}

export function Select({ children, icon, ...props }: React.SelectHTMLAttributes<HTMLSelectElement> & { icon?: ReactNode }) {
  return <div className={"select-wrap" + (icon ? " select-icon" : "")}>
    {icon && <span className="control-icon">{icon}</span>}
    <select {...props}>{children}</select><ChevronDown size={14} className="select-arrow" aria-hidden />
  </div>;
}

export function Delta({ change, metric, small = false }: { change: number | null | undefined; metric: MetricKey; small?: boolean }) {
  if (change == null) return <span className="delta delta-flat">—</span>;
  const lowerBetter = metric === "cpa" || metric === "cpc" || metric === "cpm";
  const color = metric === "spend" || change === 0 ? "flat" : (change < 0) === lowerBetter ? "good" : "bad";
  return <span className={"delta delta-" + color + (small ? " delta-small" : "")}>
    {change > 0 ? <ArrowUpRight size={13} /> : change < 0 ? <ArrowDownRight size={13} /> : null}{pct(change, true)}
  </span>;
}

export function Value({ metric, measure, compact = false }: { metric: MetricKey; measure?: Measure; compact?: boolean }) {
  const status = measure && STATES[measure.state];
  return <span className="tabular" title={status || undefined}>
    {format(metric, measure?.value, compact)}
    {status === "待到齐" && <span className="pending-dot" aria-label={status} />}
  </span>;
}

export function HelpTip({ children }: { children: string }) {
  return <span className="help-tip" title={children} aria-label={children}><CircleHelp size={14} /></span>;
}

export function Modal({ title, onClose, children, drawer = false }: {
  title: string; onClose: () => void; children: ReactNode; drawer?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => { if (dialog?.open) dialog.close(); };
  }, []);
  return <dialog ref={ref} className={drawer ? "drawer" : "modal"} onCancel={event => { event.preventDefault(); onClose(); }}
    aria-label={title} onClick={event => { if (event.target === ref.current) onClose(); }}>
    <div className="dialog-inner">
      <header className="dialog-heading"><h2>{title}</h2>
        <button className="icon-button" aria-label="关闭" onClick={onClose}><X size={18} /></button>
      </header>
      {children}
    </div>
  </dialog>;
}
