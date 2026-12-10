import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRight, BarChart3, FileText, Film, Image, Layers3, Search, Sparkles, Upload,
} from "lucide-react";
import {
  count, ORIGIN, pct, PLATFORM, query, shortDay, submit, useRead,
  type Asset, type Assets, type ScriptAnalysis,
} from "./data";
import { Badge, Button, Modal, PageTitle, PanelTitle, Select, State, Value } from "./ui";
import { Toolbar } from "./toolbar";
import { useWorkspace } from "./workspace";

type Competitor = {
  id: string; title: string; brand: string; category: string; creative_type: string; selling_point: string;
  structure: string; platform: keyof typeof PLATFORM; published_day: string; origin: string; thumbnail: string | null;
};
type CompetitorData = { rows: Competitor[]; options: Record<string, string[]> };
type Brief = {
  summary: string; count: number; selling_points: [string, number][]; types: [string, number][];
  structures: [string, number][]; timeline: [string, number][]; refs: { id: string; title: string }[];
};

function Distribution({ title, values, total }: { title: string; values: [string, number][]; total: number }) {
  return <div className="distribution"><h3>{title}</h3>
    {values.slice(0, 6).map(([key, value]) => <div className="distribution-row" key={key}>
      <span title={key}>{key}</span><div><i style={{ width: (value / total * 100) + "%" }} /></div><strong>{value}</strong>
    </div>)}</div>;
}

