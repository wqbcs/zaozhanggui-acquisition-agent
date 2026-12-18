import { useCallback, useEffect, useMemo, useState } from 'react';
import { errorMessage } from '../api';
import {
  analyticsApi, analyticsMetricLabels, type AnalyticsDashboard, type AnalyticsDimension, type AnalyticsDimensionStatus,
  type AnalyticsFilters, type AnalyticsMetric,
} from '../analytics';
import { Icon } from '../components/Icon';
import { Badge, ErrorBox, Loading } from '../components/UI';
import { money } from '../lib/money';
import { platformLabel, platforms } from '../lib/platform';
import type { DataMode, PlatformFilter } from '../types';
import '../analytics.css';

type Tone = 'up' | 'down' | 'flat';
const statusMeta: Record<AnalyticsDimensionStatus, { label: string; tone: 'green' | 'orange' | 'neutral' }> = {
  AVAILABLE: { label: '已接入有数据', tone: 'green' },
  NO_DATA: { label: '暂无数据', tone: 'orange' },
  NOT_CONNECTED: { label: '未接入', tone: 'neutral' },
};
const shanghai = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' });
function isoDay(offsetDays = 0) {
  const date = new Date(Date.now() + offsetDays * 86400000);
  return shanghai.format(date);
}
function yuan(value: number | null | undefined) { return typeof value === 'number' ? `¥${money(value)}` : '—'; }
function wan(value: number | null | undefined) {
  if (typeof value !== 'number') return '—';
  const amount = value / 100;
  return Math.abs(amount) >= 10000 ? `${(amount / 10000).toFixed(1)}万` : `${amount.toFixed(0)}`;
}
function percentBps(value: number | null | undefined) { return typeof value === 'number' ? `${(value / 100).toFixed(2)}%` : '—'; }
function scoreText(value: number | null | undefined) { return typeof value === 'number' ? (value / 100).toFixed(2) : '—'; }
function metricText(key: string, metric: AnalyticsMetric | undefined) {
  if (!metric || metric.value === null) return '—';
  const value = metric.value;
  if (key.endsWith('_fen')) return yuan(value);
  if (key.endsWith('_bps')) return percentBps(value);
  if (key === 'roas_x100') return `${(value / 100).toFixed(2)} 倍`;
  if (key.endsWith('_x100')) return scoreText(value);
  return value.toLocaleString('zh-CN');
}
function deltaOf(current: AnalyticsMetric | undefined, previous: AnalyticsMetric | undefined): { text: string; tone: Tone } | null {
  if (!current || !previous || current.value === null || previous.value === null || !previous.value) return null;
  const ratio = (current.value - previous.value) / Math.abs(previous.value);
  if (!Number.isFinite(ratio)) return null;
  const tone: Tone = Math.abs(ratio) < 0.005 ? 'flat' : ratio > 0 ? 'up' : 'down';
  return { text: `${ratio > 0 ? '+' : ''}${(ratio * 100).toFixed(1)}%`, tone };
}

