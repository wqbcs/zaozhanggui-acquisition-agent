import { useCallback, useEffect, useMemo, useState } from 'react';
import { errorMessage } from '../api';
import { Icon } from './Icon';
import { Badge, ErrorBox } from './UI';
import type { MediaCopy } from '../media';
import { createPublishPackage, createScripts, fetchCategories, fetchHotTopics, type GrowthCategory, type GrowthScript, type GrowthTopic, type PublishPackage } from '../growth';
import '../growth.css';

const publishOptions = [
  { id: 'DOUYIN', label: '抖音' }, { id: 'XIAOHONGSHU', label: '小红书' },
  { id: 'KUAISHOU', label: '快手' }, { id: 'SHIPINHAO', label: '视频号' },
];
function yuanToFen(value: string) { const amount = Number(value.replace(/[^\d.]/g, '')); return Number.isFinite(amount) && amount > 0 ? Math.round(amount * 100) : null; }
function heatText(heat: number) { return heat >= 10000 ? `${(heat / 10000).toFixed(0)} 万播放` : `${heat} 播放`; }

export function GrowthStudio({ copy, onUseScript }: { copy: MediaCopy; onUseScript: (script: GrowthScript) => void }) {
  const [categories, setCategories] = useState<GrowthCategory[]>([]);
  const [category, setCategory] = useState('HOTPOT');
  const [topics, setTopics] = useState<GrowthTopic[]>([]);
  const [topicNote, setTopicNote] = useState('');
  const [topicId, setTopicId] = useState('');
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [productName, setProductName] = useState(copy.title || '');
  const [price, setPrice] = useState(() => copy.price_text.replace(/[^\d.]/g, ''));
  const [selling, setSelling] = useState(copy.selling_points || '');
  const [duration, setDuration] = useState(20);
  const [scripts, setScripts] = useState<GrowthScript[]>([]);
  const [scriptNotice, setScriptNotice] = useState('');
  const [selectedScript, setSelectedScript] = useState<GrowthScript | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [platforms, setPlatforms] = useState<string[]>(['DOUYIN', 'XIAOHONGSHU']);
  const [packageTitle, setPackageTitle] = useState('');
  const [packageText, setPackageText] = useState('');
  const [packageTopics, setPackageTopics] = useState('');
  const [pkg, setPkg] = useState<PublishPackage | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [copied, setCopied] = useState('');

  useEffect(() => {
    void fetchCategories().then(setCategories).catch(() => setCategories([{ id: 'HOTPOT', label: '火锅' }, { id: 'BBQ', label: '烧烤' }, { id: 'FASTFOOD', label: '快餐简餐' }]));
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setLoadingTopics(true); setError('');
    fetchHotTopics(category, controller.signal).then(data => {
      if (controller.signal.aborted) return;
      setTopics(data.items); setTopicNote(data.note); setTopicId(data.items[0]?.id ?? ''); setLoadingTopics(false);
    }).catch(reason => { if (!controller.signal.aborted) { setError(errorMessage(reason)); setLoadingTopics(false); } });
    return () => controller.abort();
  }, [category]);

  const selectedTopic = topics.find(item => item.id === topicId) ?? null;
  const priceFen = yuanToFen(price);
  const filled = productName.trim() !== '' && !!selectedTopic;
  const canPublish = packageTitle.trim() !== '' && platforms.length > 0;

  async function generate() {
    if (!selectedTopic || generating) return;
    setGenerating(true); setError(''); setScripts([]); setSelectedScript(null); setPkg(null);
    try {
      const data = await createScripts({ topic_id: selectedTopic.id, product_name: productName.trim(), price_fen: priceFen, selling_points: selling.trim(), duration_seconds: duration });
      setScripts(data.items); setScriptNotice(data.notice);
      const first = data.items[0] ?? null;
      setSelectedScript(first);
      if (first) { setPackageTitle(packageTitle || first.title); setPackageText(packageText || `${first.hook}\n${selling.trim()}`.trim()); setPackageTopics(packageTopics || `#${selectedTopic.hashtag}`); }
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setGenerating(false); }
  }
  async function buildPackage() {
    if (!canPublish || publishing) return;
    setPublishing(true); setError('');
    try {
      const topics = packageTopics.split(/[\s,，]+/).map(item => item.replace(/^#/, '')).filter(Boolean);
      setPkg(await createPublishPackage({ platforms, title: packageTitle.trim(), description: packageText.trim(), topics, price_fen: priceFen }));
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setPublishing(false); }
  }
  const copyText = useCallback(async (key: string, text: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(key); window.setTimeout(() => setCopied(''), 1600); }
    catch { setError('浏览器不允许自动复制，请手动选中文本。'); }
  }, []);
  const platformRows = useMemo(() => pkg ? Object.entries(pkg.platforms) : [], [pkg]);

  return <div className="growth">
    <div className="growth-intro"><div><span className="eyebrow">热点二创</span><h2>先找选题，再按脚本拍，最后交给自动剪辑</h2><p>按品类看热点与话题，结合你的商品和价格生成三套二创脚本；商家按脚本拍好真实素材后，用「自动成片」剪辑，不是生成 AI 假视频。</p></div><Badge tone="orange">热点为示例数据</Badge></div>
    <section className="growth-card">
      <header><h3>1 · 按品类发现热点</h3><small>{loadingTopics ? '加载中…' : `${topics.length} 条示例热点`}</small></header>
      <div className="growth-categories">{categories.map(item => <button type="button" key={item.id} className={category === item.id ? 'active' : ''} onClick={() => setCategory(item.id)}>{item.label}</button>)}</div>
      <div className="growth-topics">{topics.map((item, index) => <button type="button" key={item.id} className={`growth-topic ${topicId === item.id ? 'active' : ''}`} onClick={() => setTopicId(item.id)}>
        <span className="growth-rank">{index + 1}</span>
        <span className="growth-topic-body"><strong>{item.title}</strong><small>#{item.hashtag} · {heatText(item.heat)} · {item.angle}</small></span>
        <Icon name="chevron" size={15} />
      </button>)}</div>
      {topicNote && <p className="growth-note"><Icon name="shield" size={13} />{topicNote}</p>}
    </section>
    <section className="growth-card">
      <header><h3>2 · 结合商品生成二创脚本</h3><small>脚本会带上门店商品与价格</small></header>
      <div className="growth-form">
        <label>商品/套餐<input value={productName} maxLength={40} placeholder="例如：招牌双人牛肉火锅" onChange={event => setProductName(event.target.value)} /></label>
        <label>到店价<input value={price} inputMode="decimal" placeholder="99" onChange={event => setPrice(event.target.value)} /><em>元</em></label>
        <label className="growth-wide">卖点<textarea rows={2} maxLength={150} value={selling} placeholder="现切鲜牛肉 · 每日现熬锅底 · 两人吃刚好" onChange={event => setSelling(event.target.value)} /></label>
        <label>目标时长<select value={duration} onChange={event => setDuration(Number(event.target.value))}>{[15, 20, 30, 45].map(value => <option key={value} value={value}>{value} 秒</option>)}</select></label>
      </div>
      <button className="button button-primary growth-generate" type="button" disabled={!filled || generating} onClick={() => void generate()}><Icon name="spark" size={16} />{generating ? '正在生成脚本…' : '生成 3 套二创脚本'}</button>
      <ErrorBox message={error} />
      {scripts.length > 0 && <>
        <div className="growth-scripts">{scripts.map(script => <article key={script.id} className={`growth-script ${selectedScript?.id === script.id ? 'active' : ''}`}>
          <header><div><strong>{script.style}</strong><small>{script.title}</small></div><button type="button" className="text-button" onClick={() => setSelectedScript(script)}>{selectedScript?.id === script.id ? '已选择' : '选这套'}</button></header>
          <p className="growth-hook"><span>钩子</span>{script.hook}</p>
          <ol className="growth-shots">{script.shots.map(shot => <li key={shot.time}><span>{shot.time}</span><div><strong>{shot.shot}</strong><p>{shot.voiceover}</p><em>字幕：{shot.on_screen}</em></div></li>)}</ol>
          <p className="growth-cta"><span>结尾引导</span>{script.cta}</p>
          <div className="growth-materials">{script.required_materials.map(item => <span key={item}>{item}</span>)}</div>
          <small className="growth-script-note">{script.notice}</small>
        </article>)}</div>
        {scriptNotice && <p className="growth-note"><Icon name="shield" size={13} />{scriptNotice}</p>}
        <button className="button button-secondary growth-handoff" type="button" disabled={!selectedScript} onClick={() => selectedScript && onUseScript(selectedScript)}><Icon name="arrow" size={16} />按这套脚本去拍素材并自动剪辑</button>
      </>}
    </section>
    <section className="growth-card">
      <header><h3>3 · 发布准备</h3><small>自动发布未开放</small></header>
      <div className="growth-platforms">{publishOptions.map(item => <label key={item.id} className="growth-platform-check"><input type="checkbox" checked={platforms.includes(item.id)} onChange={event => setPlatforms(rows => event.target.checked ? [...rows, item.id] : rows.filter(id => id !== item.id))} />{item.label}</label>)}</div>
      <div className="growth-form">
        <label className="growth-wide">标题<input value={packageTitle} maxLength={80} placeholder="例如：两个人吃火锅到底要点几个菜" onChange={event => setPackageTitle(event.target.value)} /></label>
        <label className="growth-wide">正文<textarea rows={3} maxLength={2000} value={packageText} onChange={event => setPackageText(event.target.value)} /></label>
        <label className="growth-wide">话题<input value={packageTopics} placeholder="#火锅点单攻略 #本地美食" onChange={event => setPackageTopics(event.target.value)} /></label>
      </div>
      <button className="button button-secondary growth-generate" type="button" disabled={!canPublish || publishing} onClick={() => void buildPackage()}><Icon name="receipt" size={16} />{publishing ? '正在检查…' : '生成发布包并检查格式'}</button>
      {pkg && <div className="growth-package">
        <p className="growth-package-notice"><Icon name="shield" size={14} />{pkg.notice}</p>
        {platformRows.map(([code, row]) => <article key={code} className="growth-package-card">
          <header><strong>{row.label}</strong><span>{row.aspect} · {row.resolution} · 标题≤{row.title_max}字 · 话题≤{row.topic_max}个</span><Badge tone={row.checks.some(check => check.level === 'ERROR') ? 'red' : row.checks.some(check => check.level === 'WARN') ? 'orange' : 'green'}>{row.checks.some(check => check.level === 'ERROR') ? '需修改' : row.checks.some(check => check.level === 'WARN') ? '有提醒' : '格式通过'}</Badge></header>
          <div className="growth-package-text"><strong>{row.title}</strong><p>{row.description || '（正文为空）'}</p><small>{row.topics.map(topic => `#${topic}`).join(' ')}</small></div>
          <ul className="growth-checks">{row.checks.map((check, index) => <li key={index} className={`is-${check.level.toLowerCase()}`}>{check.message}</li>)}</ul>
          <div className="growth-package-actions">
            <button type="button" className="text-button" onClick={() => void copyText(`${code}-title`, row.title)}>{copied === `${code}-title` ? '已复制' : '复制标题'}</button>
            <button type="button" className="text-button" onClick={() => void copyText(`${code}-text`, `${row.title}\n${row.description}\n${row.topics.map(topic => `#${topic}`).join(' ')}`)}>{copied === `${code}-text` ? '已复制' : '复制文案'}</button>
            <span className="growth-publish-state"><Icon name="shield" size={13} />自动发布：待平台授权</span>
          </div>
          <p className="growth-requires">{row.requires}</p>
        </article>)}
      </div>}
    </section>
  </div>;
}