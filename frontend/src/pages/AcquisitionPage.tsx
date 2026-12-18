import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import QRCode from 'qrcode';
import { Badge, EmptyState, ErrorBox, Loading } from '../components/UI';
import { Icon } from '../components/Icon';
import {
  acqApi, buildCampaignBody, CAMPAIGN_STATUS_LABEL, CONVERSION_STATUS_LABEL, ERROR_CODE_LABEL, errorCodeOf,
  formatFen, formatUnits, friendlyError, isoToLocalInput, localInputToIso, parseTokenToUnits, parseYuanToFen,
  shortAddress, shortHash, switchWalletChain, TX_STATUS_LABEL, walletChainId, walletErrorCode, walletProvider,
  requestWalletAccounts, sendWalletTransaction, type AcqCampaign, type AcqChainConfig, type AcqChannel,
  type AcqConversion, type AcqModelStatus, type AcqPreparedBudget, type AcqPreparedSettlement, type AcqProfile,
  type AcqSummary, type Eip1193Provider,
} from '../acquisition';

interface EditorState {
  title: string; goal: string; audience: string; offerText: string; offerConditions: string[];
  channels: AcqChannel[]; channelCopies: Record<string, string>; executionSteps: string[]; successMetrics: string[];
  assumptions: string[]; risks: string[]; marketingBudgetFen: number | null; rewardInput: string; maxConversions: number;
  startsAt: string; expiresAt: string;
}

interface DraftMeta { mode: 'TEMPLATE' | 'MODEL'; model: string | null; fallback: string | null; missing: string[] }
interface PendingBudgetReport { campaignId: string; txHash: string; prepared: AcqPreparedBudget }
interface PendingSettlementReport { campaignId: string; settlementId: string; txHash: string; prepared: AcqPreparedSettlement }

const PENDING_REPORT_STORAGE_KEY = 'zzg.acq.pending-reports';

function readPendingReports(): { budget: PendingBudgetReport[]; settlement: PendingSettlementReport[] } {
  try {
    const raw = window.sessionStorage.getItem(PENDING_REPORT_STORAGE_KEY);
    if (!raw) return { budget: [], settlement: [] };
    const parsed = JSON.parse(raw) as { budget?: unknown; settlement?: unknown } | null;
    const budget = (Array.isArray(parsed?.budget) ? parsed.budget as Partial<PendingBudgetReport>[] : [])
      .filter(item => item && typeof item.campaignId === 'string' && typeof item.txHash === 'string' && item.prepared) as PendingBudgetReport[];
    const settlement = (Array.isArray(parsed?.settlement) ? parsed.settlement as Partial<PendingSettlementReport>[] : [])
      .filter(item => item && typeof item.campaignId === 'string' && typeof item.settlementId === 'string' && typeof item.txHash === 'string' && item.prepared) as PendingSettlementReport[];
    return { budget, settlement };
  } catch {
    return { budget: [], settlement: [] };
  }
}

function newEditor(): EditorState {
  const start = new Date();
  const end = new Date(start.getTime() + 7 * 24 * 3600 * 1000);
  return {
    title: '', goal: '', audience: '', offerText: '', offerConditions: [], channels: ['QR', 'PROMOTER'], channelCopies: {},
    executionSteps: [], successMetrics: [], assumptions: [], risks: [], marketingBudgetFen: null, rewardInput: '1',
    maxConversions: 10, startsAt: start.toISOString(), expiresAt: end.toISOString(),
  };
}

function lines(value: string): string[] { return value.split('\n').map(item => item.trim()).filter(Boolean); }
function textLines(value: string[] | undefined): string { return (value ?? []).join('\n'); }
function strList(value: unknown): string[] { return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []; }
function copyMap(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {};
  return Object.fromEntries(Object.entries(value as Record<string, unknown>).filter((entry): entry is [string, string] => typeof entry[1] === 'string'));
}
function copyMapToText(map: Record<string, string>): string { return Object.entries(map).map(([key, value]) => `${key}: ${value}`).join('\n'); }
function parseCopyText(text: string): Record<string, string> {
  const result: Record<string, string> = {};
  text.split('\n').forEach(line => { const index = line.indexOf(':'); if (index > 0) { const key = line.slice(0, index).trim(); const value = line.slice(index + 1).trim(); if (key && value) result[key] = value; } });
  return result;
}
function statusTone(status: string): 'green' | 'orange' | 'neutral' | 'red' {
  if (['ACTIVE', 'SETTLED', 'CONFIRMED'].includes(status)) return 'green';
  if (['PENDING', 'SETTLEMENT_PENDING', 'PREPARED', 'APPROVED', 'UNKNOWN', 'DRAFT'].includes(status)) return 'orange';
  if (['FAILED', 'REJECTED', 'CANCELLED'].includes(status)) return 'red';
  return 'neutral';
}
function dateTimeText(value: string | null | undefined): string {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false });
}
function errorLabel(code: string | null | undefined): string { return code ? ERROR_CODE_LABEL[code] ?? code : ''; }

