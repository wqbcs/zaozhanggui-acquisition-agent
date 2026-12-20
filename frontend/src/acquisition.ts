import { ApiError, request } from './api';

// ---------------------------------------------------------------------------
// DTOs (mirror backend/app/acquisition/schemas.py + service JSON)
// ---------------------------------------------------------------------------

export type AcqChannel = 'QR' | 'PROMOTER';

export interface AcqServiceItem { service_id?: string | null; name: string; price_fen?: number | null; rules: string; confirmed: boolean }

export interface AcqProfile {
  id: string; industry: string; store_name: string; region: string; services: AcqServiceItem[];
  brand_tone: string; target_audience: string; constraints: string[]; source_status: string;
  updated_at: string | null; created_at?: string | null;
}
export interface AcqModelStatus { configured: boolean; model: string | null; message: string }
export interface AcqProfileResponse { profile: AcqProfile | null; model_status: AcqModelStatus }
export interface AcqProfileInput {
  industry: string; store_name: string; region: string; services: AcqServiceItem[];
  brand_tone: string; target_audience: string; constraints: string[];
}

export interface AcqGenerateInput {
  goal: string; service_id?: string | null; offer_hint: string; marketing_budget_fen?: number | null;
  starts_at: string; expires_at: string; channels: AcqChannel[];
}
export interface AcqAIDraft {
  title: string; goal: string; audience: string; offer_text: string; offer_conditions: string[];
  start_at?: string | null; end_at?: string | null; channel_copies: Record<string, string>;
  execution_steps: string[]; success_metrics: string[]; assumptions: string[]; risks: string[];
}
export interface AcqGenerateResponse {
  generation_mode: 'TEMPLATE' | 'MODEL'; model: string | null; fallback_reason: string | null;
  draft: AcqAIDraft; missing_fields: string[]; assumptions: string[]; risks: string[];
  marketing_budget_fen: number | null; marketing_budget_note: string; not_approved_notice: string;
  profile_source_status: string;
}

export interface AcqOffer { offer_text: string; offer_conditions: string[] }
export interface AcqContent { channel_copies?: Record<string, string>; [key: string]: unknown }
export interface AcqCampaignInput {
  title: string; goal: string; audience: string; offer: AcqOffer; content: AcqContent; channels: AcqChannel[];
  marketing_budget_fen: number | null; reward_per_conversion_units: string; max_conversions: number;
  starts_at: string; expires_at: string;
}
export interface AcqCampaignUpdateInput extends AcqCampaignInput { expected_version: number }
export interface AcqVersion {
  version: number; content_hash: string; snapshot: Record<string, unknown>; created_by: string; created_at: string;
  approved_by: string | null; approved_at: string | null; is_current: boolean; is_approved: boolean;
}
export interface AcqLink {
  id: string; campaign_id: string; promoter_address: string | null; channel_label: string; referral_code: string;
  status: 'ACTIVE' | 'REVOKED'; has_reward: boolean; expires_at: string | null; revoked_at: string | null;
  created_at: string; share_url: string | null; base_url: string | null;
}
export interface AcqStats {
  views: number; claims: number; pending_conversions: number; confirmed_conversions: number;
  settled_count: number; settled_amount_chain_units: string;
}
export interface AcqCampaign {
  id: string; status: 'DRAFT' | 'APPROVED' | 'ACTIVE' | 'ENDED' | 'CANCELLED'; version: number;
  title: string; goal: string; audience: string; offer: AcqOffer; channels: AcqChannel[]; content: AcqContent;
  campaign_key: string; marketing_budget_fen: number | null; budget_chain_units: string;
  reward_per_conversion_units: string; max_conversions: number; budget_formula_ok: boolean;
  starts_at: string; expires_at: string; approved_version: number | null; approved_at: string | null;
  approved_content_hash: string | null; wallet_address: string | null; chain_id: number | null;
  contract_address: string | null; budget_tx_hash: string | null; budget_prev_tx_hashes?: string[];
  budget_tx_status: 'NONE' | 'PENDING' | 'CONFIRMED' | 'FAILED' | 'UNKNOWN';
  budget_tx_error_code: string | null; budget_tx_submitted_at: string | null; budget_confirmed_at: string | null;
  budget_explorer_url: string | null; ended_at: string | null; created_at: string; updated_at: string;
  public_url: string | null; is_test_data: boolean; notices: { marketing_budget: string; reward: string };
  versions?: AcqVersion[]; links?: AcqLink[]; stats?: AcqStats; summary?: AcqSummary;
}
export interface AcqCampaignList { items: AcqCampaign[]; next_cursor: string | null }

