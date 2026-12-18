"""Pure unit contracts for Douyin OAuth, credential encryption and the live gate."""
import base64
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.douyin.contracts import DouyinError
from app.douyin.credentials import decrypt_secret, encrypt_secret
from app.douyin.oauth import DouyinOAuth
from app.douyin.transport import HttpTransport
from app.models import ConnectionCredential
from app.services.douyin_oauth import (authorization_json, credential_status,
                                       effective_credential_version)

KEY = base64.urlsafe_b64encode(b"z" * 32).decode()
FUTURE = datetime.now(timezone.utc) + timedelta(hours=1)
PAST = datetime.now(timezone.utc) - timedelta(hours=1)


def settings(**overrides):
    values = dict(_env_file=None, session_secret=SecretStr("s" * 32),
                  credential_encryption_key=SecretStr(KEY), demo_only=False)
    values.update(overrides)
    return Settings(**values)


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def read(self, size=-1):
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.request = payload, error, None

    def open(self, request, timeout=None):
        self.request = request
        if self.error:
            raise self.error
        return FakeResponse(self.payload)


def token_payload(**overrides):
    data = {"error_code": 0, "description": "", "access_token": "access-value",
            "refresh_token": "refresh-value", "expires_in": 3600, "refresh_expires_in": 7200,
            "open_id": "open-123456", "scope": "data.order"}
    data.update(overrides)
    return {"data": data, "extra": {"error_code": 0, "sub_error_code": 0}}


def test_credentials_round_trip_and_tamper_rejection():
    config = settings()
    ciphertext = encrypt_secret(config, "merchant-token")
    assert ciphertext != "merchant-token"
    assert decrypt_secret(config, ciphertext) == "merchant-token"
    with pytest.raises(DouyinError, match="无法解密"):
        decrypt_secret(config, ciphertext[:-4] + "0000")


def test_credentials_require_configured_key():
    config = Settings(_env_file=None, session_secret=SecretStr("s" * 32),
                      credential_encryption_key=None, model_config_encryption_key=None)
    with pytest.raises(DouyinError, match="CREDENTIAL_KEY_MISSING"):
        encrypt_secret(config, "token")


def test_authorize_url_carries_state_but_never_the_secret():
    oauth = DouyinOAuth("client-key", "client-secret")
    url = oauth.authorize_url("state-value", "https://example.com/callback", "data.order")
    assert url.startswith("https://open.douyin.com/platform/oauth/connect/?")
    assert "state=state-value" in url and "scope=data.order" in url
    assert "client-secret" not in url


def test_token_exchange_posts_expected_body_and_returns_tokens():
    opener = FakeOpener(token_payload())
    result = DouyinOAuth("client-key", "client-secret", opener=opener).exchange("code-1")
    body = json.loads(opener.request.data)
    assert opener.request.full_url == "https://open.douyin.com/oauth/access_token/"
    assert (body["grant_type"], body["code"], body["client_key"]) == ("authorization_code", "code-1", "client-key")
    assert result["access_token"] == "access-value" and result["refresh_token"] == "refresh-value"


def test_token_exchange_maps_platform_denial_without_leaking_tokens():
    opener = FakeOpener({"data": {"error_code": 2190008, "description": "授权已拒绝"}})
    with pytest.raises(DouyinError) as caught:
        DouyinOAuth("client-key", "client-secret", opener=opener).exchange("code-1")
    assert caught.value.kind == "OAUTH_DENIED" and "access-value" not in str(caught.value)


def test_token_exchange_rejects_incomplete_payload():
    opener = FakeOpener({"data": {"error_code": 0, "access_token": "a"}})
    with pytest.raises(DouyinError, match="OAUTH_INVALID_RESPONSE"):
        DouyinOAuth("client-key", "client-secret", opener=opener).exchange("code-1")


def test_refresh_uses_refresh_grant():
    opener = FakeOpener(token_payload(access_token="new-token"))
    result = DouyinOAuth("client-key", "client-secret", opener=opener).refresh("refresh-value")
    body = json.loads(opener.request.data)
    assert body["grant_type"] == "refresh_token" and body["refresh_token"] == "refresh-value"
    assert result["access_token"] == "new-token"


def test_transport_gate_is_closed_by_default_and_opens_only_explicitly():
    assert HttpTransport("key", "secret").live_ready is False
    assert HttpTransport("key", "secret").live_blockers
    opened = HttpTransport("key", "secret", verified=True)
    assert opened.live_ready is True and opened.live_blockers == []


def test_credential_status_and_effective_version():
    active = SimpleNamespace(status="ACTIVE", refresh_expires_at=FUTURE, access_expires_at=FUTURE,
                             credential_version="cred-1")
    expired = SimpleNamespace(status="ACTIVE", refresh_expires_at=PAST, access_expires_at=PAST,
                              credential_version="cred-2")
    revoked = SimpleNamespace(status="REVOKED", refresh_expires_at=FUTURE, access_expires_at=FUTURE,
                              credential_version="cred-3")
    assert credential_status(None) == "NONE"
    assert credential_status(active) == "ACTIVE"
    assert credential_status(expired) == "EXPIRED"
    assert credential_status(revoked) == "REVOKED"
    connection = SimpleNamespace(credential_version="connection-version")
    config = settings(douyin_credential_version="app-version")
    assert effective_credential_version(connection, active, config) == "cred-1"
    assert effective_credential_version(connection, None, config) == "connection-version"
    assert effective_credential_version(SimpleNamespace(credential_version=None), None, config) == "app-version"


class FakeSession:
    def __init__(self, credential):
        self.credential = credential

    def scalar(self, query):
        return self.credential


def test_authorization_json_never_exposes_tokens():
    credential = ConnectionCredential(
        access_token_ciphertext="cipher-access", refresh_token_ciphertext="cipher-refresh",
        open_id="open-abcdef", scope="data.order", access_expires_at=FUTURE,
        refresh_expires_at=FUTURE, credential_version="cred-1", status="ACTIVE")
    connection = SimpleNamespace(id=None, tenant_id=None, store_id=None)
    result = authorization_json(FakeSession(credential), connection, settings())
    serialized = json.dumps(result, default=str)
    assert result["authorized"] is True and result["open_id_masked"] == "op***ef"
    assert "cipher-access" not in serialized and "cipher-refresh" not in serialized
    assert "access_token" not in serialized and "refresh_token" not in serialized