export function AcquisitionPage() {
  const [chainConfig, setChainConfig] = useState<AcqChainConfig | null>(null);
  const [disabled, setDisabled] = useState(false);
  const [profile, setProfile] = useState<AcqProfile | null>(null);
  const [modelStatus, setModelStatus] = useState<AcqModelStatus | null>(null);
  const [campaigns, setCampaigns] = useState<AcqCampaign[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AcqCampaign | null>(null);
  const [conversions, setConversions] = useState<AcqConversion[]>([]);
  const [summary, setSummary] = useState<AcqSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [profileForm, setProfileForm] = useState({ industry: '', storeName: '', region: '', serviceName: '', servicePrice: '', serviceRules: '', brandTone: '', targetAudience: '', constraints: '' });
  const [genForm, setGenForm] = useState(() => { const start = new Date(); const end = new Date(start.getTime() + 7 * 24 * 3600 * 1000); return { goal: '', serviceId: '', offerHint: '', budgetYuan: '', startsAt: isoToLocalInput(start.toISOString()), expiresAt: isoToLocalInput(end.toISOString()), channels: ['QR', 'PROMOTER'] as AcqChannel[] }; });
  const [editor, setEditor] = useState<EditorState>(newEditor);
  const [draftMeta, setDraftMeta] = useState<DraftMeta | null>(null);
  const [editorId, setEditorId] = useState<string | null>(null);
  const [editorVersion, setEditorVersion] = useState<number | null>(null);
  const [editorDirty, setEditorDirty] = useState(false);
  const [confirmChecked, setConfirmChecked] = useState(false);

  const [linkLabel, setLinkLabel] = useState('门店自有二维码');
  const [linkPromoter, setLinkPromoter] = useState('');
  const [qrMap, setQrMap] = useState<Record<string, string>>({});
  const [rejecting, setRejecting] = useState<{ id: string; reason: string } | null>(null);

  const [walletAddress, setWalletAddress] = useState('');
  const [walletChain, setWalletChain] = useState<number | null>(null);
  const [walletNotice, setWalletNotice] = useState('');
  const [preparedBudget, setPreparedBudget] = useState<AcqPreparedBudget | null>(null);
  const [preparedSettlement, setPreparedSettlement] = useState<AcqPreparedSettlement | null>(null);
  const [activeSettlementId, setActiveSettlementId] = useState<string | null>(null);
  const [pendingBudgetReports, setPendingBudgetReports] = useState<PendingBudgetReport[]>(() => readPendingReports().budget);
  const [pendingSettlementReports, setPendingSettlementReports] = useState<PendingSettlementReport[]>(() => readPendingReports().settlement);
  const selectedIdRef = useRef<string | null>(null);

  useEffect(() => {
    try {
      if (pendingBudgetReports.length || pendingSettlementReports.length) {
        window.sessionStorage.setItem(PENDING_REPORT_STORAGE_KEY, JSON.stringify({ budget: pendingBudgetReports, settlement: pendingSettlementReports }));
      } else {
        window.sessionStorage.removeItem(PENDING_REPORT_STORAGE_KEY);
      }
    } catch { /* sessionStorage may be unavailable; the in-memory report still protects this page session. */ }
  }, [pendingBudgetReports, pendingSettlementReports]);

  const symbol = chainConfig?.currency.symbol || '测试币';
  const decimals = chainConfig?.currency.decimals ?? 18;

  const applyProfile = useCallback((value: AcqProfile | null) => {
    setProfile(value);
    const first = value?.services?.[0];
    setProfileForm({
      industry: value?.industry ?? '', storeName: value?.store_name ?? '', region: value?.region ?? '',
      serviceName: first?.name ?? '', servicePrice: first?.price_fen !== null && first?.price_fen !== undefined ? (first.price_fen / 100).toFixed(2) : '',
      serviceRules: first?.rules ?? '', brandTone: value?.brand_tone ?? '', targetAudience: value?.target_audience ?? '',
      constraints: textLines(value?.constraints ?? []),
    });
  }, []);

  const selectCampaign = useCallback((id: string | null) => {
    if (selectedIdRef.current !== id) {
      // Pending signatures belong to the previously selected campaign; never carry them across campaigns.
      setPreparedBudget(null);
      setPreparedSettlement(null);
      setActiveSettlementId(null);
    }
    selectedIdRef.current = id;
    setSelectedId(id);
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      try {
        const config = await acqApi.chainConfig();
        if (!alive) return;
        setChainConfig(config);
        try {
          const profileResponse = await acqApi.profile();
          if (!alive) return;
          setProfile(profileResponse.profile);
          setModelStatus(profileResponse.model_status);
          const first = profileResponse.profile?.services?.[0];
          setProfileForm({
            industry: profileResponse.profile?.industry ?? '', storeName: profileResponse.profile?.store_name ?? '', region: profileResponse.profile?.region ?? '',
            serviceName: first?.name ?? '', servicePrice: first?.price_fen !== null && first?.price_fen !== undefined ? (first.price_fen / 100).toFixed(2) : '',
            serviceRules: first?.rules ?? '', brandTone: profileResponse.profile?.brand_tone ?? '', targetAudience: profileResponse.profile?.target_audience ?? '',
            constraints: textLines(profileResponse.profile?.constraints ?? []),
          });
          const list = await acqApi.campaigns();
          if (!alive) return;
          setCampaigns(list.items);
          if (list.items.length && !selectedIdRef.current) selectCampaign(list.items[0].id);
        } catch (reason) {
          if (errorCodeOf(reason) === 'ACQUISITION_DISABLED') { if (alive) setDisabled(true); return; }
          throw reason;
        }
      } catch (reason) {
        if (alive) setError(friendlyError(reason));
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [selectCampaign]);

  const refreshSelected = useCallback(async (id: string, silent = false) => {
    try {
      const [campaign, conversionRows, summaryRow] = await Promise.all([acqApi.campaign(id), acqApi.conversions(id), acqApi.summary(id)]);
      if (selectedIdRef.current !== id) return;
      setDetail(campaign); setConversions(conversionRows); setSummary(summaryRow);
    } catch (reason) { if (!silent && selectedIdRef.current === id) setError(friendlyError(reason)); }
  }, []);

  useEffect(() => {
    selectedIdRef.current = selectedId;
    if (selectedId) void refreshSelected(selectedId);
    else { setDetail(null); setConversions([]); setSummary(null); }
  }, [selectedId, refreshSelected]);

  async function reload(targetId?: string | null) {
    const list = await acqApi.campaigns();
    setCampaigns(list.items);
    const target = targetId ?? selectedIdRef.current;
    if (target) {
      if (target !== selectedIdRef.current) selectCampaign(target);
      await refreshSelected(target, true);
    }
  }

  const budgetPending = detail?.budget_tx_status === 'PENDING' || detail?.budget_tx_status === 'UNKNOWN';
  const settlementPending = conversions.some(row => row.status === 'SETTLEMENT_PENDING' || row.status === 'UNKNOWN' || row.settlement?.tx_status === 'PENDING' || row.settlement?.tx_status === 'UNKNOWN');
  useEffect(() => {
    if (!selectedId || (!budgetPending && !settlementPending)) return;
    const timer = window.setInterval(() => { void refreshSelected(selectedId, true); }, 6000);
    return () => window.clearInterval(timer);
  }, [selectedId, budgetPending, settlementPending, refreshSelected]);

  useEffect(() => {
    const provider = walletProvider() as (Eip1193Provider & { on?: (event: string, handler: (...args: unknown[]) => void) => void; removeListener?: (event: string, handler: (...args: unknown[]) => void) => void }) | null;
    if (!provider?.on) return;
    const onAccounts = (...args: unknown[]) => { const accounts = args[0]; if (Array.isArray(accounts) && typeof accounts[0] === 'string') setWalletAddress(accounts[0]); };
    const onChain = (...args: unknown[]) => { const parsed = Number.parseInt(String(args[0]), 16); if (Number.isFinite(parsed)) setWalletChain(parsed); };
    provider.on('accountsChanged', onAccounts);
    provider.on('chainChanged', onChain);
    return () => { provider.removeListener?.('accountsChanged', onAccounts); provider.removeListener?.('chainChanged', onChain); };
  }, []);

  const shareUrls = useMemo(() => {
    const urls: string[] = [];
    if (detail?.status === 'ACTIVE' && detail.public_url) urls.push(detail.public_url);
    (detail?.links ?? []).forEach(link => { if (link.status === 'ACTIVE' && link.share_url) urls.push(link.share_url); });
    return urls;
  }, [detail]);
  useEffect(() => {
    let alive = true;
    (async () => {
      const entries: [string, string][] = [];
      for (const url of shareUrls) {
        try { entries.push([url, await QRCode.toDataURL(url, { width: 360, margin: 1 })]); } catch { /* QR rendering is optional; link stays copyable. */ }
      }
      if (alive) setQrMap(Object.fromEntries(entries));
    })();
    return () => { alive = false; };
  }, [shareUrls]);

  const activeSettlement = useMemo(() => {
    if (!activeSettlementId) return null;
    for (const row of conversions) if (row.settlement?.id === activeSettlementId) return row.settlement;
    return null;
  }, [activeSettlementId, conversions]);

  function patchEditor(patch: Partial<EditorState>) { setEditor(current => ({ ...current, ...patch })); setEditorDirty(true); }
  function scrollTo(id: string) { document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  async function copyText(text: string, label: string) {
    try { await navigator.clipboard.writeText(text); setNotice(`${label}已复制`); } catch { setError('无法访问剪贴板，请手动复制链接。'); }
  }
  function downloadDataUrl(dataUrl: string, filename: string) {
    const anchor = document.createElement('a'); anchor.href = dataUrl; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); anchor.remove();
  }

  // ------------------------------------------------------------------ profile
  async function saveProfile() {
    setBusy('profile'); setError(''); setNotice('');
    try {
      let priceFen: number | null = null;
      if (profileForm.servicePrice.trim()) {
        priceFen = parseYuanToFen(profileForm.servicePrice);
        if (priceFen === null) throw new Error('服务价格格式不正确，请输入最多两位小数的金额（元）。');
      }
      const services = profileForm.serviceName.trim() ? [{ service_id: profile?.services?.[0]?.service_id ?? 'svc-1', name: profileForm.serviceName.trim(), price_fen: priceFen, rules: profileForm.serviceRules.trim(), confirmed: true }] : [];
      const response = await acqApi.saveProfile({ industry: profileForm.industry.trim(), store_name: profileForm.storeName.trim(), region: profileForm.region.trim(), services, brand_tone: profileForm.brandTone.trim(), target_audience: profileForm.targetAudience.trim(), constraints: lines(profileForm.constraints) });
      applyProfile(response.profile); setModelStatus(response.model_status); setNotice('门店获客档案已保存');
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  // ------------------------------------------------------------------ generate + draft
  async function generateDraft() {
    setBusy('generate'); setError(''); setNotice('');
    try {
      if (!genForm.goal.trim()) throw new Error('请填写活动目标。');
      let budgetFen: number | null = null;
      if (genForm.budgetYuan.trim()) { budgetFen = parseYuanToFen(genForm.budgetYuan); if (budgetFen === null) throw new Error('营销预算格式不正确，请输入最多两位小数的金额（元）。'); }
      const startsAt = localInputToIso(genForm.startsAt); const expiresAt = localInputToIso(genForm.expiresAt);
      if (!(new Date(expiresAt).getTime() > new Date(startsAt).getTime())) throw new Error('结束时间必须晚于开始时间。');
      if (!genForm.channels.length) throw new Error('请至少选择一个推广渠道。');
      const response = await acqApi.generate({ goal: genForm.goal.trim(), service_id: genForm.serviceId || null, offer_hint: genForm.offerHint.trim(), marketing_budget_fen: budgetFen, starts_at: startsAt, expires_at: expiresAt, channels: genForm.channels });
      const draft = response.draft;
      setEditor({
        title: draft.title, goal: draft.goal, audience: draft.audience, offerText: draft.offer_text, offerConditions: [...draft.offer_conditions],
        channels: [...genForm.channels], channelCopies: copyMap(draft.channel_copies), executionSteps: [...draft.execution_steps],
        successMetrics: [...draft.success_metrics], assumptions: [...draft.assumptions], risks: [...draft.risks],
        marketingBudgetFen: response.marketing_budget_fen, rewardInput: editor.rewardInput || '1', maxConversions: editor.maxConversions,
        startsAt, expiresAt,
      });
      setDraftMeta({ mode: response.generation_mode, model: response.model, fallback: response.fallback_reason, missing: response.missing_fields });
      setEditorId(null); setEditorVersion(null); setEditorDirty(true); setConfirmChecked(false); setPreparedBudget(null);
      setNotice(response.generation_mode === 'MODEL' ? `AI 已生成活动方案（${response.model ?? '模型'}），请核对并编辑后保存草稿。` : '当前使用模板模式生成活动方案（未配置或未调用 AI 模型），请核对并编辑后保存草稿。');
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function saveDraft() {
    setBusy('save'); setError(''); setNotice('');
    try {
      if (!editor.title.trim() || !editor.offerText.trim()) throw new Error('活动标题与优惠内容不能为空。');
      if (!(new Date(editor.expiresAt).getTime() > new Date(editor.startsAt).getTime())) throw new Error('结束时间必须晚于开始时间。');
      const units = parseTokenToUnits(editor.rewardInput);
      if (units === null || units === '0') throw new Error('请输入大于 0 的单次奖励（测试币，最多 18 位小数）。');
      if (!Number.isInteger(editor.maxConversions) || editor.maxConversions < 1) throw new Error('最大奖励次数必须为正整数。');
      const body = buildCampaignBody({ ...editor, rewardUnits: units });
      if (editorId) {
        const updated = await acqApi.updateCampaign(editorId, { ...body, expected_version: editorVersion ?? 1 });
        setEditorVersion(updated.version); setEditorDirty(false); setConfirmChecked(false); setPreparedBudget(null);
        setNotice(`已保存为新版本 v${updated.version}。修改后需重新审批，才能生成推广链接或进行链上操作。`);
        await reload(updated.id);
      } else {
        const created = await acqApi.createCampaign(body);
        setEditorId(created.id); setEditorVersion(created.version); setEditorDirty(false); setConfirmChecked(false); setPreparedBudget(null);
        setNotice(`已保存为活动草稿 v${created.version}，请在「活动审批预览」核对并批准。`);
        await reload(created.id);
      }
      scrollTo('acq-sec-3');
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  function loadCampaignIntoEditor(campaign: AcqCampaign) {
    setEditor({
      title: campaign.title, goal: campaign.goal, audience: campaign.audience, offerText: campaign.offer.offer_text,
      offerConditions: [...campaign.offer.offer_conditions], channels: [...campaign.channels], channelCopies: copyMap(campaign.content.channel_copies),
      executionSteps: strList(campaign.content.execution_steps), successMetrics: strList(campaign.content.success_metrics),
      assumptions: strList(campaign.content.assumptions), risks: strList(campaign.content.risks),
      marketingBudgetFen: campaign.marketing_budget_fen, rewardInput: formatUnits(campaign.reward_per_conversion_units), maxConversions: campaign.max_conversions,
      startsAt: campaign.starts_at, expiresAt: campaign.expires_at,
    });
    setDraftMeta(null); setEditorId(campaign.id); setEditorVersion(campaign.version); setEditorDirty(true); setConfirmChecked(false); setPreparedBudget(null);
    setNotice(`已把活动「${campaign.title}」v${campaign.version} 载入编辑区，修改后点击「保存为新版本」。`);
    scrollTo('acq-sec-2');
  }

  // ------------------------------------------------------------------ approval & lifecycle
  async function approveCurrent() {
    if (!detail) return;
    setBusy('approve'); setError(''); setNotice('');
    try {
      const approved = await acqApi.approve(detail.id, detail.version);
      setConfirmChecked(false);
      setNotice(`已批准版本 v${approved.approved_version}（内容指纹 ${shortHash(approved.approved_content_hash)}）。现在可以生成推广链接并准备链上预算。`);
      await reload(approved.id);
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function endCurrent(campaignId?: string) {
    const id = campaignId ?? detail?.id;
    if (!id) return;
    if (!window.confirm('结束后公开活动页将不可访问，且活动不能再启用。确认结束？')) return;
    setBusy('end'); setError(''); setNotice('');
    try { await acqApi.end(id); setPreparedBudget(null); setPreparedSettlement(null); setNotice('活动已结束'); await reload(id); } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  // ------------------------------------------------------------------ links
  async function createLink() {
    if (!detail) return;
    setBusy('link'); setError(''); setNotice('');
    try {
      const promoter = linkPromoter.trim();
      if (promoter && !/^0x[0-9a-fA-F]{40}$/.test(promoter)) throw new Error('推广员钱包地址格式不正确（应为 0x 开头的 40 位十六进制地址）。');
      const created = await acqApi.createLink(detail.id, { channel_label: linkLabel.trim() || (promoter ? '推广员链接' : '商家自有'), promoter_address: promoter || null });
      setLinkPromoter('');
      setNotice(created.has_reward ? '推广员来源链接已生成，顾客领取并由你确认后，将为该推广员生成结算交易。' : '活动链接已生成，此来源不含推广员奖励。');
      await reload(detail.id);
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function revokeLink(linkId: string) {
    if (!detail) return;
    setBusy('revoke'); setError(''); setNotice('');
    try { await acqApi.revokeLink(linkId); setNotice('链接已撤销，新的访问将不再归因该来源。'); await reload(detail.id); } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function activateCurrent() {
    if (!detail) return;
    setBusy('activate'); setError(''); setNotice('');
    try { await acqApi.activate(detail.id); setNotice('活动已启用！公开页与推广链接现在可以访问，顾客可匿名领取演示优惠。'); await reload(detail.id); } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  // ------------------------------------------------------------------ conversions
  async function confirmConversion(conversionId: string) {
    setBusy('confirm'); setError(''); setNotice('');
    try { const result = await acqApi.confirmConversion(conversionId); setNotice(result.has_reward ? `转化已确认，已固化奖励金额 ${formatUnits(result.reward_units, decimals)} ${symbol} 与结算摘要。` : '转化已确认（无推广员奖励来源，不产生链上奖励）。'); if (selectedId) await refreshSelected(selectedId, true); } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function rejectConversion() {
    if (!rejecting) return;
    setBusy('reject'); setError(''); setNotice('');
    try {
      if (!rejecting.reason.trim()) throw new Error('请填写拒绝原因。');
      await acqApi.rejectConversion(rejecting.id, rejecting.reason.trim());
      setRejecting(null); setNotice('已拒绝该转化'); if (selectedId) await refreshSelected(selectedId, true);
    } catch (reason) { setError(friendlyError(reason)); } finally { setBusy(''); }
  }

  // ------------------------------------------------------------------ wallet
  async function ensureWalletReady(): Promise<{ provider: Eip1193Provider; address: string } | null> {
    const provider = walletProvider();
    if (!provider) { setWalletNotice('未检测到浏览器钱包（window.ethereum）。请安装 MetaMask 等 EIP-1193 兼容钱包，并在钱包中添加 ME 测试网后刷新页面。'); return null; }
    if (!chainConfig?.enabled || !chainConfig.chain_id) { setWalletNotice('ME Network 尚未在服务端配置完成（缺少 chain id / 合约 / RPC），暂不能进行链上签名。'); return null; }
    let address = walletAddress;
    try {
      if (!address) { const accounts = await requestWalletAccounts(provider); address = accounts[0] ?? ''; setWalletAddress(address); }
      if (!address) { setWalletNotice('钱包未返回账户，请在钱包中解锁并授权连接。'); return null; }
      const current = await walletChainId(provider);
      setWalletChain(current);
      if (current !== chainConfig.chain_id) {
        setWalletNotice(`当前钱包网络 chainId=${current}，正在请求切换到「${chainConfig.network_name || chainConfig.chain_id}」…`);
        await switchWalletChain(provider, chainConfig);
        const after = await walletChainId(provider);
        setWalletChain(after);
        if (after !== chainConfig.chain_id) { setWalletNotice(`钱包仍在错误网络（chainId=${after}），已禁止发送交易。`); return null; }
      }
      setWalletNotice('');
      return { provider, address };
    } catch (reason) {
      setWalletNotice(friendlyError(reason)); return null;
    }
  }

  async function connectWallet() {
    setBusy('wallet');
    try { const ready = await ensureWalletReady(); if (ready) setWalletNotice('钱包已连接，网络与 ME 测试网一致，可以准备交易。'); } finally { setBusy(''); }
  }

  async function switchNetwork() {
    const provider = walletProvider();
    if (!provider || !chainConfig) return;
    try { await switchWalletChain(provider, chainConfig); const after = await walletChainId(provider); setWalletChain(after); setWalletNotice(after === chainConfig.chain_id ? '网络已切换到 ME 测试网。' : '网络仍未切换成功，已禁止发送交易。'); }
    catch (reason) { setWalletNotice(friendlyError(reason)); }
  }

  async function prepareBudget() {
    if (!detail) return;
    const campaignId = detail.id;
    setBusy('prepare-budget'); setError(''); setNotice(''); setWalletNotice('');
    try {
      const ready = await ensureWalletReady(); if (!ready) return;
      const prepared = await acqApi.prepareChain(campaignId, ready.address);
      if (selectedIdRef.current !== campaignId) return;
      setPreparedBudget(prepared);
      setWalletNotice('预算交易参数已生成，请核对活动、单次奖励、总预算、网络与合约后，在钱包中确认签名。');
      await refreshSelected(campaignId, true);
    } catch (reason) { setWalletNotice(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function reportBudget(campaignId: string, txHash: string) {
    setBusy('report-budget'); setError('');
    try {
      await acqApi.submitBudget(campaignId, txHash);
      setPendingBudgetReports(current => current.filter(row => row.txHash !== txHash));
      setPreparedBudget(current => current && current.campaign_id === campaignId ? null : current);
      setWalletNotice(`预算交易已提交（${shortHash(txHash)}），正在等待 ME 测试网回执核验；核验通过后才能启用活动。`);
      if (selectedIdRef.current === campaignId) await reload(campaignId);
    } catch (reason) {
      if (selectedIdRef.current === campaignId) {
        try {
          const current = await acqApi.campaign(campaignId);
          if (selectedIdRef.current === campaignId) setDetail(current);
          if (current.budget_tx_hash === txHash && ['PENDING', 'CONFIRMED', 'UNKNOWN'].includes(current.budget_tx_status)) {
            setPendingBudgetReports(rows => rows.filter(row => row.txHash !== txHash));
            setPreparedBudget(row => row && row.campaign_id === campaignId ? null : row);
            setWalletNotice(`预算交易（${shortHash(txHash)}）已存在于后台记录，无需重复上报。`);
            return;
          }
        } catch { /* status lookup failed too; keep the hash for retry. */ }
      }
      setWalletNotice(`交易已由钱包广播（${shortHash(txHash)}），但后台上报失败：${friendlyError(reason)}。请点击「重试上报同一交易」，不要重新签名发送第二笔交易。`);
    } finally { setBusy(''); }
  }

  async function signBudget() {
    if (!detail || !preparedBudget) return;
    if (preparedBudget.campaign_id !== detail.id || detail.status !== 'APPROVED') {
      setWalletNotice('待签名预算交易与当前活动不一致，请重新选择对应活动并生成参数。');
      return;
    }
    const campaignId = preparedBudget.campaign_id;
    setBusy('sign-budget'); setError(''); setWalletNotice('');
    try {
      const ready = await ensureWalletReady(); if (!ready) return;
      if (selectedIdRef.current !== campaignId) { setWalletNotice('当前已切换到其他活动，已禁止发送原活动的待签名预算交易。'); return; }
      if (ready.address.toLowerCase() !== preparedBudget.from.toLowerCase()) { setWalletNotice(`当前钱包账户 ${shortAddress(ready.address)} 与预算发起地址 ${shortAddress(preparedBudget.from)} 不一致，请在钱包中切换到绑定账户。已禁止发送交易。`); return; }
      let txHash: string;
      try { txHash = await sendWalletTransaction(ready.provider, preparedBudget); }
      catch (reason) { if (walletErrorCode(reason) === 4001) { setWalletNotice('你已取消签名，交易未提交；可稍后重新点击签名。'); return; } throw reason; }
      setPendingBudgetReports(current => [...current.filter(row => row.txHash !== txHash), { campaignId, txHash, prepared: preparedBudget }]);
      await reportBudget(campaignId, txHash);
    } catch (reason) { setWalletNotice(friendlyError(reason)); } finally { setBusy(''); }
  }

  async function prepareSettlementFor(conversionId: string) {
    if (!detail) return;
    const campaignId = detail.id;
    setBusy('prepare-settle'); setError(''); setNotice(''); setWalletNotice('');
    try {
      const ready = await ensureWalletReady(); if (!ready) { scrollTo('acq-sec-6'); return; }
      const prepared = await acqApi.prepareSettlement(conversionId);
      if (selectedIdRef.current !== campaignId) return;
      setPreparedSettlement(prepared); setActiveSettlementId(prepared.settlement_id);
      setWalletNotice('结算交易参数已生成，请核对单笔奖励、推广员地址、网络与合约后，在钱包中确认签名。');
      await refreshSelected(campaignId, true); scrollTo('acq-sec-6');
    } catch (reason) { setWalletNotice(friendlyError(reason)); scrollTo('acq-sec-6'); } finally { setBusy(''); }
  }

  async function reportSettlement(campaignId: string, settlementId: string, txHash: string) {
    setBusy('report-settle'); setError('');
    try {
      await acqApi.submitSettlement(settlementId, txHash);
      setPendingSettlementReports(current => current.filter(row => row.txHash !== txHash));
      setPreparedSettlement(current => current && current.settlement_id === settlementId ? null : current);
      setActiveSettlementId(settlementId);
      setWalletNotice(`结算交易已提交（${shortHash(txHash)}），等待后台核验链上 RewardPaid 事件；核验通过前不会显示为已结算。`);
      if (selectedIdRef.current === campaignId) await reload(campaignId);
    } catch (reason) {
      try {
        const current = await acqApi.settlement(settlementId);
        if (current.tx_hash === txHash && ['PENDING', 'UNKNOWN', 'SETTLED'].includes(current.tx_status)) {
          setPendingSettlementReports(rows => rows.filter(row => row.txHash !== txHash));
          setPreparedSettlement(row => row && row.settlement_id === settlementId ? null : row);
          if (selectedIdRef.current === campaignId) setActiveSettlementId(settlementId);
          setWalletNotice(current.tx_status === 'SETTLED'
            ? `结算交易（${shortHash(txHash)}）已通过后台核验，无需重复上报。`
            : `结算交易（${shortHash(txHash)}）已存在于后台记录，等待链上核验。`);
          if (selectedIdRef.current === campaignId) await reload(campaignId);
          return;
        }
      } catch { /* status lookup failed too; keep the hash for retry. */ }
      setWalletNotice(`结算交易已由钱包广播（${shortHash(txHash)}），但后台上报失败：${friendlyError(reason)}。请点击「重试上报同一交易」，不要重新签名发送第二笔交易。`);
    } finally { setBusy(''); }
  }

  async function signSettlement() {
    if (!detail || !preparedSettlement) return;
    if (preparedSettlement.campaign_id !== detail.id) {
      setWalletNotice('待签名结算交易与当前活动不一致，请重新选择对应活动并生成结算参数。');
      return;
    }
    const { campaign_id: campaignId, settlement_id: settlementId } = preparedSettlement;
    setBusy('sign-settle'); setError(''); setWalletNotice('');
    try {
      const ready = await ensureWalletReady(); if (!ready) return;
      if (selectedIdRef.current !== campaignId) { setWalletNotice('当前已切换到其他活动，已禁止发送原活动的待签名结算交易。'); return; }
      if (ready.address.toLowerCase() !== preparedSettlement.from.toLowerCase()) { setWalletNotice(`当前钱包账户 ${shortAddress(ready.address)} 与活动结算钱包 ${shortAddress(preparedSettlement.from)} 不一致，已禁止发送交易。`); return; }
      let txHash: string;
      try { txHash = await sendWalletTransaction(ready.provider, preparedSettlement); }
      catch (reason) { if (walletErrorCode(reason) === 4001) { setWalletNotice('你已取消签名，未提交结算交易，不会记为失败；可稍后重新签名。'); return; } throw reason; }
      setPendingSettlementReports(current => [...current.filter(row => row.txHash !== txHash), { campaignId, settlementId, txHash, prepared: preparedSettlement }]);
      await reportSettlement(campaignId, settlementId, txHash);
    } catch (reason) { setWalletNotice(friendlyError(reason)); } finally { setBusy(''); }
  }

  // ------------------------------------------------------------------ render guards
  if (loading) return <Loading text="正在读取获客 Agent 数据…" />;
  if (disabled) return <div className="acq-page"><section className="acq-card acq-disabled"><h2>获客 Agent 尚未开启</h2><p>服务端当前 <code>ACQUISITION_ENABLED=false</code>。请配置 ME Network 测试网参数后开启功能开关，再刷新本页。</p></section></div>;

  const editingExisting = Boolean(editorId);
  const budgetForDetail = preparedBudget && detail && preparedBudget.campaign_id === detail.id && detail.status === 'APPROVED' ? preparedBudget : null;
  const pendingBudgetForDetail = detail ? pendingBudgetReports.find(item => item.campaignId === detail.id) ?? null : null;
  const preparedSettlementForDetail = preparedSettlement && detail && preparedSettlement.campaign_id === detail.id ? preparedSettlement : null;
  const pendingSettlementForDetail = detail ? pendingSettlementReports.find(item => item.campaignId === detail.id) ?? null : null;
  const editorUnits = parseTokenToUnits(editor.rewardInput);
  const editorBudgetUnits = editorUnits !== null && editorUnits !== '0' ? (BigInt(editorUnits) * BigInt(Math.max(1, Math.floor(editor.maxConversions)))).toString() : null;

  return <div className="acq-page">
    <header className="acq-header">
      <div>
        <span className="eyebrow">获客 Agent · 实体商家活动与链上奖励结算</span>
        <h1>灶掌柜获客工作台</h1>
        <p className="acq-subtitle">用 AI/模板生成到店活动，匿名顾客领取，商家确认转化，并通过 ME Network 测试网完成可核验的推广奖励结算。</p>
      </div>
      <div className="acq-header-badges">
        <Badge tone="orange">演示数据 · 非真实收入</Badge>
        <Badge tone={chainConfig?.enabled ? 'green' : 'neutral'}>{chainConfig?.network_name || 'ME Network'} {chainConfig?.chain_id ? `· chainId ${chainConfig.chain_id}` : '· 未配置'}</Badge>
      </div>
    </header>
    <nav className="acq-steps" aria-label="页面区块导航">
      {[['acq-sec-1', '① 获客工作台'], ['acq-sec-2', '② 创建活动'], ['acq-sec-3', '③ 活动审批预览'], ['acq-sec-4', '④ 推广渠道'], ['acq-sec-5', '⑤ 转化确认'], ['acq-sec-6', '⑥ 钱包与结算'], ['acq-sec-7', '⑦ 活动复盘']].map(([id, label]) => <button key={id} type="button" onClick={() => scrollTo(id)}>{label}</button>)}
    </nav>
    {error && <ErrorBox message={error} />}
    {notice && <div className="acq-notice acq-notice-ok" role="status">{notice}</div>}

    {/* ① 工作台 */}
    <section id="acq-sec-1" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">① 获客工作台</span><h2>活动总览与当前活动</h2></div><button className="acq-btn acq-btn-primary" onClick={() => scrollTo('acq-sec-2')}><Icon name="plus" size={16} />新建获客活动</button></div>
      <div className="acq-metrics">
        <div className="acq-metric"><span>活动数</span><strong>{campaigns.length}</strong><small>当前门店获客活动</small></div>
        <div className="acq-metric"><span>访问 / 参与（链下系统记录）</span><strong>{summary ? `${summary.off_chain.views} / ${summary.off_chain.claims}` : '—'}</strong><small>{selectedId ? '来自所选活动的匿名事件' : '请选择活动'}</small></div>
        <div className="acq-metric"><span>待确认转化</span><strong>{summary ? summary.off_chain.pending_conversions : '—'}</strong><small>需商家确认或拒绝</small></div>
        <div className="acq-metric"><span>链上已结算奖励（ME 测试网核验）</span><strong>{summary ? `${formatUnits(summary.on_chain.settled_amount_chain_units, decimals)} ${symbol}` : '—'}</strong><small>仅统计回执核验通过（RewardPaid）</small></div>
      </div>
      {campaigns.length === 0 ? <EmptyState icon="spark" title="还没有获客活动">先在「创建活动」填写门店档案并生成第一个活动草案。</EmptyState> : <div className="acq-table-wrap"><table className="acq-table"><thead><tr><th>活动</th><th>状态</th><th>版本</th><th>优惠</th><th>访问 / 参与</th><th>待确认</th><th>已结算</th><th>操作</th></tr></thead><tbody>
        {campaigns.map(campaign => <tr key={campaign.id} className={campaign.id === selectedId ? 'acq-row-active' : ''} onClick={() => selectCampaign(campaign.id)}>
          <td><strong>{campaign.title}</strong><small>{campaign.channels.join(' / ')} · {dateTimeText(campaign.expires_at)} 截止</small></td>
          <td><Badge tone={statusTone(campaign.status)}>{CAMPAIGN_STATUS_LABEL[campaign.status] ?? campaign.status}</Badge></td>
          <td>v{campaign.version}{campaign.approved_version === campaign.version ? ' · 已批准' : ''}</td>
          <td>{campaign.offer.offer_text}</td>
          <td>{campaign.stats ? `${campaign.stats.views} / ${campaign.stats.claims}` : '—'}</td>
          <td>{campaign.stats ? campaign.stats.pending_conversions : '—'}</td>
          <td>{campaign.stats ? `${campaign.stats.settled_count} 笔` : '—'}</td>
          <td className="acq-row-actions" onClick={event => event.stopPropagation()}>
            {(['DRAFT', 'APPROVED'].includes(campaign.status) && !['PENDING', 'CONFIRMED', 'UNKNOWN'].includes(campaign.budget_tx_status) && !pendingBudgetReports.some(item => item.campaignId === campaign.id)) && <button className="acq-btn acq-btn-small" onClick={() => loadCampaignIntoEditor(campaign)}>编辑</button>}
            {!['ENDED', 'CANCELLED'].includes(campaign.status) && <button className="acq-btn acq-btn-small" onClick={event => { event.stopPropagation(); void endCurrent(campaign.id); }}>结束</button>}
          </td>
        </tr>)}
      </tbody></table></div>}
      {detail && <div className="acq-selected-bar"><span>当前操作活动：<strong>{detail.title}</strong>（v{detail.version} · {CAMPAIGN_STATUS_LABEL[detail.status] ?? detail.status}）</span>{!['ENDED', 'CANCELLED'].includes(detail.status) && <button className="acq-btn acq-btn-small" onClick={() => void endCurrent()}>结束当前活动</button>}</div>}
    </section>

    {/* ② 创建活动 */}
    <section id="acq-sec-2" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">② 创建活动</span><h2>门店档案 → AI/模板方案 → 保存草稿</h2></div>{modelStatus && <Badge tone={modelStatus.configured ? 'green' : 'neutral'}>{modelStatus.configured ? `AI 模型：${modelStatus.model}` : '未配置模型 · 模板模式'}</Badge>}</div>
      <div className="acq-two-col">
        <div className="acq-subcard">
          <h3>门店获客档案</h3>
          <p className="acq-hint">{modelStatus?.message || '填写门店信息，用于生成更贴合的活动方案。'}</p>
          <div className="acq-form-grid">
            <label>行业<input value={profileForm.industry} onChange={event => setProfileForm({ ...profileForm, industry: event.target.value })} placeholder="例如：餐饮 / 火锅" /></label>
            <label>门店名称<input value={profileForm.storeName} onChange={event => setProfileForm({ ...profileForm, storeName: event.target.value })} placeholder="例如：灶掌柜牛肉面（西关店）" /></label>
            <label>地区<input value={profileForm.region} onChange={event => setProfileForm({ ...profileForm, region: event.target.value })} placeholder="例如：兰州 · 城关区" /></label>
            <label>主推商品/服务<input value={profileForm.serviceName} onChange={event => setProfileForm({ ...profileForm, serviceName: event.target.value })} placeholder="例如：双人午市套餐" /></label>
            <label>参考价格（元）<input value={profileForm.servicePrice} onChange={event => setProfileForm({ ...profileForm, servicePrice: event.target.value })} placeholder="例如 128.00" inputMode="decimal" /></label>
            <label>使用规则<input value={profileForm.serviceRules} onChange={event => setProfileForm({ ...profileForm, serviceRules: event.target.value })} placeholder="例如：仅限堂食，工作日午市可用" /></label>
            <label className="acq-span-2">品牌语气<input value={profileForm.brandTone} onChange={event => setProfileForm({ ...profileForm, brandTone: event.target.value })} placeholder="例如：亲切、实在、不夸张" /></label>
            <label className="acq-span-2">目标人群<input value={profileForm.targetAudience} onChange={event => setProfileForm({ ...profileForm, targetAudience: event.target.value })} placeholder="例如：周边 1 公里上班族" /></label>
            <label className="acq-span-2">经营约束（每行一条）<textarea rows={2} value={profileForm.constraints} onChange={event => setProfileForm({ ...profileForm, constraints: event.target.value })} placeholder={'不夸大优惠\n不承诺虚假折扣'} /></label>
          </div>
          <button className="acq-btn acq-btn-primary" onClick={() => void saveProfile()} disabled={busy === 'profile'}>{busy === 'profile' ? '保存中…' : '保存门店档案'}</button>
        </div>
        <div className="acq-subcard">
          <h3>生成活动方案</h3>
          <div className="acq-form-grid">
            <label className="acq-span-2">活动目标<input value={genForm.goal} onChange={event => setGenForm({ ...genForm, goal: event.target.value })} placeholder="例如：提升工作日午市客流" /></label>
            <label>主推商品<select value={genForm.serviceId} onChange={event => setGenForm({ ...genForm, serviceId: event.target.value })}><option value="">不指定（按门店档案）</option>{(profile?.services ?? []).map(item => <option key={item.service_id ?? item.name} value={item.service_id ?? ''}>{item.name}</option>)}</select></label>
            <label>优惠方向提示<input value={genForm.offerHint} onChange={event => setGenForm({ ...genForm, offerHint: event.target.value })} placeholder="例如：双人套餐立减 20 元" /></label>
            <label>人民币营销预算（元）<input value={genForm.budgetYuan} onChange={event => setGenForm({ ...genForm, budgetYuan: event.target.value })} placeholder="例如 1000.00" inputMode="decimal" /></label>
            <div className="acq-field-block"><span>推广渠道</span><div className="acq-checks">{([['QR', '门店二维码/自有渠道'], ['PROMOTER', '推广员带客']] as [AcqChannel, string][]).map(([value, label]) => <label key={value} className="acq-check"><input type="checkbox" checked={genForm.channels.includes(value)} onChange={event => setGenForm({ ...genForm, channels: event.target.checked ? [...genForm.channels, value] : genForm.channels.filter(item => item !== value) })} />{label}</label>)}</div></div>
            <label>开始时间<input type="datetime-local" value={genForm.startsAt} onChange={event => setGenForm({ ...genForm, startsAt: event.target.value })} /></label>
            <label>结束时间<input type="datetime-local" value={genForm.expiresAt} onChange={event => setGenForm({ ...genForm, expiresAt: event.target.value })} /></label>
          </div>
          <div className="acq-btn-row">
            <button className="acq-btn acq-btn-primary" onClick={() => void generateDraft()} disabled={busy === 'generate'}><Icon name="spark" size={16} />{busy === 'generate' ? '生成中…' : '生成活动方案'}</button>
            <button className="acq-btn" onClick={() => { setEditor(newEditor()); setDraftMeta(null); setEditorId(null); setEditorVersion(null); setEditorDirty(false); setConfirmChecked(false); setNotice('已重置方案编辑区，可直接手动填写活动内容。'); }}>手动填写空白方案</button>
          </div>
          <p className="acq-hint">人民币营销预算仅作链下估算，与 ME 测试网奖励预算分开核算，不能互相换算；单次链上奖励由你在下方独立填写。</p>
        </div>
      </div>

      <div className="acq-subcard acq-editor">
        <div className="acq-card-head"><div><h3>方案编辑区</h3>{draftMeta && <p className="acq-hint">{draftMeta.mode === 'MODEL' ? `AI 生成（模型：${draftMeta.model ?? '—'}）` : `模板模式生成${draftMeta.fallback ? `：${draftMeta.fallback}` : ''}`}{draftMeta.missing.length > 0 ? ` · 缺失字段：${draftMeta.missing.join('、')}` : ''}</p>}</div><div className="acq-header-badges">{editorId ? <Badge tone="orange">编辑活动 v{editorVersion}·{editorDirty ? '有未保存修改' : '已保存'}</Badge> : <Badge tone="neutral">未保存为活动草稿</Badge>}</div></div>
        <div className="acq-form-grid acq-form-grid-3">
          <label className="acq-span-2">活动标题<input value={editor.title} onChange={event => patchEditor({ title: event.target.value })} placeholder="例如：工作日午市套餐立减" maxLength={120} /></label>
          <label>人民币营销预算<span className="acq-readonly">{formatFen(editor.marketingBudgetFen)}</span></label>
          <label className="acq-span-2">活动目标<input value={editor.goal} onChange={event => patchEditor({ goal: event.target.value })} placeholder="活动要解决的问题" maxLength={500} /></label>
          <label>目标人群<input value={editor.audience} onChange={event => patchEditor({ audience: event.target.value })} placeholder="面向谁" maxLength={500} /></label>
          <label className="acq-span-2">优惠内容（对顾客公开）<input value={editor.offerText} onChange={event => patchEditor({ offerText: event.target.value })} placeholder="例如：双人套餐立减 20 元" maxLength={300} /></label>
          <label>开始时间<input type="datetime-local" value={isoToLocalInput(editor.startsAt)} onChange={event => patchEditor({ startsAt: localInputToIso(event.target.value) })} /></label>
          <label>结束时间<input type="datetime-local" value={isoToLocalInput(editor.expiresAt)} onChange={event => patchEditor({ expiresAt: localInputToIso(event.target.value) })} /></label>
          <div className="acq-field-block"><span>渠道</span><div className="acq-checks">{([['QR', '二维码/自有'], ['PROMOTER', '推广员']] as [AcqChannel, string][]).map(([value, label]) => <label key={value} className="acq-check"><input type="checkbox" checked={editor.channels.includes(value)} onChange={event => patchEditor({ channels: event.target.checked ? [...editor.channels, value] : editor.channels.filter(item => item !== value) })} />{label}</label>)}</div></div>
          <label className="acq-span-3">优惠限制（每行一条，对顾客公开）<textarea rows={2} value={textLines(editor.offerConditions)} onChange={event => patchEditor({ offerConditions: lines(event.target.value) })} placeholder={'工作日 11:00-14:00 可用\n每桌限用一次'} /></label>
          <label className="acq-span-3">渠道文案（每行 “渠道: 文案”，如 QR: 扫码领取午市优惠）<textarea rows={2} value={copyMapToText(editor.channelCopies)} onChange={event => patchEditor({ channelCopies: parseCopyText(event.target.value) })} /></label>
          <label className="acq-span-3">执行步骤（每行一步）<textarea rows={2} value={textLines(editor.executionSteps)} onChange={event => patchEditor({ executionSteps: lines(event.target.value) })} /></label>
          <label className="acq-span-3">成功指标（每行一条）<textarea rows={2} value={textLines(editor.successMetrics)} onChange={event => patchEditor({ successMetrics: lines(event.target.value) })} /></label>
          <label className="acq-span-3">前提假设（每行一条，仅内部可见）<textarea rows={2} value={textLines(editor.assumptions)} onChange={event => patchEditor({ assumptions: lines(event.target.value) })} placeholder="模板/模型给出的前提假设，可自行修改" /></label>
          <label className="acq-span-3">风险提示（每行一条，仅内部可见）<textarea rows={2} value={textLines(editor.risks)} onChange={event => patchEditor({ risks: lines(event.target.value) })} placeholder="模板/模型给出的风险提示，可自行修改" /></label>
          <div className="acq-reward-box acq-span-3">
            <div className="acq-panel-title"><Icon name="shield" size={16} />ME Network 测试网奖励（由商家独立填写，AI 不会自动设定金额）</div>
            <div className="acq-form-grid acq-form-grid-3">
              <label>单次奖励（{symbol}）<input value={editor.rewardInput} onChange={event => patchEditor({ rewardInput: event.target.value })} placeholder="例如 1" inputMode="decimal" /></label>
              <label>最大奖励次数<input type="number" min={1} step={1} value={editor.maxConversions} onChange={event => patchEditor({ maxConversions: Math.floor(Number(event.target.value) || 0) })} /></label>
              <div className="acq-field-block"><span>链上预算合计（单次奖励 × 最大次数）</span><strong className="acq-readonly">{editorBudgetUnits ? `${formatUnits(editorBudgetUnits, decimals)} ${symbol}` : '请输入有效数值'}</strong><small>仅 ME 测试网演示资产，非真实收入；与人民币预算分开核算。</small></div>
            </div>
          </div>
        </div>
        <div className="acq-btn-row">
          <button className="acq-btn acq-btn-primary" onClick={() => void saveDraft()} disabled={busy === 'save'}>{busy === 'save' ? '保存中…' : editingExisting ? `保存为新版本（当前 v${editorVersion}）` : '保存为活动草稿'}</button>
          <span className="acq-hint">{editingExisting ? '已审批的活动修改后会生成新版本并撤销原审批。' : '保存后生成 DRAFT 活动与版本快照，等待审批。'}</span>
        </div>
      </div>
    </section>

    {/* ③ 审批预览 */}
    <section id="acq-sec-3" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">③ 活动审批预览</span><h2>{detail ? `核对并批准：${detail.title}` : '尚未选择活动'}</h2></div>{detail && <Badge tone={statusTone(detail.status)}>{CAMPAIGN_STATUS_LABEL[detail.status] ?? detail.status} · v{detail.version}</Badge>}</div>
      {!detail ? <EmptyState icon="receipt" title="暂无活动可预览">先在「② 创建活动」保存活动草稿。</EmptyState> : <>
        {editorId === detail.id && editorDirty && <p className="acq-notice acq-notice-warn" role="status">编辑区还有未保存的修改；当前审批针对已保存的 v{detail.version}。如需把改动纳入审批，请先点击「保存为新版本」。</p>}
        <div className="acq-two-col">
          <div className="acq-subcard">
            <h3>对顾客公开的内容</h3>
            <dl className="acq-kv">
              <dt>活动标题</dt><dd>{detail.title}</dd>
              <dt>活动目标</dt><dd>{detail.goal || '—'}</dd>
              <dt>目标人群</dt><dd>{detail.audience || '—'}</dd>
              <dt>优惠内容</dt><dd><strong>{detail.offer.offer_text}</strong></dd>
              <dt>优惠限制</dt><dd>{detail.offer.offer_conditions.length ? <ul>{detail.offer.offer_conditions.map((rule, index) => <li key={index}>{rule}</li>)}</ul> : '无额外限制'}</dd>
              <dt>推广渠道</dt><dd>{detail.channels.join(' / ')}</dd>
              <dt>活动时间</dt><dd>{dateTimeText(detail.starts_at)} 至 {dateTimeText(detail.expires_at)}</dd>
            </dl>
            <p className="acq-hint">公开页不会展示商家钱包地址、推广员地址、活动密钥或链上内部参数。</p>
          </div>
          <div className="acq-subcard">
            <h3>预算与奖励（分栏核算）</h3>
            <div className="acq-budget-grid">
              <div className="acq-budget-col acq-budget-cny">
                <span className="acq-eyebrow">人民币营销预算（链下估算）</span>
                <strong>{formatFen(detail.marketing_budget_fen)}</strong>
                <small>{detail.notices.marketing_budget}</small>
              </div>
              <div className="acq-budget-col acq-budget-chain">
                <span className="acq-eyebrow">ME Network 测试网奖励预算（链上）</span>
                <strong>{formatUnits(detail.budget_chain_units, decimals)} {symbol}</strong>
                <ul>
                  <li>单次奖励：{formatUnits(detail.reward_per_conversion_units, decimals)} {symbol}</li>
                  <li>最大奖励次数：{detail.max_conversions}</li>
                  <li>预算校验：{detail.budget_formula_ok ? '单次奖励 × 最大次数 = 预算合计 ✓' : '不符合公式，禁止上链'}</li>
                  <li>网络：{chainConfig?.network_name || '未配置'}（chainId {chainConfig?.chain_id ?? detail.chain_id ?? '未配置'}）</li>
                  <li>合约：{chainConfig?.contract_address ? shortAddress(chainConfig.contract_address) : '未配置'}</li>
                </ul>
                <small>{detail.notices.reward}</small>
              </div>
            </div>
            <dl className="acq-kv">
              <dt>当前版本内容指纹</dt><dd>{detail.approved_content_hash ? shortHash(detail.approved_content_hash) : '批准后生成'}</dd>
              <dt>批准状态</dt><dd>{detail.approved_version === detail.version ? `已批准 v${detail.approved_version}（${dateTimeText(detail.approved_at)}）` : `尚未批准当前 v${detail.version}`}</dd>
            </dl>
            {detail.status === 'DRAFT' ? <div className="acq-approve-box">
              <label className="acq-check"><input type="checkbox" checked={confirmChecked} onChange={event => setConfirmChecked(event.target.checked)} />我已核对以上活动内容、优惠限制、人民币预算与测试网奖励预算，确认批准该版本。</label>
              <button className="acq-btn acq-btn-primary" onClick={() => void approveCurrent()} disabled={!confirmChecked || busy === 'approve'}><Icon name="check" size={16} />{busy === 'approve' ? '批准中…' : `批准版本 v${detail.version}`}</button>
            </div> : detail.status === 'APPROVED' ? <p className="acq-hint">已批准，可在「⑥ 钱包与结算」创建预算交易并启用活动。</p> : detail.status === 'ACTIVE' ? <p className="acq-hint">活动已启用；如需修改内容，请先结束活动再新建（已启用活动不可编辑）。</p> : null}
          </div>
        </div>
      </>}
    </section>

    {/* ④ 推广渠道 */}
    <section id="acq-sec-4" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">④ 推广渠道</span><h2>活动链接、推广员来源与二维码</h2></div></div>
      {!detail ? <EmptyState icon="link" title="请先选择活动">选择或创建活动后管理推广链接。</EmptyState> : <>
        {detail.status === 'ACTIVE' && detail.public_url ? <div className="acq-public-link">
          <div><span className="acq-eyebrow">公开活动页（启用中）</span><code>{detail.public_url}</code></div>
          <div className="acq-btn-row"><button className="acq-btn acq-btn-small" onClick={() => void copyText(detail.public_url!, '活动链接')}>复制链接</button>{qrMap[detail.public_url] && <button className="acq-btn acq-btn-small" onClick={() => downloadDataUrl(qrMap[detail.public_url!], 'campaign-qr.png')}><Icon name="download" size={14} />下载二维码</button>}</div>
          {qrMap[detail.public_url] && <img className="acq-qr" src={qrMap[detail.public_url]} alt="公开活动页二维码" />}
        </div> : <p className="acq-notice acq-notice-warn">{detail.status === 'DRAFT' || detail.approved_version !== detail.version ? '批准当前版本后才能生成推广链接。' : detail.status === 'APPROVED' ? '活动已批准，可先生成推广链接；活动启用后链接才可被顾客访问。' : '活动已结束/取消，历史链接不可再访问。'}</p>}
        {detail.approved_version === detail.version && ['APPROVED', 'ACTIVE'].includes(detail.status) && <div className="acq-link-form">
          <h3>生成新的推广来源链接</h3>
          <div className="acq-form-grid acq-form-grid-3">
            <label>渠道备注<input value={linkLabel} onChange={event => setLinkLabel(event.target.value)} placeholder="例如：门店前台立牌 / 地推员小王" maxLength={60} /></label>
            <label>推广员收款地址（可选，填写后该来源产生链上奖励）<input value={linkPromoter} onChange={event => setLinkPromoter(event.target.value)} placeholder="0x…（留空即为商家自有、不含推广员奖励）" /></label>
            <div className="acq-field-block"><span>&nbsp;</span><button className="acq-btn acq-btn-primary" onClick={() => void createLink()} disabled={busy === 'link'}>{busy === 'link' ? '生成中…' : '生成链接'}</button></div>
          </div>
          <p className="acq-hint">推广员地址由商家填写，私钥始终只在推广员自己的钱包中；留空则顾客领取后不产生链上奖励。</p>
        </div>}
        {detail.links && detail.links.length > 0 ? <div className="acq-link-grid">
          {detail.links.map(link => <article key={link.id} className={`acq-link-card ${link.status === 'REVOKED' ? 'acq-link-revoked' : ''}`}>
            <div className="acq-link-head"><strong>{link.channel_label}</strong><Badge tone={link.status === 'ACTIVE' ? 'green' : 'red'}>{link.status === 'ACTIVE' ? '有效' : '已撤销'}</Badge></div>
            <dl className="acq-kv">
              <dt>参考码</dt><dd><code>{link.referral_code}</code></dd>
              <dt>奖励归属</dt><dd>{link.has_reward ? `推广员 ${shortAddress(link.promoter_address)}` : '商家自有 · 无推广员奖励'}</dd>
              <dt>有效期至</dt><dd>{dateTimeText(link.expires_at)}</dd>
            </dl>
            {link.share_url && <code className="acq-share-url">{link.share_url}</code>}
            <div className="acq-btn-row">
              {link.share_url && <button className="acq-btn acq-btn-small" onClick={() => void copyText(link.share_url!, '来源链接')}>复制</button>}
              {link.share_url && qrMap[link.share_url] && <button className="acq-btn acq-btn-small" onClick={() => downloadDataUrl(qrMap[link.share_url!], `qr-${link.referral_code}.png`)}><Icon name="download" size={14} />下载二维码</button>}
              {link.status === 'ACTIVE' && <button className="acq-btn acq-btn-small" onClick={() => void revokeLink(link.id)} disabled={busy === 'revoke'}>撤销</button>}
            </div>
            {link.share_url && qrMap[link.share_url] && <img className="acq-qr" src={qrMap[link.share_url]} alt={`${link.channel_label} 二维码`} />}
          </article>)}
        </div> : <p className="acq-hint">还没有生成任何推广链接。</p>}
      </>}
    </section>

    {/* ⑤ 转化确认 */}
    <section id="acq-sec-5" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">⑤ 转化确认</span><h2>匿名领取记录（演示数据）</h2></div>{detail && <button className="acq-btn acq-btn-small" onClick={() => void refreshSelected(detail.id)}><Icon name="refresh" size={14} />刷新</button>}</div>
      {!detail ? <EmptyState icon="receipt" title="请先选择活动">选择活动后查看匿名领取与转化。</EmptyState> : conversions.length === 0 ? <EmptyState icon="receipt" title="尚无领取记录">活动启用后，把「④ 推广渠道」的链接或二维码发给顾客；顾客领取后会出现在这里，由你确认到店或拒绝。</EmptyState> : <div className="acq-table-wrap"><table className="acq-table"><thead><tr><th>匿名 claim 短码</th><th>来源</th><th>领取时间</th><th>推广员</th><th>状态</th><th>奖励（测试网）</th><th>链上核验</th><th>操作</th></tr></thead><tbody>
        {conversions.map(row => <tr key={row.id}>
          <td><code>{row.claim_ref}</code><small>演示数据 · 不存储个人信息</small></td>
          <td>{row.channel_label ?? '公开页/未归因'}<small>{row.referral_code ? `参考码 ${row.referral_code}` : '无来源码'}</small></td>
          <td>{dateTimeText(row.created_at)}</td>
          <td>{row.promoter_address ? shortAddress(row.promoter_address) : '—（无奖励）'}</td>
          <td><Badge tone={statusTone(row.status)}>{CONVERSION_STATUS_LABEL[row.status] ?? row.status}</Badge>{row.reject_reason && <small>拒绝原因：{row.reject_reason}</small>}{row.settlement?.error_code && <small>{errorLabel(row.settlement.error_code)}</small>}</td>
          <td>{row.reward_units !== '0' ? `${formatUnits(row.reward_units, decimals)} ${symbol}` : '—'}</td>
          <td>{row.settlement ? <><Badge tone={statusTone(row.settlement.tx_status)}>{TX_STATUS_LABEL[row.settlement.tx_status] ?? row.settlement.tx_status}</Badge>{row.settlement.tx_hash && <small><code>{shortHash(row.settlement.tx_hash)}</code></small>}{row.settlement.explorer_url && <a className="acq-link" href={row.settlement.explorer_url} target="_blank" rel="noreferrer">浏览器查看</a>}</> : '—'}</td>
          <td className="acq-row-actions">
            {row.status === 'PENDING' && <><button className="acq-btn acq-btn-small acq-btn-primary" onClick={() => void confirmConversion(row.id)} disabled={busy === 'confirm'}>确认</button><button className="acq-btn acq-btn-small" onClick={() => setRejecting({ id: row.id, reason: '' })}>拒绝</button></>}
            {row.status === 'PENDING' && <small className="acq-hint">争议：可先拒绝并写明原因，不发起结算</small>}
            {['CONFIRMED', 'FAILED', 'UNKNOWN'].includes(row.status) && !pendingSettlementReports.some(item => item.campaignId === detail.id && item.settlementId === row.settlement?.id) && <button className="acq-btn acq-btn-small acq-btn-primary" onClick={() => void prepareSettlementFor(row.id)} disabled={busy === 'prepare-settle'}>{row.status === 'CONFIRMED' ? '准备结算' : '重新准备结算'}</button>}
            {row.status === 'SETTLEMENT_PENDING' && <small className="acq-hint">等待签名或链上核验</small>}
            {row.status === 'SETTLED' && <small className="acq-hint">已通过回执核验</small>}
            {row.status === 'REJECTED' && <small className="acq-hint">已拒绝，不产生奖励</small>}
          </td>
        </tr>)}
      </tbody></table></div>}
      {rejecting && <div className="acq-reject-box"><label>拒绝原因（必填）<input value={rejecting.reason} onChange={event => setRejecting({ ...rejecting, reason: event.target.value })} placeholder="例如：演示数据，未实际到店核销" maxLength={300} /></label><button className="acq-btn acq-btn-primary" onClick={() => void rejectConversion()} disabled={busy === 'reject'}>确认拒绝</button><button className="acq-btn" onClick={() => setRejecting(null)}>取消</button></div>}
    </section>

    {/* ⑥ 钱包与结算 */}
    <section id="acq-sec-6" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">⑥ 钱包与链上结算</span><h2>ME Network 测试网 · 钱包签名</h2></div><Badge tone={chainConfig?.enabled ? 'green' : 'red'}>{chainConfig?.enabled ? '链上配置已就绪' : '链上未配置'}</Badge></div>
      {!chainConfig?.enabled && <p className="acq-notice acq-notice-warn">服务端未完成 ME Network 配置（chain id / 合约地址 / RPC / 公开 RPC 至少缺一项），无法发起链上交易。</p>}
      <div className="acq-two-col">
        <div className="acq-subcard">
          <h3>网络与合约</h3>
          <dl className="acq-kv">
            <dt>网络</dt><dd>{chainConfig?.network_name || '未配置'}</dd>
            <dt>Chain ID</dt><dd>{chainConfig?.chain_id ?? '未配置'}</dd>
            <dt>奖励合约</dt><dd>{chainConfig?.contract_address ? <><code>{shortAddress(chainConfig.contract_address)}</code> <button className="acq-btn acq-btn-small" onClick={() => void copyText(chainConfig.contract_address, '合约地址')}>复制</button></> : '未配置'}</dd>
            <dt>测试币</dt><dd>{chainConfig?.currency.name || symbol}（{symbol}，{decimals} 位小数）</dd>
            <dt>确认数要求</dt><dd>{chainConfig?.confirmations ?? 1}</dd>
            <dt>公开 RPC</dt><dd>{chainConfig?.public_rpc_url ? '已提供（仅无凭据公开 RPC）' : '未提供 · 需在钱包中手动配置网络'}</dd>
          </dl>
          <p className="acq-hint">服务端只读 RPC 凭据不会下发到浏览器；本页面永远不会索要助记词或私钥。</p>
        </div>
        <div className="acq-subcard">
          <h3>商家钱包（EIP-1193）</h3>
          {!walletProvider() ? <p className="acq-notice acq-notice-warn">未检测到浏览器钱包（window.ethereum）。请安装 MetaMask 等 EIP-1193 兼容钱包，并在钱包中添加 {chainConfig?.network_name || 'ME 测试网'}（chainId {chainConfig?.chain_id ?? '—'}）后刷新本页。</p> : <>
            <div className="acq-btn-row">
              <button className="acq-btn acq-btn-primary" onClick={() => void connectWallet()} disabled={busy === 'wallet'}><Icon name="link" size={16} />{walletAddress ? '重新连接钱包' : '连接钱包'}</button>
              {walletAddress && chainConfig?.chain_id && walletChain !== chainConfig.chain_id && <button className="acq-btn" onClick={() => void switchNetwork()}>切换到 {chainConfig.network_name || 'ME 测试网'}</button>}
            </div>
            {walletAddress && <dl className="acq-kv">
              <dt>已连接地址</dt><dd><code>{walletAddress}</code></dd>
              <dt>钱包网络</dt><dd>{walletChain !== null ? `chainId ${walletChain} ` : '— '}{walletChain !== null && chainConfig?.chain_id !== undefined && (walletChain === chainConfig.chain_id ? <Badge tone="green">网络正确</Badge> : <Badge tone="red">错误网络 · 禁止发送交易</Badge>)}</dd>
            </dl>}
            {!walletAddress && <p className="acq-hint">点击「连接钱包」后才可准备并签署预算或结算交易；用户点击并确认前不会发起任何交易。</p>}
          </>}
          {walletNotice && <p className="acq-notice acq-notice-info" role="status">{walletNotice}</p>}
        </div>
      </div>

      <div className="acq-two-col">
        <div className="acq-subcard">
          <h3>活动预算上链（createCampaign）</h3>
          {!detail ? <p className="acq-hint">请先选择活动。</p> : <>
            <p className="acq-hint">当前活动：<strong>{detail.title}</strong> v{detail.version} · 预算状态：<Badge tone={statusTone(detail.budget_tx_status)}>{TX_STATUS_LABEL[detail.budget_tx_status] ?? detail.budget_tx_status}</Badge></p>
            {detail.budget_tx_hash && <dl className="acq-kv"><dt>交易哈希</dt><dd><code>{shortHash(detail.budget_tx_hash)}</code></dd><dt>浏览器</dt><dd>{detail.budget_explorer_url ? <a className="acq-link" href={detail.budget_explorer_url} target="_blank" rel="noreferrer">在 ME 浏览器查看</a> : '未配置浏览器地址'}</dd>{detail.budget_tx_error_code && <><dt>失败/异常原因</dt><dd>{errorLabel(detail.budget_tx_error_code)}（{detail.budget_tx_error_code}）</dd></>}</dl>}
            {detail.status === 'APPROVED' && detail.budget_tx_status === 'CONFIRMED' && <button className="acq-btn acq-btn-primary" onClick={() => void activateCurrent()} disabled={busy === 'activate'}><Icon name="check" size={16} />启用活动</button>}
            {detail.status === 'APPROVED' && !['PENDING', 'CONFIRMED'].includes(detail.budget_tx_status) && !budgetForDetail && !pendingBudgetForDetail && <button className="acq-btn acq-btn-primary" onClick={() => void prepareBudget()} disabled={busy === 'prepare-budget'}>{busy === 'prepare-budget' ? '生成中…' : '准备预算交易参数'}</button>}
            {detail.status === 'APPROVED' && detail.budget_tx_status === 'UNKNOWN' && !pendingBudgetForDetail && <button className="acq-btn" onClick={() => void prepareBudget()} disabled={busy === 'prepare-budget'}>基于旧交易重新生成参数</button>}
            {['PENDING', 'UNKNOWN'].includes(detail.budget_tx_status) && !budgetForDetail && <p className="acq-hint">后台每 15 秒自动核验一次回执与 CampaignCreated 事件；重新生成参数时会保留原交易哈希并继续核验，核验通过前不能启用活动。</p>}
            {pendingBudgetForDetail && <div className="acq-tx-box">
              <div className="acq-panel-title"><Icon name="clock" size={16} />交易已由钱包广播，等待补报后端</div>
              <dl className="acq-kv">
                <dt>活动</dt><dd>{detail.title}</dd>
                <dt>交易哈希</dt><dd><code>{pendingBudgetForDetail.txHash}</code></dd>
              </dl>
              <p className="acq-hint">后台上报曾失败。请直接重试上报同一交易，不要重新签名发送第二笔交易。</p>
              <div className="acq-btn-row"><button className="acq-btn acq-btn-primary" onClick={() => void reportBudget(pendingBudgetForDetail.campaignId, pendingBudgetForDetail.txHash)} disabled={busy === 'report-budget'}>{busy === 'report-budget' ? '上报中…' : '重试上报同一交易'}</button><button className="acq-btn" onClick={() => void copyText(pendingBudgetForDetail.txHash, '交易哈希')}>复制哈希</button></div>
            </div>}
            {preparedBudget && budgetForDetail && !pendingBudgetForDetail && <div className="acq-tx-box">
              <div className="acq-panel-title"><Icon name="shield" size={16} />请核对预算交易（{preparedBudget.function}）后再签名</div>
              <dl className="acq-kv">
                <dt>活动</dt><dd>{detail.title}</dd>
                <dt>单次奖励</dt><dd>{formatUnits(preparedBudget.reward_per_conversion_units, decimals)} {symbol}</dd>
                <dt>最大次数</dt><dd>{preparedBudget.max_conversions}</dd>
                <dt>总预算（msg.value）</dt><dd><strong>{formatUnits(preparedBudget.value, decimals)} {symbol}</strong></dd>
                <dt>网络</dt><dd>{preparedBudget.network_name || chainConfig?.network_name}（chainId {preparedBudget.chain_id}）</dd>
                <dt>合约</dt><dd><code>{preparedBudget.to}</code></dd>
                <dt>发起钱包</dt><dd><code>{preparedBudget.from}</code></dd>
                <dt>结束时间（链上）</dt><dd>{dateTimeText(preparedBudget.expires_at)}</dd>
              </dl>
              <div className="acq-btn-row"><button className="acq-btn acq-btn-primary" onClick={() => void signBudget()} disabled={busy === 'sign-budget'}>{busy === 'sign-budget' ? '等待钱包签名…' : '在钱包中确认并发送'}</button><button className="acq-btn" onClick={() => { setPreparedBudget(null); setWalletNotice('已取消本次待签名交易，未提交。'); }}>取消</button></div>
            </div>}
            {detail.status === 'ACTIVE' && <p className="acq-hint">活动已启用：预算已锁定在合约。推广来源结算请在左侧「⑤ 转化确认」确认后点击「准备结算」。</p>}
            {detail.status === 'DRAFT' && <p className="acq-hint">请先完成审批，才能创建链上预算。</p>}
          </>}
        </div>
        <div className="acq-subcard">
          <h3>推广员奖励结算（settle）</h3>
          {!preparedSettlement && !pendingSettlementForDetail && !activeSettlement && <p className="acq-hint">在「⑤ 转化确认」确认一条带推广员地址的转化后，点击「准备结算」，再回到这里核对并签名。无奖励来源（商家自有链接）不产生结算。</p>}
          {pendingSettlementForDetail && <div className="acq-tx-box">
            <div className="acq-panel-title"><Icon name="clock" size={16} />结算交易已由钱包广播，等待补报后端</div>
            <dl className="acq-kv">
              <dt>活动</dt><dd>{detail?.title ?? pendingSettlementForDetail.prepared.campaign_title}</dd>
              <dt>交易哈希</dt><dd><code>{pendingSettlementForDetail.txHash}</code></dd>
            </dl>
            <p className="acq-hint">后台上报曾失败。请直接重试上报同一交易，不要重新签名发送第二笔交易。</p>
            <div className="acq-btn-row"><button className="acq-btn acq-btn-primary" onClick={() => void reportSettlement(pendingSettlementForDetail.campaignId, pendingSettlementForDetail.settlementId, pendingSettlementForDetail.txHash)} disabled={busy === 'report-settle'}>{busy === 'report-settle' ? '上报中…' : '重试上报同一交易'}</button><button className="acq-btn" onClick={() => void copyText(pendingSettlementForDetail.txHash, '交易哈希')}>复制哈希</button></div>
          </div>}
          {preparedSettlement && preparedSettlementForDetail && !pendingSettlementForDetail && <div className="acq-tx-box">
            <div className="acq-panel-title"><Icon name="shield" size={16} />请核对结算交易（{preparedSettlement.function}）后再签名</div>
            <dl className="acq-kv">
              <dt>活动</dt><dd>{preparedSettlement.campaign_title}</dd>
              <dt>单笔奖励</dt><dd><strong>{formatUnits(preparedSettlement.amount_chain_units, decimals)} {symbol}</strong></dd>
              <dt>推广员收款地址</dt><dd><code>{preparedSettlement.promoter}</code></dd>
              <dt>网络</dt><dd>{preparedSettlement.network_name || chainConfig?.network_name}（chainId {preparedSettlement.chain_id}）</dd>
              <dt>合约</dt><dd><code>{preparedSettlement.to}</code></dd>
              <dt>发起钱包</dt><dd><code>{preparedSettlement.from}</code></dd>
              <dt>转化摘要</dt><dd><code>{shortHash(preparedSettlement.conversion_hash)}</code></dd>
            </dl>
            <div className="acq-btn-row"><button className="acq-btn acq-btn-primary" onClick={() => void signSettlement()} disabled={busy === 'sign-settle'}>{busy === 'sign-settle' ? '等待钱包签名…' : '在钱包中确认并发送'}</button><button className="acq-btn" onClick={() => { setPreparedSettlement(null); setWalletNotice('已取消本次待签名结算，未提交交易；转化仍为待结算，可稍后重新准备。'); }}>取消</button></div>
          </div>}
          {activeSettlement && <div className="acq-tx-box">
            <div className="acq-panel-title"><Icon name="clock" size={16} />最近一次提交的结算状态</div>
            <dl className="acq-kv">
              <dt>结算状态</dt><dd><Badge tone={statusTone(activeSettlement.tx_status)}>{TX_STATUS_LABEL[activeSettlement.tx_status] ?? activeSettlement.tx_status}</Badge> {activeSettlement.tx_status === 'SETTLED' ? '· 已通过链上回执核验（RewardPaid 事件匹配）' : ''}</dd>
              <dt>交易哈希</dt><dd>{activeSettlement.tx_hash ? <code>{activeSettlement.tx_hash}</code> : '—'}</dd>
              <dt>确认数 / 区块</dt><dd>{activeSettlement.confirmations} 次确认 · 区块 {activeSettlement.block_number ?? '—'}</dd>
              <dt>错误原因</dt><dd>{activeSettlement.error_code ? `${errorLabel(activeSettlement.error_code)}（${activeSettlement.error_code}）` : '—'}</dd>
              <dt>浏览器</dt><dd>{activeSettlement.explorer_url ? <a className="acq-link" href={activeSettlement.explorer_url} target="_blank" rel="noreferrer">在 ME 浏览器查看</a> : '—'}</dd>
            </dl>
            <p className="acq-hint">只有后台回执与事件核验为 SETTLED 才表示结算成功；钱包弹窗成功不代表已入账。</p>
          </div>}
        </div>
      </div>
    </section>

    {/* ⑦ 活动复盘 */}
    <section id="acq-sec-7" className="acq-card">
      <div className="acq-card-head"><div><span className="acq-eyebrow">⑦ 活动复盘</span><h2>链下记录与链上核验分栏</h2></div></div>
      {!summary ? <EmptyState icon="chart" title="暂无复盘数据">选择活动后展示链下事件与链上结算汇总。</EmptyState> : <div className="acq-two-col">
        <div className="acq-subcard">
          <h3>链下活动事件（系统记录）</h3>
          <p className="acq-hint">{summary.off_chain.source}</p>
          <div className="acq-metrics acq-metrics-2">
            <div className="acq-metric"><span>浏览（去重）</span><strong>{summary.off_chain.views}</strong></div>
            <div className="acq-metric"><span>参与/领取</span><strong>{summary.off_chain.claims}</strong></div>
            <div className="acq-metric"><span>匿名访客（去重）</span><strong>{summary.off_chain.unique_visitors}</strong></div>
            <div className="acq-metric"><span>转化记录</span><strong>{summary.off_chain.conversions_total}</strong></div>
            <div className="acq-metric"><span>待确认</span><strong>{summary.off_chain.pending_conversions}</strong></div>
            <div className="acq-metric"><span>已确认（可结算口径）</span><strong>{summary.off_chain.confirmed_conversions}</strong></div>
            <div className="acq-metric"><span>已拒绝</span><strong>{summary.off_chain.rejected_conversions}</strong></div>
            <div className="acq-metric"><span>人民币营销预算（估算）</span><strong>{formatFen(summary.marketing_budget_fen)}</strong></div>
          </div>
          {summary.off_chain.by_channel.length > 0 && <div className="acq-table-wrap"><table className="acq-table"><thead><tr><th>渠道</th><th>参考码</th><th>状态</th><th>浏览</th><th>领取</th></tr></thead><tbody>{summary.off_chain.by_channel.map(channel => <tr key={channel.referral_code}><td>{channel.channel_label}{channel.promoter_address ? <small>{shortAddress(channel.promoter_address)}</small> : <small>商家自有</small>}</td><td><code>{channel.referral_code}</code></td><td>{channel.status === 'ACTIVE' ? '有效' : '已撤销'}</td><td>{channel.views}</td><td>{channel.claims}</td></tr>)}</tbody></table></div>}
        </div>
        <div className="acq-subcard">
          <h3>链上结算（ME 测试网核验）</h3>
          <p className="acq-hint">{summary.on_chain.source}</p>
          <dl className="acq-kv">
            <dt>网络 / Chain ID</dt><dd>{summary.on_chain.network_name || '未配置'} · {summary.on_chain.chain_id ?? '—'}</dd>
            <dt>合约</dt><dd><code>{summary.on_chain.contract_address ? shortAddress(summary.on_chain.contract_address) : '未配置'}</code></dd>
            <dt>预算交易</dt><dd><Badge tone={statusTone(summary.on_chain.budget_tx_status)}>{TX_STATUS_LABEL[summary.on_chain.budget_tx_status] ?? summary.on_chain.budget_tx_status}</Badge>{summary.on_chain.budget_tx_hash && <> <code>{shortHash(summary.on_chain.budget_tx_hash)}</code></>}{summary.on_chain.budget_explorer_url && <> <a className="acq-link" href={summary.on_chain.budget_explorer_url} target="_blank" rel="noreferrer">浏览器查看</a></>}</dd>
            <dt>链上预算总额</dt><dd>{formatUnits(summary.on_chain.budget_chain_units, decimals)} {symbol}（单次 {formatUnits(summary.on_chain.reward_per_conversion_units, decimals)} × {summary.on_chain.max_conversions} 次）</dd>
            <dt>已结算笔数</dt><dd><strong>{summary.on_chain.settled_count}</strong></dd>
            <dt>已结算奖励合计</dt><dd><strong>{formatUnits(summary.on_chain.settled_amount_chain_units, decimals)} {symbol}</strong></dd>
            <dt>待签名 / 待核验 / 失败 / 未知</dt><dd>{summary.on_chain.prepared_count} / {summary.on_chain.pending_count} / {summary.on_chain.failed_count} / {summary.on_chain.unknown_count}</dd>
          </dl>
          <div className="acq-notice acq-notice-warn"><p>{summary.notices.reward}</p><p>{summary.notices.marketing_budget}</p><p>{summary.notices.demo}</p></div>
        </div>
      </div>}
    </section>
  </div>;
}