export type AcqConversionStatus = 'PENDING' | 'CONFIRMED' | 'REJECTED' | 'SETTLEMENT_PENDING' | 'SETTLED' | 'FAILED' | 'UNKNOWN';
export interface AcqSettlement {
  id: string; campaign_id: string; conversion_id: string; chain_id: number; contract_address: string;
  wallet_address: string; promoter_address: string; amount_chain_units: string; tx_hash: string | null;
  prev_tx_hashes?: string[];
  tx_status: 'PREPARED' | 'PENDING' | 'SETTLED' | 'FAILED' | 'UNKNOWN'; status: string; receipt_status: number | null;
  block_number: number | null; confirmations: number; error_code: string | null; error_detail: string | null;
  submitted_at: string | null; confirmed_at: string | null; created_at: string; updated_at: string;
  explorer_url: string | null; network_name: string; is_test_data: boolean; verified: boolean;
  conversion_status: AcqConversionStatus | null;
}
export interface AcqConversion {
  id: string; campaign_id: string; claim_ref: string; promoter_address: string | null; has_reward: boolean;
  status: AcqConversionStatus; reward_units: string; conversion_hash: string | null; is_test_data: boolean;
  reject_reason: string | null; confirmed_at: string | null; created_at: string; updated_at: string;
  channel_label: string | null; referral_code: string | null; settlement: AcqSettlement | null;
}

export interface AcqSummary {
  campaign_id: string; status: string; marketing_budget_fen: number | null;
  off_chain: {
    source: string; views: number; claims: number; unique_visitors: number; conversions_total: number;
    pending_conversions: number; confirmed_conversions: number; rejected_conversions: number;
    by_channel: { referral_code: string; channel_label: string; promoter_address: string | null; status: string; views: number; claims: number }[];
  };
  on_chain: {
    source: string; network_name: string; chain_id: number | null; contract_address: string | null;
    campaign_key: string; wallet_address: string | null; budget_chain_units: string;
    reward_per_conversion_units: string; max_conversions: number;
    budget_tx_status: string; budget_tx_hash: string | null; budget_explorer_url: string | null;
    settled_count: number; settled_amount_chain_units: string; prepared_count: number;
    pending_count: number; failed_count: number; unknown_count: number;
  };
  notices: { marketing_budget: string; reward: string; demo: string };
}

export interface AcqChainConfig {
  enabled: boolean; network_name: string; chain_id: number | null;
  currency: { name: string; symbol: string; decimals: number };
  contract_address: string; explorer_tx_base_url: string; public_rpc_url: string | null; confirmations: number;
}

export interface AcqPreparedBudget {
  campaign_id: string; function: 'createCampaign'; chain_id: number; to: string; data: string; value: string;
  from: string; campaign_key: string; reward_per_conversion_units: string; max_conversions: number;
  expires_at_chain: number; expires_at: string; budget_chain_units: string; network_name: string;
}
export interface AcqPreparedSettlement {
  settlement_id: string; campaign_id: string; function: 'settle'; chain_id: number; to: string; data: string; value: string;
  from: string; campaign_key: string; conversion_hash: string; promoter: string; to_promoter: string;
  amount_chain_units: string; expires_at: string; campaign_title: string; tx_status: string; network_name: string;
}

