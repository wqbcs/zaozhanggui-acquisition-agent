import { useEffect, useRef, useState } from 'react';
import { acqApi, errorCodeOf, friendlyError, type AcqPublicView } from '../acquisition';
import { CampaignHero } from '../components/Art';

function formatWindow(starts: string, expires: string): string {
  const format = (value: string) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  };
  return `${format(starts)} 至 ${format(expires)}`;
}

export function PublicCampaignPage({ token, refCode }: { token: string; refCode: string }) {
  const [view, setView] = useState<AcqPublicView | null>(null);
  const [phase, setPhase] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState('');
  const [claimed, setClaimed] = useState(false);
  const [claimBusy, setClaimBusy] = useState(false);
  const [claimMessage, setClaimMessage] = useState('');
  const [claimError, setClaimError] = useState('');
  const viewed = useRef(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const data = await acqApi.publicCampaign(token, refCode || undefined);
        if (!alive) return;
        setView(data);
        setClaimed(data.claimed);
        setPhase('ready');
        if (!viewed.current) {
          viewed.current = true;
          acqApi.publicEvent(token, 'VIEW', refCode || undefined).catch(() => undefined);
        }
      } catch (reason) {
        if (!alive) return;
        const code = errorCodeOf(reason);
        if (code === 'PUBLIC_CAMPAIGN_NOT_AVAILABLE') setError('活动不存在、尚未开始或已结束。');
        else if (code === 'RATE_LIMITED') setError('访问太频繁，请稍后再试。');
        else if (code === 'ACQUISITION_DISABLED') setError('活动页面暂未开放。');
        else setError(friendlyError(reason));
        setPhase('error');
      }
    })();
    return () => { alive = false; };
  }, [token, refCode]);

  async function claim() {
    if (claimBusy || claimed) return;
    setClaimBusy(true);
    setClaimError('');
    setClaimMessage('');
    try {
      const result = await acqApi.publicEvent(token, 'CLAIM', refCode || undefined);
      setClaimed(true);
      setClaimMessage(result.duplicate ? '你已领取过该演示优惠，每个浏览器每个活动只能领取一次。' : '领取成功！请向店员出示本页面（演示数据，不代表真实订单或到店核销）。');
    } catch (reason) {
      const code = errorCodeOf(reason);
      if (code === 'RATE_LIMITED') setClaimError('操作太频繁，请稍后再试。');
      else if (code === 'PUBLIC_CAMPAIGN_NOT_AVAILABLE') { setClaimError('活动已结束，无法领取。'); setClaimed(true); }
      else if (code === 'REFERRAL_CODE_INVALID') setClaimError('推广来源已失效，请重新扫描门店活动链接。');
      else setClaimError(friendlyError(reason));
    } finally {
      setClaimBusy(false);
    }
  }

  if (phase === 'loading') return <div className="acq-public"><div className="acq-public-card acq-public-center"><span className="spinner" /><p>正在加载活动…</p></div></div>;
  if (phase === 'error' || !view) return <div className="acq-public"><div className="acq-public-card acq-public-center"><h1>暂不可用</h1><p>{error || '活动暂不可用。'}</p></div></div>;

  const campaign = view.campaign;
  const copies = Object.entries(campaign.content.channel_copies ?? {}).filter(([, copy]) => copy.trim());

  return <div className="acq-public">
    <main className="acq-public-card">
      <CampaignHero />
      <div className="acq-public-badges"><span className="acq-chip acq-chip-demo">演示优惠 · 测试数据</span>{campaign.store.name && <span className="acq-chip">{campaign.store.name}{campaign.store.region ? ` · ${campaign.store.region}` : ''}</span>}</div>
      <h1>{campaign.title}</h1>
      {campaign.store.industry && <p className="acq-public-store">{campaign.store.industry}{campaign.goal ? ` · ${campaign.goal}` : ''}</p>}
      <section className="acq-public-offer">
        <span className="acq-eyebrow">优惠内容</span>
        <strong>{campaign.offer.offer_text}</strong>
        {campaign.offer.offer_conditions.length > 0 && <ul>{campaign.offer.offer_conditions.map((rule, index) => <li key={index}>{rule}</li>)}</ul>}
      </section>
      {copies.length > 0 && <section className="acq-public-copy"><span className="acq-eyebrow">推荐语</span>{copies.map(([channel, copy]) => <p key={channel}>{copy}</p>)}</section>}
      <dl className="acq-public-meta">
        <div><dt>活动时间</dt><dd>{formatWindow(campaign.starts_at, campaign.expires_at)}</dd></div>
        {campaign.audience && <div><dt>适合人群</dt><dd>{campaign.audience}</dd></div>}
        {view.attribution && <div><dt>推荐来源</dt><dd>{view.attribution.channel_label}</dd></div>}
      </dl>
      <button className="acq-btn acq-btn-primary acq-btn-block" onClick={() => void claim()} disabled={claimBusy || claimed}>
        {claimed ? '已领取（演示）' : claimBusy ? '正在领取…' : '领取演示优惠'}
      </button>
      {claimMessage && <p className="acq-notice acq-notice-ok" role="status">{claimMessage}</p>}
      {claimError && <p className="acq-notice acq-notice-error" role="alert">{claimError}</p>}
      <div className="acq-public-notices">
        <p>{view.demo_notice}</p>
        <p>{view.privacy_notice}</p>
      </div>
    </main>
    <footer className="acq-public-footer">本页为活动演示页，不收集姓名、电话等个人信息。</footer>
  </div>;
}