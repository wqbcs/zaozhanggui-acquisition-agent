"""HTTP surface for merchant authorization, store binding and live acceptance."""

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from ..identity import authenticate
from ..services import connections
from ..services.douyin_oauth import (accept_contract, bind_poi, complete_authorization,
                                     external_failure, merchant_pois, revoke,
                                     run_account_acceptance, start_authorization)
from ..douyin.contracts import DouyinError

router = APIRouter(prefix="/api/v1")


class BindPoi(BaseModel):
    model_config = ConfigDict(extra="forbid")
    poi_id: str = Field(min_length=1, max_length=128)


class ContractAcceptance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_id: UUID
    evidence_refs: list[str]
    note: str = Field(default="", max_length=500)


def _external(call):
    try:
        return call()
    except DouyinError as exc:
        external_failure(exc)


@router.get("/connection/douyin/authorize")
def douyin_authorize(request: Request):
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session)
        return start_authorization(session, actor, request.app.state.settings)


@router.get("/connection/douyin/callback")
def douyin_callback(request: Request, code: str | None = None, state: str | None = None):
    settings = request.app.state.settings
    origin = settings.app_public_origin.rstrip("/")
    try:
        with request.app.state.session_factory.begin() as session:
            result = complete_authorization(session, settings, code or "", state or "")
        location = origin + result["return_path"] + "?douyin=connected"
    except HTTPException as exc:
        reason = exc.detail.get("code") if isinstance(exc.detail, dict) else "OAUTH_FAILED"
        location = origin + "/connection?douyin=error&reason=" + quote(str(reason or "OAUTH_FAILED"))
    return RedirectResponse(location, status_code=302)


@router.get("/connection/douyin/pois")
def douyin_pois(request: Request):
    with request.app.state.session_factory() as session:
        actor, _ = authenticate(request, session)
        return _external(lambda: merchant_pois(session, actor, request.app.state.settings))


@router.put("/connection/binding")
def bind_store(payload: BindPoi, request: Request):
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)
        _external(lambda: bind_poi(session, actor, request.app.state.settings, payload.poi_id))
        return connections.connection_json(session, actor, request.app.state.settings)


@router.post("/connection/acceptance/run")
def run_acceptance(request: Request):
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)
        return _external(lambda: run_account_acceptance(session, actor, request.app.state.settings))


@router.post("/connection/acceptance/contract")
def accept_contract_route(payload: ContractAcceptance, request: Request):
    with request.app.state.session_factory.begin() as session:
        admin, _ = authenticate(request, session, write=True, mode="ADMIN")
        return accept_contract(session, admin, request.app.state.settings,
                               payload.store_id, payload.evidence_refs, payload.note)


@router.delete("/connection/douyin/authorization")
def revoke_authorization(request: Request):
    with request.app.state.session_factory.begin() as session:
        actor, _ = authenticate(request, session, write=True)
        revoke(session, actor, request.app.state.settings)
        return connections.connection_json(session, actor, request.app.state.settings)