export interface AcqPublicView {
  campaign: {
    title: string; goal: string; audience: string; offer: AcqOffer; content: { channel_copies: Record<string, string> };
    channels: AcqChannel[]; starts_at: string; expires_at: string;
    store: { name: string; region: string; industry: string }; is_test_data: boolean;
  };
  attribution: { referral_code: string; channel_label: string } | null;
  claimed: boolean; privacy_notice: string; demo_notice: string;
}
export interface AcqPublicEventResult {
  type: 'VIEW' | 'CLAIM'; recorded?: boolean; duplicate?: boolean; claimed?: boolean;
  conversion_status?: string; claimed_at?: string;
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const acqApi = {
  profile: () => request<AcqProfileResponse>('/acquisition/profile'),
  saveProfile: (body: AcqProfileInput) => request<AcqProfileResponse>('/acquisition/profile', { method: 'PUT', body }),
  generate: (body: AcqGenerateInput) => request<AcqGenerateResponse>('/acquisition/campaigns/generate', { method: 'POST', body }),
  campaigns: () => request<AcqCampaignList>('/acquisition/campaigns?limit=50'),
  campaign: (campaignId: string) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}`),
  createCampaign: (body: AcqCampaignInput) => request<AcqCampaign>('/acquisition/campaigns', { method: 'POST', body }),
  updateCampaign: (campaignId: string, body: AcqCampaignUpdateInput) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}`, { method: 'PUT', body }),
  approve: (campaignId: string, expectedVersion: number) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/approve`, { method: 'POST', body: { expected_version: expectedVersion } }),
  createLink: (campaignId: string, body: { channel_label: string; promoter_address?: string | null }) => request<AcqLink>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/links`, { method: 'POST', body }),
  revokeLink: (linkId: string) => request<AcqLink>(`/acquisition/links/${encodeURIComponent(linkId)}/revoke`, { method: 'POST', body: {} }),
  activate: (campaignId: string) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/activate`, { method: 'POST', body: {} }),
  end: (campaignId: string) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/end`, { method: 'POST', body: {} }),
  prepareChain: (campaignId: string, walletAddress: string) => request<AcqPreparedBudget>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/chain/prepare`, { method: 'POST', body: { wallet_address: walletAddress } }),
  submitBudget: (campaignId: string, txHash: string) => request<AcqCampaign>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/chain/submit`, { method: 'POST', body: { tx_hash: txHash } }),
  conversions: (campaignId: string) => request<AcqConversion[]>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/conversions`),
  confirmConversion: (conversionId: string) => request<AcqConversion>(`/acquisition/conversions/${encodeURIComponent(conversionId)}/confirm`, { method: 'POST', body: {} }),
  rejectConversion: (conversionId: string, reason: string) => request<AcqConversion>(`/acquisition/conversions/${encodeURIComponent(conversionId)}/reject`, { method: 'POST', body: { reason } }),
  prepareSettlement: (conversionId: string) => request<AcqPreparedSettlement>(`/acquisition/conversions/${encodeURIComponent(conversionId)}/settlement/prepare`, { method: 'POST', body: {} }),
  submitSettlement: (settlementId: string, txHash: string) => request<AcqSettlement>(`/acquisition/settlements/${encodeURIComponent(settlementId)}/submit`, { method: 'POST', body: { tx_hash: txHash } }),
  settlement: (settlementId: string) => request<AcqSettlement>(`/acquisition/settlements/${encodeURIComponent(settlementId)}`),
  summary: (campaignId: string) => request<AcqSummary>(`/acquisition/campaigns/${encodeURIComponent(campaignId)}/summary`),
  chainConfig: () => request<AcqChainConfig>('/acquisition/chain-config'),
  publicCampaign: (token: string, ref?: string) => request<AcqPublicView>(`/acquisition/public/campaigns/${encodeURIComponent(token)}${ref ? `?ref=${encodeURIComponent(ref)}` : ''}`),
  publicEvent: (token: string, type: 'VIEW' | 'CLAIM', ref?: string) => request<AcqPublicEventResult>(`/acquisition/public/campaigns/${encodeURIComponent(token)}/events`, { method: 'POST', body: { type, ...(ref ? { ref } : {}) } }),
};

// ---------------------------------------------------------------------------
// Wallet adapter (EIP-1193 only; never asks for or stores keys / mnemonics)
// ---------------------------------------------------------------------------

export interface Eip1193Provider {
  request(args: { method: string; params?: unknown[] }): Promise<unknown>;
}

export function walletProvider(): Eip1193Provider | null {
  if (typeof window === 'undefined') return null;
  const candidate = (window as unknown as { ethereum?: Eip1193Provider }).ethereum;
  return candidate && typeof candidate.request === 'function' ? candidate : null;
}

export function walletErrorCode(error: unknown): number | undefined {
  const code = (error as { code?: unknown } | null)?.code;
  return typeof code === 'number' ? code : undefined;
}

export async function requestWalletAccounts(provider: Eip1193Provider): Promise<string[]> {
  const accounts = await provider.request({ method: 'eth_requestAccounts' });
  return Array.isArray(accounts) ? accounts.filter((value): value is string => typeof value === 'string') : [];
}

export async function walletChainId(provider: Eip1193Provider): Promise<number> {
  const raw = await provider.request({ method: 'eth_chainId' });
  return Number.parseInt(String(raw), 16);
}

export async function switchWalletChain(provider: Eip1193Provider, config: AcqChainConfig): Promise<void> {
  if (!config.chain_id) throw new Error('尚未配置 ME 测试网 chain id');
  const chainIdHex = `0x${config.chain_id.toString(16)}`;
  try {
    await provider.request({ method: 'wallet_switchEthereumChain', params: [{ chainId: chainIdHex }] });
  } catch (error) {
    const code = walletErrorCode(error);
    if (code === 4001) throw new Error('你已取消切换网络，请在钱包中切换到 ME 测试网后再继续。');
    if (code === 4902) {
      if (!config.public_rpc_url) {
        throw new Error(`钱包尚未添加网络「${config.network_name || config.chain_id}」，且服务端未提供公开 RPC，请在钱包中手动添加该网络后再重试。`);
      }
      await provider.request({ method: 'wallet_addEthereumChain', params: [{
        chainId: chainIdHex,
        chainName: config.network_name || `ME Network ${config.chain_id}`,
        nativeCurrency: config.currency,
        rpcUrls: [config.public_rpc_url],
      }] });
      return;
    }
    throw error;
  }
}

export async function sendWalletTransaction(provider: Eip1193Provider, tx: { from: string; to: string; data: string; value: string }): Promise<string> {
  const valueHex = `0x${BigInt(tx.value || '0').toString(16)}`;
  const hash = await provider.request({ method: 'eth_sendTransaction', params: [{ from: tx.from, to: tx.to, data: tx.data, value: valueHex }] });
  if (typeof hash !== 'string' || !/^0x[0-9a-fA-F]{64}$/.test(hash)) throw new Error('钱包未返回有效的交易哈希');
  return hash.toLowerCase();
}

// ---------------------------------------------------------------------------
// Formatting and pure helpers (tested in acquisition.test.mjs)
// ---------------------------------------------------------------------------

export function formatUnits(value: string | null | undefined, decimals = 18): string {
  const raw = (value ?? '0').trim();
  if (!/^\d+$/.test(raw)) return '0';
  const digits = raw.replace(/^0+(?=\d)/, '');
  if (decimals <= 0) return digits;
  const padded = digits.padStart(decimals + 1, '0');
  const whole = padded.slice(0, padded.length - decimals);
  const fraction = padded.slice(padded.length - decimals).replace(/0+$/, '');
  return fraction ? `${whole}.${fraction}` : whole;
}

export function formatFen(fen: number | null | undefined): string {
  if (fen === null || fen === undefined) return '未填写';
  return `¥${(fen / 100).toFixed(2)}`;
}

export function parseYuanToFen(input: string): number | null {
  const value = input.trim();
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.split('.');
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
}

export function parseTokenToUnits(input: string): string | null {
  const value = input.trim();
  if (!/^\d+(\.\d{1,18})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.split('.');
  const units = `${whole}${fraction.padEnd(18, '0')}`.replace(/^0+(?=\d)/, '');
  return units;
}

export function shortAddress(address: string | null | undefined): string {
  if (!address) return '—';
  return address.length > 12 ? `${address.slice(0, 6)}…${address.slice(-4)}` : address;
}

export function shortHash(hash: string | null | undefined): string {
  if (!hash) return '—';
  return hash.length > 18 ? `${hash.slice(0, 10)}…${hash.slice(-6)}` : hash;
}

export const CAMPAIGN_STATUS_LABEL: Record<string, string> = {
  DRAFT: '草稿', APPROVED: '已审批 · 待上链启用', ACTIVE: '进行中', ENDED: '已结束', CANCELLED: '已取消',
};

export const CONVERSION_STATUS_LABEL: Record<string, string> = {
  PENDING: '待确认', CONFIRMED: '已确认 · 待结算', REJECTED: '已拒绝', SETTLEMENT_PENDING: '结算待核验',
  SETTLED: '已结算', FAILED: '结算失败', UNKNOWN: '待核验（未知）',
};

export const TX_STATUS_LABEL: Record<string, string> = {
  NONE: '未提交', PREPARED: '待签名', PENDING: '等待链上确认', CONFIRMED: '已确认', SETTLED: '已结算（链上核验）',
  FAILED: '失败', UNKNOWN: '待核验（未知）',
};

export const ERROR_CODE_LABEL: Record<string, string> = {
  ME_TX_REVERTED: '交易在链上被回滚', ME_CONTRACT_MISMATCH: '合约地址与活动配置不一致',
  WALLET_ADDRESS_MISMATCH: '钱包地址与活动绑定地址不一致', ME_TX_EVENT_MISMATCH: '交易事件与活动/转化不匹配',
  ME_CHAIN_ID_MISMATCH: '链 ID 与配置不一致', ME_RPC_UNAVAILABLE: 'RPC 暂不可用，稍后自动重试',
  ME_TX_NOT_CONFIRMED: '尚未确认（可能未打包），稍后自动重试',
};

export function errorCodeOf(error: unknown): string | undefined {
  return error instanceof ApiError ? error.code : undefined;
}

export function friendlyError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'ME_TX_EVENT_MISMATCH') return error.message;
    return error.message || '操作未完成，请重试。';
  }
  const code = walletErrorCode(error);
  if (code === 4001) return '你已取消钱包操作，交易未提交；可稍后重试。';
  if (code === 4100) return '钱包未授权当前站点使用该账户。请点击「重新连接钱包」，在钱包弹窗中批准连接后再试。';
  if (code === 4902) return '钱包尚未添加 ME 测试网，请点击「切换到 ME Network Testnet」完成网络添加后再试。';
  if (code === -32602) {
    const rawMessage = error && typeof error === 'object' && typeof (error as { message?: unknown }).message === 'string'
      ? (error as { message: string }).message
      : '';
    if (/https|rpcUrls/i.test(rawMessage)) return '当前钱包要求 HTTPS RPC 地址，无法添加网络。请让服务端配置 HTTPS 的 ME 测试网公开 RPC 后重试。';
  }
  if (error instanceof Error && error.message.trim()) return error.message;
  if (error && typeof error === 'object' && typeof (error as { message?: unknown }).message === 'string' && (error as { message: string }).message.trim()) {
    return (error as { message: string }).message;
  }
  return '操作未完成，请重试。';
}

export function publicTokenFromPath(pathname: string): string | null {
  const match = /^\/c\/([A-Za-z0-9_-]{16,})$/.exec(pathname);
  return match ? match[1] : null;
}

export function buildCampaignBody(editor: {
  title: string; goal: string; audience: string; offerText: string; offerConditions: string[]; channels: AcqChannel[];
  channelCopies: Record<string, string>; executionSteps: string[]; successMetrics: string[]; assumptions: string[]; risks: string[];
  marketingBudgetFen: number | null; rewardUnits: string; maxConversions: number; startsAt: string; expiresAt: string;
}): AcqCampaignInput {
  return {
    title: editor.title.trim(), goal: editor.goal.trim(), audience: editor.audience.trim(),
    offer: { offer_text: editor.offerText.trim(), offer_conditions: editor.offerConditions.map(value => value.trim()).filter(Boolean) },
    content: {
      channel_copies: editor.channelCopies, execution_steps: editor.executionSteps, success_metrics: editor.successMetrics,
      assumptions: editor.assumptions, risks: editor.risks,
    },
    channels: editor.channels, marketing_budget_fen: editor.marketingBudgetFen,
    reward_per_conversion_units: editor.rewardUnits, max_conversions: editor.maxConversions,
    starts_at: editor.startsAt, expires_at: editor.expiresAt,
  };
}

export function isoToLocalInput(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60_000).toISOString().slice(0, 16);
}

export function localInputToIso(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString();
}