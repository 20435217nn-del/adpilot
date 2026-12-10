import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDownToLine, ArrowRight, Check, CircleAlert, Clock3, Database, FileSpreadsheet, RefreshCw, UploadCloud } from "lucide-react";
import { api, count, localTime, PLATFORM, query, submit, useRead, type Platform, type Preview, type Sources } from "./data";
import { Badge, Button, PageTitle, PanelTitle, Select, State } from "./ui";
import { ReplayButton } from "./strategy";
import { useWorkspace } from "./workspace";

function CsvImport() {
  const { refresh, changeDataset, notify } = useWorkspace();
  const [platform, setPlatform] = useState<Platform>("qianchuan");
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<{ accepted_rows: number; duplicate: boolean }>();
  const [dragging, setDragging] = useState(false);
  function selectFile(next: File | undefined) {
    if (!next) return;
    if (!next.name.toLowerCase().endsWith(".csv") || next.size > 2 * 1024 * 1024) {
      setError("请选择 2 MB 以内的 CSV 文件。"); return;
    }
    setFile(next); setPreview(undefined); setMapping({}); setDone(undefined); setError(""); setDirty(false);
  }
  async function check(selected = file, explicit?: Record<string, string>) {
    if (!selected) return;
    setBusy(true); setError(""); setDone(undefined);
    try {
      const body = new FormData();
      body.set("file", selected); body.set("platform", platform);
      if (explicit) body.set("mapping", JSON.stringify(explicit));
      const result = await api<Preview>("/api/imports/preview", { method: "POST", body });
      setPreview(result); setMapping(result.mapping); setDirty(false);
      await refresh();
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  async function useSample() {
    setBusy(true); setError("");
    try {
      const response = await fetch("/api/sources/sample/" + platform);
      if (!response.ok) throw new Error("暂时无法读取样例文件。");
      const sample = new File([await response.blob()], platform + "-sample.csv", { type: "text/csv" });
      selectFile(sample);
      await check(sample);
    } catch (failure) { setError((failure as Error).message); setBusy(false); }
  }
  async function commit() {
    if (!preview || dirty) return;
    setBusy(true); setError("");
    try {
      const result = await submit<{ dataset_id: string; accepted_rows: number; duplicate: boolean }>("/api/imports/" + preview.id + "/commit");
      setDone(result); await refresh(); await changeDataset(result.dataset_id);
      notify(result.duplicate ? "该报表已导入，已切换到现有数据集。" : "导入完成，已切换到新的数据集。");
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="panel import-panel">
    <PanelTitle title="CSV 导入" detail="支持 UTF-8 和 GB18030，最多 2 MB 或 10,000 行">
      <a className="btn" href={"/api/sources/sample/" + platform}><ArrowDownToLine size={15} />下载样例</a>
    </PanelTitle>
    <div className="import-body">
      <div className="control-row">
        <label className="inline-label">报表平台<Select aria-label="CSV 报表平台" value={platform} onChange={event => {
          setPlatform(event.target.value as Platform); setPreview(undefined); setMapping({}); setDone(undefined);
        }}>{Object.entries(PLATFORM).map(([id, label]) => <option value={id} key={id}>{label}</option>)}</Select></label>
        <Button variant="ghost" busy={busy} onClick={useSample}>试用样例报表</Button>
      </div>
      <div className={"upload-zone" + (dragging ? " upload-active" : "")} onDragOver={event => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)} onDrop={event => { event.preventDefault(); setDragging(false); selectFile(event.dataTransfer.files[0]); }}>
        <span className="upload-icon"><UploadCloud size={24} /></span>
        <strong>{file?.name || "拖入 CSV 文件，或点击选择"}</strong>
        <small>{file ? count(file.size) + " 字节" : "请使用模拟报表或自有测试数据"}</small>
        <label className="btn file-label">选择 CSV<input type="file" accept=".csv,text/csv" aria-label="选择 CSV 文件"
          onChange={event => selectFile(event.target.files?.[0])} /></label>
      </div>
      {file && <div className="control-row"><Button busy={busy} onClick={() => check(file, preview ? mapping : undefined)}>
        <FileSpreadsheet size={16} />{preview ? "重新预检" : "开始预检"}</Button></div>}
      {preview && !done && <div className="preview">
        <div className="preview-heading"><h3>字段映射与预检</h3><Badge tone={preview.error_count ? "red" : "green"}>
          {preview.error_count ? preview.error_count + " 个错误" : "预检通过"}</Badge></div>
        <p>识别 {count(preview.row_count)} 行 · 有效 {count(preview.accepted_rows)} 行 · 重复 {count(preview.duplicate_rows)} 行</p>
        <div className="mapping-grid">{preview.fields.map(field => <label key={field.key}>{field.label}{field.required && <span className="text-danger"> *</span>}
          <Select aria-label={field.label + "对应列"} value={mapping[field.key] || ""} onChange={event => {
            setMapping(current => ({ ...current, [field.key]: event.target.value })); setDirty(true);
          }}><option value="">未映射</option>{preview.headers.map(header => <option key={header}>{header}</option>)}</Select>
        </label>)}</div>
        {!!preview.sample.length && <details className="csv-example"><summary>查看原始行样例</summary>
          <div className="table-scroll"><table className="data-table"><thead><tr>{preview.headers.map(header => <th key={header}>{header}</th>)}</tr></thead>
            <tbody>{preview.sample.map((item, index) => <tr key={index}>{preview.headers.map(header => <td key={header}>{item[header]}</td>)}</tr>)}</tbody></table></div>
        </details>}
        {!!preview.errors.length && <ul className="import-errors">{preview.errors.map((item, index) =>
          <li key={index}><CircleAlert size={15} />第 {item.line} 行 · {item.message}</li>)}</ul>}
        <div className="control-row">
          <Button variant="primary" busy={busy} disabled={dirty || !!preview.error_count} onClick={commit}><Check size={16} />确认入库</Button>
          {dirty && <small className="muted">映射已更改，请重新预检。</small>}
        </div>
      </div>}
      {done && <div className="success-box"><Check size={18} /><span>{done.duplicate ? "已使用相同内容的现有数据集。" :
        "已写入 " + count(done.accepted_rows) + " 行投放事实。"}</span>
        <Link className="text-button" to="/">查看导入后的看板 <ArrowRight size={14} /></Link>
      </div>}
      {error && <div className="inline-error" role="alert">{error}</div>}
    </div>
  </section>;
}

export function SourcesPage() {
  const { scope, dataset, version, refresh, notify, boot } = useWorkspace();
  const data = useRead<Sources>(query("/api/sources", scope), version);
  const [busy, setBusy] = useState(false);
  async function sync() {
    setBusy(true);
    try {
      const result = await submit<{ duplicate: boolean; rows: number }>("/api/sources/sync");
      await refresh();
      notify(result.duplicate ? "千川与聚光的演示报表已同步到当前版本。" : "模拟报表已同步。");
    } catch (failure) { notify((failure as Error).message, true); }
    finally { setBusy(false); }
  }
  return <>
    <PageTitle title="数据接入" detail="管理报表来源、到数进度与导入校验">
      <ReplayButton variant="primary" />
    </PageTitle>
    <div className="source-cards">{Object.entries(PLATFORM).map(([id, label]) => <section className="panel source-card" key={id}>
      <span className={"kpi-icon " + (id === "qianchuan" ? "kpi-violet" : "kpi-orange")}><Database size={18} /></span>
      <div><h2>{label}</h2><p>{id === "qianchuan" ? "支付订单与归因支付金额" : "种草互动与流量指标"}</p></div>
      <Badge tone="purple">Mock API</Badge>
    </section>)}</div>
    <section className="panel sync-panel">
      <div className="sync-copy"><Clock3 size={20} /><div><strong>{dataset.name}</strong>
        <small>统计至 {data.data?.watermark || dataset.watermark}{data.data?.last_run && " · 最近同步 " + localTime(data.data.last_run.finished_at)}</small></div></div>
      {dataset.id === boot.default_dataset ? <Button busy={busy} onClick={sync}><RefreshCw size={16} />同步模拟报表</Button> :
        <Badge tone="neutral">{dataset.channel === "csv" ? "CSV 批次" : "每日调度"}</Badge>}
    </section>
    <CsvImport />
    <section className="panel batch-panel">
      <PanelTitle title="接入批次" detail="查看当前数据和本会话的预检、导入记录" />
      {!data.data ? <State error={data.error} retry={data.retry} loading={!data.error} /> :
        !data.data.batches.length ? <State empty="暂无导入批次。" /> : <div className="table-scroll"><table className="data-table">
          <thead><tr><th>批次</th><th>平台</th><th>方式</th><th>有效行</th><th>重复行</th><th>时间</th><th>状态</th></tr></thead>
          <tbody>{data.data.batches.map(batch => <tr key={batch.id}>
            <td><strong>{batch.name}</strong><small>{batch.id.slice(0, 8)}</small></td><td>{PLATFORM[batch.platform]}</td>
            <td>{batch.channel === "csv" ? "CSV" : "Mock API"}</td><td className="tabular">{count(batch.accepted_rows)}</td>
            <td className="tabular">{count(batch.duplicate_rows)}</td><td>{localTime(batch.created_at)}</td>
            <td><Badge tone={batch.status === "committed" ? "green" : batch.status === "invalid" ? "red" : "neutral"}>
              {batch.status === "committed" ? "已入库" : batch.status === "invalid" ? "预检失败" : "待确认"}</Badge></td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </>;
}