function TrendChart({ data }: { data: AnalyticsDashboard }) {
  const width = 880; const height = 260; const pad = { left: 54, right: 18, top: 18, bottom: 30 };
  const values = data.trend.flatMap(point => [point.metrics.paid_gmv_fen?.value, point.metrics.verification_amount_fen?.value]).filter((item): item is number => typeof item === 'number');
  const max = Math.max(1, ...values);
  const innerWidth = width - pad.left - pad.right;
  const innerHeight = height - pad.top - pad.bottom;
  const step = data.trend.length > 1 ? innerWidth / (data.trend.length - 1) : innerWidth;
  const x = (index: number) => pad.left + index * step;
  const y = (value: number) => pad.top + innerHeight - (value / max) * innerHeight;
  const line = (key: 'paid_gmv_fen' | 'verification_amount_fen') => data.trend.map((point, index) => {
    const value = point.metrics[key]?.value;
    return typeof value === 'number' ? `${index === 0 ? 'M' : 'L'}${x(index).toFixed(1)},${y(value).toFixed(1)}` : '';
  }).join(' ').replace(/L?\s*M/g, 'M');
  const gmvPath = line('paid_gmv_fen');
  const areaPath = gmvPath ? `${gmvPath} L${x(data.trend.length - 1).toFixed(1)},${pad.top + innerHeight} L${pad.left},${pad.top + innerHeight} Z` : '';
  const ticks = [0, .25, .5, .75, 1];
  const labelEvery = Math.max(1, Math.ceil(data.trend.length / 6));
  return <div className="an-chart">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="支付销售额与有效核销金额趋势">
      <defs><linearGradient id="an-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#2f6b4f" stopOpacity=".22" /><stop offset="100%" stopColor="#2f6b4f" stopOpacity="0" /></linearGradient></defs>
      {ticks.map(tick => <g key={tick}><line x1={pad.left} x2={width - pad.right} y1={y(max * tick)} y2={y(max * tick)} className="an-grid" />{tick > 0 && <text x={pad.left - 8} y={y(max * tick) + 4} textAnchor="end" className="an-axis">{wan(max * tick)}</text>}</g>)}
      {areaPath && <path d={areaPath} fill="url(#an-area)" />}
      {gmvPath && <path d={gmvPath} className="an-line-gmv" />}
      <path d={line('verification_amount_fen')} className="an-line-verify" />
      {data.trend.map((point, index) => index % labelEvery === 0 || index === data.trend.length - 1
        ? <text key={point.date} x={x(index)} y={height - 8} textAnchor="middle" className="an-axis">{point.date.slice(5)}</text> : null)}
      {data.trend.map((point, index) => {
        const gmv = point.metrics.paid_gmv_fen?.value; const verify = point.metrics.verification_amount_fen?.value;
        return <g key={`p-${point.date}`}>
          {typeof gmv === 'number' && <circle cx={x(index)} cy={y(gmv)} r={2.6} className="an-dot-gmv"><title>{`${point.date} 支付 ${yuan(gmv)}`}</title></circle>}
          {typeof verify === 'number' && <circle cx={x(index)} cy={y(verify)} r={2.2} className="an-dot-verify"><title>{`${point.date} 核销 ${yuan(verify)}`}</title></circle>}
        </g>;
      })}
    </svg>
    <div className="an-legend"><span><i className="an-swatch-gmv" />支付销售额</span><span><i className="an-swatch-verify" />有效核销金额</span><em>悬浮数据点查看当日金额</em></div>
  </div>;
}

function PlatformBars({ data }: { data: AnalyticsDashboard }) {
  const rows = data.platform_breakdown;
  const max = Math.max(1, ...rows.map(row => row.metrics.paid_gmv_fen?.value ?? 0));
  if (!rows.length) return <p className="an-empty">当前范围没有分平台数据。</p>;
  return <div className="an-platforms">
    {rows.map(row => {
      const gmv = row.metrics.paid_gmv_fen?.value ?? null;
      const verify = row.metrics.verification_amount_fen?.value ?? null;
      const share = gmv !== null ? (gmv / (data.summary.paid_gmv_fen.value || gmv || 1)) * 100 : null;
      return <div className="an-platform-row" key={row.platform}>
        <div className="an-platform-name"><strong>{platformLabel(row.platform)}</strong><span>{gmv === null ? '无支付数据' : `占 ${share?.toFixed(1)}%`}</span></div>
        <div className="an-platform-bar"><span style={{ width: `${gmv === null ? 0 : Math.max(2, (gmv / max) * 100)}%` }} /></div>
        <div className="an-platform-value"><strong>{yuan(gmv)}</strong><span>核销 {yuan(verify)}</span></div>
      </div>;
    })}
  </div>;
}

function DimensionCard({ dimension }: { dimension: AnalyticsDimension }) {
  const meta = dimension.status === 'AVAILABLE'
    ? (dimension.mode === 'MOCK' ? { label: '示例数据', tone: 'orange' as const } : { label: '已接入有数据', tone: 'green' as const })
    : statusMeta[dimension.status];
  const keys = Object.keys(dimension.metrics).slice(0, 4);
  return <article className={`an-dimension is-${dimension.status.toLowerCase()}`}>
    <header><h3>{dimension.label}</h3><Badge tone={meta.tone}>{meta.label}</Badge></header>
    {dimension.status === 'AVAILABLE' ? <dl>{keys.map(key => <div key={key}><dt>{analyticsMetricLabels[key] ?? key}</dt><dd>{metricText(key, dimension.metrics[key])}</dd></div>)}</dl>
      : <p className="an-dimension-empty">{dimension.status === 'NOT_CONNECTED' ? '平台接口未接入，也没有导入这类数据；这里不填估算值。' : '本期没有采集到这类数据。'}</p>}
    <footer>{dimension.source}</footer>
  </article>;
}

