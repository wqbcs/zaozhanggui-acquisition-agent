"""Merchant authorization, store binding and real read-only acceptance.

Nothing here fabricates a PASSED result: acceptance is written only from live
platform responses, and the contract gate stays closed until an administrator
has verified the transport layer in the official environment.
"""

import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select

from ..douyin.contracts import CONTRACT_VERSION, PATHS, DouyinError, parse_error
from ..douyin.credentials import decrypt_secret, encrypt_secret
from ..douyin.oauth import DouyinOAuth
from ..douyin.transport import HttpTransport
from ..models import (AuditLog, ConnectionCredential, ConnectionOAuthState, ConnectionVerification,
                      PlatformConnection, SourceScope, Store)
from .common import audit, connection_for, fail, now

REFRESH_MARGIN = timedelta(seconds=300)
CALL_DEADLINE = 20.0
CONNECTION_FIELDS = ("registered_account_id", "bound_poi_id", "order_account_id", "refund_account_id")


def _oauth(settings):
    return DouyinOAuth(settings.douyin_client_key.get_secret_value(),
                       settings.douyin_client_secret.get_secret_value(),
                       base=settings.douyin_open_base)


def require_app(settings):
    if settings.demo_only:
        fail("DEMO_ONLY", "当前部署为演示模式，不能发起真实商家授权", 409)
    if not settings.douyin_client_key or not settings.douyin_client_secret:
        fail("DOUYIN_APP_NOT_CONFIGURED", "管理员尚未配置抖音应用凭据，真实接入暂不可用", 409)
    if not settings.douyin_oauth_scope:
        fail("DOUYIN_SCOPE_NOT_CONFIGURED", "管理员尚未配置抖音授权范围，真实接入暂不可用", 409)


def redirect_uri(settings):
    if settings.douyin_oauth_redirect_uri:
        return settings.douyin_oauth_redirect_uri
    return settings.app_public_origin.rstrip("/") + "/api/v1/connection/douyin/callback"


def credential_for(session, connection, *, lock=False):
    query = select(ConnectionCredential).where(ConnectionCredential.connection_id == connection.id,
                                               ConnectionCredential.tenant_id == connection.tenant_id,
                                               ConnectionCredential.store_id == connection.store_id)
    return session.scalar(query.with_for_update() if lock else query)


def effective_credential_version(connection, credential, settings):
    if credential is not None and credential.credential_version:
        return credential.credential_version
    return connection.credential_version or settings.douyin_credential_version


def credential_status(credential):
    if credential is None:
        return "NONE"
    if credential.status != "ACTIVE":
        return "REVOKED"
    expiration = credential.refresh_expires_at or credential.access_expires_at
    if expiration is not None and expiration <= now():
        return "EXPIRED"
    return "ACTIVE"


def _mask(open_id):
    if not open_id:
        return None
    return open_id[:2] + "***" + open_id[-2:] if len(open_id) > 5 else "***"


def _iso(value):
    return value.isoformat() if value is not None else None


def authorization_json(session, connection, settings):
    credential = credential_for(session, connection)
    status = credential_status(credential)
    return {"authorized": status == "ACTIVE", "status": status,
            "open_id_masked": _mask(credential.open_id) if credential else None,
            "scope": credential.scope if credential else "",
            "expires_at": _iso(credential.access_expires_at) if credential else None,
            "refresh_expires_at": _iso(credential.refresh_expires_at) if credential else None,
            "credential_version": credential.credential_version if credential else None,
            "authorized_at": _iso(credential.authorized_at) if credential else None}


def start_authorization(session, actor, settings, *, platform="DOUYIN_LIFE"):
    require_app(settings)
    connection = connection_for(session, actor, lock=True, platform=platform)
    state = secrets.token_urlsafe(32)
    created = now()
    session.add(ConnectionOAuthState(tenant_id=actor.tenant_id, store_id=actor.store_id,
                                     connection_id=connection.id,
                                     state_hash=hashlib.sha256(state.encode()).hexdigest(),
                                     return_path="/connection", created_at=created,
                                     expires_at=created + timedelta(minutes=10)))
    audit(session, actor, "START_DOUYIN_AUTHORIZATION", "connection", connection.id)
    session.flush()
    return {"authorize_url": _oauth(settings).authorize_url(state, redirect_uri(settings), settings.douyin_oauth_scope),
            "expires_at": (created + timedelta(minutes=10)).isoformat()}


