import { useRef, useState } from "react";
import { CalendarDays, ChevronDown, FolderOpen } from "lucide-react";
import { dayShift, PLATFORM, shortDay, type Platform } from "./data";
import { Button, Select } from "./ui";
import { useWorkspace } from "./workspace";

function DateControl() {
  const { scope, dataset, updateScope } = useWorkspace();
  const latest = dataset.watermark;
  const end = scope.end || latest;
  const start = scope.start || dayShift(end, -13);
  const [from, setFrom] = useState(start);
  const [through, setThrough] = useState(end);
  const details = useRef<HTMLDetailsElement>(null);
  function apply(nextStart?: string, nextEnd?: string) {
    updateScope({ start: nextStart, end: nextEnd });
    if (details.current) details.current.open = false;
  }
  return <details className="date-control" ref={details}>
    <summary className="btn"><CalendarDays size={16} /><span>{shortDay(start)} – {shortDay(end)}</span><ChevronDown size={14} /></summary>
    <div className="date-popover">
      <div className="quick-dates">{[7, 14, 30, 60].map(n =>
        <Button key={n} variant="ghost" onClick={() => apply(n === 14 ? undefined : dayShift(latest, 1 - n), n === 14 ? undefined : latest)}>近 {n} 天</Button>)}</div>
      <label>开始日期<input type="date" value={from} max={through || latest} onChange={event => setFrom(event.target.value)} /></label>
      <label>结束日期<input type="date" value={through} min={from} onChange={event => setThrough(event.target.value)} /></label>
      <Button variant="primary" onClick={() => apply(from, through)} disabled={!from || !through || through < from}>应用日期</Button>
    </div>
  </details>;
}

export function Toolbar({ right }: { right?: React.ReactNode }) {
  const { scope, filters, dataset, updateScope } = useWorkspace();
  const accounts = filters.accounts.filter(account => !scope.platform || scope.platform === account.platform);
  return <div className="toolbar">
    <div className="toolbar-filters">
      <Select aria-label="项目" value={scope.project || ""} onChange={event => updateScope({ project: Number(event.target.value) || undefined })}
        icon={<FolderOpen size={15} />}>
        <option value="">全部项目</option>{filters.projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
      </Select>
      <Select aria-label="平台" value={scope.platform || ""} onChange={event => updateScope({ platform: (event.target.value || undefined) as Platform | undefined, account: undefined })}>
        <option value="">全部平台</option>{Object.entries(PLATFORM).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
      </Select>
      <Select aria-label="账户" value={scope.account || ""} onChange={event => updateScope({ account: Number(event.target.value) || undefined })}>
        <option value="">全部账户</option>{accounts.map(account => <option key={account.id} value={account.id}>{account.name}</option>)}
      </Select>
      <DateControl key={String(scope.start) + String(scope.end) + dataset.watermark} />
    </div>
    {right}
  </div>;
}
