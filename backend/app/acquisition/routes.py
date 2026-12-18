"""HTTP routes for the acquisition agent (merchant OWNER, anonymous public, admin read-only)."""
from __future__ import annotations

import secrets
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from ..identity import authenticate
from ..security import digest
from ..services.common import idempotent
from . import service
from . import schemas
from . import chain

router = APIRouter(prefix="/api/v1/acquisition", tags=["acquisition"])
admin_router = APIRouter(prefix="/api/v1/admin", tags=["acquisition-admin"])


def _settings(request: Request) -> Any:
    return request.app.state.settings


def _enabled(request: Request) -> None:
    service._require_enabled(_settings(request))


def _write(request: Request, route: str, payload: dict[str, Any], operation, *, status: int = 200):
    """Run one idempotent merchant write inside a single transaction."""
    factory = request.app.state.session_factory
    with factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)

        def perform():
            result, resource_type, resource_id = operation(session, actor)
            return result, resource_type, resource_id, status

        return idempotent(session, actor, request.headers.get("idempotency-key"), route, payload, perform)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

@router.get("/profile")
def get_profile(request: Request):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.get_profile(session, _settings(request), actor)


@router.put("/profile")
def put_profile(payload: schemas.ProfileInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.save_profile(session, _settings(request), actor, payload)
        return result, "acquisition_profile", UUID(result["profile"]["id"])

    return _write(request, "acquisition/profile", payload.model_dump(mode="json"), operation)


# ---------------------------------------------------------------------------
# Campaigns: generation, CRUD, approval, lifecycle
# ---------------------------------------------------------------------------

@router.post("/campaigns/generate")
def generate_campaign(payload: schemas.GenerateInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.generate_draft(session, _settings(request), actor, payload)
        return result, "acquisition_generate", actor.store_id

    return _write(request, "acquisition/campaigns/generate", payload.model_dump(mode="json"), operation)


@router.post("/campaigns", status_code=201)
def create_campaign(payload: schemas.CampaignDraftInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.create_campaign(session, _settings(request), actor, payload)
        return result, "acquisition_campaign", UUID(result["id"])

    return _write(request, "acquisition/campaigns", payload.model_dump(mode="json"), operation)


@router.get("/campaigns")
def list_campaigns(request: Request, status: str | None = None, cursor: str | None = None,
                   limit: int = Query(default=20, ge=1, le=50)):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.list_campaigns(session, _settings(request), actor, status=status, cursor=cursor, limit=limit)


@router.get("/campaigns/{campaign_id}")
def campaign_detail(campaign_id: UUID, request: Request):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.campaign_detail(session, _settings(request), actor, campaign_id)


@router.put("/campaigns/{campaign_id}")
def update_campaign(campaign_id: UUID, payload: schemas.CampaignUpdateInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.update_campaign(session, _settings(request), actor, campaign_id, payload)
        return result, "acquisition_campaign", campaign_id

    return _write(request, f"acquisition/campaigns/{campaign_id}", payload.model_dump(mode="json"), operation)


@router.post("/campaigns/{campaign_id}/approve")
def approve_campaign(campaign_id: UUID, payload: schemas.ApproveInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.approve_campaign(session, _settings(request), actor, campaign_id, payload)
        return result, "acquisition_campaign", campaign_id

    return _write(request, f"acquisition/campaigns/{campaign_id}/approve", payload.model_dump(mode="json"), operation)


@router.post("/campaigns/{campaign_id}/links", status_code=201)
def create_link(campaign_id: UUID, payload: schemas.LinkInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.create_link(session, _settings(request), actor, campaign_id, payload)
        return result, "acquisition_referral_link", UUID(result["id"])

    return _write(request, f"acquisition/campaigns/{campaign_id}/links", payload.model_dump(mode="json"), operation)


@router.post("/links/{link_id}/revoke")
def revoke_link(link_id: UUID, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.revoke_link(session, _settings(request), actor, link_id)
        return result, "acquisition_referral_link", link_id

    return _write(request, f"acquisition/links/{link_id}/revoke", {}, operation)


@router.post("/campaigns/{campaign_id}/activate")
def activate_campaign(campaign_id: UUID, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.activate_campaign(session, _settings(request), actor, campaign_id)
        return result, "acquisition_campaign", campaign_id

    return _write(request, f"acquisition/campaigns/{campaign_id}/activate", {}, operation)


@router.post("/campaigns/{campaign_id}/end")
def end_campaign(campaign_id: UUID, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.end_campaign(session, _settings(request), actor, campaign_id)
        return result, "acquisition_campaign", campaign_id

    return _write(request, f"acquisition/campaigns/{campaign_id}/end", {}, operation)


# ---------------------------------------------------------------------------
# Conversions
# ---------------------------------------------------------------------------

@router.get("/campaigns/{campaign_id}/conversions")
def list_conversions(campaign_id: UUID, request: Request, status: str | None = None,
                     limit: int = Query(default=100, ge=1, le=200)):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.list_conversions(session, _settings(request), actor, campaign_id, status=status, limit=limit)


@router.post("/conversions/{conversion_id}/confirm")
def confirm_conversion(conversion_id: UUID, request: Request):
    _enabled(request)
    key = request.headers.get("idempotency-key")

    def operation(session, actor):
        result, _campaign_id = service.confirm_conversion(session, _settings(request), actor, conversion_id, key)
        return result, "acquisition_conversion", conversion_id

    return _write(request, f"acquisition/conversions/{conversion_id}/confirm", {"conversion_id": str(conversion_id)}, operation)


@router.post("/conversions/{conversion_id}/reject")
def reject_conversion(conversion_id: UUID, payload: schemas.RejectInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result, _campaign_id = service.reject_conversion(session, _settings(request), actor, conversion_id, payload)
        return result, "acquisition_conversion", conversion_id

    return _write(request, f"acquisition/conversions/{conversion_id}/reject", payload.model_dump(mode="json"), operation)


@router.get("/campaigns/{campaign_id}/summary")
def campaign_summary(campaign_id: UUID, request: Request):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.campaign_summary(session, _settings(request), actor, campaign_id)


# ---------------------------------------------------------------------------
# Chain: prepare / submit / status (merchant-signed, backend read-only)
# ---------------------------------------------------------------------------

@router.post("/campaigns/{campaign_id}/chain/prepare")
def prepare_campaign_chain(campaign_id: UUID, payload: schemas.ChainPrepareInput, request: Request):
    _enabled(request)
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)
        return service.prepare_campaign_chain(session, _settings(request), actor, campaign_id, payload)


@router.post("/campaigns/{campaign_id}/chain/submit", status_code=202)
def submit_campaign_budget(campaign_id: UUID, payload: schemas.TxSubmitInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.submit_campaign_budget_tx(session, _settings(request), actor, campaign_id, payload)
        return result, "acquisition_campaign", campaign_id

    return _write(request, f"acquisition/campaigns/{campaign_id}/chain/submit", payload.model_dump(mode="json"), operation)


@router.post("/conversions/{conversion_id}/settlement/prepare")
def prepare_settlement(conversion_id: UUID, request: Request):
    _enabled(request)
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)
        return service.prepare_settlement(session, _settings(request), actor, conversion_id)


@router.post("/settlements/{settlement_id}/submit", status_code=202)
def submit_settlement(settlement_id: UUID, payload: schemas.TxSubmitInput, request: Request):
    _enabled(request)

    def operation(session, actor):
        result = service.submit_settlement_tx(session, _settings(request), actor, settlement_id, payload)
        return result, "acquisition_settlement", settlement_id

    return _write(request, f"acquisition/settlements/{settlement_id}/submit", payload.model_dump(mode="json"), operation)


@router.get("/settlements/{settlement_id}")
def get_settlement(settlement_id: UUID, request: Request):
    _enabled(request)
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return service.get_settlement(session, _settings(request), actor, settlement_id)


# ---------------------------------------------------------------------------
# Anonymous public endpoints (no login; rate limited; whitelist fields only)
# ---------------------------------------------------------------------------

@router.get("/chain-config")
def chain_config(request: Request):
    return chain.public_chain_config(_settings(request))


@router.get("/public/campaigns/{public_token}")
def public_campaign(public_token: str, request: Request, response: Response, ref: str | None = None):
    settings = _settings(request)
    service._require_enabled(settings)
    client_ip = request.client.host if request.client else "unknown"
    service.rate_limit("pub-view:" + digest(client_ip), service.PUBLIC_VIEW_LIMIT_PER_MINUTE)
    cookie = request.cookies.get(service.PUBLIC_COOKIE)
    if not cookie or len(cookie) > 128:
        cookie = secrets.token_urlsafe(16)
    with request.app.state.session_factory() as session:
        data = service.public_campaign_view(session, settings, public_token, ref, cookie)
    response.set_cookie(service.PUBLIC_COOKIE, cookie, max_age=30 * 24 * 3600, httponly=True, samesite="lax",
                        secure=(settings.app_env == "production"),
                        path=f"/api/v1/acquisition/public/campaigns/{public_token}")
    return data


@router.post("/public/campaigns/{public_token}/events")
def public_event(public_token: str, payload: schemas.PublicEventInput, request: Request, response: Response):
    settings = _settings(request)
    service._require_enabled(settings)
    client_ip = request.client.host if request.client else "unknown"
    service.rate_limit("pub-event:" + digest(client_ip), int(settings.acquisition_public_rate_limit or 20))
    cookie = request.cookies.get(service.PUBLIC_COOKIE)
    if not cookie or len(cookie) > 128:
        cookie = secrets.token_urlsafe(16)
    with request.app.state.session_factory.begin() as session:
        data = service.public_event(session, settings, public_token, payload, cookie)
    response.set_cookie(service.PUBLIC_COOKIE, cookie, max_age=30 * 24 * 3600, httponly=True, samesite="lax",
                        secure=(settings.app_env == "production"),
                        path=f"/api/v1/acquisition/public/campaigns/{public_token}")
    return data


# ---------------------------------------------------------------------------
# Admin read-only diagnostics
# ---------------------------------------------------------------------------

@admin_router.get("/acquisition-status")
def acquisition_status(request: Request):
    with request.app.state.session_factory() as session:
        authenticate(request, session, mode="ADMIN")
        return service.admin_status(session, _settings(request))