def complete_authorization(session, settings, code, state):
    if not isinstance(state, str) or not state or not isinstance(code, str) or not code:
        fail("OAUTH_STATE_INVALID", "授权回调参数不完整，请重新发起授权", 409)
    row = session.scalar(select(ConnectionOAuthState).where(
        ConnectionOAuthState.state_hash == hashlib.sha256(state.encode()).hexdigest()).with_for_update())
    if row is None or row.consumed_at is not None or row.expires_at <= now():
        fail("OAUTH_STATE_INVALID", "授权链接已失效或已被使用，请重新发起授权", 409)
    connection = session.scalar(select(PlatformConnection).where(
        PlatformConnection.id == row.connection_id, PlatformConnection.tenant_id == row.tenant_id,
        PlatformConnection.store_id == row.store_id).with_for_update())
    if connection is None:
        fail("CONNECTION_NOT_FOUND", "授权对应的商家连接已不存在", 404)
    row.consumed_at = now()
    result = _oauth(settings).exchange(code)
    credential = credential_for(session, connection, lock=True)
    version = secrets.token_hex(16)
    expires_at = now() + timedelta(seconds=result["expires_in"])
    refresh_expires = now() + timedelta(seconds=result["refresh_expires_in"]) if result["refresh_expires_in"] else None
    values = dict(access_token_ciphertext=encrypt_secret(settings, result["access_token"]),
                  refresh_token_ciphertext=encrypt_secret(settings, result["refresh_token"]),
                  open_id=result["open_id"] or (credential.open_id if credential else None),
                  scope=result["scope"] or "", access_expires_at=expires_at,
                  refresh_expires_at=refresh_expires, credential_version=version, status="ACTIVE",
                  authorized_at=now(), last_refreshed_at=None)
    if credential is None:
        credential = ConnectionCredential(tenant_id=connection.tenant_id, store_id=connection.store_id,
                                          connection_id=connection.id, **values)
        session.add(credential)
    else:
        for key, value in values.items():
            setattr(credential, key, value)
        credential.row_version += 1
    connection.credential_version = version
    connection.status = "REGISTERED"
    _system_audit(session, connection, "AUTHORIZE_DOUYIN_MERCHANT", "connection", connection.id,
                  {"credential_version": version})
    session.flush()
    return {"return_path": row.return_path}


def _system_audit(session, connection, action, target_type, target_id, details=None):
    session.add(AuditLog(tenant_id=connection.tenant_id, store_id=connection.store_id, actor_type="SYSTEM",
                         actor_user_id=None, action=action, target_type=target_type, target_id=str(target_id),
                         request_id=uuid4(), details=details or {}))


def _active_credential(session, connection):
    credential = credential_for(session, connection)
    status = credential_status(credential)
    if status == "NONE":
        fail("DOUYIN_NOT_AUTHORIZED", "尚未完成抖音商家授权，请先授权", 409)
    if status == "REVOKED":
        fail("DOUYIN_NOT_AUTHORIZED", "抖音商家授权已被撤销，请重新授权", 409)
    if status == "EXPIRED":
        fail("DOUYIN_AUTHORIZATION_EXPIRED", "抖音商家授权已过期，请重新授权", 409)
    if not connection.registered_account_id:
        fail("ACCOUNT_ID_REQUIRED", "请先登记本店抖音账户 ID，再拉取门店", 409)
    return credential


def _transport(settings, connection):
    cache = MerchantTokenCache(connection.tenant_id, connection.store_id, connection.id, settings)
    return HttpTransport(settings.douyin_client_key.get_secret_value(),
                         settings.douyin_client_secret.get_secret_value(), token_cache=cache,
                         verified=settings.douyin_transport_verified)


def _call(settings, connection, endpoint, query, deadline=None):
    transport = _transport(settings, connection)
    response = transport.request("GET", PATHS[endpoint], query,
                                 deadline=time.monotonic() + CALL_DEADLINE if deadline is None else deadline)
    payload = response.json()
    data = parse_error(payload, response.status, response.headers)
    extra = payload.get("extra") if isinstance(payload, dict) else None
    return data, (extra or {}).get("logid")


