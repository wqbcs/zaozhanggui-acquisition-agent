import { useMemo, useState } from 'react';
import { Icon } from './Icon';
import { fenToYuan, margin, money } from '../lib/money';
import { costingPlatforms, quickCosting, quickCostingDraft, type CostingPlatform, type CostingDraft, type QuickInput } from '../costing';

const blank: QuickInput = { sale: '', food: '', packaging: '', commission: '', other: '', target_margin: '45' };
const examples: QuickInput[] = [
  { sale: '59.90', food: '16.00', packaging: '2.00', commission: '4', other: '1.50', target_margin: '45' },
  { sale: '29.90', food: '8.50', packaging: '1.20', commission: '3', other: '0.80', target_margin: '50' },
];

function Field({ label, value, onChange, suffix, placeholder }: { label: string; value: string; onChange: (value: string) => void; suffix: string; placeholder?: string }) {
  return <label className="quick-field"><span>{label}</span><div><input inputMode="decimal" value={value} placeholder={placeholder ?? '0.00'} onChange={event => onChange(event.target.value)} autoComplete="off" /><em>{suffix}</em></div></label>;
}

export function QuickCosting({ platform, onPlatform, name, onAdopt }: {
  platform: CostingPlatform; onPlatform: (value: CostingPlatform) => void; name: string;
  onAdopt: (draft: CostingDraft, label: string) => void;
}) {
  const [input, setInput] = useState<QuickInput>(blank);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const { result, error } = useMemo(() => quickCosting(input), [input]);
  const filled = input.sale.trim() !== '' && input.food.trim() !== '';
  const loss = !!result && result.profit_fen < 0;
  const thin = !!result && !loss && (result.margin_bps ?? 0) < 3000;
  function update(key: keyof QuickInput, value: string) { setInput(previous => ({ ...previous, [key]: value })); }
  function adopt() {
    const draft = quickCostingDraft(input, name, platform);
    if (draft) onAdopt(draft, '快速核算');
  }
  return <section className="quick-costing" aria-label="快速毛利核算">
    <div className="quick-heading">
      <div><span className="eyebrow">先算一笔</span><h2>快速核算：这份套餐到底赚多少</h2><p>填售价、食材、包装和平台扣点，立刻看到每份毛利与毛利率；需要拆分到每种食材时再进入明细。</p></div>
      <button type="button" className="cost-text-button" onClick={() => setInput(examples[(input.sale === examples[0].sale ? 1 : 0)])}><Icon name="spark" size={14} />填入示例</button>
    </div>
    <div className="quick-body">
      <div className="quick-inputs">
        <div className="quick-platforms" role="radiogroup" aria-label="核算渠道">{costingPlatforms.map(item => <button type="button" key={item.id} role="radio" aria-checked={platform === item.id} className={platform === item.id ? 'active' : ''} onClick={() => onPlatform(item.id)}>{item.short}</button>)}</div>
        <div className="quick-grid">
          <Field label="套餐售价" value={input.sale} onChange={value => update('sale', value)} suffix="元" />
          <Field label="食材成本" value={input.food} onChange={value => update('food', value)} suffix="元/份" />
          <Field label="包装耗材" value={input.packaging} onChange={value => update('packaging', value)} suffix="元/份" />
          <Field label="平台扣点" value={input.commission} onChange={value => update('commission', value)} suffix="%" />
        </div>
        {showAdvanced ? <div className="quick-grid">
          <Field label="其他每份费用" value={input.other} onChange={value => update('other', value)} suffix="元/份" placeholder="0.00（人工/能源等）" />
          <Field label="目标毛利率" value={input.target_margin} onChange={value => update('target_margin', value)} suffix="%" />
        </div> : <button type="button" className="cost-text-button quick-more" onClick={() => setShowAdvanced(true)}><Icon name="plus" size={14} />再加其他费用与目标毛利率</button>}
        <p className="quick-note">平台扣点按售价计算，仅估算佣金/技术服务费；达人佣金、配送费、活动补贴请填在其他费用或明细中。</p>
      </div>
      <div className="quick-result">
        <div className={`quick-profit ${loss ? 'is-loss' : thin ? 'is-thin' : filled ? 'is-ok' : ''}`}>
          <span>每份毛利</span>
          <strong>{result && filled ? <>¥{money(result.profit_fen)}</> : '—'}<small>元</small></strong>
          <div className="quick-margin">毛利率 <b>{result && filled ? margin(result.margin_bps) : '—'}</b></div>
        </div>
        <dl className="quick-breakdown">
          <div><dt>售价</dt><dd>{filled ? `¥${money(result?.sale_fen)}` : '—'}</dd></div>
          <div><dt>平台扣点</dt><dd>{filled ? `−¥${money(result?.commission_fen)}` : '—'}</dd></div>
          <div><dt>食材 + 包装 + 其他</dt><dd>{filled ? `−¥${money(result?.cost_fen)}` : '—'}</dd></div>
          <div className="quick-breakdown-total"><dt>商家实收（未扣成本）</dt><dd>{filled && result ? `¥${money(result.sale_fen - result.commission_fen)}` : '—'}</dd></div>
          <div><dt>保本售价</dt><dd>{result?.break_even_price_fen != null ? `¥${fenToYuan(result.break_even_price_fen)}` : '—'}</dd></div>
          <div><dt>达到目标毛利率的售价</dt><dd>{result?.target_price_fen != null ? `¥${fenToYuan(result.target_price_fen)}` : '—'}</dd></div>
        </dl>
        {error && <p className="quick-error" role="status">{error}</p>}
        {loss && <p className="quick-warning"><Icon name="help" size={15} />每份毛利为负：这个价格卖得越多亏得越多，先调价或降成本。</p>}
        {thin && <p className="quick-warning"><Icon name="help" size={15} />毛利率低于 30%，扣除房租人工后可能不赚钱。</p>}
        <button type="button" className="button button-primary quick-adopt" disabled={!result || !filled} onClick={adopt}><Icon name="arrow" size={16} />带入明细核算</button>
      </div>
    </div>
  </section>;
}