export function AnalyticsPage({ mode, platform }: { mode: DataMode; platform: PlatformFilter }) {
  const [range, setRange] = useState(30);
  const [start, setStart] = useState(() => isoDay(-29));
  const [end, setEnd] = useState(() => isoDay());
  const [data, setData] = useState<AnalyticsDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const filters: AnalyticsFilters = useMemo(() => ({ mode, platform, start_date: start, end_date: end }), [mode, platform, start, end]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    analyticsApi.dashboard(filters, controller.signal).then(value => { if (!controller.signal.aborted) { setData(value); setLoading(false); } })
      .catch(reason => { if (!controller.signal.aborted) { setError(errorMessage(reason)); setLoading(false); } });
    return () => controller.abort();
  }, [filters, refresh]);

  const applyRange = useCallback((days: number) => { setRange(days); setEnd(isoDay()); setStart(isoDay(-(days - 1))); }, []);
  async function exportCsv() {
    if (exporting) return;
    setExporting(true); setError('');
    try {
      const file = await analyticsApi.export(filters);
      const url = URL.createObjectURL(new Blob([file.content], { type: 'text/csv;charset=utf-8' }));
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = file.filename; document.body.append(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setExporting(false); }
  }

  const insights = useMemo(() => {
    if (!data) return [];
    const s = data.summary;
    const value = (key: string) => s[key]?.value ?? null;
    const rows: { tone: 'warn' | 'good' | 'info'; title: string; detail: string }[] = [];
    const refundRate = value('refund_rate_bps');
    if (refundRate !== null && refundRate > 500) rows.push({ tone: 'warn', title: '退款率偏高', detail: `支付订单退款率 ${percentBps(refundRate)}，先看退款原因与出餐时长。` });
    const roas = value('roas_x100');
    if (roas !== null && roas < 200) rows.push({ tone: 'warn', title: '投放产出偏低', detail: `ROAS ${(roas / 100).toFixed(2)} 倍，投放费用换回的支付金额不足 2 倍，建议收紧计划或换素材。` });
    const gmv = value('paid_gmv_fen'); const verify = value('verification_amount_fen');
    if (gmv && verify !== null) {
      const rate = (verify / gmv) * 100;
      if (rate < 70) rows.push({ tone: 'warn', title: '到店核销率偏低', detail: `核销金额为支付金额的 ${rate.toFixed(1)}%，核对有效期、门店接待与提醒触达。` });
      else rows.push({ tone: 'good', title: '核销承接正常', detail: `核销金额为支付金额的 ${rate.toFixed(1)}%。` });
    }
    const creatorShare = value('creator_gmv_share_bps');
    if (creatorShare !== null && creatorShare > 4000) rows.push({ tone: 'info', title: '达人带货占比较高', detail: `达人带货占支付金额 ${percentBps(creatorShare)}，注意佣金与复购，避免只靠达人。` });
    const negative = value('negative_review_rate_bps');
    if (negative !== null && negative > 500) rows.push({ tone: 'warn', title: '差评率需要处理', detail: `差评率 ${percentBps(negative)}，先处理高频问题再加大投放。` });
    const scanRate = value('offline_scan_order_rate_bps');
    if (scanRate !== null && scanRate < 5000) rows.push({ tone: 'info', title: '扫码下单转化一般', detail: `扫码下单率 ${percentBps(scanRate)}，可优化桌贴位置与首屏活动。` });
    if (!rows.length) rows.push({ tone: 'info', title: '本期没有触发预警', detail: '关键指标在常规区间；继续积累数据后再看趋势。' });
    return rows;
  }, [data]);

  return <div className="analytics-page">
    <header className="an-heading">
      <div><span className="eyebrow">按周期复盘</span><h1>经营复盘<span className="heading-dot">.</span></h1><p>把多平台的销售、退款、投放、评价、达人和线下扫码放在一张表里看；没有接入的数据如实标出。</p></div>
      <div className="an-heading-actions"><Badge tone={mode === 'MOCK' ? 'orange' : 'green'}>{mode === 'MOCK' ? '示例数据' : '真实数据'}</Badge><button className="button button-secondary" type="button" disabled={exporting} onClick={() => void exportCsv()}><Icon name="download" size={16} />{exporting ? '导出中…' : '导出 CSV'}</button></div>
    </header>
    <div className="an-toolbar">
      <div className="an-presets" role="group" aria-label="时间范围">{[7, 30, 90].map(days => <button type="button" key={days} className={range === days ? 'active' : ''} onClick={() => applyRange(days)}>近 {days} 天</button>)}</div>
      <label>开始<input type="date" value={start} max={end} onChange={event => { setStart(event.target.value); setRange(0); }} /></label>
      <label>结束<input type="date" value={end} min={start} onChange={event => { setEnd(event.target.value); setRange(0); }} /></label>
      <span className="an-scope">{platformLabel(platform)} · {data?.source_label ?? '读取中'}</span>
      <button className="an-refresh" type="button" aria-label="刷新复盘数据" onClick={() => setRefresh(value => value + 1)}><Icon name="refresh" size={16} /></button>
    </div>
    <ErrorBox message={error} onRetry={() => setRefresh(value => value + 1)} />
    {loading && !data ? <Loading text="正在汇总经营数据…" /> : !data ? null : <>
      {data.warnings.length > 0 && <div className="an-warnings">{data.warnings.map((warning, index) => <p key={index}><Icon name="shield" size={14} />{warning}</p>)}</div>}
      <section className="an-kpis" aria-label="关键指标">
        {([
          { key: 'paid_gmv_fen', label: '支付销售额', hint: '支付口径', kind: 'money' },
          { key: 'verification_amount_fen', label: '有效核销金额', hint: '履约口径', kind: 'money' },
          { key: 'refund_amount_fen', label: '退款金额', hint: '退款成功日', kind: 'money' },
          { key: 'ad_spend_fen', label: '投放费用', hint: '广告与推广', kind: 'money' },
          { key: 'creator_gmv_fen', label: '达人带货', hint: '明确归因', kind: 'money' },
          { key: 'offline_scan_count', label: '线下扫码', hint: '扫码人数', kind: 'count' },
        ] as const).map(item => {
          const metric = data.summary[item.key];
          const delta = deltaOf(metric, data.comparison[item.key]);
          return <article className="an-kpi" key={item.key}>
            <span>{item.label}</span>
            <strong>{metricText(item.key, metric)}</strong>
            <div><em>{item.hint}</em>{metric && metric.value !== null && metric.quality !== 'COMPLETE' && <Badge tone="orange">{metric.quality === 'PARTIAL' ? '部分覆盖' : '未接入'}</Badge>}{delta && <span className={`an-delta is-${delta.tone}`}>{delta.tone === 'up' ? '↑' : delta.tone === 'down' ? '↓' : '·'}{delta.text}</span>}</div>
          </article>;
        })}
      </section>
      <div className="an-charts">
        <section className="an-card an-trend"><div className="an-card-head"><div><h2>每日走势</h2><p>{data.start_date} 至 {data.end_date} · 已覆盖 {data.coverage.covered_days}/{data.coverage.selected_days} 天</p></div></div><TrendChart data={data} /></section>
        <section className="an-card an-split"><div className="an-card-head"><div><h2>平台贡献</h2><p>按支付销售额对比，未覆盖平台不参与合计</p></div></div><PlatformBars data={data} /></section>
      </div>
      <section className="an-dimensions-section">
        <div className="an-card-head"><div><h2>经营维度</h2><p>每个维度标明来源与接入状态；未接入的维度不会用其他数据推算</p></div><button className="text-button" type="button" onClick={() => setRefresh(value => value + 1)}><Icon name="refresh" size={14} />刷新</button></div>
        <div className="an-dimension-grid">{data.dimensions.map(dimension => <DimensionCard key={dimension.id} dimension={dimension} />)}</div>
      </section>
      <div className="an-lower">
        <section className="an-card an-insights"><div className="an-card-head"><div><h2>复盘结论</h2><p>由本期数字触发的规则提示，不代替经营判断</p></div></div>
          <div className="an-insight-list">{insights.map((row, index) => <div className={`an-insight is-${row.tone}`} key={index}><span>{row.tone === 'warn' ? '需关注' : row.tone === 'good' ? '表现正常' : '可优化'}</span><div><strong>{row.title}</strong><p>{row.detail}</p></div></div>)}</div>
        </section>
        <section className="an-card an-coverage"><div className="an-card-head"><div><h2>数据覆盖</h2><p>只汇总已覆盖的记录</p></div></div>
          <dl>
            <div><dt>有效记录</dt><dd>{data.coverage.actual_rows} / {data.coverage.expected_rows}</dd></div>
            <div><dt>覆盖天数</dt><dd>{data.coverage.covered_days} / {data.coverage.selected_days}</dd></div>
            <div><dt>覆盖平台</dt><dd>{data.filters.platforms.length ? data.filters.platforms.map(platformLabel).join('、') : '无'}</dd></div>
            <div><dt>数据截止</dt><dd>{data.data_as_of ? new Date(data.data_as_of).toLocaleString('zh-CN', { hour12: false }) : '—'}</dd></div>
          </dl>
          <p className="an-footnote"><Icon name="shield" size={13} />退款、投放、评价、达人与线下扫码的覆盖范围取决于平台接口与导入报表，缺失时保持空白。</p>
        </section>
      </div>
    </>}
  </div>;
}