def merchant_pois(session, actor, settings, *, platform="DOUYIN_LIFE"):
    connection = connection_for(session, actor, platform=platform)
    _active_credential(session, connection)
    data, logid = _call(settings, connection, "shops",
                        {"account_id": connection.registered_account_id, "page": 1, "size": 50})
    rows = data.get("pois")
    if not isinstance(rows, list):
        fail("DOUYIN_INVALID_SCOPE", "抖音未返回门店列表，无法绑定", 502)
    pois = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        shop = raw.get("poi") or {}
        account = raw.get("root_account") or raw.get("account") or {}
        poi_id, account_id = shop.get("poi_id"), account.get("account_id")
        if not poi_id or not account_id:
            continue
        pois.append({"poi_id": str(poi_id), "name": shop.get("poi_name") or shop.get("name") or "",
                     "address": shop.get("address") or "", "account_id": str(account_id),
                     "account_type": account.get("account_type")})
    return {"account_id": connection.registered_account_id, "pois": pois, "logid": logid,
            "truncated": isinstance(data.get("total"), int) and data["total"] > len(rows)}


def bind_poi(session, actor, settings, poi_id, *, platform="DOUYIN_LIFE"):
    connection = connection_for(session, actor, lock=True, platform=platform)
    _active_credential(session, connection)
    listing = merchant_pois(session, actor, settings, platform=platform)
    candidate = next((p for p in listing["pois"] if p["poi_id"] == poi_id), None)
    if candidate is None:
        fail("POI_NOT_FOUND", "所选门店不属于当前授权账户，请重新授权或核对门店", 409)
    if candidate["account_id"] != connection.registered_account_id:
        fail("ACCOUNT_SCOPE_MISMATCH", "门店所属账户与登记的账户 ID 不一致，请先更正登记", 409)
    connection.bound_poi_id = poi_id
    connection.order_account_id = candidate["account_id"]
    connection.refund_account_id = candidate["account_id"]
    connection.binding_version += 1
    connection.mode_version += 1
    connection.status = "REGISTERED"
    current = session.get(SourceScope, connection.active_source_scope_id) if connection.active_source_scope_id else None
    if current is not None and current.provider_environment != "LOCAL_MOCK":
        connection.active_source_scope_id = None
    audit(session, actor, "BIND_POI", "connection", connection.id,
          details={"poi_id": poi_id, "binding_version": connection.binding_version})
    session.flush()
    return {"poi_id": poi_id, "binding_version": connection.binding_version, "mode_version": connection.mode_version}


def run_account_acceptance(session, actor, settings, *, platform="DOUYIN_LIFE"):
    connection = connection_for(session, actor, lock=True, platform=platform)
    credential = _active_credential(session, connection)
    if not connection.bound_poi_id or not connection.order_account_id:
        fail("POI_REQUIRED", "请先绑定单店门店，再运行账号范围验收", 409)
    account, poi = connection.registered_account_id, connection.bound_poi_id
    window_end = int(now().timestamp())
    window_start = window_end - 86400
    probes = [
        ("shops", {"account_id": account, "page": 1, "size": 50}),
        ("products", {"account_id": account, "goods_query_type": 3, "count": 1}),
        ("orders", {"account_id": account, "page_num": 1, "page_size": 1,
                    "update_order_start_time": window_start, "update_order_end_time": window_end}),
        ("verifications", {"account_id": account, "cursor": "0", "size": 1,
                           "start_time": window_start, "end_time": window_end, "poi_ids": [poi]}),
    ]
    checks, evidence = [], []
    for endpoint, query in probes:
        try:
            data, logid = _call(settings, connection, endpoint, query)
            if endpoint == "shops":
                rows = data.get("pois") or []
                if len(rows) != 1:
                    raise DouyinError("SCOPE_UNSUPPORTED", "仅支持独立单店账户")
                raw = rows[0] if isinstance(rows[0], dict) else {}
                shop, root = raw.get("poi") or {}, raw.get("root_account") or raw.get("account") or {}
                if str(shop.get("poi_id")) != poi or str(root.get("account_id")) != account or root.get("account_type") != "Shop":
                    raise DouyinError("SCOPE_UNSUPPORTED", "账户或门店范围与绑定不一致")
            checks.append({"endpoint": endpoint, "ok": True, "logid": logid})
            evidence.append(f"{endpoint}:ok:{logid or 'no-logid'}")
        except DouyinError as exc:
            checks.append({"endpoint": endpoint, "ok": False, "logid": exc.logid, "error_class": exc.kind})
            evidence.append(f"{endpoint}:failed:{exc.kind}")
    result = "PASSED" if all(check["ok"] for check in checks) else "FAILED"
    verified_at = now()
    session.add(ConnectionVerification(
        tenant_id=actor.tenant_id, store_id=actor.store_id, connection_id=connection.id,
        verification_type="ACCOUNT_SCOPE", provider_environment="DOUYIN_PRODUCTION",
        binding_version=connection.binding_version,
        credential_version=effective_credential_version(connection, credential, settings),
        contract_version=CONTRACT_VERSION, result=result, evidence_refs=evidence,
        capability_results={"checks": checks}, verified_by=actor.user_id, verified_at=verified_at))
    audit(session, actor, "ACCEPT_DOUYIN_SCOPE", "connection", connection.id,
          details={"result": result, "checks": checks})
    session.flush()
    return {"result": result, "checks": checks, "verified_at": verified_at.isoformat()}


