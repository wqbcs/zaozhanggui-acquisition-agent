"""Business rules for the acquisition agent: profile, AI draft, campaign lifecycle,
referral attribution, anonymous claims, conversion review and ME Network settlement.

Layer rule: this module never reads the HTTP Request and never signs transactions.
HTTP boundary (auth/CSRF/idempotency/DTO) lives in routes.py; chain facts live in chain.py.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import and_, delete, func, or_, select, tuple_, update

from ..merchant_ai.provider import MerchantAIError, chat_json
from ..merchant_ai.service import resolve_model
from ..models import AuditLog
from ..services.common import (
    Actor,
    audit,
    content_hash,
    fail,
    now,
    scope_values,
    scoped,
)
from . import chain
from .models import (
    AcquisitionCampaign,
    AcquisitionCampaignVersion,
    AcquisitionConversion,
    AcquisitionEvent,
    AcquisitionProfile,
    AcquisitionReferralLink,
    AcquisitionSettlement,
    parse_units,
)
from .schemas import (
    AIDraft,
    ApproveInput,
    CampaignDraftInput,
    CampaignUpdateInput,
    ChainPrepareInput,
    GenerateInput,
    LinkInput,
    ProfileInput,
    PublicEventInput,
    RejectInput,
    TxSubmitInput,
)

logger = logging.getLogger("zzg.acquisition")

PUBLIC_COOKIE = "zzg_anon"
PUBLIC_VIEW_LIMIT_PER_MINUTE = 60
PENDING_TIMEOUT_SECONDS = 300
RECONCILE_BATCH = 20
MAX_UNITS = 2 ** 128 - 1
MAX_CONVERSIONS_LIMIT = 2 ** 32 - 1
COMMITTED_STATUSES = ("CONFIRMED", "SETTLEMENT_PENDING", "SETTLED", "UNKNOWN")
NOTICE_DEMO = "演示优惠：不代表真实订单、支付或到店核销。"
NOTICE_PRIVACY = "本页不收集姓名、电话等个人信息，仅使用本机匿名标识做领取去重；同一浏览器每个活动只能领取一次演示优惠。"
NOTICE_BUDGET = "人民币营销预算为商家填写的估算值，与 ME Network 测试网奖励预算分开核算，不能互相换算，也不能视为经营收入或成本。"
NOTICE_REWARD = "链上奖励使用 ME Network 测试网资产，仅用于演示结算流程，非真实收入。"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _require_enabled(settings: Any) -> None:
    if not getattr(settings, "acquisition_enabled", False):
        fail("ACQUISITION_DISABLED", "获客 Agent 功能尚未启用", 503)


def _require_chain(settings: Any) -> None:
    _require_enabled(settings)
    if not chain.chain_configured(settings):
        fail("ME_NETWORK_DISABLED", "ME Network 测试网尚未配置，链上功能暂不可用", 409)


def _campaign_key_hex(campaign: AcquisitionCampaign) -> str:
    return "0x" + bytes(campaign.campaign_key).hex()


def _remember_tx_hash(history: Any, tx_hash: str | None) -> list[str]:
    """Append a transaction hash to the ordered retry history without duplicates."""
    values = [item for item in list(history or []) if isinstance(item, str) and item]
    if tx_hash and tx_hash not in values:
        values.append(tx_hash)
    return values


def _tx_candidates(primary: str | None, history: Any) -> list[str]:
    """All hashes that may have executed the same on-chain action, oldest first."""
    values = [item for item in list(history or []) if isinstance(item, str) and item]
    if primary and primary not in values:
        values.append(primary)
    return values


def effective_status(campaign: AcquisitionCampaign) -> str:
    if campaign.status == "ACTIVE" and campaign.expires_at <= now():
        return "ENDED"
    return campaign.status


def _system_audit(session, *, tenant_id, store_id, action: str, target_type: str, target_id: Any,
                  details: dict[str, Any] | None = None) -> None:
    session.add(AuditLog(tenant_id=tenant_id, store_id=store_id, actor_type="SYSTEM", actor_user_id=None,
                         action=action, target_type=target_type, target_id=str(target_id), request_id=uuid4(),
                         details=details or {}))


# ---------------------------------------------------------------------------
# Public token & anonymous identifiers
# ---------------------------------------------------------------------------

def public_token_for(settings: Any, campaign: AcquisitionCampaign) -> str:
    """Derive the 192-bit public link token from the server secret and campaign_key.

    Only ``sha256(token)`` is persisted (``public_token_hash``); storing the raw token is
    unnecessary because it can be re-derived server-side by holders of SESSION_SECRET.
    """
    secret = settings.session_secret.get_secret_value().encode("utf-8")
    digest = hmac.new(secret, b"acq-public-token:v1:" + bytes(campaign.campaign_key), hashlib.sha256).digest()[:24]
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def public_token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def _public_url(settings: Any, campaign: AcquisitionCampaign) -> str | None:
    if campaign.public_token_hash is None:
        return None
    token = public_token_for(settings, campaign)
    if public_token_hash(token) != bytes(campaign.public_token_hash):
        return None
    return f"{settings.app_public_origin.rstrip('/')}/c/{token}"


def _visitor_hash(campaign: AcquisitionCampaign, cookie: str) -> str:
    return hashlib.sha256(f"visitor:v1:{bytes(campaign.campaign_key).hex()}:{cookie}".encode()).hexdigest()


def _claim_hash(campaign: AcquisitionCampaign, visitor_hash: str) -> str:
    return hashlib.sha256(f"claim:v1:{bytes(campaign.campaign_key).hex()}:{visitor_hash}".encode()).hexdigest()


# ---------------------------------------------------------------------------
# Public rate limiting (in-process sliding window, mirrors identity._attempts)
# ---------------------------------------------------------------------------

_public_hits: dict[str, list[float]] = {}
_public_hits_lock = threading.Lock()


def rate_limit(bucket: str, limit: int, window: float = 60.0) -> None:
    with _public_hits_lock:
        clock = time.monotonic()
        if len(_public_hits) > 20000:
            _public_hits.clear()
        recent = [stamp for stamp in _public_hits.get(bucket, []) if clock - stamp < window]
        if len(recent) >= limit:
            fail("RATE_LIMITED", "请求过于频繁，请稍后再试", 429)
        recent.append(clock)
        _public_hits[bucket] = recent


def reset_rate_limits() -> None:
    with _public_hits_lock:
        _public_hits.clear()


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def _profile_for(session, actor: Actor) -> AcquisitionProfile | None:
    return session.scalar(scoped(AcquisitionProfile, actor))


def profile_json(row: AcquisitionProfile) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "industry": row.industry,
        "store_name": row.store_name,
        "region": row.region,
        "services": row.services_json or [],
        "brand_tone": row.brand_tone,
        "target_audience": row.target_audience,
        "constraints": row.constraints_json or [],
        "source_status": row.source_status,
        "updated_at": _iso(row.updated_at),
        "created_at": _iso(row.created_at),
    }


def model_status(session, settings: Any, actor: Actor) -> dict[str, Any]:
    try:
        endpoint = resolve_model(session, settings, actor.tenant_id, actor.store_id, "planner")
    except MerchantAIError:
        return {"configured": False, "model": None, "message": "当前门店 planner 模型配置不可用，将使用模板模式"}
    except Exception:  # noqa: BLE001  # pragma: no cover - defensive: never break the profile page on provider config issues
        logger.warning("acq.model_status.error tenant=%s store=%s", actor.tenant_id, actor.store_id)
        return {"configured": False, "model": None, "message": "当前门店 planner 模型配置不可用，将使用模板模式"}
    if endpoint is None:
        return {"configured": False, "model": None, "message": "当前门店未配置 planner 模型，将使用模板模式生成草案"}
    return {"configured": True, "model": endpoint.model, "message": "已配置 planner 模型"}


def get_profile(session, settings: Any, actor: Actor) -> dict[str, Any]:
    row = _profile_for(session, actor)
    return {"profile": profile_json(row) if row else None, "model_status": model_status(session, settings, actor)}


def save_profile(session, settings: Any, actor: Actor, payload: ProfileInput) -> dict[str, Any]:
    row = _profile_for(session, actor)
    if row is None:
        row = AcquisitionProfile(**scope_values(actor))
    row.industry = payload.industry
    row.store_name = payload.store_name
    row.region = payload.region
    row.services_json = [item.model_dump(mode="json") for item in payload.services]
    row.brand_tone = payload.brand_tone
    row.target_audience = payload.target_audience
    row.constraints_json = list(payload.constraints)
    row.source_status = "MERCHANT_INPUT"
    row.updated_at = now()
    session.add(row)
    session.flush()
    audit(session, actor, "ACQ_PROFILE_SAVE", "acquisition_profile", row.id, details={"services": len(row.services_json)})
    return {"profile": profile_json(row), "model_status": model_status(session, settings, actor)}


# ---------------------------------------------------------------------------
# AI draft generation (planner model or explicit TEMPLATE fallback)
# ---------------------------------------------------------------------------

_PLANNER_SYSTEM_PROMPT = (
    "你是实体门店获客活动策划助手。只输出一个 JSON 对象，不要输出 Markdown 或解释。"
    "JSON 必须包含字段：title, goal, audience, offer_text, offer_conditions, start_at, end_at, "
    "channel_copies, execution_steps, success_metrics, assumptions, risks。"
    "规则：1) 不知道的门店价格、库存、营业时间必须写 needs_merchant_input 或放入 assumptions，禁止编造；"
    "2) 禁止输出任何链上奖励金额、代币数量、钱包地址或转账指令，链上奖励由商家在独立表单中确认；"
    "3) offer_conditions 提供 1-5 条清晰的使用限制；channel_copies 的键只能是 QR 或 PROMOTER；"
    "4) 所有文本使用简体中文，简洁具体，不承诺无法验证的效果。"
)


def _missing_fields(profile: AcquisitionProfile | None, payload: GenerateInput, service: dict[str, Any] | None) -> list[str]:
    missing: list[str] = []
    if profile is None:
        missing.append("门店获客资料")
        return missing
    if not profile.store_name.strip():
        missing.append("门店展示名")
    if not profile.industry.strip():
        missing.append("行业")
    if not (profile.services_json or []):
        missing.append("商品/服务与价格")
    if payload.service_id and service is None:
        missing.append(f"服务项 {payload.service_id}")
    if not payload.offer_hint.strip():
        missing.append("优惠内容")
    if payload.marketing_budget_fen is None:
        missing.append("人民币营销预算")
    return missing


def _template_draft(profile: AcquisitionProfile, payload: GenerateInput,
                    service: dict[str, Any] | None, missing: list[str]) -> AIDraft:
    store_name = profile.store_name.strip() or "本店"
    offer_hint = payload.offer_hint.strip()
    if offer_hint:
        offer_text = offer_hint
    elif service and service.get("name"):
        offer_text = f"{service['name']} 到店体验优惠"
    else:
        offer_text = "needs_merchant_input"
    conditions: list[str] = []
    if service and str(service.get("rules") or "").strip():
        conditions.append(str(service["rules"]).strip())
    if not conditions:
        conditions.append("needs_merchant_input：请商家补充使用条件与限制")
    copies = {
        "QR": f"扫码查看「{store_name}」活动详情，领取演示优惠。",
        "PROMOTER": f"分享「{store_name}」活动给朋友，商家确认有效转化后按活动规则结算推广奖励。",
    }
    selected_copies = {channel: copies[channel] for channel in payload.channels if channel in copies}
    assumptions = [
        "本草案由模板模式生成，未调用 AI 模型；所有优惠、价格与规则需商家逐项确认。",
        "活动时间沿用商家填写的开始与结束时间。",
    ]
    if payload.marketing_budget_fen is not None:
        assumptions.append(f"人民币营销预算按商家填写的 {payload.marketing_budget_fen / 100:.2f} 元估算，与链上测试网奖励无关。")
    if missing:
        assumptions.append("仍缺少门店资料：" + "、".join(missing) + "，请补充后再审批。")
    return AIDraft(
        title=f"{store_name}·{payload.goal[:40]}",
        goal=payload.goal,
        audience=profile.target_audience.strip() or "门店周边潜在顾客（needs_merchant_input：请商家确认目标客群）",
        offer_text=offer_text,
        offer_conditions=conditions,
        start_at=_iso(payload.starts_at),
        end_at=_iso(payload.expires_at),
        channel_copies=selected_copies,
        execution_steps=[
            "确认门店资料、优惠条件与活动期限",
            "审批当前活动版本并锁定内容",
            "生成活动公开链接、推广来源链接与二维码",
            "顾客匿名访问并领取演示优惠（不收集个人信息）",
            "商家人工确认或拒绝待确认转化",
            "商家在 ME Network 测试网钱包签名结算推广奖励",
        ],
        success_metrics=[
            "链下：活动页访问次数",
            "链下：匿名领取次数",
            "链下：商家确认的有效转化数",
            "链上：ME 测试网已结算奖励笔数",
        ],
        assumptions=assumptions,
        risks=[
            "演示优惠不代表真实订单、支付或到店核销。",
            "链上奖励使用 ME Network 测试网资产，非真实收入。",
            "门店价格、营业时间与库存需商家自行确认，模板不会猜测。",
        ],
    )


def _model_messages(profile: AcquisitionProfile, payload: GenerateInput, service: dict[str, Any] | None) -> list[dict[str, str]]:
    context = {
        "store_profile": {
            "store_name": profile.store_name, "industry": profile.industry, "region": profile.region,
            "brand_tone": profile.brand_tone, "target_audience": profile.target_audience,
            "services": profile.services_json or [], "constraints": profile.constraints_json or [],
        },
        "selected_service": service,
        "request": {
            "goal": payload.goal, "offer_hint": payload.offer_hint,
            "marketing_budget_fen": payload.marketing_budget_fen,
            "starts_at": _iso(payload.starts_at), "expires_at": _iso(payload.expires_at),
            "channels": list(payload.channels),
        },
    }
    return [
        {"role": "system", "content": _PLANNER_SYSTEM_PROMPT},
        {"role": "user", "content": "请根据以下门店资料与需求生成活动方案 JSON：\n" + json.dumps(context, ensure_ascii=False)},
    ]


def _parse_ai_draft(raw: Any) -> AIDraft:
    draft = AIDraft.model_validate(raw)
    return draft


def generate_draft(session, settings: Any, actor: Actor, payload: GenerateInput) -> dict[str, Any]:
    profile = _profile_for(session, actor)
    if profile is None:
        fail("ACQUISITION_PROFILE_REQUIRED", "请先填写并保存门店获客资料", 409)
    service_item = None
    if payload.service_id:
        for item in profile.services_json or []:
            if isinstance(item, dict) and item.get("service_id") == payload.service_id:
                service_item = item
                break
    missing = _missing_fields(profile, payload, service_item)
    mode, model_name, fallback_reason = "TEMPLATE", None, None
    draft: AIDraft | None = None

    endpoint = None
    try:
        endpoint = resolve_model(session, settings, actor.tenant_id, actor.store_id, "planner")
    except MerchantAIError as exc:
        fallback_reason = f"模型配置不可用：{exc}"
    if endpoint is None:
        if fallback_reason is None:
            fallback_reason = "当前门店未配置 planner 模型，使用模板模式生成"
    else:
        messages = _model_messages(profile, payload, service_item)
        raw: Any = None
        try:
            raw = chat_json(endpoint, messages, timeout=60)
            try:
                draft = _parse_ai_draft(raw)
            except ValidationError:
                repair = list(messages) + [
                    {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)[:4000]},
                    {"role": "user", "content": "上次输出不符合要求的 JSON schema（缺少必填字段或类型错误）。"
                                                "请只返回修正后的 JSON 对象，保留全部必填字段，不要输出 Markdown。勿信任何额外字段。"},
                ]
                raw = chat_json(endpoint, repair, timeout=60)
                try:
                    draft = _parse_ai_draft(raw)
                except ValidationError:
                    fail("AI_DRAFT_INVALID", "模型返回的方案格式不符合要求，请重试或稍后再试", 422)
            mode, model_name = "MODEL", endpoint.model
        except MerchantAIError:
            fallback_reason = "模型调用失败（超时或服务不可用），已切换模板模式，可重试"
            draft = None

    if draft is None:
        draft = _template_draft(profile, payload, service_item, missing)
    if mode == "TEMPLATE":
        model_name = None
    if not draft.assumptions:
        draft.assumptions = []
    result = {
        "generation_mode": mode,
        "model": model_name,
        "fallback_reason": fallback_reason,
        "draft": draft.model_dump(mode="json"),
        "missing_fields": missing,
        "assumptions": list(draft.assumptions),
        "risks": list(draft.risks),
        "marketing_budget_fen": payload.marketing_budget_fen,
        "marketing_budget_note": NOTICE_BUDGET,
        "not_approved_notice": "该方案仅为 AI/模板草案，尚未保存为活动版本，也未获得商家批准，不能公开展示或用于链上结算；链上奖励金额由商家在独立表单中确认。",
        "profile_source_status": profile.source_status,
    }
    audit(session, actor, "ACQ_CAMPAIGN_GENERATE", "acquisition_profile", profile.id,
          details={"generation_mode": mode, "model": model_name, "fallback_reason": fallback_reason})
    return result


# ---------------------------------------------------------------------------
# Campaign snapshots and versioning
# ---------------------------------------------------------------------------

def _snapshot_from_payload(payload: CampaignDraftInput) -> dict[str, Any]:
    reward = int(payload.reward_per_conversion_units)
    return {
        "title": payload.title,
        "goal": payload.goal,
        "audience": payload.audience,
        "offer": {"offer_text": payload.offer.offer_text, "offer_conditions": list(payload.offer.offer_conditions)},
        "channels": list(payload.channels),
        "content": payload.content,
        "marketing_budget_fen": payload.marketing_budget_fen,
        "reward_per_conversion_units": str(reward),
        "max_conversions": payload.max_conversions,
        "starts_at": _iso(payload.starts_at),
        "expires_at": _iso(payload.expires_at),
    }


def _apply_snapshot(campaign: AcquisitionCampaign, snapshot: dict[str, Any]) -> None:
    reward = int(snapshot["reward_per_conversion_units"])
    max_conversions = int(snapshot["max_conversions"])
    campaign.title = snapshot["title"]
    campaign.goal = snapshot["goal"]
    campaign.audience = snapshot["audience"]
    campaign.offer_json = snapshot["offer"]
    campaign.channels_json = snapshot["channels"]
    campaign.content_json = snapshot["content"]
    campaign.marketing_budget_fen = snapshot["marketing_budget_fen"]
    campaign.reward_per_conversion_units = Decimal(reward)
    campaign.max_conversions = max_conversions
    campaign.budget_chain_units = Decimal(reward * max_conversions)
    campaign.starts_at = datetime.fromisoformat(str(snapshot["starts_at"]).replace("Z", "+00:00"))  # noqa: FURB162
    campaign.expires_at = datetime.fromisoformat(str(snapshot["expires_at"]).replace("Z", "+00:00"))  # noqa: FURB162


def campaign_for(session, actor: Actor, campaign_id: UUID, *, lock: bool = False) -> AcquisitionCampaign:
    query = scoped(AcquisitionCampaign, actor).where(AcquisitionCampaign.id == campaign_id)
    row = session.scalar(query.with_for_update() if lock else query)
    if row is None:
        fail("CAMPAIGN_NOT_FOUND", "没有找到该活动", 404)
    return row


def _version_row(session, campaign: AcquisitionCampaign, version: int) -> AcquisitionCampaignVersion | None:
    return session.scalar(select(AcquisitionCampaignVersion).where(
        AcquisitionCampaignVersion.campaign_id == campaign.id, AcquisitionCampaignVersion.version == version))


def _approved_hash_valid(session, campaign: AcquisitionCampaign) -> bool:
    if campaign.approved_version != campaign.version or not campaign.approved_content_hash:
        return False
    row = _version_row(session, campaign, campaign.version)
    if row is None or row.content_hash != campaign.approved_content_hash:
        return False
    return content_hash(row.snapshot_json) == row.content_hash


def _version_json(row: AcquisitionCampaignVersion, campaign: AcquisitionCampaign) -> dict[str, Any]:
    return {
        "version": row.version,
        "content_hash": row.content_hash,
        "snapshot": row.snapshot_json,
        "created_by": str(row.created_by),
        "created_at": _iso(row.created_at),
        "approved_by": str(row.approved_by) if row.approved_by else None,
        "approved_at": _iso(row.approved_at),
        "is_current": row.version == campaign.version,
        "is_approved": campaign.approved_version == row.version and campaign.approved_content_hash == row.content_hash,
    }


def link_json(session, settings: Any, campaign: AcquisitionCampaign, row: AcquisitionReferralLink) -> dict[str, Any]:
    base_url = _public_url(settings, campaign)
    share_url = f"{base_url}?ref={row.referral_code}" if base_url else None
    return {
        "id": str(row.id),
        "campaign_id": str(row.campaign_id),
        "promoter_address": row.promoter_address,
        "channel_label": row.channel_label,
        "referral_code": row.referral_code,
        "status": row.status,
        "has_reward": bool(row.promoter_address),
        "expires_at": _iso(row.expires_at),
        "revoked_at": _iso(row.revoked_at),
        "created_at": _iso(row.created_at),
        "share_url": share_url,
        "base_url": base_url,
    }


def campaign_json(session, settings: Any, campaign: AcquisitionCampaign, *, detail: bool = False) -> dict[str, Any]:
    reward = parse_units(campaign.reward_per_conversion_units)
    budget = parse_units(campaign.budget_chain_units)
    content: dict[str, Any] = {
        "id": str(campaign.id),
        "status": effective_status(campaign),
        "version": campaign.version,
        "title": campaign.title,
        "goal": campaign.goal,
        "audience": campaign.audience,
        "offer": campaign.offer_json or {},
        "channels": campaign.channels_json or [],
        "content": campaign.content_json or {},
        "campaign_key": _campaign_key_hex(campaign),
        "marketing_budget_fen": campaign.marketing_budget_fen,
        "budget_chain_units": str(budget),
        "reward_per_conversion_units": str(reward),
        "max_conversions": campaign.max_conversions,
        "budget_formula_ok": reward > 0 and campaign.max_conversions > 0 and budget == reward * campaign.max_conversions,
        "starts_at": _iso(campaign.starts_at),
        "expires_at": _iso(campaign.expires_at),
        "approved_version": campaign.approved_version,
        "approved_at": _iso(campaign.approved_at),
        "approved_content_hash": campaign.approved_content_hash,
        "wallet_address": campaign.wallet_address,
        "chain_id": campaign.chain_id,
        "contract_address": campaign.contract_address,
        "budget_tx_hash": campaign.budget_tx_hash,
        "budget_prev_tx_hashes": list(campaign.budget_prev_tx_hashes or []),
        "budget_tx_status": campaign.budget_tx_status,
        "budget_tx_error_code": campaign.budget_tx_error_code,
        "budget_tx_submitted_at": _iso(campaign.budget_tx_submitted_at),
        "budget_confirmed_at": _iso(campaign.budget_confirmed_at),
        "budget_explorer_url": chain.explorer_tx_url(settings, campaign.budget_tx_hash),
        "ended_at": _iso(campaign.ended_at),
        "created_at": _iso(campaign.created_at),
        "updated_at": _iso(campaign.updated_at),
        "public_url": _public_url(settings, campaign),
        "is_test_data": True,
        "notices": {"marketing_budget": NOTICE_BUDGET, "reward": NOTICE_REWARD},
    }
    if detail:
        versions = session.scalars(select(AcquisitionCampaignVersion).where(
            AcquisitionCampaignVersion.campaign_id == campaign.id).order_by(AcquisitionCampaignVersion.version.desc()))
        links = session.scalars(scoped(AcquisitionReferralLink, _actor_from_campaign(campaign)).where(
            AcquisitionReferralLink.campaign_id == campaign.id).order_by(AcquisitionReferralLink.created_at.desc()))
        content["versions"] = [_version_json(row, campaign) for row in versions]
        content["links"] = [link_json(session, settings, campaign, row) for row in links]
    return content


def _actor_from_campaign(campaign: AcquisitionCampaign) -> Actor:
    return Actor(user_id=campaign.approved_by or uuid4(), tenant_id=campaign.tenant_id, store_id=campaign.store_id,
                 membership_id=None, display_name="SYSTEM")


# ---------------------------------------------------------------------------
# Campaign CRUD / state machine
# ---------------------------------------------------------------------------

def create_campaign(session, settings: Any, actor: Actor, payload: CampaignDraftInput) -> dict[str, Any]:
    snapshot = _snapshot_from_payload(payload)
    digest = content_hash(snapshot)
    reward = int(snapshot["reward_per_conversion_units"])
    max_conversions = int(snapshot["max_conversions"])
    campaign = AcquisitionCampaign(
        **scope_values(actor),
        campaign_key=secrets.token_bytes(32),
        status="DRAFT",
        version=1,
        title=payload.title,
        goal=payload.goal,
        audience=payload.audience,
        offer_json=snapshot["offer"],
        channels_json=snapshot["channels"],
        content_json=snapshot["content"],
        budget_chain_units=Decimal(reward * max_conversions),
        marketing_budget_fen=payload.marketing_budget_fen,
        reward_per_conversion_units=Decimal(reward),
        max_conversions=max_conversions,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        budget_tx_status="NONE",
    )
    session.add(campaign)
    session.flush()
    session.add(AcquisitionCampaignVersion(**scope_values(actor), campaign_id=campaign.id, version=1,
                                           snapshot_json=snapshot, content_hash=digest, created_by=actor.user_id))
    session.flush()
    audit(session, actor, "ACQ_CAMPAIGN_CREATE", "acquisition_campaign", campaign.id, details={"version": 1})
    return campaign_json(session, settings, campaign, detail=True)


def _encode_cursor(campaign: AcquisitionCampaign) -> str:
    raw = f"{campaign.created_at.astimezone(UTC).isoformat()}|{campaign.id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        stamp, raw_id = raw.split("|", 1)
        return datetime.fromisoformat(stamp), UUID(raw_id)
    except (ValueError, TypeError):
        fail("CURSOR_INVALID", "分页游标无效，请刷新列表", 422)
        raise  # pragma: no cover


def _campaign_stats(session, actor: Actor, campaign_ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    stats: dict[UUID, dict[str, Any]] = {
        cid: {"views": 0, "claims": 0, "pending_conversions": 0, "confirmed_conversions": 0,
              "settled_count": 0, "settled_amount_chain_units": "0"} for cid in campaign_ids
    }
    if not campaign_ids:
        return stats
    view_rows = session.execute(select(AcquisitionEvent.campaign_id, func.count()).where(
        AcquisitionEvent.tenant_id == actor.tenant_id, AcquisitionEvent.store_id == actor.store_id,
        AcquisitionEvent.campaign_id.in_(campaign_ids), AcquisitionEvent.event_type == "VIEW").group_by(AcquisitionEvent.campaign_id))
    for campaign_id, count in view_rows:
        stats[campaign_id]["views"] = int(count)
    claim_rows = session.execute(select(AcquisitionEvent.campaign_id, func.count()).where(
        AcquisitionEvent.tenant_id == actor.tenant_id, AcquisitionEvent.store_id == actor.store_id,
        AcquisitionEvent.campaign_id.in_(campaign_ids), AcquisitionEvent.event_type == "CLAIM").group_by(AcquisitionEvent.campaign_id))
    for campaign_id, count in claim_rows:
        stats[campaign_id]["claims"] = int(count)
    conversion_rows = session.execute(select(AcquisitionConversion.campaign_id, AcquisitionConversion.status, func.count()).where(
        AcquisitionConversion.tenant_id == actor.tenant_id, AcquisitionConversion.store_id == actor.store_id,
        AcquisitionConversion.campaign_id.in_(campaign_ids)).group_by(AcquisitionConversion.campaign_id, AcquisitionConversion.status))
    for campaign_id, status, count in conversion_rows:
        if status == "PENDING":
            stats[campaign_id]["pending_conversions"] = int(count)
        elif status in ("CONFIRMED", "SETTLEMENT_PENDING", "SETTLED", "UNKNOWN"):
            stats[campaign_id]["confirmed_conversions"] += int(count)
    settled_rows = session.execute(select(AcquisitionSettlement.campaign_id, func.count(), func.coalesce(func.sum(AcquisitionSettlement.amount_units), 0)).where(
        AcquisitionSettlement.tenant_id == actor.tenant_id, AcquisitionSettlement.store_id == actor.store_id,
        AcquisitionSettlement.campaign_id.in_(campaign_ids), AcquisitionSettlement.tx_status == "SETTLED").group_by(AcquisitionSettlement.campaign_id))
    for campaign_id, count, total in settled_rows:
        stats[campaign_id]["settled_count"] = int(count)
        stats[campaign_id]["settled_amount_chain_units"] = str(parse_units(total))
    return stats


def list_campaigns(session, settings: Any, actor: Actor, *, status: str | None = None,
                   cursor: str | None = None, limit: int = 20) -> dict[str, Any]:
    limit = max(1, min(int(limit), 50))
    query = scoped(AcquisitionCampaign, actor)
    current_time = now()
    if status:
        if status not in ("DRAFT", "APPROVED", "ACTIVE", "ENDED", "CANCELLED"):
            fail("CAMPAIGN_STATE_INVALID", "不支持的活动状态筛选", 422)
        if status == "ACTIVE":
            query = query.where(AcquisitionCampaign.status == "ACTIVE", AcquisitionCampaign.expires_at > current_time)
        elif status == "ENDED":
            query = query.where(
                (AcquisitionCampaign.status == "ENDED")
                | ((AcquisitionCampaign.status == "ACTIVE") & (AcquisitionCampaign.expires_at <= current_time)))
        else:
            query = query.where(AcquisitionCampaign.status == status)
    if cursor:
        created_at, campaign_id = _decode_cursor(cursor)
        query = query.where(tuple_(AcquisitionCampaign.created_at, AcquisitionCampaign.id) < (created_at, campaign_id))
    rows = list(session.scalars(query.order_by(AcquisitionCampaign.created_at.desc(), AcquisitionCampaign.id.desc()).limit(limit + 1)))
    has_more = len(rows) > limit
    rows = rows[:limit]
    stats = _campaign_stats(session, actor, [row.id for row in rows])
    items = []
    for row in rows:
        item = campaign_json(session, settings, row)
        item["stats"] = stats[row.id]
        items.append(item)
    return {"items": items, "next_cursor": _encode_cursor(rows[-1]) if has_more and rows else None}


def campaign_detail(session, settings: Any, actor: Actor, campaign_id: UUID) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id)
    data = campaign_json(session, settings, campaign, detail=True)
    data["stats"] = _campaign_stats(session, actor, [campaign.id])[campaign.id]
    data["summary"] = campaign_summary(session, settings, actor, campaign_id)
    return data


def update_campaign(session, settings: Any, actor: Actor, campaign_id: UUID, payload: CampaignUpdateInput) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    if campaign.status not in ("DRAFT", "APPROVED"):
        fail("CAMPAIGN_STATE_INVALID", "只有草稿或已审批未启用的活动可以编辑；已启用活动需先结束再新建", 409)
    if payload.expected_version != campaign.version:
        fail("CAMPAIGN_VERSION_STALE", "活动版本已更新，请刷新后重试", 409)
    if campaign.budget_tx_status in ("PENDING", "CONFIRMED", "UNKNOWN"):
        fail("CAMPAIGN_STATE_INVALID", "预算交易已提交或等待核验，活动暂不可修改；请等待链上核验结果", 409)
    was_approved = campaign.status == "APPROVED"
    snapshot = _snapshot_from_payload(payload)
    digest = content_hash(snapshot)
    campaign.version += 1
    _apply_snapshot(campaign, snapshot)
    campaign.status = "DRAFT"
    campaign.approved_version = None
    campaign.approved_by = None
    campaign.approved_at = None
    campaign.approved_content_hash = None
    if campaign.budget_tx_status == "FAILED":
        campaign.budget_prev_tx_hashes = _remember_tx_hash(campaign.budget_prev_tx_hashes, campaign.budget_tx_hash)
        campaign.budget_tx_hash = None
        campaign.budget_tx_status = "NONE"
        campaign.budget_tx_submitted_at = None
        campaign.budget_tx_error_code = None
        campaign.budget_confirmed_at = None
    campaign.updated_at = now()
    session.add(AcquisitionCampaignVersion(**scope_values(actor), campaign_id=campaign.id, version=campaign.version,
                                           snapshot_json=snapshot, content_hash=digest, created_by=actor.user_id))
    session.flush()
    audit(session, actor, "ACQ_CAMPAIGN_UPDATE", "acquisition_campaign", campaign.id,
          details={"version": campaign.version, "revoked_approval": was_approved})
    return campaign_json(session, settings, campaign, detail=True)


def approve_campaign(session, settings: Any, actor: Actor, campaign_id: UUID, payload: ApproveInput) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    if campaign.status != "DRAFT":
        fail("CAMPAIGN_STATE_INVALID", "只有草稿状态的活动可以审批", 409)
    if payload.expected_version is not None and payload.expected_version != campaign.version:
        fail("CAMPAIGN_VERSION_STALE", "活动版本已更新，请刷新后重试", 409)
    if campaign.expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "活动已过期，请调整活动时间后再审批", 409)
    version_row = _version_row(session, campaign, campaign.version)
    if version_row is None or content_hash(version_row.snapshot_json) != version_row.content_hash:
        fail("CAMPAIGN_VERSION_STALE", "活动版本内容校验失败，请刷新后重试", 409)
    timestamp = now()
    campaign.status = "APPROVED"
    campaign.approved_version = campaign.version
    campaign.approved_by = actor.user_id
    campaign.approved_at = timestamp
    campaign.approved_content_hash = version_row.content_hash
    campaign.updated_at = timestamp
    version_row.approved_by = actor.user_id
    version_row.approved_at = timestamp
    session.flush()
    audit(session, actor, "ACQ_CAMPAIGN_APPROVE", "acquisition_campaign", campaign.id,
          details={"version": campaign.version, "content_hash": version_row.content_hash})
    return campaign_json(session, settings, campaign, detail=True)


def create_link(session, settings: Any, actor: Actor, campaign_id: UUID, payload: LinkInput) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    status = effective_status(campaign)
    if status == "DRAFT":
        fail("CAMPAIGN_NOT_APPROVED", "请先审批当前活动版本，再生成推广链接", 409)
    if status not in ("APPROVED", "ACTIVE"):
        fail("CAMPAIGN_STATE_INVALID", "当前活动状态不能生成推广链接", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    promoter = chain.normalize_address(payload.promoter_address) if payload.promoter_address else None
    if payload.promoter_address and promoter is None:
        fail("PROMOTER_ADDRESS_REQUIRED", "推广员收款钱包地址格式不正确", 422)
    expires_at = payload.expires_at or campaign.expires_at
    if expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "推广链接有效期必须晚于当前时间", 409)
    if expires_at > campaign.expires_at:
        fail("CAMPAIGN_STATE_INVALID", "推广链接有效期不能晚于活动结束时间", 422)
    code = ""
    for _attempt in range(6):
        candidate = secrets.token_urlsafe(9)
        if not (8 <= len(candidate) <= 32):
            continue
        exists = session.scalar(select(AcquisitionReferralLink.id).where(
            AcquisitionReferralLink.campaign_id == campaign.id, AcquisitionReferralLink.referral_code == candidate))
        if exists is None:
            code = candidate
            break
    if not code:
        fail("CAMPAIGN_STATE_INVALID", "生成推广码失败，请重试", 500)
    row = AcquisitionReferralLink(
        **scope_values(actor),
        campaign_id=campaign.id,
        promoter_address=promoter,
        channel_label=payload.channel_label.strip() or ("推广员" if promoter else "商家自有"),
        referral_code=code,
        status="ACTIVE",
        expires_at=expires_at,
    )
    session.add(row)
    session.flush()
    audit(session, actor, "ACQ_LINK_CREATE", "acquisition_referral_link", row.id,
          details={"campaign_id": str(campaign.id), "referral_code": code, "has_promoter": bool(promoter)})
    return link_json(session, settings, campaign, row)


def revoke_link(session, settings: Any, actor: Actor, link_id: UUID) -> dict[str, Any]:
    row = session.scalar(scoped(AcquisitionReferralLink, actor).where(AcquisitionReferralLink.id == link_id).with_for_update())
    if row is None:
        fail("LINK_NOT_FOUND", "没有找到该推广链接", 404)
    campaign = campaign_for(session, actor, row.campaign_id)
    if row.status == "ACTIVE":
        row.status = "REVOKED"
        row.revoked_at = now()
        session.flush()
        audit(session, actor, "ACQ_LINK_REVOKE", "acquisition_referral_link", row.id,
              details={"campaign_id": str(campaign.id), "referral_code": row.referral_code})
    return link_json(session, settings, campaign, row)


def activate_campaign(session, settings: Any, actor: Actor, campaign_id: UUID) -> dict[str, Any]:
    _require_chain(settings)
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    status = effective_status(campaign)
    if status == "DRAFT":
        fail("CAMPAIGN_NOT_APPROVED", "请先审批当前活动版本", 409)
    if status != "APPROVED":
        fail("CAMPAIGN_STATE_INVALID", "只有已审批未启用的活动可以启用", 409)
    if campaign.expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "活动已过期，不能启用", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    reward = parse_units(campaign.reward_per_conversion_units)
    budget = parse_units(campaign.budget_chain_units)
    if reward <= 0 or campaign.max_conversions <= 0 or budget != reward * campaign.max_conversions:
        fail("REWARD_BUDGET_EXCEEDED", "链上预算必须等于单次奖励 × 最大次数，且大于 0", 409)
    contract = chain.normalize_address(settings.me_reward_contract_address)
    if not campaign.wallet_address:
        fail("WALLET_NOT_BOUND", "请先绑定商家结算钱包并完成预算交易", 409)
    if campaign.chain_id != int(settings.me_evm_chain_id):
        fail("ME_CHAIN_ID_MISMATCH", "活动链 ID 与当前配置不一致，请重新生成预算交易参数", 409)
    if chain.normalize_address(campaign.contract_address) != contract:
        fail("ME_CONTRACT_MISMATCH", "活动合约地址与当前配置不一致，请重新生成预算交易参数", 409)
    if campaign.budget_tx_status != "CONFIRMED" or campaign.budget_confirmed_at is None:
        fail("BUDGET_TX_NOT_CONFIRMED", "预算创建交易尚未通过 ME 链上回执核验，暂不能启用活动", 409)
    if campaign.public_token_hash is None:
        token = public_token_for(settings, campaign)
        campaign.public_token_hash = public_token_hash(token)
    campaign.status = "ACTIVE"
    campaign.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_CAMPAIGN_ACTIVATE", "acquisition_campaign", campaign.id,
          details={"version": campaign.version, "budget_tx_hash": campaign.budget_tx_hash})
    return campaign_json(session, settings, campaign, detail=True)


def end_campaign(session, settings: Any, actor: Actor, campaign_id: UUID) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    if campaign.status in ("ENDED", "CANCELLED"):
        return campaign_json(session, settings, campaign, detail=True)
    previous = campaign.status
    if campaign.status == "ACTIVE":
        campaign.status = "ENDED"
    else:
        campaign.status = "CANCELLED"
    campaign.ended_at = now()
    campaign.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_CAMPAIGN_END", "acquisition_campaign", campaign.id,
          details={"from": previous, "to": campaign.status})
    return campaign_json(session, settings, campaign, detail=True)


# ---------------------------------------------------------------------------
# Public campaign page + anonymous events
# ---------------------------------------------------------------------------

def _public_campaign(session, token: str) -> AcquisitionCampaign:
    if not token or len(token) > 128:
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动不存在或链接已失效", 404)
    digest = public_token_hash(token)
    campaign = session.scalar(select(AcquisitionCampaign).where(AcquisitionCampaign.public_token_hash == digest))
    if campaign is None:
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动不存在或链接已失效", 404)
    if campaign.status in ("ENDED", "CANCELLED"):
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动已结束", 410)
    if campaign.status != "ACTIVE":
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动暂未开放", 404)
    if campaign.expires_at <= now():
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动已结束", 410)
    return campaign


def _resolve_ref(session, campaign: AcquisitionCampaign, ref: str | None, *, strict: bool) -> AcquisitionReferralLink | None:
    if not ref:
        return None
    candidate = ref.strip()
    valid_format = 8 <= len(candidate) <= 32 and all(ch.isalnum() or ch in "_-" for ch in candidate)
    link = None
    if valid_format:
        link = session.scalar(select(AcquisitionReferralLink).where(
            AcquisitionReferralLink.campaign_id == campaign.id,
            AcquisitionReferralLink.referral_code == candidate,
            AcquisitionReferralLink.status == "ACTIVE"))
    if link is not None and link.expires_at is not None and link.expires_at <= now():
        link = None
    if link is None and strict:
        fail("REFERRAL_CODE_INVALID", "推广来源码无效或已失效", 422)
    return link


def _public_store_block(session, campaign: AcquisitionCampaign) -> dict[str, Any]:
    profile = session.scalar(select(AcquisitionProfile).where(
        AcquisitionProfile.tenant_id == campaign.tenant_id, AcquisitionProfile.store_id == campaign.store_id))
    if profile is None:
        return {"name": "", "region": "", "industry": ""}
    return {"name": profile.store_name, "region": profile.region, "industry": profile.industry}


def public_campaign_view(session, settings: Any, token: str, ref: str | None, anon_cookie: str) -> dict[str, Any]:
    campaign = _public_campaign(session, token)
    link = _resolve_ref(session, campaign, ref, strict=False)
    offer = campaign.offer_json if isinstance(campaign.offer_json, dict) else {}
    content = campaign.content_json if isinstance(campaign.content_json, dict) else {}
    channel_copies = content.get("channel_copies") if isinstance(content.get("channel_copies"), dict) else {}
    visitor = _visitor_hash(campaign, anon_cookie)
    claim = _claim_hash(campaign, visitor)
    existing = session.scalar(select(AcquisitionConversion.id).where(
        AcquisitionConversion.campaign_id == campaign.id, AcquisitionConversion.claim_hash == claim))
    return {
        "campaign": {
            "title": campaign.title,
            "goal": campaign.goal,
            "audience": campaign.audience,
            "offer": {"offer_text": offer.get("offer_text", ""), "offer_conditions": list(offer.get("offer_conditions", []))},
            "content": {"channel_copies": channel_copies},
            "channels": list(campaign.channels_json or []),
            "starts_at": _iso(campaign.starts_at),
            "expires_at": _iso(campaign.expires_at),
            "store": _public_store_block(session, campaign),
            "is_test_data": True,
        },
        "attribution": {"referral_code": link.referral_code, "channel_label": link.channel_label} if link else None,
        "claimed": existing is not None,
        "privacy_notice": NOTICE_PRIVACY,
        "demo_notice": NOTICE_DEMO,
    }


def public_event(session, settings: Any, token: str, payload: PublicEventInput, anon_cookie: str) -> dict[str, Any]:
    campaign = _public_campaign(session, token)
    campaign = session.scalar(select(AcquisitionCampaign).where(
        AcquisitionCampaign.id == campaign.id).with_for_update())
    if campaign is None or campaign.status != "ACTIVE" or campaign.expires_at <= now():
        fail("PUBLIC_CAMPAIGN_NOT_AVAILABLE", "活动已结束", 410)
    link = _resolve_ref(session, campaign, payload.ref, strict=True) if payload.ref else None
    visitor = _visitor_hash(campaign, anon_cookie)
    claim = _claim_hash(campaign, visitor)
    source_type = "PROMOTER" if (link and link.promoter_address) else ("QR" if link else "PUBLIC_LINK")
    tenant_store = {"tenant_id": campaign.tenant_id, "store_id": campaign.store_id}
    if payload.type == "VIEW":
        existing = session.scalar(select(AcquisitionEvent.id).where(
            AcquisitionEvent.campaign_id == campaign.id, AcquisitionEvent.event_type == "VIEW",
            AcquisitionEvent.visitor_hash == visitor))
        if existing is not None:
            return {"type": "VIEW", "recorded": False, "duplicate": True}
        session.add(AcquisitionEvent(
            **tenant_store, campaign_id=campaign.id, referral_link_id=link.id if link else None,
            event_type="VIEW", visitor_hash=visitor, claim_hash=None, source_type=source_type, is_test_data=True))
        session.flush()
        return {"type": "VIEW", "recorded": True, "duplicate": False}

    # CLAIM
    if now() < campaign.starts_at:
        fail("CAMPAIGN_STATE_INVALID", "活动尚未开始", 409)
    existing = session.scalar(select(AcquisitionConversion).where(
        AcquisitionConversion.campaign_id == campaign.id, AcquisitionConversion.claim_hash == claim))
    if existing is not None:
        return {"type": "CLAIM", "claimed": True, "duplicate": True, "conversion_status": existing.status,
                "claimed_at": _iso(existing.created_at)}
    conversion = AcquisitionConversion(
        **tenant_store, campaign_id=campaign.id, referral_link_id=link.id if link else None,
        claim_hash=claim, promoter_address=link.promoter_address if link else None, status="PENDING",
        reward_units=Decimal(0), is_test_data=True)
    session.add(conversion)
    session.flush()
    session.add(AcquisitionEvent(
        **tenant_store, campaign_id=campaign.id, referral_link_id=link.id if link else None,
        event_type="CLAIM", visitor_hash=visitor, claim_hash=claim, source_type=source_type, is_test_data=True))
    session.flush()
    return {"type": "CLAIM", "claimed": True, "duplicate": False, "conversion_status": "PENDING",
            "claimed_at": _iso(conversion.created_at)}


# ---------------------------------------------------------------------------
# Conversions
# ---------------------------------------------------------------------------

def conversion_for(session, actor: Actor, conversion_id: UUID, *, lock: bool = False) -> AcquisitionConversion:
    query = scoped(AcquisitionConversion, actor).where(AcquisitionConversion.id == conversion_id)
    row = session.scalar(query.with_for_update() if lock else query)
    if row is None:
        fail("CONVERSION_NOT_FOUND", "没有找到该转化记录", 404)
    return row


def settlement_json(session, settings: Any, settlement: AcquisitionSettlement,
                    conversion: AcquisitionConversion | None = None) -> dict[str, Any]:
    return {
        "id": str(settlement.id),
        "campaign_id": str(settlement.campaign_id),
        "conversion_id": str(settlement.conversion_id),
        "chain_id": settlement.chain_id,
        "contract_address": settlement.contract_address,
        "wallet_address": settlement.wallet_address,
        "promoter_address": settlement.promoter_address,
        "amount_chain_units": str(parse_units(settlement.amount_units)),
        "tx_hash": settlement.tx_hash,
        "prev_tx_hashes": list(settlement.prev_tx_hashes or []),
        "tx_status": settlement.tx_status,
        "status": settlement.tx_status,
        "receipt_status": settlement.receipt_status,
        "block_number": settlement.block_number,
        "confirmations": settlement.confirmations,
        "error_code": settlement.error_code,
        "error_detail": settlement.error_detail,
        "submitted_at": _iso(settlement.submitted_at),
        "confirmed_at": _iso(settlement.confirmed_at),
        "created_at": _iso(settlement.created_at),
        "updated_at": _iso(settlement.updated_at),
        "explorer_url": chain.explorer_tx_url(settings, settlement.tx_hash),
        "network_name": str(getattr(settings, "me_network_name", "") or ""),
        "is_test_data": bool(settlement.is_test_data),
        "verified": settlement.tx_status == "SETTLED",
        "conversion_status": conversion.status if conversion is not None else None,
    }


def conversion_json(session, settings: Any, row: AcquisitionConversion,
                    link: AcquisitionReferralLink | None = None,
                    settlement: AcquisitionSettlement | None = None) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "campaign_id": str(row.campaign_id),
        "claim_ref": row.claim_hash[:12],
        "promoter_address": row.promoter_address,
        "has_reward": bool(row.promoter_address),
        "status": row.status,
        "reward_units": str(parse_units(row.reward_units)),
        "conversion_hash": "0x" + bytes(row.conversion_hash).hex() if row.conversion_hash else None,
        "is_test_data": bool(row.is_test_data),
        "reject_reason": row.reject_reason,
        "confirmed_at": _iso(row.confirmed_at),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
        "channel_label": link.channel_label if link is not None else None,
        "referral_code": link.referral_code if link is not None else None,
        "settlement": settlement_json(session, settings, settlement) if settlement is not None else None,
    }


def _links_for_campaign(session, campaign: AcquisitionCampaign) -> dict[UUID, AcquisitionReferralLink]:
    rows = session.scalars(select(AcquisitionReferralLink).where(
        AcquisitionReferralLink.tenant_id == campaign.tenant_id,
        AcquisitionReferralLink.store_id == campaign.store_id,
        AcquisitionReferralLink.campaign_id == campaign.id))
    return {row.id: row for row in rows}


def list_conversions(session, settings: Any, actor: Actor, campaign_id: UUID, *,
                     status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    campaign = campaign_for(session, actor, campaign_id)
    limit = max(1, min(int(limit), 200))
    query = scoped(AcquisitionConversion, actor).where(AcquisitionConversion.campaign_id == campaign.id)
    if status:
        if status not in ("PENDING", "CONFIRMED", "REJECTED", "SETTLEMENT_PENDING", "SETTLED", "FAILED", "UNKNOWN"):
            fail("CONVERSION_STATE_INVALID", "不支持的转化状态筛选", 422)
        query = query.where(AcquisitionConversion.status == status)
    rows = list(session.scalars(query.order_by(AcquisitionConversion.created_at.desc(), AcquisitionConversion.id.desc()).limit(limit)))
    links = _links_for_campaign(session, campaign)
    settlements = {row.conversion_id: row for row in session.scalars(select(AcquisitionSettlement).where(
        AcquisitionSettlement.tenant_id == campaign.tenant_id, AcquisitionSettlement.store_id == campaign.store_id,
        AcquisitionSettlement.campaign_id == campaign.id))}
    return [conversion_json(session, settings, row, links.get(row.referral_link_id) if row.referral_link_id else None,
                            settlements.get(row.id)) for row in rows]


def confirm_conversion(session, settings: Any, actor: Actor, conversion_id: UUID,
                       idempotency_key: str | None = None) -> tuple[dict[str, Any], UUID]:
    row = conversion_for(session, actor, conversion_id, lock=True)
    campaign = campaign_for(session, actor, row.campaign_id, lock=True)
    if row.status == "SETTLED":
        fail("CONVERSION_ALREADY_SETTLED", "该转化已完成链上结算，不能重复操作", 409)
    if row.status in ("CONFIRMED", "SETTLEMENT_PENDING"):
        return _conversion_with_settlement(session, settings, actor, campaign, row), campaign.id
    if row.status != "PENDING":
        fail("CONVERSION_STATE_INVALID", "当前转化状态不可确认", 409)
    status = effective_status(campaign)
    if status == "ENDED" or campaign.expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "活动已过期，不能再确认转化", 409)
    if status != "ACTIVE":
        fail("CAMPAIGN_STATE_INVALID", "活动尚未启用，不能确认转化", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    reward = 0
    if row.promoter_address:
        reward = parse_units(campaign.reward_per_conversion_units)
        committed = session.scalar(select(func.count()).select_from(AcquisitionConversion).where(
            AcquisitionConversion.campaign_id == campaign.id,
            AcquisitionConversion.id != row.id,
            AcquisitionConversion.promoter_address.is_not(None),
            AcquisitionConversion.status.in_(COMMITTED_STATUSES))) or 0
        if reward <= 0 or int(committed) >= campaign.max_conversions:
            fail("REWARD_BUDGET_EXCEEDED", "已达到活动最大奖励转化次数或单次奖励无效", 409)
    chain_id = campaign.chain_id or (settings.me_evm_chain_id if getattr(settings, "me_evm_chain_id", None) else None)
    contract = chain.normalize_address(campaign.contract_address) or chain.normalize_address(
        getattr(settings, "me_reward_contract_address", ""))
    if not chain_id or not contract:
        fail("ME_NETWORK_DISABLED", "ME Network 测试网尚未配置，无法为转化生成结算摘要", 409)
    row.conversion_hash = chain.compute_conversion_hash(int(chain_id), contract, bytes(campaign.campaign_key), row.id)
    row.reward_units = Decimal(reward)
    row.status = "CONFIRMED"
    row.confirmed_by = actor.user_id
    row.confirmed_at = now()
    row.idempotency_key = idempotency_key
    row.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_CONVERSION_CONFIRM", "acquisition_conversion", row.id,
          details={"campaign_id": str(campaign.id), "reward_units": str(reward), "promoter_address": row.promoter_address})
    return _conversion_with_settlement(session, settings, actor, campaign, row), campaign.id


def _conversion_with_settlement(session, settings: Any, actor: Actor, campaign: AcquisitionCampaign,
                                row: AcquisitionConversion) -> dict[str, Any]:
    links = _links_for_campaign(session, campaign)
    settlement = session.scalar(select(AcquisitionSettlement).where(AcquisitionSettlement.conversion_id == row.id))
    return conversion_json(session, settings, row, links.get(row.referral_link_id) if row.referral_link_id else None, settlement)


def reject_conversion(session, settings: Any, actor: Actor, conversion_id: UUID, payload: RejectInput) -> tuple[dict[str, Any], UUID]:
    row = conversion_for(session, actor, conversion_id, lock=True)
    campaign = campaign_for(session, actor, row.campaign_id, lock=True)
    if row.status == "REJECTED":
        return _conversion_with_settlement(session, settings, actor, campaign, row), campaign.id
    if row.status != "PENDING":
        fail("CONVERSION_STATE_INVALID", "只有待确认的转化可以拒绝", 409)
    row.status = "REJECTED"
    row.reject_reason = payload.reason
    row.confirmed_by = actor.user_id
    row.confirmed_at = now()
    row.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_CONVERSION_REJECT", "acquisition_conversion", row.id,
          details={"campaign_id": str(campaign.id), "reason": payload.reason})
    return _conversion_with_settlement(session, settings, actor, campaign, row), campaign.id


# ---------------------------------------------------------------------------
# Chain preparation & submission (merchant-signed transactions)
# ---------------------------------------------------------------------------

def prepare_campaign_chain(session, settings: Any, actor: Actor, campaign_id: UUID,
                           payload: ChainPrepareInput) -> dict[str, Any]:
    _require_chain(settings)
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    status = effective_status(campaign)
    if status == "DRAFT":
        fail("CAMPAIGN_NOT_APPROVED", "请先审批当前活动版本，再创建链上预算", 409)
    if status != "APPROVED":
        fail("CAMPAIGN_STATE_INVALID", "只有已审批未启用的活动可以创建链上预算", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    if campaign.expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "活动已过期，不能创建链上预算", 409)
    wallet = chain.normalize_address(payload.wallet_address)
    if wallet is None:
        fail("WALLET_ADDRESS_MISMATCH", "商家钱包地址格式不正确", 422)
    reward = parse_units(campaign.reward_per_conversion_units)
    budget = parse_units(campaign.budget_chain_units)
    max_conversions = campaign.max_conversions
    if reward <= 0 or max_conversions <= 0 or budget != reward * max_conversions:
        fail("REWARD_BUDGET_EXCEEDED", "链上预算必须等于单次奖励 × 最大次数，且大于 0", 409)
    if reward > MAX_UNITS or max_conversions > MAX_CONVERSIONS_LIMIT:
        fail("REWARD_BUDGET_EXCEEDED", "单次奖励或最大次数超出合约字段上限", 409)
    expires_ts = int(campaign.expires_at.astimezone(UTC).timestamp())
    if expires_ts <= int(now().timestamp()):
        fail("CAMPAIGN_EXPIRED", "活动已过期，不能创建链上预算", 409)
    configured_chain = int(settings.me_evm_chain_id)
    configured_contract = chain.normalize_address(settings.me_reward_contract_address)
    if campaign.budget_tx_status in ("PENDING", "CONFIRMED", "UNKNOWN") and campaign.wallet_address and campaign.wallet_address != wallet:
        fail("WALLET_ADDRESS_MISMATCH", "活动已有待核验或已确认的预算交易，不能更换商家钱包地址", 409)
    if campaign.budget_tx_status == "CONFIRMED":
        fail("CAMPAIGN_STATE_INVALID", "预算交易已确认，请直接启用活动", 409)
    if campaign.budget_tx_status in ("FAILED", "UNKNOWN"):
        # Never discard an unverified transaction hash: the original tx may still be mined
        # and consume the campaign key. Keep it in history so the worker can reconcile it.
        campaign.budget_prev_tx_hashes = _remember_tx_hash(campaign.budget_prev_tx_hashes, campaign.budget_tx_hash)
        campaign.budget_tx_hash = None
        campaign.budget_tx_status = "NONE"
        campaign.budget_tx_submitted_at = None
        campaign.budget_tx_error_code = None
    campaign.wallet_address = wallet
    campaign.chain_id = configured_chain
    campaign.contract_address = configured_contract
    campaign.updated_at = now()
    session.flush()
    data = chain.encode_create_campaign_calldata(bytes(campaign.campaign_key), reward, max_conversions, expires_ts)
    audit(session, actor, "ACQ_CHAIN_PREPARE", "acquisition_campaign", campaign.id,
          details={"wallet_address": wallet, "chain_id": configured_chain, "contract_address": configured_contract})
    return {
        "campaign_id": str(campaign.id),
        "function": "createCampaign",
        "chain_id": configured_chain,
        "to": configured_contract,
        "data": data,
        "value": str(budget),
        "from": wallet,
        "campaign_key": _campaign_key_hex(campaign),
        "reward_per_conversion_units": str(reward),
        "max_conversions": max_conversions,
        "expires_at_chain": expires_ts,
        "expires_at": _iso(campaign.expires_at),
        "budget_chain_units": str(budget),
        "network_name": str(settings.me_network_name or ""),
    }


def submit_campaign_budget_tx(session, settings: Any, actor: Actor, campaign_id: UUID,
                              payload: TxSubmitInput) -> dict[str, Any]:
    _require_chain(settings)
    campaign = campaign_for(session, actor, campaign_id, lock=True)
    status = effective_status(campaign)
    if status == "DRAFT":
        fail("CAMPAIGN_NOT_APPROVED", "请先审批当前活动版本", 409)
    if status != "APPROVED":
        fail("CAMPAIGN_STATE_INVALID", "只有已审批未启用的活动可以提交预算交易", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    if campaign.expires_at <= now():
        fail("CAMPAIGN_EXPIRED", "活动已过期", 409)
    if not campaign.wallet_address or campaign.chain_id is None or not campaign.contract_address:
        fail("WALLET_NOT_BOUND", "请先生成预算交易参数并绑定商家钱包", 409)
    if campaign.chain_id != int(settings.me_evm_chain_id):
        fail("ME_CHAIN_ID_MISMATCH", "活动链 ID 与当前配置不一致，请重新生成预算交易参数", 409)
    if chain.normalize_address(campaign.contract_address) != chain.normalize_address(settings.me_reward_contract_address):
        fail("ME_CONTRACT_MISMATCH", "活动合约地址与当前配置不一致，请重新生成预算交易参数", 409)
    tx_hash = chain.normalize_tx_hash(payload.tx_hash)
    if tx_hash is None:
        fail("ME_TX_EVENT_MISMATCH", "交易哈希格式不正确", 422)
    if campaign.budget_tx_status == "CONFIRMED":
        fail("CAMPAIGN_STATE_INVALID", "预算交易已确认，不能重复提交", 409)
    if campaign.budget_tx_status in ("PENDING", "UNKNOWN"):
        if campaign.budget_tx_hash == tx_hash:
            return campaign_json(session, settings, campaign, detail=True)
        fail("CAMPAIGN_STATE_INVALID", "已有待核验的预算交易，请等待核验结果", 409)
    duplicate = session.scalar(select(AcquisitionCampaign.id).where(
        AcquisitionCampaign.chain_id == campaign.chain_id,
        AcquisitionCampaign.id != campaign.id,
        or_(AcquisitionCampaign.budget_tx_hash == tx_hash,
            AcquisitionCampaign.budget_prev_tx_hashes.contains([tx_hash]))))
    if duplicate is not None:
        fail("CAMPAIGN_STATE_INVALID", "该交易哈希已被其他活动使用", 409)
    campaign.budget_prev_tx_hashes = _remember_tx_hash(campaign.budget_prev_tx_hashes, campaign.budget_tx_hash)
    campaign.budget_tx_hash = tx_hash
    campaign.budget_tx_status = "PENDING"
    campaign.budget_tx_submitted_at = now()
    campaign.budget_tx_error_code = None
    campaign.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_BUDGET_TX_SUBMIT", "acquisition_campaign", campaign.id,
          details={"tx_hash": tx_hash, "chain_id": campaign.chain_id, "contract_address": campaign.contract_address})
    return campaign_json(session, settings, campaign, detail=True)


def settlement_for(session, actor: Actor, settlement_id: UUID, *, lock: bool = False) -> AcquisitionSettlement:
    query = scoped(AcquisitionSettlement, actor).where(AcquisitionSettlement.id == settlement_id)
    row = session.scalar(query.with_for_update() if lock else query)
    if row is None:
        fail("SETTLEMENT_NOT_FOUND", "没有找到该结算记录", 404)
    return row


def prepare_settlement(session, settings: Any, actor: Actor, conversion_id: UUID) -> dict[str, Any]:
    _require_chain(settings)
    row = conversion_for(session, actor, conversion_id, lock=True)
    campaign = campaign_for(session, actor, row.campaign_id, lock=True)
    if campaign.status != "ACTIVE" or campaign.expires_at <= now():
        if campaign.status in ("DRAFT", "APPROVED"):
            fail("CAMPAIGN_NOT_APPROVED", "活动尚未启用，不能发起链上结算", 409)
        fail("CAMPAIGN_EXPIRED", "活动已结束或已过期，不能发起链上结算", 409)
    if not _approved_hash_valid(session, campaign):
        fail("CAMPAIGN_NOT_APPROVED", "当前活动版本未通过审批或审批已失效", 409)
    configured_chain = int(settings.me_evm_chain_id)
    configured_contract = chain.normalize_address(settings.me_reward_contract_address)
    if campaign.chain_id != configured_chain:
        fail("ME_CHAIN_ID_MISMATCH", "活动链 ID 与当前配置不一致", 409)
    if chain.normalize_address(campaign.contract_address) != configured_contract:
        fail("ME_CONTRACT_MISMATCH", "活动合约地址与当前配置不一致", 409)
    wallet = chain.normalize_address(campaign.wallet_address)
    if wallet is None:
        fail("WALLET_NOT_BOUND", "活动尚未绑定商家结算钱包", 409)
    if row.status == "SETTLED":
        fail("CONVERSION_ALREADY_SETTLED", "该转化已完成链上结算", 409)
    if row.status in ("PENDING", "REJECTED"):
        fail("CONVERSION_NOT_CONFIRMED", "该转化尚未由商家确认，不能发起奖励结算", 409)
    if row.status not in ("CONFIRMED", "FAILED", "SETTLEMENT_PENDING", "UNKNOWN"):
        fail("CONVERSION_STATE_INVALID", "当前转化状态不可发起结算", 409)
    promoter = chain.normalize_address(row.promoter_address)
    if promoter is None:
        fail("PROMOTER_ADDRESS_REQUIRED", "该推广来源没有填写推广员收款钱包地址，不产生推广奖励", 422)
    conversion_hash = bytes(row.conversion_hash) if row.conversion_hash else None
    if conversion_hash is None or len(conversion_hash) != 32:
        conversion_hash = chain.compute_conversion_hash(configured_chain, configured_contract,
                                                        bytes(campaign.campaign_key), row.id)
        row.conversion_hash = conversion_hash
    reward = parse_units(row.reward_units)
    expected_reward = parse_units(campaign.reward_per_conversion_units)
    budget = parse_units(campaign.budget_chain_units)
    if reward <= 0 or reward != expected_reward or reward > budget:
        fail("REWARD_BUDGET_EXCEEDED", "奖励金额与活动预算规则不一致", 409)
    committed = session.scalar(select(func.count()).select_from(AcquisitionConversion).where(
        AcquisitionConversion.campaign_id == campaign.id,
        AcquisitionConversion.id != row.id,
        AcquisitionConversion.promoter_address.is_not(None),
        AcquisitionConversion.status.in_(COMMITTED_STATUSES))) or 0
    if int(committed) >= campaign.max_conversions:
        fail("REWARD_BUDGET_EXCEEDED", "已达到活动最大奖励转化次数", 409)
    settlement = session.scalar(select(AcquisitionSettlement).where(
        AcquisitionSettlement.conversion_id == row.id).with_for_update())
    if settlement is not None:
        if settlement.tx_status == "SETTLED":
            fail("CONVERSION_ALREADY_SETTLED", "该转化已完成链上结算", 409)
        if settlement.tx_status == "PENDING":
            fail("CONVERSION_STATE_INVALID", "该奖励交易已提交，正在等待链上核验", 409)
        settlement.prev_tx_hashes = _remember_tx_hash(settlement.prev_tx_hashes, settlement.tx_hash)
        settlement.chain_id = configured_chain
        settlement.contract_address = configured_contract
        settlement.wallet_address = wallet
        settlement.promoter_address = promoter
        settlement.amount_units = Decimal(reward)
        settlement.tx_hash = None
        settlement.tx_status = "PREPARED"
        settlement.receipt_status = None
        settlement.block_number = None
        settlement.confirmations = 0
        settlement.error_code = None
        settlement.error_detail = None
        settlement.submitted_at = None
        settlement.confirmed_at = None
        settlement.updated_at = now()
    else:
        settlement = AcquisitionSettlement(
            **scope_values(actor), campaign_id=campaign.id, conversion_id=row.id,
            chain_id=configured_chain, contract_address=configured_contract, wallet_address=wallet,
            promoter_address=promoter, amount_units=Decimal(reward), tx_status="PREPARED", confirmations=0,
            is_test_data=True)
        session.add(settlement)
    row.status = "SETTLEMENT_PENDING"
    row.updated_at = now()
    session.flush()
    data = chain.encode_settle_calldata(bytes(campaign.campaign_key), conversion_hash, promoter)
    audit(session, actor, "ACQ_SETTLEMENT_PREPARE", "acquisition_settlement", settlement.id,
          details={"campaign_id": str(campaign.id), "conversion_id": str(row.id), "amount_units": str(reward),
                   "promoter_address": promoter})
    return {
        "settlement_id": str(settlement.id),
        "campaign_id": str(campaign.id),
        "function": "settle",
        "chain_id": configured_chain,
        "to": configured_contract,
        "data": data,
        "value": "0",
        "from": wallet,
        "campaign_key": _campaign_key_hex(campaign),
        "conversion_hash": "0x" + conversion_hash.hex(),
        "promoter": promoter,
        "to_promoter": promoter,
        "amount_chain_units": str(reward),
        "expires_at": _iso(campaign.expires_at),
        "campaign_title": campaign.title,
        "tx_status": "PREPARED",
        "network_name": str(settings.me_network_name or ""),
    }


def submit_settlement_tx(session, settings: Any, actor: Actor, settlement_id: UUID,
                         payload: TxSubmitInput) -> dict[str, Any]:
    _require_chain(settings)
    settlement = settlement_for(session, actor, settlement_id, lock=True)
    campaign = campaign_for(session, actor, settlement.campaign_id)
    conversion = session.get(AcquisitionConversion, settlement.conversion_id)
    if conversion is None:
        fail("CONVERSION_NOT_FOUND", "没有找到该结算对应的转化记录", 404)
    tx_hash = chain.normalize_tx_hash(payload.tx_hash)
    if tx_hash is None:
        fail("ME_TX_EVENT_MISMATCH", "交易哈希格式不正确", 422)
    if settlement.tx_status == "SETTLED":
        fail("CONVERSION_ALREADY_SETTLED", "该转化已完成链上结算", 409)
    if settlement.tx_status in ("PENDING", "UNKNOWN"):
        if settlement.tx_hash == tx_hash:
            return settlement_json(session, settings, settlement, conversion)
        fail("SETTLEMENT_STATE_INVALID", "已有待核验的交易哈希，请等待核验结果", 409)
    if settlement.tx_status != "PREPARED":
        fail("SETTLEMENT_STATE_INVALID", "该结算记录状态不可提交，请重新生成结算交易参数", 409)
    if settlement.chain_id != int(settings.me_evm_chain_id):
        fail("ME_CHAIN_ID_MISMATCH", "结算链 ID 与当前配置不一致", 409)
    if chain.normalize_address(settlement.contract_address) != chain.normalize_address(settings.me_reward_contract_address):
        fail("ME_CONTRACT_MISMATCH", "结算合约地址与当前配置不一致", 409)
    duplicate = session.scalar(select(AcquisitionSettlement.id).where(
        AcquisitionSettlement.chain_id == settlement.chain_id,
        AcquisitionSettlement.id != settlement.id,
        or_(AcquisitionSettlement.tx_hash == tx_hash,
            AcquisitionSettlement.prev_tx_hashes.contains([tx_hash]))))
    if duplicate is not None:
        fail("SETTLEMENT_STATE_INVALID", "该交易哈希已被其他结算使用", 409)
    settlement.prev_tx_hashes = _remember_tx_hash(settlement.prev_tx_hashes, settlement.tx_hash)
    settlement.tx_hash = tx_hash
    settlement.tx_status = "PENDING"
    settlement.submitted_at = now()
    settlement.error_code = None
    settlement.error_detail = None
    settlement.updated_at = now()
    conversion.status = "SETTLEMENT_PENDING"
    conversion.updated_at = now()
    session.flush()
    audit(session, actor, "ACQ_SETTLEMENT_SUBMIT", "acquisition_settlement", settlement.id,
          details={"campaign_id": str(campaign.id), "conversion_id": str(conversion.id), "tx_hash": tx_hash})
    return settlement_json(session, settings, settlement, conversion)


def get_settlement(session, settings: Any, actor: Actor, settlement_id: UUID) -> dict[str, Any]:
    settlement = settlement_for(session, actor, settlement_id)
    conversion = session.get(AcquisitionConversion, settlement.conversion_id)
    return settlement_json(session, settings, settlement, conversion)


# ---------------------------------------------------------------------------
# Summary / dashboard
# ---------------------------------------------------------------------------

def campaign_summary(session, settings: Any, actor: Actor, campaign_id: UUID) -> dict[str, Any]:
    campaign = campaign_for(session, actor, campaign_id)
    events = session.execute(select(AcquisitionEvent.event_type, AcquisitionEvent.visitor_hash,
                                    AcquisitionEvent.referral_link_id).where(
        AcquisitionEvent.tenant_id == campaign.tenant_id, AcquisitionEvent.store_id == campaign.store_id,
        AcquisitionEvent.campaign_id == campaign.id))
    views = 0
    claims = 0
    visitors: set[str] = set()
    link_views: dict[UUID, int] = {}
    link_claims: dict[UUID, int] = {}
    for event_type, visitor_hash, link_id in events:
        visitors.add(visitor_hash)
        if event_type == "VIEW":
            views += 1
            if link_id is not None:
                link_views[link_id] = link_views.get(link_id, 0) + 1
        elif event_type == "CLAIM":
            claims += 1
            if link_id is not None:
                link_claims[link_id] = link_claims.get(link_id, 0) + 1
    conversions_by_status: dict[str, int] = {}
    link_conversions: dict[UUID, int] = {}
    for status, count, link_id in session.execute(select(
            AcquisitionConversion.status, func.count(), AcquisitionConversion.referral_link_id).where(
            AcquisitionConversion.tenant_id == campaign.tenant_id, AcquisitionConversion.store_id == campaign.store_id,
            AcquisitionConversion.campaign_id == campaign.id).group_by(
            AcquisitionConversion.status, AcquisitionConversion.referral_link_id)):
        conversions_by_status[status] = conversions_by_status.get(status, 0) + int(count)
        if link_id is not None:
            link_conversions[link_id] = link_conversions.get(link_id, 0) + int(count)
    links = list(session.scalars(select(AcquisitionReferralLink).where(
        AcquisitionReferralLink.tenant_id == campaign.tenant_id, AcquisitionReferralLink.store_id == campaign.store_id,
        AcquisitionReferralLink.campaign_id == campaign.id).order_by(AcquisitionReferralLink.created_at)))
    by_channel = [{
        "referral_code": link.referral_code,
        "channel_label": link.channel_label,
        "promoter_address": link.promoter_address,
        "status": link.status,
        "views": link_views.get(link.id, 0),
        "claims": link_conversions.get(link.id, 0),
    } for link in links]
    settlements = list(session.scalars(select(AcquisitionSettlement).where(
        AcquisitionSettlement.tenant_id == campaign.tenant_id, AcquisitionSettlement.store_id == campaign.store_id,
        AcquisitionSettlement.campaign_id == campaign.id)))
    settled_count = 0
    settled_amount = 0
    status_counts = {"PREPARED": 0, "PENDING": 0, "SETTLED": 0, "FAILED": 0, "UNKNOWN": 0}
    for settlement in settlements:
        if settlement.tx_status in status_counts:
            status_counts[settlement.tx_status] += 1
        if settlement.tx_status == "SETTLED":
            settled_count += 1
            settled_amount += parse_units(settlement.amount_units)
    return {
        "campaign_id": str(campaign.id),
        "status": effective_status(campaign),
        "marketing_budget_fen": campaign.marketing_budget_fen,
        "off_chain": {
            "source": "系统记录（链下，非真实订单或到店核销）",
            "views": views,
            "claims": claims,
            "unique_visitors": len(visitors),
            "conversions_total": sum(conversions_by_status.values()),
            "pending_conversions": conversions_by_status.get("PENDING", 0),
            "confirmed_conversions": sum(conversions_by_status.get(s, 0) for s in COMMITTED_STATUSES),
            "rejected_conversions": conversions_by_status.get("REJECTED", 0),
            "by_channel": by_channel,
        },
        "on_chain": {
            "source": "ME Network 测试网核验（链上回执与事件）",
            "network_name": str(getattr(settings, "me_network_name", "") or ""),
            "chain_id": campaign.chain_id,
            "contract_address": campaign.contract_address,
            "campaign_key": _campaign_key_hex(campaign),
            "wallet_address": campaign.wallet_address,
            "budget_chain_units": str(parse_units(campaign.budget_chain_units)),
            "reward_per_conversion_units": str(parse_units(campaign.reward_per_conversion_units)),
            "max_conversions": campaign.max_conversions,
            "budget_tx_status": campaign.budget_tx_status,
            "budget_tx_hash": campaign.budget_tx_hash,
            "budget_explorer_url": chain.explorer_tx_url(settings, campaign.budget_tx_hash),
            "settled_count": settled_count,
            "settled_amount_chain_units": str(settled_amount),
            "prepared_count": status_counts["PREPARED"],
            "pending_count": status_counts["PENDING"],
            "failed_count": status_counts["FAILED"],
            "unknown_count": status_counts["UNKNOWN"],
        },
        "notices": {"marketing_budget": NOTICE_BUDGET, "reward": NOTICE_REWARD, "demo": NOTICE_DEMO},
    }


# ---------------------------------------------------------------------------
# Worker reconciliation: receipts, events, expiry and retention cleanup
# ---------------------------------------------------------------------------

def _expire_campaigns(session) -> None:
    current_time = now()
    session.execute(update(AcquisitionCampaign).where(
        AcquisitionCampaign.status == "ACTIVE", AcquisitionCampaign.expires_at <= current_time).values(
        status="ENDED", ended_at=AcquisitionCampaign.expires_at, updated_at=current_time))


def cleanup_anonymous(session, settings: Any) -> int:
    retention_days = int(getattr(settings, "acquisition_retention_days", 30) or 30)
    cutoff = now() - timedelta(days=retention_days)
    result = session.execute(delete(AcquisitionEvent).where(AcquisitionEvent.created_at < cutoff))
    return int(result.rowcount or 0)


def _aged(submitted_at: datetime | None) -> bool:
    if submitted_at is None:
        return False
    return (now() - submitted_at).total_seconds() > PENDING_TIMEOUT_SECONDS


def _mark_budget_pending_or_unknown(session, settings: Any, campaign: AcquisitionCampaign, error_code: str) -> None:
    if campaign.budget_tx_status == "UNKNOWN" or _aged(campaign.budget_tx_submitted_at):
        previous = campaign.budget_tx_status
        campaign.budget_tx_status = "UNKNOWN"
        campaign.budget_tx_error_code = error_code
        campaign.updated_at = now()
        session.flush()
        if previous != "UNKNOWN":
            _system_audit(session, tenant_id=campaign.tenant_id, store_id=campaign.store_id,
                          action="ACQ_BUDGET_TX_UNKNOWN", target_type="acquisition_campaign", target_id=campaign.id,
                          details={"tx_hash": campaign.budget_tx_hash, "error_code": error_code})


def _budget_snapshot(campaign: AcquisitionCampaign) -> dict[str, Any]:
    """Copy everything needed for RPC verification before any network call."""
    return {
        "id": campaign.id, "tenant_id": campaign.tenant_id, "store_id": campaign.store_id,
        "status": campaign.budget_tx_status, "tx_hash": campaign.budget_tx_hash,
        "history": list(campaign.budget_prev_tx_hashes or []),
        "version": campaign.version, "chain_id": campaign.chain_id,
        "contract_address": campaign.contract_address, "wallet_address": campaign.wallet_address,
        "campaign_key": bytes(campaign.campaign_key),
        "reward_units": parse_units(campaign.reward_per_conversion_units),
        "budget_units": parse_units(campaign.budget_chain_units),
        "max_conversions": campaign.max_conversions, "expires_at": campaign.expires_at,
        "submitted_at": campaign.budget_tx_submitted_at, "error_code": campaign.budget_tx_error_code,
    }


def _lock_budget_campaign(session, snap: dict[str, Any]) -> AcquisitionCampaign | None:
    campaign = session.scalar(select(AcquisitionCampaign).where(
        AcquisitionCampaign.id == snap["id"]).with_for_update().execution_options(populate_existing=True))
    if campaign is None:
        return None
    if (campaign.budget_tx_status != snap["status"] or campaign.budget_tx_hash != snap["tx_hash"]
            or list(campaign.budget_prev_tx_hashes or []) != snap["history"]
            or campaign.version != snap["version"] or campaign.chain_id != snap["chain_id"]
            or campaign.contract_address != snap["contract_address"] or campaign.wallet_address != snap["wallet_address"]
            or bytes(campaign.campaign_key) != snap["campaign_key"]
            or parse_units(campaign.reward_per_conversion_units) != snap["reward_units"]
            or parse_units(campaign.budget_chain_units) != snap["budget_units"]
            or campaign.max_conversions != snap["max_conversions"] or campaign.expires_at != snap["expires_at"]):
        # A concurrent edit / prepare / submit changed the state while RPC calls were in flight.
        return None
    return campaign


def _budget_candidate_results(settings: Any, snap: dict[str, Any], latest_block: int, min_confirmations: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    expires_ts = int(snap["expires_at"].astimezone(UTC).timestamp())
    for candidate in _tx_candidates(snap["tx_hash"], snap["history"]):
        try:
            receipt = chain.fetch_receipt(settings, candidate)
            if receipt is None:
                results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
                continue
            tx = chain.fetch_transaction(settings, candidate)
        except chain.ChainRPCError:
            results.append({"hash": candidate, "kind": "error", "code": "ME_RPC_UNAVAILABLE"})
            continue
        if tx is None:
            results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
            continue
        verdict = chain.check_budget_receipt(
            campaign_key=snap["campaign_key"], wallet_address=snap["wallet_address"] or "",
            contract_address=snap["contract_address"] or "", reward_units=snap["reward_units"],
            budget_units=snap["budget_units"], max_conversions=snap["max_conversions"],
            expires_at_ts=expires_ts, tx=tx, receipt=receipt, latest_block=latest_block,
            min_confirmations=min_confirmations)
        if verdict.status == "CONFIRMED":
            results.append({"hash": candidate, "kind": "confirmed", "verdict": verdict})
        elif verdict.status == "PENDING":
            results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
        else:
            results.append({"hash": candidate, "kind": "failed", "code": verdict.error_code, "verdict": verdict})
    return results


def _reconcile_budget(session, settings: Any, snap: dict[str, Any], *, chain_ok: bool,
                      chain_error: str | None, latest_block: int, expected_chain: int) -> str:
    if not chain_ok or snap["chain_id"] != expected_chain:
        error = "ME_CHAIN_ID_MISMATCH" if snap["chain_id"] != expected_chain else (chain_error or "ME_RPC_UNAVAILABLE")
        if snap["status"] not in ("PENDING", "UNKNOWN") or not snap["tx_hash"]:
            return "unchanged"
        locked = _lock_budget_campaign(session, snap)
        if locked is None:
            return "skipped"
        _mark_budget_pending_or_unknown(session, settings, locked, error)
        return "checked"
    results = _budget_candidate_results(settings, snap, latest_block,
                                        int(getattr(settings, "me_tx_confirmations", 1) or 1))
    if not results:
        return "unchanged"
    confirmed = next((row for row in results if row["kind"] == "confirmed"), None)
    locked = _lock_budget_campaign(session, snap)
    if locked is None:
        return "skipped"
    if confirmed is not None:
        winning = confirmed["hash"]
        verdict = confirmed["verdict"]
        locked.budget_prev_tx_hashes = [h for h in list(locked.budget_prev_tx_hashes or []) if h != winning]
        locked.budget_tx_hash = winning
        locked.budget_tx_status = "CONFIRMED"
        locked.budget_tx_error_code = None
        locked.budget_confirmed_at = now()
        locked.updated_at = now()
        session.flush()
        _system_audit(session, tenant_id=locked.tenant_id, store_id=locked.store_id,
                      action="ACQ_BUDGET_TX_CONFIRMED", target_type="acquisition_campaign", target_id=locked.id,
                      details={"tx_hash": winning, "block_number": verdict.block_number,
                               "previous_tx_hash": snap["tx_hash"]})
        logger.info("acq.budget.confirmed campaign=%s tx=%s", locked.id, winning)
        return "checked"
    if snap["status"] == "NONE" and not snap["tx_hash"]:
        # History-only state (waiting for a new signed tx): keep polling old hashes above.
        return "unchanged"
    primary = next((row for row in results if row["hash"] == snap["tx_hash"]), None)
    if primary is None:
        return "unchanged"
    if primary["kind"] == "failed" and all(row["kind"] == "failed" for row in results):
        locked.budget_tx_status = "FAILED"
        locked.budget_tx_error_code = primary["code"]
        locked.updated_at = now()
        session.flush()
        _system_audit(session, tenant_id=locked.tenant_id, store_id=locked.store_id,
                      action="ACQ_BUDGET_TX_FAILED", target_type="acquisition_campaign", target_id=locked.id,
                      details={"tx_hash": primary["hash"], "error_code": primary["code"],
                               "block_number": primary.get("verdict").block_number if primary.get("verdict") else None})
        logger.warning("acq.budget.failed campaign=%s tx=%s error=%s", locked.id, primary["hash"], primary["code"])
        return "checked"
    code = primary.get("code") or "ME_TX_NOT_CONFIRMED"
    _mark_budget_pending_or_unknown(session, settings, locked, code)
    return "checked"


def _mark_settlement_state(session, settlement: AcquisitionSettlement, conversion: AcquisitionConversion | None,
                           status: str, error_code: str | None) -> None:
    settlement.tx_status = status
    settlement.error_code = error_code
    settlement.updated_at = now()
    if conversion is not None:
        conversion.status = "UNKNOWN" if status == "UNKNOWN" else status
        conversion.updated_at = now()
    session.flush()


def _settlement_snapshot(session, settlement: AcquisitionSettlement) -> dict[str, Any] | None:
    conversion = session.get(AcquisitionConversion, settlement.conversion_id)
    campaign = session.get(AcquisitionCampaign, settlement.campaign_id)
    if conversion is None or campaign is None:
        return None
    return {
        "id": settlement.id, "tenant_id": settlement.tenant_id, "store_id": settlement.store_id,
        "conversion_id": settlement.conversion_id, "campaign_id": settlement.campaign_id,
        "status": settlement.tx_status, "tx_hash": settlement.tx_hash,
        "history": list(settlement.prev_tx_hashes or []),
        "chain_id": settlement.chain_id, "contract_address": settlement.contract_address,
        "wallet_address": settlement.wallet_address, "promoter_address": settlement.promoter_address,
        "amount_units": parse_units(settlement.amount_units), "submitted_at": settlement.submitted_at,
        "error_code": settlement.error_code,
        "conversion_hash": bytes(conversion.conversion_hash) if conversion.conversion_hash else None,
        "campaign_key": bytes(campaign.campaign_key),
    }


def _lock_settlement_bundle(session, snap: dict[str, Any]):
    # Lock order matches prepare_settlement: conversion -> campaign -> settlement.
    conversion = session.scalar(select(AcquisitionConversion).where(
        AcquisitionConversion.id == snap["conversion_id"]).with_for_update().execution_options(populate_existing=True))
    campaign = session.scalar(select(AcquisitionCampaign).where(
        AcquisitionCampaign.id == snap["campaign_id"]).with_for_update().execution_options(populate_existing=True))
    settlement = session.scalar(select(AcquisitionSettlement).where(
        AcquisitionSettlement.id == snap["id"]).with_for_update().execution_options(populate_existing=True))
    if conversion is None or campaign is None or settlement is None:
        return None
    conversion_hash = bytes(conversion.conversion_hash) if conversion.conversion_hash else None
    if (settlement.tx_status != snap["status"] or settlement.tx_hash != snap["tx_hash"]
            or list(settlement.prev_tx_hashes or []) != snap["history"]
            or settlement.chain_id != snap["chain_id"] or settlement.contract_address != snap["contract_address"]
            or settlement.wallet_address != snap["wallet_address"] or settlement.promoter_address != snap["promoter_address"]
            or parse_units(settlement.amount_units) != snap["amount_units"]
            or conversion_hash != snap["conversion_hash"]
            or bytes(campaign.campaign_key) != snap["campaign_key"]):
        # A concurrent prepare / submit / confirm changed state while RPC calls were in flight.
        return None
    return conversion, campaign, settlement


def _settlement_candidate_results(settings: Any, snap: dict[str, Any], latest_block: int,
                                  min_confirmations: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for candidate in _tx_candidates(snap["tx_hash"], snap["history"]):
        try:
            receipt = chain.fetch_receipt(settings, candidate)
            if receipt is None:
                results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
                continue
            tx = chain.fetch_transaction(settings, candidate)
        except chain.ChainRPCError:
            results.append({"hash": candidate, "kind": "error", "code": "ME_RPC_UNAVAILABLE"})
            continue
        if tx is None:
            results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
            continue
        verdict = chain.check_settlement_receipt(
            campaign_key=snap["campaign_key"], conversion_hash=snap["conversion_hash"],
            promoter_address=snap["promoter_address"], wallet_address=snap["wallet_address"],
            contract_address=snap["contract_address"], amount_units=snap["amount_units"],
            tx=tx, receipt=receipt, latest_block=latest_block, min_confirmations=min_confirmations)
        if verdict.status == "CONFIRMED":
            results.append({"hash": candidate, "kind": "confirmed", "verdict": verdict})
        elif verdict.status == "PENDING":
            results.append({"hash": candidate, "kind": "pending", "code": "ME_TX_NOT_CONFIRMED"})
        else:
            results.append({"hash": candidate, "kind": "failed", "code": verdict.error_code, "verdict": verdict})
    return results


def _reconcile_settlement(session, settings: Any, snap: dict[str, Any], *, chain_ok: bool,
                          chain_error: str | None, latest_block: int, expected_chain: int) -> str:
    if not chain_ok or snap["chain_id"] != expected_chain:
        error = "ME_CHAIN_ID_MISMATCH" if snap["chain_id"] != expected_chain else (chain_error or "ME_RPC_UNAVAILABLE")
        if snap["status"] not in ("PENDING", "UNKNOWN") or not snap["tx_hash"]:
            return "unchanged"
        bundle = _lock_settlement_bundle(session, snap)
        if bundle is None:
            return "skipped"
        conversion, _campaign, settlement = bundle
        if settlement.tx_status != "UNKNOWN" or settlement.error_code != error:
            previous = settlement.tx_status
            _mark_settlement_state(session, settlement, conversion, "UNKNOWN", error)
            if previous != "UNKNOWN":
                _system_audit(session, tenant_id=settlement.tenant_id, store_id=settlement.store_id,
                              action="ACQ_SETTLEMENT_UNKNOWN", target_type="acquisition_settlement",
                              target_id=settlement.id, details={"tx_hash": settlement.tx_hash, "error_code": error})
            return "checked" if error == "ME_RPC_UNAVAILABLE" else "unknown"
        return "unchanged"
    if snap["conversion_hash"] is None or not snap["promoter_address"]:
        bundle = _lock_settlement_bundle(session, snap)
        if bundle is None:
            return "skipped"
        conversion, _campaign, settlement = bundle
        _mark_settlement_state(session, settlement, conversion, "FAILED", "ME_TX_EVENT_MISMATCH")
        return "failed"
    results = _settlement_candidate_results(settings, snap, latest_block,
                                            int(getattr(settings, "me_tx_confirmations", 1) or 1))
    if not results:
        return "unchanged"
    confirmed = next((row for row in results if row["kind"] == "confirmed"), None)
    if confirmed is not None:
        bundle = _lock_settlement_bundle(session, snap)
        if bundle is None:
            return "skipped"
        conversion, _campaign, settlement = bundle
        winning = confirmed["hash"]
        verdict = confirmed["verdict"]
        settlement.prev_tx_hashes = [h for h in list(settlement.prev_tx_hashes or []) if h != winning]
        settlement.tx_hash = winning
        settlement.tx_status = "SETTLED"
        settlement.receipt_status = 1
        settlement.block_number = verdict.block_number
        settlement.confirmations = verdict.confirmations
        settlement.confirmed_at = now()
        settlement.error_code = None
        settlement.error_detail = None
        settlement.updated_at = now()
        conversion.status = "SETTLED"
        conversion.updated_at = now()
        session.flush()
        _system_audit(session, tenant_id=settlement.tenant_id, store_id=settlement.store_id,
                      action="ACQ_SETTLEMENT_VERIFIED", target_type="acquisition_settlement", target_id=settlement.id,
                      details={"tx_hash": winning, "block_number": verdict.block_number,
                               "amount_units": str(parse_units(settlement.amount_units)),
                               "promoter_address": settlement.promoter_address,
                               "previous_tx_hash": snap["tx_hash"]})
        logger.info("acq.settlement.verified settlement=%s tx=%s", settlement.id, winning)
        return "settled"
    if snap["status"] == "PREPARED" and not snap["tx_hash"]:
        # A retry was prepared while an older tx hash is still being reconciled; no new tx yet.
        return "unchanged"
    primary = next((row for row in results if row["hash"] == snap["tx_hash"]), None)
    if primary is None:
        return "unchanged"
    bundle = _lock_settlement_bundle(session, snap)
    if bundle is None:
        return "skipped"
    conversion, _campaign, settlement = bundle
    if primary["kind"] == "failed" and all(row["kind"] == "failed" for row in results):
        verdict = primary["verdict"]
        settlement.tx_status = "FAILED"
        settlement.receipt_status = verdict.receipt_status
        settlement.block_number = verdict.block_number
        settlement.confirmations = verdict.confirmations
        settlement.error_code = verdict.error_code
        settlement.updated_at = now()
        conversion.status = "FAILED"
        conversion.updated_at = now()
        session.flush()
        _system_audit(session, tenant_id=settlement.tenant_id, store_id=settlement.store_id,
                      action="ACQ_SETTLEMENT_FAILED", target_type="acquisition_settlement", target_id=settlement.id,
                      details={"tx_hash": primary["hash"], "error_code": verdict.error_code,
                               "block_number": verdict.block_number})
        logger.warning("acq.settlement.failed settlement=%s tx=%s error=%s",
                       settlement.id, primary["hash"], verdict.error_code)
        return "failed"
    if primary["kind"] == "failed":
        # The latest tx failed, but an older candidate is still unresolved; never finalize FAILED yet.
        if settlement.tx_status != "UNKNOWN" or settlement.error_code != primary["code"]:
            previous = settlement.tx_status
            _mark_settlement_state(session, settlement, conversion, "UNKNOWN", primary["code"])
            if previous != "UNKNOWN":
                _system_audit(session, tenant_id=settlement.tenant_id, store_id=settlement.store_id,
                              action="ACQ_SETTLEMENT_UNKNOWN", target_type="acquisition_settlement",
                              target_id=settlement.id, details={"tx_hash": settlement.tx_hash, "error_code": primary["code"]})
            return "unknown"
        return "unchanged"
    if primary["kind"] == "pending":
        if (_aged(snap["submitted_at"]) or snap["status"] == "UNKNOWN") and (
                snap["status"] != "UNKNOWN" or snap["error_code"] != "ME_TX_NOT_CONFIRMED"):
            _mark_settlement_state(session, settlement, conversion, "UNKNOWN", "ME_TX_NOT_CONFIRMED")
            return "unknown"
        return "unchanged"
    if snap["status"] != "UNKNOWN" or snap["error_code"] != "ME_RPC_UNAVAILABLE":
        previous = settlement.tx_status
        _mark_settlement_state(session, settlement, conversion, "UNKNOWN", "ME_RPC_UNAVAILABLE")
        if previous != "UNKNOWN":
            _system_audit(session, tenant_id=settlement.tenant_id, store_id=settlement.store_id,
                          action="ACQ_SETTLEMENT_UNKNOWN", target_type="acquisition_settlement",
                          target_id=settlement.id, details={"tx_hash": settlement.tx_hash, "error_code": "ME_RPC_UNAVAILABLE"})
        return "checked"
    return "unchanged"


def reconcile_chain(session, settings: Any, *, limit: int = RECONCILE_BATCH) -> dict[str, int]:
    """Verify pending budget txs and settlement receipts. Called by the existing worker tick."""
    summary = {"budget_checked": 0, "settlement_checked": 0, "settled": 0, "failed": 0, "unknown": 0, "skipped": 0}
    _expire_campaigns(session)
    if not chain.chain_configured(settings):
        summary["skipped"] = 1
        return summary
    expected_chain = int(settings.me_evm_chain_id)
    chain_ok = True
    chain_error: str | None = None
    latest_block = 0
    try:
        live_chain_id = chain.fetch_chain_id(settings)
        if live_chain_id == expected_chain:
            latest_block = chain.fetch_block_number(settings)
        else:
            chain_ok = False
            chain_error = "ME_CHAIN_ID_MISMATCH"
    except chain.ChainRPCError:
        chain_ok = False
        chain_error = "ME_RPC_UNAVAILABLE"
    budget_limit = max(1, limit // 2)
    budget_history = func.jsonb_array_length(AcquisitionCampaign.budget_prev_tx_hashes) > 0
    budget_rows = session.scalars(select(AcquisitionCampaign).where(or_(
        AcquisitionCampaign.budget_tx_status.in_(("PENDING", "UNKNOWN")),
        and_(AcquisitionCampaign.budget_tx_status == "NONE", budget_history),
    )).order_by(AcquisitionCampaign.updated_at).limit(budget_limit))
    budget_snapshots = [snap for snap in (_budget_snapshot(row) for row in budget_rows)
                        if _tx_candidates(snap["tx_hash"], snap["history"])]
    for snap in budget_snapshots:
        summary["budget_checked"] += 1
        try:
            if _reconcile_budget(session, settings, snap, chain_ok=chain_ok, chain_error=chain_error,
                                 latest_block=latest_block, expected_chain=expected_chain) == "skipped":
                summary["skipped"] += 1
        except Exception:  # pragma: no cover - defensive isolation, next tick retries
            logger.exception("acq.budget.reconcile_error campaign=%s", snap["id"])
    remaining = max(limit - len(budget_snapshots), 1)
    settlement_history = func.jsonb_array_length(AcquisitionSettlement.prev_tx_hashes) > 0
    settlement_rows = session.scalars(select(AcquisitionSettlement).where(or_(
        AcquisitionSettlement.tx_status.in_(("PENDING", "UNKNOWN")),
        and_(AcquisitionSettlement.tx_status == "PREPARED", settlement_history),
    )).order_by(AcquisitionSettlement.updated_at).limit(remaining))
    settlement_snapshots = [snap for snap in (_settlement_snapshot(session, row) for row in settlement_rows)
                            if snap is not None and _tx_candidates(snap["tx_hash"], snap["history"])]
    for snap in settlement_snapshots:
        summary["settlement_checked"] += 1
        try:
            result = _reconcile_settlement(session, settings, snap, chain_ok=chain_ok, chain_error=chain_error,
                                           latest_block=latest_block, expected_chain=expected_chain)
            if result == "settled":
                summary["settled"] += 1
            elif result == "failed":
                summary["failed"] += 1
            elif result == "unknown":
                summary["unknown"] += 1
            elif result == "skipped":
                summary["skipped"] += 1
        except Exception:  # pragma: no cover - defensive isolation, next tick retries
            logger.exception("acq.settlement.reconcile_error settlement=%s", snap["id"])
    try:
        cleanup_anonymous(session, settings)
    except Exception:  # pragma: no cover - cleanup must never break settlement verification
        logger.exception("acq.cleanup.error")
    return summary


# ---------------------------------------------------------------------------
# Admin (read-only) diagnostics
# ---------------------------------------------------------------------------

def admin_status(session, settings: Any) -> dict[str, Any]:
    settlement_counts = {status: 0 for status in ("PREPARED", "PENDING", "SETTLED", "FAILED", "UNKNOWN")}
    for status, count in session.execute(select(AcquisitionSettlement.tx_status, func.count()).group_by(
            AcquisitionSettlement.tx_status)):
        settlement_counts[status] = int(count)
    pending_budget = int(session.scalar(select(func.count()).select_from(AcquisitionCampaign).where(
        AcquisitionCampaign.budget_tx_status.in_(("PENDING", "UNKNOWN")))) or 0)
    pending_conversions = int(session.scalar(select(func.count()).select_from(AcquisitionConversion).where(
        AcquisitionConversion.status == "PENDING")) or 0)
    return {
        "acquisition_enabled": bool(getattr(settings, "acquisition_enabled", False)),
        "network_name": str(getattr(settings, "me_network_name", "") or ""),
        "chain_id": getattr(settings, "me_evm_chain_id", None),
        "contract_configured": bool(chain.normalize_address(getattr(settings, "me_reward_contract_address", ""))),
        "rpc_configured": bool(chain.rpc_url(settings)),
        "pending_budget_tx": pending_budget,
        "settlements": settlement_counts,
        "pending_conversions": pending_conversions,
    }