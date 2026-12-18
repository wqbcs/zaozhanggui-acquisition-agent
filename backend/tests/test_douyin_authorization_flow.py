"""End-to-end authorization contract on PostgreSQL: state is single-use and tokens stay server-side."""
import base64
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.douyin.contracts import DouyinError
from app.douyin.credentials import decrypt_secret
from app.main import create_app
from app.models import ConnectionCredential
from app.services import douyin_oauth
from app.services.bootstrap import initialize

KEY = base64.urlsafe_b64encode(b"y" * 32).decode()
ACCESS_TOKEN = "live-access-token-value"
ORIGIN = {"Origin": "http://testserver"}


class FakeOAuth:
    def authorize_url(self, state, redirect_uri, scope):
        return f"https://open.douyin.com/platform/oauth/connect/?state={state}&scope={scope}&redirect_uri={redirect_uri}"

    def exchange(self, code):
        if code != "good-code":
            raise DouyinError("OAUTH_DENIED", "授权被拒绝")
        return {"access_token": ACCESS_TOKEN, "refresh_token": "live-refresh-token-value",
                "expires_in": 3600, "refresh_expires_in": 7200, "open_id": "open-abcdef", "scope": "data.order"}

    def refresh(self, refresh_token):
        return {"access_token": ACCESS_TOKEN + "-next", "refresh_token": "live-refresh-token-value",
                "expires_in": 3600, "refresh_expires_in": 7200, "open_id": "open-abcdef", "scope": "data.order"}


@pytest.fixture
def system():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for authorization flow")
    base = create_engine(url)
    schema = "oauth_test_" + uuid4().hex
    with base.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    sessions = sessionmaker(engine, expire_on_commit=False, autoflush=False)
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    settings = Settings(_env_file=None, database_url=url, app_env="test", app_public_origin="http://testserver",
                        session_secret="isolated-test-session-secret-32-chars",
                        bootstrap_owner_login="owner", bootstrap_owner_password="owner123",
                        bootstrap_admin_login="admin", bootstrap_admin_password="admin123",
                        demo_only=False, douyin_client_key="test-client-key",
                        douyin_client_secret="test-client-secret", douyin_oauth_scope="data.order",
                        credential_encryption_key=KEY)
    initialize(sessions, settings)
    client = TestClient(create_app(session_factory=sessions, settings=settings))
    try:
        yield sessions, settings, client
    finally:
        client.close()
        engine.dispose()
        with base.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


def login(client):
    response = client.post("/api/v1/auth/login", json={"login_name": "owner", "password": "owner123"},
                           headers=ORIGIN)
    assert response.status_code == 200, response.text
    body = response.json()
    return {"X-Zzg-Ctx": body["token"], "X-CSRF-Token": body["csrf_token"], **ORIGIN}


def test_authorization_flow_is_state_gated_and_never_exposes_tokens(system, monkeypatch):
    sessions, settings, client = system
    headers = login(client)
    monkeypatch.setattr(douyin_oauth, "_oauth", lambda value: FakeOAuth())

    blocked = client.get("/api/v1/connection", headers=headers).json()
    assert blocked["live_ready"] is False
    assert any("尚未完成抖音商家授权" in blocker for blocker in blocked["live_blockers"])
    assert "live-access-token-value" not in json.dumps(blocked)

    started = client.get("/api/v1/connection/douyin/authorize", headers=headers)
    assert started.status_code == 200, started.text
    state = started.json()["authorize_url"].split("state=")[1].split("&")[0]
    with sessions() as session:
        stored = session.execute(text("SELECT state_hash FROM connection_oauth_states")).scalar_one()
    assert stored == hashlib.sha256(state.encode()).hexdigest() and stored != state

    callback = client.get(f"/api/v1/connection/douyin/callback?code=good-code&state={state}",
                          follow_redirects=False)
    assert callback.status_code == 302 and "douyin=connected" in callback.headers["location"]
    assert "live-access-token-value" not in callback.headers["location"]

    with sessions() as session:
        credential = session.scalar(select(ConnectionCredential))
        assert credential.status == "ACTIVE"
        assert credential.access_token_ciphertext != ACCESS_TOKEN
        assert decrypt_secret(settings, credential.access_token_ciphertext) == ACCESS_TOKEN
        version = credential.credential_version

    refreshed = client.get("/api/v1/connection", headers=headers).json()
    assert refreshed["douyin_authorization"]["authorized"] is True
    assert refreshed["douyin_authorization"]["open_id_masked"] == "op***ef"
    assert ACCESS_TOKEN not in json.dumps(refreshed)
    assert refreshed["live_ready"] is False

    replay = client.get(f"/api/v1/connection/douyin/callback?code=good-code&state={state}",
                        follow_redirects=False)
    assert replay.status_code == 302 and "OAUTH_STATE_INVALID" in replay.headers["location"]
    with sessions() as session:
        assert session.scalar(select(ConnectionCredential)).credential_version == version

    revoked = client.delete("/api/v1/connection/douyin/authorization", headers=headers)
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["douyin_authorization"]["status"] == "REVOKED"
    assert "live-access-token-value" not in revoked.text


def test_authorize_requires_configured_app_credentials(system):
    _, settings, client = system
    headers = login(client)
    settings.douyin_client_key = None
    response = client.get("/api/v1/connection/douyin/authorize", headers=headers)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "DOUYIN_APP_NOT_CONFIGURED"