def accept_contract(session, admin, settings, store_id, evidence_refs, note=""):
    if admin.tenant_id is not None:
        fail("ADMIN_REQUIRED", "仅管理员可登记官方契约验收", 403)
    store = session.get(Store, store_id)
    if store is None:
        fail("STORE_NOT_FOUND", "门店不存在", 404)
    connection = session.scalar(select(PlatformConnection).where(
        PlatformConnection.tenant_id == store.tenant_id, PlatformConnection.store_id == store.id,
        PlatformConnection.platform == "DOUYIN_LIFE").with_for_update())
    if connection is None:
        fail("CONNECTION_NOT_FOUND", "该门店没有抖音连接", 404)
    if not settings.douyin_transport_verified:
        fail("TRANSPORT_NOT_VERIFIED", "管理员尚未完成官方环境传输层验收，不能登记契约验收", 409)
    credential = credential_for(session, connection)
    version = effective_credential_version(connection, credential, settings)
    scope_row = session.scalar(select(ConnectionVerification).where(
        ConnectionVerification.tenant_id == store.tenant_id, ConnectionVerification.store_id == store.id,
        ConnectionVerification.connection_id == connection.id,
        ConnectionVerification.verification_type == "ACCOUNT_SCOPE",
        ConnectionVerification.provider_environment == "DOUYIN_PRODUCTION",
        ConnectionVerification.binding_version == connection.binding_version,
        ConnectionVerification.credential_version == version,
        ConnectionVerification.contract_version == CONTRACT_VERSION,
        ConnectionVerification.result == "PASSED").order_by(ConnectionVerification.verified_at.desc()).limit(1))
    if scope_row is None:
        fail("ACCOUNT_SCOPE_NOT_VERIFIED", "当前绑定与凭据版本的账号范围尚未验收通过", 409)
    refs = [ref for ref in (evidence_refs or []) if isinstance(ref, str) and ref.strip()]
    if not refs or len(refs) > 20 or any(len(ref) > 200 for ref in refs):
        fail("EVIDENCE_REQUIRED", "请填写 1 至 20 条官方联调证据编号", 422)
    verified_at = now()
    session.add(ConnectionVerification(
        tenant_id=store.tenant_id, store_id=store.id, connection_id=connection.id,
        verification_type="CONTRACT_ACCEPTANCE", provider_environment="DOUYIN_PRODUCTION",
        binding_version=connection.binding_version, credential_version=version,
        contract_version=CONTRACT_VERSION, result="PASSED", evidence_refs=refs,
        capability_results={"note": note[:500], "accepted_by": str(admin.user_id)},
        verified_by=admin.user_id, verified_at=verified_at))
    session.add(AuditLog(tenant_id=store.tenant_id, store_id=store.id, actor_type="ADMIN",
                         actor_user_id=admin.user_id, action="ACCEPT_DOUYIN_CONTRACT",
                         target_type="connection", target_id=str(connection.id), request_id=uuid4(),
                         details={"evidence_refs": refs, "note": note[:200]}))
    session.flush()
    return {"result": "PASSED", "verified_at": verified_at.isoformat(), "evidence_refs": refs}