function CompetitorLibrary() {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [brief, setBrief] = useState<Brief>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const source = useRead<CompetitorData>(query("/api/competitors", filters));
  function filter(key: string, value: string) {
    setBrief(undefined); setError("");
    setFilters(current => ({ ...current, [key]: value }));
  }
  async function makeBrief() {
    const key = query("/api/competitors/brief", filters);
    setBusy(true); setError("");
    try {
      const response = await fetch(key);
      if (!response.ok) throw new Error("简报生成失败，请重试。");
      setBrief(await response.json() as Brief);
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  const fields = [
    ["brand", "品牌"], ["category", "品类"], ["selling_point", "卖点"], ["creative_type", "创意类型"],
  ];
  return <>
    <section className="panel competitor-controls">
      <PanelTitle title="竞品素材库" detail="虚构品牌与样例素材 · 按发布日期筛选">
        <Button variant="primary" busy={busy} onClick={makeBrief}><BarChart3 size={16} />生成竞品简报</Button>
      </PanelTitle>
      <div className="competitor-filters">
        <label className="search-field"><Search size={16} /><input aria-label="检索竞品标题" placeholder="搜索竞品素材" value={filters.query || ""} onChange={event => filter("query", event.target.value)} /></label>
        {fields.map(([key, label]) => <Select key={key} aria-label={label} value={filters[key] || ""} onChange={event => filter(key, event.target.value)}>
          <option value="">全部{label}</option>
          {(source.data?.options[key] || (filters[key] ? [filters[key]] : [])).map(value => <option key={value}>{value}</option>)}
        </Select>)}
        <label className="date-label">起<input aria-label="竞品开始日期" type="date" value={filters.start || ""} onChange={event => filter("start", event.target.value)} /></label>
        <label className="date-label">至<input aria-label="竞品结束日期" type="date" value={filters.end || ""} onChange={event => filter("end", event.target.value)} /></label>
      </div>
    </section>
    {error && <div className="inline-error" role="alert">{error}</div>}
    {brief && <section className="panel brief-panel" aria-label="竞品简报">
      <PanelTitle title="竞品简报" detail={brief.summary}><Badge tone="purple">样例统计 · {brief.count} 条</Badge></PanelTitle>
      {brief.count > 0 && <div className="distribution-grid">
        <Distribution title="卖点分布" values={brief.selling_points} total={brief.count} />
        <Distribution title="创意类型" values={brief.types} total={brief.count} />
        <Distribution title="脚本结构" values={brief.structures} total={brief.count} />
        <Distribution title="发布时间" values={brief.timeline.map(([day, count]) => [shortDay(day), count])} total={brief.count} />
      </div>}
    </section>}
    {!source.data ? <State error={source.error} retry={source.retry} loading={!source.error} /> :
      !source.data.rows.length ? <State empty="没有符合筛选条件的竞品素材。" /> :
        <div className="creative-grid">{source.data.rows.map(row => <article className="panel creative-card" key={row.id}>
          <div className="creative-image">
            {row.thumbnail && <img src={row.thumbnail} alt="虚构个护样例画面" loading="lazy" />}
            <Badge tone="neutral">{ORIGIN[row.origin]}</Badge>
          </div>
          <div className="creative-info"><small>{row.brand} · {row.category} · {PLATFORM[row.platform]}</small>
            <h3>{row.title}</h3><div className="tag-row"><Badge tone="purple">{row.creative_type}</Badge><Badge>{row.selling_point}</Badge></div>
            <p>{row.structure}</p><small>发布于 {row.published_day}</small>
          </div>
        </article>)}</div>}
  </>;
}

function ScriptAnalyzer({ asset, onClose }: { asset?: Asset; onClose: () => void }) {
  const { scope, refresh } = useWorkspace();
  const [script, setScript] = useState(asset?.script || "");
  const [result, setResult] = useState<ScriptAnalysis | null>(asset?.script_analysis || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function fileText(file: File | undefined) {
    if (!file) return;
    if (file.size > 64 * 1024) { setError("脚本文件最多 64 KB。"); return; }
    const value = (await file.text()).trim();
    if (value.length > 8000) { setError("脚本最多 8,000 字。"); return; }
    setScript(value); setResult(null); setError("");
  }
  async function analyze() {
    setError(""); setBusy(true);
    try {
      setResult(await submit<ScriptAnalysis>(query("/api/assets/script", scope), { script, asset_id: asset?.id }));
      await refresh();
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <Modal title={asset ? "分析素材脚本" : "分析新脚本"} onClose={onClose}>
    <div className="dialog-body">
      {asset && <Badge tone="purple">{asset.name}</Badge>}
      <label className="script-label">广告脚本<textarea autoFocus placeholder="粘贴开头台词、场景描述、产品卖点和行动引导…" rows={6}
        value={script} maxLength={8000} onChange={event => { setScript(event.target.value); setResult(null); }} /></label>
      <div className="script-controls">
        <label className="btn file-label"><Upload size={15} />上传文本<input type="file" accept=".txt,.md,text/plain" aria-label="上传脚本文件"
          onChange={event => void fileText(event.target.files?.[0])} /></label>
        <Button variant="ghost" onClick={() => { setScript("洗完脸还紧绷？看看这层绵密泡沫，温和洗去一天的浮尘。轻揉后用清水冲洗，点击查看洁面套装。"); setResult(null); }}>填入样例</Button>
        <small className="muted tabular">{count(script.length)} / 8,000</small>
      </div>
      {error && <div className="inline-error" role="alert">{error}</div>}
      {result && <section className="script-result" aria-label="脚本分析结果">
        <Badge tone="purple">{result.mode === "model" ? "模型标签" : "规则标签"}</Badge>
        {result.tags.map(tag => <article key={tag.field}><small>{tag.field}</small><strong>{tag.tag}</strong><blockquote>「{tag.quote}」</blockquote></article>)}
      </section>}
    </div>
    <div className="dialog-footer"><Button onClick={onClose}>关闭</Button>
      <Button variant="primary" busy={busy} disabled={!script.trim()} onClick={analyze}><Sparkles size={16} />提取脚本标签</Button></div>
  </Modal>;
}

function AssetDetail({ asset, onClose, onAnalyze }: { asset: Asset; onClose: () => void; onAnalyze: () => void }) {
  return <Modal title={asset.name} onClose={onClose}>
    <div className="dialog-body asset-detail">
      {asset.media_url ? <video controls preload="metadata" poster={asset.thumbnail || undefined} src={asset.media_url} aria-label="原创演示短片" /> :
        asset.thumbnail ? <img src={asset.thumbnail} alt={asset.name + "的演示静帧"} /> : null}
      <div className="tag-row">{asset.tags.map(tag => <Badge tone="purple" key={tag}>{tag}</Badge>)}</div>
      <div className="detail-metrics"><div><span>投放天数</span><strong>{asset.lifetime} 天</strong></div>
        <div><span>曝光</span><strong><Value metric="impressions" measure={asset.metrics.impressions} compact /></strong></div>
        <div><span>点击率</span><strong><Value metric="ctr" measure={asset.metrics.ctr} /></strong></div>
        <div><span>成交 CPA</span><strong><Value metric="cpa" measure={asset.metrics.cpa} /></strong></div></div>
      {asset.script && <blockquote>{asset.script}</blockquote>}
    </div>
    <div className="dialog-footer"><Button variant="primary" onClick={onAnalyze}><Sparkles size={15} />分析脚本</Button></div>
  </Modal>;
}

export function CreativePage() {
  const { scope, version } = useWorkspace();
  const result = useRead<Assets>(query("/api/assets", scope), version);
  const [params, updateParams] = useSearchParams();
  const [tab, setTab] = useState<"assets" | "competitors">("assets");
  const [keyword, setKeyword] = useState("");
  const [tag, setTag] = useState("");
  const [life, setLife] = useState("");
  const [analyzing, setAnalyzing] = useState<Asset | true>();
  const showing = result.data?.assets.find(asset => asset.id === Number(params.get("asset")));
  const filtered = result.data?.assets.filter(asset => asset.name.includes(keyword) && (!tag || asset.tags.includes(tag))
    && (life !== "new" || asset.lifetime <= 14) && (life !== "established" || asset.lifetime > 14)) || [];
  useEffect(() => {
    if (params.get("asset")) setTab("assets");
  }, [params]);
  return <>
    <PageTitle title="素材中心" detail="在素材标签、投放周期与效果之间下钻">
      {tab === "assets" && <Button variant="primary" onClick={() => setAnalyzing(true)}><Sparkles size={16} />分析脚本</Button>}
    </PageTitle>
    <div className="tabs navigation-tabs" aria-label="素材中心视图">
      <button aria-pressed={tab === "assets"} onClick={() => setTab("assets")}><Film size={16} />投放素材</button>
      <button aria-pressed={tab === "competitors"} onClick={() => { setTab("competitors"); updateParams({}); }}><Layers3 size={16} />竞品素材</button>
    </div>
    {tab === "competitors" ? <CompetitorLibrary /> : <>
      <Toolbar />
      <div className="asset-filters">
        <label className="search-field"><Search size={16} /><input aria-label="搜索素材" value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="搜索素材名称" /></label>
        <Select aria-label="创意标签" value={tag} onChange={event => setTag(event.target.value)}>
          <option value="">全部标签</option>{result.data?.groups.map(group => <option key={group.tag}>{group.tag}</option>)}
        </Select>
        <Select aria-label="素材投放天数" value={life} onChange={event => setLife(event.target.value)}>
          <option value="">全部投放周期</option><option value="new">投放 ≤ 14 天</option><option value="established">投放 &gt; 14 天</option>
        </Select>
        <span className="muted">{filtered.length} 条素材</span>
      </div>
      {!result.data ? <State error={result.error} retry={result.retry} loading={!result.error} /> :
        !filtered.length ? <State empty="当前筛选没有投放素材。" /> :
          <div className="creative-grid">{filtered.map(asset => <article className="panel creative-card" key={asset.id}>
            <button className="creative-image creative-image-button" aria-label={"预览 " + asset.name} onClick={() => updateParams({ asset: String(asset.id) })}>
              {asset.thumbnail ? <img src={asset.thumbnail} alt="" loading="lazy" /> : <div className="image-placeholder"><FileText size={36} /></div>}
              <Badge>{asset.format === "video" ? <><Film size={13} />视频</> : asset.format === "image" ? <><Image size={13} />图片</> : "脚本"}</Badge>
            </button>
            <div className="creative-info"><small>{asset.code.toUpperCase()} · 已投放 {asset.lifetime} 天</small><h3>{asset.name}</h3>
              <div className="tag-row">{asset.tags.slice(0, 2).map(value => <Badge tone="purple" key={value}>{value}</Badge>)}</div>
              <div className="asset-stats"><div><small>点击率</small><strong><Value metric="ctr" measure={asset.metrics.ctr} /></strong></div>
                <div><small>成交 CPA</small><strong><Value metric="cpa" measure={asset.metrics.cpa} /></strong></div>
                <button className="icon-button" aria-label={"查看素材 " + asset.name} onClick={() => updateParams({ asset: String(asset.id) })}><ArrowRight size={17} /></button></div>
            </div>
          </article>)}</div>}
      {!!result.data?.groups.length && <section className="panel tag-comparison">
        <PanelTitle title="创意标签表现" detail="在当前投放范围内，按标签汇总曝光和点击率" />
        <div className="table-scroll"><table className="data-table">
          <thead><tr><th>标签</th><th>素材数</th><th className="align-right">曝光</th><th className="align-right">CTR</th></tr></thead>
          <tbody>{result.data.groups.map(group => <tr key={group.tag}><td><Badge tone="purple">{group.tag}</Badge></td>
            <td>{group.assets}</td><td className="align-right">{count(group.impressions)}</td><td className="align-right">{pct(group.ctr)}</td></tr>)}</tbody>
        </table></div>
        {result.data.insight && <div className="creative-insight">
          <Sparkles size={17} /><div><strong>建议复盘「{result.data.insight.tag}」</strong>
            <p>当前标签 CTR {pct(result.data.insight.ctr)} · {count(result.data.insight.impressions)} 次曝光。{result.data.insight.suggestion}</p></div>
        </div>}
      </section>}
    </>}
    {showing && !analyzing && <AssetDetail asset={showing} onClose={() => updateParams({})} onAnalyze={() => setAnalyzing(showing)} />}
    {analyzing && <ScriptAnalyzer asset={analyzing === true ? undefined : analyzing} onClose={() => setAnalyzing(undefined)} />}
  </>;
}