def revoke(session, actor, settings, *, platform="DOUYIN_LIFE"):
    connection = connection_for(session, actor, lock=True, platform=platform)
    credential = credential_for(session, connection, lock=True)
    if credential is not None:
        credential.status = "REVOKED"
        credential.credential_version = secrets.token_hex(16)
        credential.row_version += 1
    current = session.get(SourceScope, connection.active_source_scope_id) if connection.active_source_scope_id else None
    if current is not None and current.provider_environment != "LOCAL_MOCK":
        connection.active_source_scope_id = None
    connection.mode_version += 1
    audit(session, actor, "REVOKE_DOUYIN_AUTHORIZATION", "connection", connection.id)
    session.flush()
    return {"authorized": False}


def external_failure(exc: DouyinError):
    """Translate transport errors into stable Chinese API errors without secrets."""
    auth_kinds = {"MERCHANT_AUTH_REQUIRED", "TOKEN_EXPIRED", "OAUTH_EXPIRED"}
    if exc.kind in auth_kinds:
        fail("DOUYIN_NOT_AUTHORIZED", "抖音商家授权已失效，请重新授权", 409)
    if exc.kind == "APP_PERMISSION_MISSING":
        fail("DOUYIN_PERMISSION_MISSING", "抖音应用缺少该接口权限，请先完成应用审核与权限开通", 409)
    if exc.kind in {"SCOPE_UNSUPPORTED", "SCOPE_MISMATCH"}:
        fail("DOUYIN_SCOPE_UNSUPPORTED", "仅支持独立单店账户，当前账户或门店范围不匹配", 409)
    fail("DOUYIN_API_UNAVAILABLE", f"抖音接口暂时不可用（{exc.kind}），请稍后重试", 502)


class MerchantTokenCache:
    """Reads the encrypted merchant token and persists refreshes.

    The connector calls ``refresh_token`` once after a rejected token, so the
    rejected value forces exactly one refresh instead of looping.
    """

    def __init__(self, tenant_id, store_id, connection_id, settings, *, factory=None):
        self.tenant_id, self.store_id, self.connection_id = tenant_id, store_id, connection_id
        self.settings = settings
        self._factory = factory

    def _session_factory(self):
        if self._factory is not None:
            return self._factory
        from ..db import SessionLocal
        return SessionLocal

    def get(self, *, rejected_token=None, deadline=None):
        with self._session_factory().begin() as session:
            row = self._row(session)
            token = decrypt_secret(self.settings, row.access_token_ciphertext)
            if rejected_token == token or row.access_expires_at <= now() + REFRESH_MARGIN:
                return self._refresh(session, row)
            return token

    def refresh_token(self, deadline=None):
        with self._session_factory().begin() as session:
            return self._refresh(session, self._row(session))

    def _row(self, session):
        row = session.scalar(select(ConnectionCredential).where(
            ConnectionCredential.tenant_id == self.tenant_id, ConnectionCredential.store_id == self.store_id,
            ConnectionCredential.connection_id == self.connection_id).with_for_update())
        if row is None or row.status != "ACTIVE":
            raise DouyinError("MERCHANT_AUTH_REQUIRED", "商家授权已被撤销，请重新授权")
        return row

    def _refresh(self, session, row):
        if row.refresh_expires_at is not None and row.refresh_expires_at <= now():
            raise DouyinError("OAUTH_EXPIRED", "商家授权已过期，请重新授权")
        result = _oauth(self.settings).refresh(decrypt_secret(self.settings, row.refresh_token_ciphertext))
        row.access_token_ciphertext = encrypt_secret(self.settings, result["access_token"])
        row.refresh_token_ciphertext = encrypt_secret(self.settings, result["refresh_token"])
        row.access_expires_at = now() + timedelta(seconds=result["expires_in"])
        if result["refresh_expires_in"]:
            row.refresh_expires_at = now() + timedelta(seconds=result["refresh_expires_in"])
        if result["open_id"]:
            row.open_id = result["open_id"]
        if result["scope"]:
            row.scope = result["scope"]
        row.last_refreshed_at = now()
        row.row_version += 1
        return result["access_token"]