"""End-to-end contracts for the acquisition agent; every test owns an isolated PostgreSQL schema."""
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from alembic import command
from app.acquisition import chain
from app.acquisition import service as acquisition_service
from app.config import Settings
from app.main import create_app
from app.models import (
    AcquisitionCampaign,
    AcquisitionConversion,
    AcquisitionEvent,
    AuditLog,
    Membership,
    Store,
    Tenant,
    User,
)
from app.security import hash_password
from app.services.bootstrap import initialize
from app.services.common import now

CONTRACT = "0x5fbdb2315678afecb367f032d93f642f64180aa3"
WALLET = "0xd3643aee3cbae320b273a30d18dbfe5d1517a6d5"
PROMOTER = "0x2ab2b4e342b59bedd90204c1294b9f47abb560cd"
ONE_TOKEN = "1000000000000000000"

PROFILE = {
    "industry": "餐饮",
    "store_name": "灶掌柜测试店",
    "region": "兰州",
    "services": [
        {"service_id": "svc-1", "name": "双人套餐", "price_fen": 12800, "rules": "仅堂食", "confirmed": True},
    ],
    "brand_tone": "亲切、实在",
    "target_audience": "周边上班族",
    "constraints": ["不夸大优惠", "不承诺虚假折扣"],
}


@pytest.fixture
def acq():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required")
    base = create_engine(url)
    schema = "acquisition_test_" + uuid4().hex
    with base.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    sessions = sessionmaker(engine, expire_on_commit=False, autoflush=False)
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    settings = Settings(
        _env_file=None, database_url=url, app_env="test", app_public_origin="http://testserver",
        session_secret="isolated-test-session-secret-32-chars", bootstrap_owner_login="owner",
        bootstrap_owner_password="owner123", bootstrap_admin_login="admin", bootstrap_admin_password="admin123",
        demo_only=True, acquisition_enabled=True, me_network_name="ME Network Testnet", me_evm_chain_id=400,
        me_evm_rpc_url="http://127.0.0.1:1/rpc", me_public_rpc_url="http://127.0.0.1:1/rpc",
        me_explorer_tx_base_url="https://www.explorer-testnet.me/tx", me_reward_contract_address=CONTRACT,
        me_tx_confirmations=1, acquisition_public_rate_limit=200,
    )
    acquisition_service.reset_rate_limits()
    initialize(sessions, settings)
    client = TestClient(create_app(session_factory=sessions, settings=settings))
    try:
        yield sessions, settings, client
    finally:
        client.close()
        engine.dispose()
        with base.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        base.dispose()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def owner(client):
    response = client.post("/api/v1/auth/login", headers={"Origin": "http://testserver"},
                           json={"login_name": "owner", "password": "owner123"})
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "OWNER"
    return {"Origin": "http://testserver", "X-CSRF-Token": response.json()["csrf_token"], "Idempotency-Key": str(uuid4())}


def admin(client):
    response = client.post("/api/v1/auth/login", headers={"Origin": "http://testserver"},
                           json={"login_name": "admin", "password": "admin123"})
    assert response.status_code == 200, response.text
    return {"Origin": "http://testserver", "X-CSRF-Token": response.json()["csrf_token"]}


def fresh(headers: dict) -> dict:
    out = dict(headers)
    out["Idempotency-Key"] = str(uuid4())
    return out


def code(response) -> str:
    return response.json()["detail"]["code"]


def campaign_payload(*, title="午市套餐立减", starts_delta_minutes=-5, max_conversions=5,
                     reward_per_conversion_units=ONE_TOKEN, **over):
    stamp = datetime.now(UTC)
    body = {
        "title": title, "goal": "提升工作日午市客流", "audience": "周边上班族",
        "offer": {"offer_text": "双人套餐立减20元", "offer_conditions": ["工作日 11:00-14:00 可用"]},
        "content": {"channel_copies": {"QR": "扫码领取午市优惠", "PROMOTER": "老客带新客"}},
        "channels": ["QR", "PROMOTER"], "marketing_budget_fen": 100000,
        "reward_per_conversion_units": reward_per_conversion_units, "max_conversions": max_conversions,
        "starts_at": (stamp + timedelta(minutes=starts_delta_minutes)).isoformat(),
        "expires_at": (stamp + timedelta(days=7)).isoformat(),
    }
    body.update(over)
    return body


def save_profile(client, headers):
    response = client.put("/api/v1/acquisition/profile", headers=fresh(headers), json=PROFILE)
    assert response.status_code == 200, response.text
    return response.json()


def patch_rpc(monkeypatch, *, chain_id=400, latest_block=250, receipts=None, txs=None, down=False):
    def fetch_chain_id(settings):
        if down:
            raise chain.ChainRPCError("rpc down")
        return chain_id

    def fetch_block_number(settings):
        if down:
            raise chain.ChainRPCError("rpc down")
        return latest_block

    monkeypatch.setattr(chain, "fetch_chain_id", fetch_chain_id)
    monkeypatch.setattr(chain, "fetch_block_number", fetch_block_number)
    monkeypatch.setattr(chain, "fetch_receipt", lambda settings, h: (receipts or {}).get(h))
    monkeypatch.setattr(chain, "fetch_transaction", lambda settings, h: (txs or {}).get(h))


def reconcile(sessions, settings):
    with sessions.begin() as session:
        return acquisition_service.reconcile_chain(session, settings)


def budget_envelope(prep, tx_hash, *, block=190, wallet=WALLET, contract=CONTRACT, tx_from=None, tx_to=None,
                    receipt_status=1, reward=None, budget=None, merchant=None, max_count=None, expires=None):
    words = [int(reward if reward is not None else prep["reward_per_conversion_units"]),
             int(budget if budget is not None else prep["budget_chain_units"]),
             int(max_count if max_count is not None else prep["max_conversions"]),
             int(expires if expires is not None else prep["expires_at_chain"])]
    data = "0x" + "".join(f"{w:064x}" for w in words)
    topic2 = "0x" + "0" * 24 + (merchant or wallet)[2:]
    log = {"address": contract, "topics": [chain.TOPIC_CREATED, prep["campaign_key"].lower(), topic2], "data": data}
    tx = {"hash": tx_hash, "from": tx_from or wallet, "to": tx_to or contract, "blockNumber": hex(block)}
    receipt = {"transactionHash": tx_hash, "status": hex(receipt_status), "blockNumber": hex(block), "logs": [log]}
    return tx, receipt


def settle_envelope(prep, tx_hash, *, block=210, wallet=WALLET, contract=CONTRACT, tx_from=None, tx_to=None,
                    receipt_status=1, promoter=None, amount=None, merchant=None):
    promoter_addr = promoter or prep["promoter"]
    words = [int("0" * 24 + (merchant or wallet)[2:], 16),
             int(amount if amount is not None else prep["amount_chain_units"])]
    data = "0x" + "".join(f"{w:064x}" for w in words)
    topics = [chain.TOPIC_REWARD_PAID, prep["campaign_key"].lower(), prep["conversion_hash"].lower(),
              "0x" + chain.encode_word_address(promoter_addr)]
    log = {"address": contract, "topics": topics, "data": data}
    tx = {"hash": tx_hash, "from": tx_from or wallet, "to": tx_to or contract, "blockNumber": hex(block)}
    receipt = {"transactionHash": tx_hash, "status": hex(receipt_status), "blockNumber": hex(block), "logs": [log]}
    return tx, receipt


def bootstrap_active(acq, headers, monkeypatch, *, promoter=PROMOTER, skip_link=False, **campaign_over):
    sessions, settings, client = acq
    save_profile(client, headers)
    created = client.post("/api/v1/acquisition/campaigns", headers=fresh(headers),
                          json=campaign_payload(**campaign_over))
    assert created.status_code == 201, created.text
    cid = created.json()["id"]
    approved = client.post(f"/api/v1/acquisition/campaigns/{cid}/approve", headers=fresh(headers),
                           json={"expected_version": 1})
    assert approved.status_code == 200, approved.text
    link = None
    if not skip_link:
        body = {"channel_label": "地推员小王"}
        if promoter:
            body["promoter_address"] = promoter
        created_link = client.post(f"/api/v1/acquisition/campaigns/{cid}/links", headers=fresh(headers), json=body)
        assert created_link.status_code == 201, created_link.text
        link = created_link.json()
    prepared = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                           json={"wallet_address": WALLET})
    assert prepared.status_code == 200, prepared.text
    prep = prepared.json()
    budget_tx = "0x" + secrets.token_hex(32)
    submitted = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                            json={"tx_hash": budget_tx})
    assert submitted.status_code == 202, submitted.text
    tx, receipt = budget_envelope(prep, budget_tx)
    patch_rpc(monkeypatch, receipts={budget_tx: receipt}, txs={budget_tx: tx}, latest_block=200)
    summary = reconcile(sessions, settings)
    assert summary["budget_checked"] == 1
    activated = client.post(f"/api/v1/acquisition/campaigns/{cid}/activate", headers=fresh(headers))
    assert activated.status_code == 200, activated.text
    campaign = activated.json()
    token = campaign["public_url"].rsplit("/c/", 1)[1]
    return {"campaign_id": cid, "campaign": campaign, "link": link, "token": token, "prep": prep,
            "budget_tx": budget_tx}


def public_claim(client, token, *, ref=None):
    anon = TestClient(client.app)
    query = f"?ref={ref}" if ref else ""
    view = anon.get(f"/api/v1/acquisition/public/campaigns/{token}{query}")
    assert view.status_code == 200, view.text
    body = {"type": "CLAIM"}
    if ref:
        body["ref"] = ref
    claim = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json=body)
    assert claim.status_code == 200, claim.text
    return anon, view.json(), claim.json()


def list_conversions(client, headers, cid, status=None):
    suffix = f"?status={status}" if status else ""
    response = client.get(f"/api/v1/acquisition/campaigns/{cid}/conversions{suffix}")
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, headers, conversion_id):
    return client.post(f"/api/v1/acquisition/conversions/{conversion_id}/confirm", headers=fresh(headers))


def prepare_settlement(client, headers, conversion_id):
    return client.post(f"/api/v1/acquisition/conversions/{conversion_id}/settlement/prepare", headers=headers)


def submit_settlement(client, headers, settlement_id, tx_hash):
    return client.post(f"/api/v1/acquisition/settlements/{settlement_id}/submit", headers=fresh(headers),
                       json={"tx_hash": tx_hash})


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------

def test_acquisition_disabled_returns_503_and_public_chain_config(acq, monkeypatch):
    _, settings, client = acq
    monkeypatch.setattr(settings, "acquisition_enabled", False)
    response = client.get("/api/v1/acquisition/profile")
    assert response.status_code == 503
    assert code(response) == "ACQUISITION_DISABLED"

    config_response = client.get("/api/v1/acquisition/chain-config")
    assert config_response.status_code == 200
    body = config_response.json()
    assert body["enabled"] is False and body["chain_id"] is None
    assert body["contract_address"] == ""

    monkeypatch.setattr(settings, "acquisition_enabled", True)
    enabled = client.get("/api/v1/acquisition/chain-config").json()
    assert enabled["enabled"] is True and enabled["chain_id"] == 400
    assert enabled["contract_address"] == CONTRACT
    assert enabled["public_rpc_url"] == "http://127.0.0.1:1/rpc"
    assert "secret" not in str(enabled).lower()


def test_acquisition_generate_template_fallback(acq):
    sessions, _, client = acq
    headers = owner(client)

    missing_profile = client.post("/api/v1/acquisition/campaigns/generate", headers=fresh(headers),
                                  json={"goal": "拉新", "starts_at": datetime.now(UTC).isoformat(),
                                        "expires_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
                                        "channels": ["QR"]})
    assert missing_profile.status_code == 409
    assert code(missing_profile) == "ACQUISITION_PROFILE_REQUIRED"

    saved = save_profile(client, headers)
    assert saved["profile"]["store_name"] == "灶掌柜测试店"
    assert saved["profile"]["source_status"] == "MERCHANT_INPUT"
    assert saved["model_status"]["configured"] is False

    stamp = datetime.now(UTC)
    generated = client.post("/api/v1/acquisition/campaigns/generate", headers=fresh(headers), json={
        "goal": "提升工作日午市客流", "service_id": "svc-1", "offer_hint": "双人套餐减20",
        "marketing_budget_fen": 100000, "starts_at": (stamp + timedelta(hours=1)).isoformat(),
        "expires_at": (stamp + timedelta(days=7)).isoformat(), "channels": ["QR", "PROMOTER"],
    })
    assert generated.status_code == 200, generated.text
    body = generated.json()
    assert body["generation_mode"] == "TEMPLATE" and body["model"] is None
    assert body["fallback_reason"]
    draft = body["draft"]
    for field in ("title", "goal", "audience", "offer_text", "channel_copies", "execution_steps",
                  "success_metrics", "assumptions", "risks"):
        assert field in draft
    assert "QR" in draft["channel_copies"] and "PROMOTER" in draft["channel_copies"]
    assert all("reward" not in key for key in draft)
    assert "奖励金额由商家" in body["not_approved_notice"]
    assert body["marketing_budget_fen"] == 100000
    assert body["profile_source_status"] == "MERCHANT_INPUT"
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(AcquisitionCampaign)) == 0
        actions = list(session.scalars(select(AuditLog.action).where(AuditLog.action == "ACQ_CAMPAIGN_GENERATE")))
        assert actions == ["ACQ_CAMPAIGN_GENERATE"]


def test_acquisition_edit_after_approve_revokes(acq):
    _, _, client = acq
    headers = owner(client)
    save_profile(client, headers)
    created = client.post("/api/v1/acquisition/campaigns", headers=fresh(headers), json=campaign_payload()).json()
    cid = created["id"]
    assert created["status"] == "DRAFT" and created["version"] == 1

    approved = client.post(f"/api/v1/acquisition/campaigns/{cid}/approve", headers=fresh(headers),
                           json={"expected_version": 1})
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "APPROVED" and body["approved_version"] == 1
    assert body["approved_content_hash"] == body["versions"][0]["content_hash"]

    link_before = client.post(f"/api/v1/acquisition/campaigns/{cid}/links", headers=fresh(headers),
                              json={"channel_label": "门店二维码"})
    assert link_before.status_code == 201
    link_id = link_before.json()["id"]

    stale = client.put(f"/api/v1/acquisition/campaigns/{cid}", headers=fresh(headers),
                       json={**campaign_payload(title="改了标题"), "expected_version": 99})
    assert stale.status_code == 409 and code(stale) == "CAMPAIGN_VERSION_STALE"

    edited = client.put(f"/api/v1/acquisition/campaigns/{cid}", headers=fresh(headers),
                        json={**campaign_payload(title="工作日午市套餐立减"), "expected_version": 1})
    assert edited.status_code == 200, edited.text
    body = edited.json()
    assert body["status"] == "DRAFT" and body["version"] == 2
    assert body["approved_version"] is None and body["approved_at"] is None
    assert len(body["versions"]) == 2
    assert body["versions"][0]["version"] == 2 and body["versions"][0]["is_current"] is True
    assert body["versions"][1]["is_current"] is False and body["versions"][1]["is_approved"] is False

    revoked = client.post(f"/api/v1/acquisition/links/{link_id}/revoke", headers=fresh(headers))
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "REVOKED" and revoked.json()["revoked_at"]

    created_detail = client.get(f"/api/v1/acquisition/campaigns/{cid}")
    assert created_detail.status_code == 200
    assert [row["version"] for row in created_detail.json()["versions"]] == [2, 1]


def test_acquisition_idempotent_replay(acq):
    sessions, _, client = acq
    headers = owner(client)
    save_profile(client, headers)
    key_headers = fresh(headers)

    payload = campaign_payload()
    first = client.post("/api/v1/acquisition/campaigns", headers=key_headers, json=payload)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/acquisition/campaigns", headers=key_headers, json=payload)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(AcquisitionCampaign)) == 1

    conflict = client.post("/api/v1/acquisition/campaigns", headers=key_headers,
                           json={**payload, "title": "换了内容的请求"})
    assert conflict.status_code == 409 and code(conflict) == "IDEMPOTENCY_CONFLICT"

    no_key = {k: v for k, v in headers.items() if k != "Idempotency-Key"}
    missing = client.post("/api/v1/acquisition/campaigns", headers=no_key, json=campaign_payload())
    assert missing.status_code == 400 and code(missing) == "IDEMPOTENCY_KEY_REQUIRED"

    # cursor list returns one item and no next cursor
    listing = client.get("/api/v1/acquisition/campaigns")
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1 and listing.json()["next_cursor"] is None


def test_acquisition_prepare_requires_confirmed_and_approved(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    save_profile(client, headers)
    created = client.post("/api/v1/acquisition/campaigns", headers=fresh(headers), json=campaign_payload()).json()
    cid = created["id"]

    early = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                        json={"wallet_address": WALLET})
    assert early.status_code == 409 and code(early) == "CAMPAIGN_NOT_APPROVED"

    draft_submit = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                               json={"tx_hash": "0x" + "1" * 64})
    assert draft_submit.status_code == 409 and code(draft_submit) == "CAMPAIGN_NOT_APPROVED"

    approved = client.post(f"/api/v1/acquisition/campaigns/{cid}/approve", headers=fresh(headers),
                           json={"expected_version": 1})
    assert approved.status_code == 200, approved.text

    prepared = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                           json={"wallet_address": WALLET})
    assert prepared.status_code == 200, prepared.text
    prep = prepared.json()
    assert prep["function"] == "createCampaign" and prep["chain_id"] == 400 and prep["to"] == CONTRACT
    assert prep["from"] == WALLET
    assert prep["value"] == str(5 * int(ONE_TOKEN))
    assert prep["data"].startswith("0x8cbbe80c")
    assert len(prep["data"]) == 2 + 8 + 64 * 4
    assert "data" in prep and prep["campaign_key"] == created["campaign_key"]

    tx_hash = "0x" + secrets.token_hex(32)
    submitted = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                            json={"tx_hash": tx_hash})
    assert submitted.status_code == 202, submitted.text
    assert submitted.json()["budget_tx_status"] == "PENDING"
    assert submitted.json()["budget_tx_hash"] == tx_hash

    activate_early = client.post(f"/api/v1/acquisition/campaigns/{cid}/activate", headers=fresh(headers))
    assert activate_early.status_code == 409 and code(activate_early) == "BUDGET_TX_NOT_CONFIRMED"

    # receipt with mismatched event content must fail, not confirm
    bad_tx, bad_receipt = budget_envelope(prep, tx_hash, reward=1)
    patch_rpc(monkeypatch, receipts={tx_hash: bad_receipt}, txs={tx_hash: bad_tx}, latest_block=200)
    summary = reconcile(sessions, settings)
    assert summary["budget_checked"] == 1
    failed = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert failed["budget_tx_status"] == "FAILED"
    assert failed["budget_tx_error_code"] == "ME_TX_EVENT_MISMATCH"
    still_blocked = client.post(f"/api/v1/acquisition/campaigns/{cid}/activate", headers=fresh(headers))
    assert still_blocked.status_code == 409 and code(still_blocked) == "BUDGET_TX_NOT_CONFIRMED"

    # FAILED allows re-prepare, then a matching receipt confirms
    reprepared = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                             json={"wallet_address": WALLET})
    assert reprepared.status_code == 200, reprepared.text
    tx_hash2 = "0x" + secrets.token_hex(32)
    resubmitted = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                              json={"tx_hash": tx_hash2})
    assert resubmitted.status_code == 202 and resubmitted.json()["budget_tx_status"] == "PENDING"
    good_tx, good_receipt = budget_envelope(reprepared.json(), tx_hash2)
    patch_rpc(monkeypatch, receipts={tx_hash2: good_receipt}, txs={tx_hash2: good_tx}, latest_block=200)
    summary = reconcile(sessions, settings)
    assert summary["budget_checked"] == 1
    confirmed = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert confirmed["budget_tx_status"] == "CONFIRMED" and confirmed["budget_confirmed_at"]
    assert confirmed["budget_explorer_url"] == "https://www.explorer-testnet.me/tx/" + tx_hash2

    activated = client.post(f"/api/v1/acquisition/campaigns/{cid}/activate", headers=fresh(headers))
    assert activated.status_code == 200, activated.text
    body = activated.json()
    assert body["status"] == "ACTIVE" and body["public_url"].startswith("http://testserver/c/")
    assert len(body["public_url"].rsplit("/c/", 1)[1]) >= 16

    # ACTIVE campaigns cannot be edited
    edit_active = client.put(f"/api/v1/acquisition/campaigns/{cid}", headers=fresh(headers),
                             json={**campaign_payload(), "expected_version": 1})
    assert edit_active.status_code == 409 and code(edit_active) == "CAMPAIGN_STATE_INVALID"


def test_acquisition_claim_dedupe(acq, monkeypatch):
    sessions, _settings, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]

    anon = TestClient(client.app)
    unavailable = anon.get("/api/v1/acquisition/public/campaigns/unknown-token-0123456789")
    assert unavailable.status_code == 404 and code(unavailable) == "PUBLIC_CAMPAIGN_NOT_AVAILABLE"

    view = anon.get(f"/api/v1/acquisition/public/campaigns/{token}?ref={ref}")
    assert view.status_code == 200, view.text
    body = view.json()
    assert body["campaign"]["title"] == "午市套餐立减"
    assert body["campaign"]["is_test_data"] is True
    assert body["attribution"] == {"referral_code": ref, "channel_label": "地推员小王"}
    assert body["claimed"] is False and body["privacy_notice"] and body["demo_notice"]
    raw = str(body)
    assert WALLET not in raw and PROMOTER not in raw and "contract_address" not in raw and "wallet" not in raw
    assert "zzg_anon" in anon.cookies

    # invalid ref is ignored on GET, rejected on POST events
    lenient = anon.get(f"/api/v1/acquisition/public/campaigns/{token}?ref=bad!")
    assert lenient.status_code == 200 and lenient.json()["attribution"] is None
    bad_event = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events",
                          json={"type": "VIEW", "ref": "bad!"})
    assert bad_event.status_code == 422 and code(bad_event) == "REFERRAL_CODE_INVALID"

    first_view = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json={"type": "VIEW", "ref": ref})
    assert first_view.status_code == 200, first_view.text
    assert first_view.json()["recorded"] is True and first_view.json()["duplicate"] is False
    second_view = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json={"type": "VIEW", "ref": ref})
    assert second_view.status_code == 200 and second_view.json()["duplicate"] is True
    assert second_view.json()["recorded"] is False

    claim = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json={"type": "CLAIM", "ref": ref})
    assert claim.status_code == 200, claim.text
    assert claim.json()["claimed"] is True and claim.json()["duplicate"] is False
    assert claim.json()["conversion_status"] == "PENDING"
    dedupe = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json={"type": "CLAIM", "ref": ref})
    assert dedupe.status_code == 200 and dedupe.json()["duplicate"] is True
    assert dedupe.json()["claimed_at"] == claim.json()["claimed_at"]

    after = anon.get(f"/api/v1/acquisition/public/campaigns/{token}")
    assert after.json()["claimed"] is True
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(AcquisitionConversion)) == 1
        assert session.scalar(select(func.count()).select_from(AcquisitionEvent)) == 2
        event_types = sorted(session.scalars(select(AcquisitionEvent.event_type)))
        assert event_types == ["CLAIM", "VIEW"]
        assert all(row.is_test_data for row in session.scalars(select(AcquisitionEvent)))
        assert all(row.is_test_data for row in session.scalars(select(AcquisitionConversion)))

    pending = list_conversions(client, headers, cid, status="PENDING")
    assert len(pending) == 1
    conversion = pending[0]
    assert conversion["promoter_address"] == PROMOTER and conversion["has_reward"] is True
    assert conversion["channel_label"] == "地推员小王" and conversion["referral_code"] == ref
    assert conversion["status"] == "PENDING" and conversion["reward_units"] == "0"

    # another anonymous visitor gets a separate claim
    _, view2, claim2 = public_claim(client, token, ref=ref)
    assert view2["claimed"] is False and claim2["duplicate"] is False
    assert len(list_conversions(client, headers, cid)) == 2

    summary = client.get(f"/api/v1/acquisition/campaigns/{cid}/summary")
    assert summary.status_code == 200, summary.text
    off_chain = summary.json()["off_chain"]
    assert off_chain["claims"] == 2 and off_chain["pending_conversions"] == 2
    assert off_chain["unique_visitors"] == 2
    assert off_chain["by_channel"][0]["claims"] == 2

    # reject flow requires reason and is idempotent
    no_reason = client.post(f"/api/v1/acquisition/conversions/{conversion['id']}/reject", headers=fresh(headers),
                            json={})
    assert no_reason.status_code == 422
    rejected = client.post(f"/api/v1/acquisition/conversions/{conversion['id']}/reject", headers=fresh(headers),
                           json={"reason": "演示数据：未到店核销"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED" and rejected.json()["reject_reason"] == "演示数据：未到店核销"
    rejected_again = client.post(f"/api/v1/acquisition/conversions/{conversion['id']}/reject", headers=fresh(headers),
                                 json={"reason": "重复拒绝"})
    assert rejected_again.status_code == 200 and rejected_again.json()["reject_reason"] == "演示数据：未到店核销"

    ended = client.post(f"/api/v1/acquisition/campaigns/{cid}/end", headers=fresh(headers))
    assert ended.status_code == 200 and ended.json()["status"] == "ENDED"
    gone = anon.get(f"/api/v1/acquisition/public/campaigns/{token}")
    assert gone.status_code == 410 and code(gone) == "PUBLIC_CAMPAIGN_NOT_AVAILABLE"


def test_acquisition_claim_before_start(acq, monkeypatch):
    _, _, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch, starts_delta_minutes=30)
    token = boot["token"]
    anon = TestClient(client.app)
    view = anon.get(f"/api/v1/acquisition/public/campaigns/{token}")
    assert view.status_code == 200, view.text
    claim = anon.post(f"/api/v1/acquisition/public/campaigns/{token}/events", json={"type": "CLAIM"})
    assert claim.status_code == 409 and code(claim) == "CAMPAIGN_STATE_INVALID"


def test_acquisition_settlement_unique_conversion_tx(acq, monkeypatch):
    sessions, _, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]

    public_claim(client, token, ref=ref)
    public_claim(client, token, ref=ref)
    first = [c for c in list_conversions(client, headers, cid) if c["status"] == "PENDING"]
    assert len(first) == 2
    conv1 = first[0]["id"]
    conv2 = first[1]["id"]

    early = prepare_settlement(client, headers, conv1)
    assert early.status_code == 409 and code(early) == "CONVERSION_NOT_CONFIRMED"

    confirmed1 = confirm(client, headers, conv1)
    assert confirmed1.status_code == 200, confirmed1.text
    body = confirmed1.json()
    assert body["status"] == "CONFIRMED" and body["reward_units"] == ONE_TOKEN
    assert body["conversion_hash"].startswith("0x") and len(body["conversion_hash"]) == 66
    assert body["confirmed_at"]
    replay = confirm(client, headers, conv1)
    assert replay.status_code == 200 and replay.json()["status"] == "CONFIRMED"
    assert replay.json()["conversion_hash"] == body["conversion_hash"]

    confirmed2 = confirm(client, headers, conv2)
    assert confirmed2.status_code == 200

    prep1 = prepare_settlement(client, headers, conv1)
    assert prep1.status_code == 200, prep1.text
    p1 = prep1.json()
    assert p1["function"] == "settle" and p1["chain_id"] == 400 and p1["to"] == CONTRACT
    assert p1["from"] == WALLET and p1["value"] == "0" and p1["promoter"] == PROMOTER
    assert p1["amount_chain_units"] == ONE_TOKEN and p1["conversion_hash"] == body["conversion_hash"]
    assert p1["data"].startswith("0x643e581f") and len(p1["data"]) == 2 + 8 + 64 * 3
    settlement1 = p1["settlement_id"]

    tx_hash = "0x" + secrets.token_hex(32)
    submitted = submit_settlement(client, headers, settlement1, tx_hash)
    assert submitted.status_code == 202, submitted.text
    s1 = submitted.json()
    assert s1["tx_status"] == "PENDING" and s1["conversion_status"] == "SETTLEMENT_PENDING"
    assert s1["explorer_url"] == "https://www.explorer-testnet.me/tx/" + tx_hash
    assert s1["network_name"] == "ME Network Testnet"

    same = submit_settlement(client, headers, settlement1, tx_hash)
    assert same.status_code == 202 and same.json()["tx_hash"] == tx_hash

    other = submit_settlement(client, headers, settlement1, "0x" + secrets.token_hex(32))
    assert other.status_code == 409 and code(other) == "SETTLEMENT_STATE_INVALID"

    while_pending = prepare_settlement(client, headers, conv1)
    assert while_pending.status_code == 409 and code(while_pending) == "CONVERSION_STATE_INVALID"

    confirmed_again = confirm(client, headers, conv1)
    assert confirmed_again.status_code == 200 and confirmed_again.json()["status"] == "SETTLEMENT_PENDING"

    prep2 = prepare_settlement(client, headers, conv2)
    assert prep2.status_code == 200, prep2.text
    settlement2 = prep2.json()["settlement_id"]
    duplicate_tx = submit_settlement(client, headers, settlement2, tx_hash)
    assert duplicate_tx.status_code == 409 and code(duplicate_tx) == "SETTLEMENT_STATE_INVALID"

    fetched = client.get(f"/api/v1/acquisition/settlements/{settlement1}")
    assert fetched.status_code == 200 and fetched.json()["tx_hash"] == tx_hash
    assert fetched.json()["verified"] is False

    summary = client.get(f"/api/v1/acquisition/campaigns/{cid}/summary").json()
    assert summary["off_chain"]["confirmed_conversions"] == 2
    assert summary["on_chain"]["pending_count"] == 1 and summary["on_chain"]["prepared_count"] == 1
    assert summary["on_chain"]["reward_per_conversion_units"] == ONE_TOKEN
    assert summary["on_chain"]["contract_address"] == CONTRACT
    with sessions() as session:
        event_types = list(session.scalars(select(AcquisitionEvent.event_type)))
        assert event_types == ["CLAIM", "CLAIM"]


def test_acquisition_settlement_verify_mismatch(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]

    public_claim(client, token, ref=ref)
    conv = list_conversions(client, headers, cid)[0]
    conv_id = conv["id"]
    assert confirm(client, headers, conv_id).status_code == 200
    prep_resp = prepare_settlement(client, headers, conv_id)
    assert prep_resp.status_code == 200, prep_resp.text
    prep = prep_resp.json()
    settlement_id = prep["settlement_id"]

    tx_hash = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_hash).status_code == 202

    # wrong reward amount in the RewardPaid event -> FAILED + ME_TX_EVENT_MISMATCH
    bad_tx, bad_receipt = settle_envelope(prep, tx_hash, amount=int(ONE_TOKEN) + 1)
    patch_rpc(monkeypatch, latest_block=250, receipts={tx_hash: bad_receipt}, txs={tx_hash: bad_tx})
    summary = reconcile(sessions, settings)
    assert summary["settlement_checked"] == 1 and summary["failed"] == 1 and summary["settled"] == 0
    failed = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert failed["tx_status"] == "FAILED" and failed["error_code"] == "ME_TX_EVENT_MISMATCH"
    assert failed["verified"] is False and failed["conversion_status"] == "FAILED"
    assert failed["receipt_status"] == 1
    detail = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert detail["stats"]["settled_count"] == 0
    # a FAILED settlement is not a committed conversion
    assert detail["stats"]["confirmed_conversions"] == 0

    # wrong contract / wrong sender are rejected too
    retried = prepare_settlement(client, headers, conv_id)
    assert retried.status_code == 200, retried.text
    prep2 = retried.json()
    assert prep2["settlement_id"] == settlement_id and prep2["tx_status"] == "PREPARED"
    tx_hash2 = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_hash2).status_code == 202
    wrong_tx, wrong_receipt = settle_envelope(prep2, tx_hash2)
    wrong_receipt["logs"][0]["address"] = "0x" + "9" * 40
    patch_rpc(monkeypatch, latest_block=250, receipts={tx_hash2: wrong_receipt}, txs={tx_hash2: wrong_tx})
    reconcile(sessions, settings)
    assert code_error(client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()) == "ME_TX_EVENT_MISMATCH"

    # retry with a matching receipt -> SETTLED, conversion SETTLED
    retried2 = prepare_settlement(client, headers, conv_id)
    assert retried2.status_code == 200
    prep3 = retried2.json()
    tx_hash3 = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_hash3).status_code == 202
    good_tx, good_receipt = settle_envelope(prep3, tx_hash3)
    patch_rpc(monkeypatch, latest_block=250, receipts={tx_hash3: good_receipt}, txs={tx_hash3: good_tx})
    summary = reconcile(sessions, settings)
    assert summary["settlement_checked"] == 1 and summary["settled"] == 1 and summary["failed"] == 0
    settled = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert settled["tx_status"] == "SETTLED" and settled["verified"] is True
    assert settled["conversion_status"] == "SETTLED" and settled["confirmed_at"]
    assert settled["block_number"] == 210 and settled["confirmations"] == 250 - 210 + 1

    detail = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert detail["stats"]["settled_count"] == 1
    assert detail["stats"]["settled_amount_chain_units"] == ONE_TOKEN
    summary = client.get(f"/api/v1/acquisition/campaigns/{cid}/summary").json()
    assert summary["on_chain"]["settled_count"] == 1
    assert summary["on_chain"]["settled_amount_chain_units"] == ONE_TOKEN

    settled_retry = prepare_settlement(client, headers, conv_id)
    assert settled_retry.status_code == 409 and code(settled_retry) != ""


def code_error(settlement):
    error = settlement.get("error_code")
    assert error, settlement
    return error


def test_acquisition_verify_wrong_chain(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]

    public_claim(client, token, ref=ref)
    conv_id = list_conversions(client, headers, cid)[0]["id"]
    assert confirm(client, headers, conv_id).status_code == 200
    prep_response = prepare_settlement(client, headers, conv_id)
    assert prep_response.status_code == 200
    prep = prep_response.json()
    settlement_id = prep["settlement_id"]
    tx_hash = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_hash).status_code == 202

    good_tx, good_receipt = settle_envelope(prep, tx_hash)
    patch_rpc(monkeypatch, chain_id=1, latest_block=250, receipts={tx_hash: good_receipt}, txs={tx_hash: good_tx})
    summary = reconcile(sessions, settings)
    assert summary["settlement_checked"] == 1 and summary["settled"] == 0
    unknown = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert unknown["tx_status"] == "UNKNOWN" and unknown["error_code"] == "ME_CHAIN_ID_MISMATCH"
    assert unknown["verified"] is False and unknown["conversion_status"] == "UNKNOWN"

    # RPC unavailable also never becomes success
    patch_rpc(monkeypatch, down=True)
    summary = reconcile(sessions, settings)
    assert summary["settlement_checked"] >= 1
    still_unknown = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert still_unknown["tx_status"] == "UNKNOWN" and still_unknown["verified"] is False

    # once the chain answers with the expected chain id and a valid receipt, the same tx settles
    patch_rpc(monkeypatch, chain_id=400, latest_block=250, receipts={tx_hash: good_receipt}, txs={tx_hash: good_tx})
    summary = reconcile(sessions, settings)
    assert summary["settled"] == 1
    settled = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert settled["tx_status"] == "SETTLED" and settled["conversion_status"] == "SETTLED"


def test_acquisition_budget_unknown_reprepare_preserves_original_tx(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    save_profile(client, headers)
    created = client.post("/api/v1/acquisition/campaigns", headers=fresh(headers), json=campaign_payload())
    assert created.status_code == 201, created.text
    cid = created.json()["id"]
    approved = client.post(f"/api/v1/acquisition/campaigns/{cid}/approve", headers=fresh(headers),
                           json={"expected_version": 1})
    assert approved.status_code == 200, approved.text
    prep = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                       json={"wallet_address": WALLET}).json()
    tx_a = "0x" + secrets.token_hex(32)
    submitted = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                            json={"tx_hash": tx_a})
    assert submitted.status_code == 202, submitted.text

    with sessions.begin() as session:
        row = session.scalar(select(AcquisitionCampaign).where(AcquisitionCampaign.id == UUID(cid)))
        row.budget_tx_submitted_at = now() - timedelta(seconds=600)
    patch_rpc(monkeypatch, down=True)
    reconcile(sessions, settings)
    unknown = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert unknown["budget_tx_status"] == "UNKNOWN" and unknown["budget_tx_hash"] == tx_a

    # Re-preparing archives the old hash instead of discarding it.
    reprepared = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/prepare", headers=headers,
                             json={"wallet_address": WALLET})
    assert reprepared.status_code == 200, reprepared.text
    archived = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert archived["budget_tx_status"] == "NONE" and archived["budget_tx_hash"] is None
    assert archived["budget_prev_tx_hashes"] == [tx_a]

    # A second tx is submitted and reverts, while the original tx actually created the campaign.
    tx_b = "0x" + secrets.token_hex(32)
    submitted_b = client.post(f"/api/v1/acquisition/campaigns/{cid}/chain/submit", headers=fresh(headers),
                              json={"tx_hash": tx_b})
    assert submitted_b.status_code == 202, submitted_b.text
    old_tx, old_receipt = budget_envelope(prep, tx_a, block=190)
    bad_tx, bad_receipt = budget_envelope(reprepared.json(), tx_b, block=191, receipt_status=0)
    patch_rpc(monkeypatch, latest_block=220, receipts={tx_a: old_receipt, tx_b: bad_receipt},
              txs={tx_a: old_tx, tx_b: bad_tx})
    summary = reconcile(sessions, settings)
    assert summary["budget_checked"] == 1
    confirmed = client.get(f"/api/v1/acquisition/campaigns/{cid}").json()
    assert confirmed["budget_tx_status"] == "CONFIRMED"
    assert confirmed["budget_tx_hash"] == tx_a and confirmed["budget_tx_error_code"] is None
    assert tx_a not in confirmed["budget_prev_tx_hashes"]
    activated = client.post(f"/api/v1/acquisition/campaigns/{cid}/activate", headers=fresh(headers))
    assert activated.status_code == 200, activated.text


def test_acquisition_settlement_unknown_reprepare_preserves_original_tx(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]
    public_claim(client, token, ref=ref)
    conv_id = list_conversions(client, headers, cid)[0]["id"]
    assert confirm(client, headers, conv_id).status_code == 200
    prep_resp = prepare_settlement(client, headers, conv_id)
    assert prep_resp.status_code == 200, prep_resp.text
    prep = prep_resp.json()
    assert prep["campaign_id"] == cid
    settlement_id = prep["settlement_id"]
    tx_a = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_a).status_code == 202

    patch_rpc(monkeypatch, down=True)
    reconcile(sessions, settings)
    unknown = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert unknown["tx_status"] == "UNKNOWN" and unknown["tx_hash"] == tx_a

    retried = prepare_settlement(client, headers, conv_id)
    assert retried.status_code == 200, retried.text
    retry_prep = retried.json()
    assert retry_prep["settlement_id"] == settlement_id
    archived = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert archived["tx_status"] == "PREPARED" and archived["tx_hash"] is None
    assert archived["prev_tx_hashes"] == [tx_a]

    tx_b = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_b).status_code == 202
    old_tx, old_receipt = settle_envelope(prep, tx_a, block=210)
    bad_tx, bad_receipt = settle_envelope(retry_prep, tx_b, block=211, receipt_status=0)
    patch_rpc(monkeypatch, latest_block=250, receipts={tx_a: old_receipt, tx_b: bad_receipt},
              txs={tx_a: old_tx, tx_b: bad_tx})
    summary = reconcile(sessions, settings)
    assert summary["settled"] == 1 and summary["failed"] == 0
    settled = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert settled["tx_status"] == "SETTLED" and settled["tx_hash"] == tx_a
    assert settled["verified"] is True and settled["conversion_status"] == "SETTLED"
    assert tx_a not in settled["prev_tx_hashes"]


def test_acquisition_worker_skips_stale_settlement_snapshot_after_concurrent_retry(acq, monkeypatch):
    sessions, settings, client = acq
    headers = owner(client)
    boot = bootstrap_active(acq, headers, monkeypatch)
    cid, token, ref = boot["campaign_id"], boot["token"], boot["link"]["referral_code"]
    public_claim(client, token, ref=ref)
    conv_id = list_conversions(client, headers, cid)[0]["id"]
    assert confirm(client, headers, conv_id).status_code == 200
    prep = prepare_settlement(client, headers, conv_id).json()
    settlement_id = prep["settlement_id"]
    tx_a = "0x" + secrets.token_hex(32)
    assert submit_settlement(client, headers, settlement_id, tx_a).status_code == 202
    patch_rpc(monkeypatch, down=True)
    reconcile(sessions, settings)
    assert client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()["tx_status"] == "UNKNOWN"

    # While the worker is checking old tx A, the merchant re-prepares and submits tx B.
    tx_b = "0x" + secrets.token_hex(32)
    old_tx, old_receipt = settle_envelope(prep, tx_a, block=210)
    patch_rpc(monkeypatch, latest_block=250, receipts={tx_a: old_receipt}, txs={tx_a: old_tx})
    plain_receipt = chain.fetch_receipt
    triggered = False

    def racing_receipt(settings_arg, tx_hash):
        nonlocal triggered
        if not triggered:
            triggered = True
            retried = prepare_settlement(client, headers, conv_id)
            assert retried.status_code == 200, retried.text
            submitted = submit_settlement(client, headers, settlement_id, tx_b)
            assert submitted.status_code == 202, submitted.text
        return plain_receipt(settings_arg, tx_hash)

    monkeypatch.setattr(chain, "fetch_receipt", racing_receipt)
    summary = reconcile(sessions, settings)
    assert triggered and summary["settlement_checked"] == 1
    assert summary["settled"] == 0 and summary["skipped"] == 1
    current = client.get(f"/api/v1/acquisition/settlements/{settlement_id}").json()
    assert current["tx_status"] == "PENDING" and current["tx_hash"] == tx_b
    assert current["prev_tx_hashes"] == [tx_a] and current["conversion_status"] == "SETTLEMENT_PENDING"


def test_acquisition_owner_only_and_tenant_scope(acq):
    sessions, _, client = acq
    headers = owner(client)
    save_profile(client, headers)
    created = client.post("/api/v1/acquisition/campaigns", headers=fresh(headers), json=campaign_payload()).json()
    cid = created["id"]

    # anonymous access is rejected
    anon = TestClient(client.app)
    assert anon.get("/api/v1/acquisition/profile").status_code == 401
    assert anon.post("/api/v1/acquisition/campaigns", json=campaign_payload()).status_code == 401
    assert anon.get(f"/api/v1/acquisition/campaigns/{cid}").status_code == 401

    # admin is read-only: blocked from merchant endpoints, can read diagnostics
    admin_headers = admin(client)
    assert client.get("/api/v1/acquisition/profile").status_code == 403
    assert client.post(f"/api/v1/acquisition/campaigns/{cid}/approve", headers={**admin_headers, "Idempotency-Key": str(uuid4())},
                       json={"expected_version": 1}).status_code == 403
    status_response = client.get("/api/v1/admin/acquisition-status")
    assert status_response.status_code == 200, status_response.text
    status = status_response.json()
    assert status["acquisition_enabled"] is True and status["chain_id"] == 400
    assert status["contract_configured"] is True and status["rpc_configured"] is True
    assert set(status["settlements"]) == {"PREPARED", "PENDING", "SETTLED", "FAILED", "UNKNOWN"}
    assert "127.0.0.1" not in str(status) and "secret" not in status_response.text.lower()

    # second tenant/owner cannot see or touch the first tenant's campaigns
    with sessions.begin() as session:
        tenant = Tenant(name="隔离商家", status="ACTIVE")
        user = User(login_name="owner2-" + uuid4().hex[:8], display_name="二店店长",
                    password_hash=hash_password("owner2-pass"), system_role="NONE", status="ACTIVE",
                    password_changed_at=now())
        session.add_all([tenant, user])
        session.flush()
        store = Store(tenant_id=tenant.id, name="隔离门店", timezone="Asia/Shanghai", status="ACTIVE")
        session.add(store)
        session.flush()
        member = Membership(user_id=user.id, tenant_id=tenant.id, store_id=store.id, role="OWNER", status="ACTIVE")
        session.add(member)
        session.flush()
        login_name = user.login_name

    other = TestClient(client.app)
    login = other.post("/api/v1/auth/login", headers={"Origin": "http://testserver"},
                       json={"login_name": login_name, "password": "owner2-pass"})
    assert login.status_code == 200, login.text
    other_headers = {"Origin": "http://testserver", "X-CSRF-Token": login.json()["csrf_token"]}

    assert other.get("/api/v1/acquisition/profile").json()["profile"] is None
    assert other.get("/api/v1/acquisition/campaigns").json()["items"] == []
    hidden = other.get(f"/api/v1/acquisition/campaigns/{cid}")
    assert hidden.status_code == 404 and code(hidden) == "CAMPAIGN_NOT_FOUND"
    hidden_approve = other.post(f"/api/v1/acquisition/campaigns/{cid}/approve",
                                headers={**other_headers, "Idempotency-Key": str(uuid4())},
                                json={"expected_version": 1})
    assert hidden_approve.status_code == 404 and code(hidden_approve) == "CAMPAIGN_NOT_FOUND"
    hidden_confirm = other.post(f"/api/v1/acquisition/conversions/{uuid4()}/confirm",
                                headers={**other_headers, "Idempotency-Key": str(uuid4())})
    assert hidden_confirm.status_code == 404 and code(hidden_confirm) == "CONVERSION_NOT_FOUND"
    other.close()

    # owner cannot read admin diagnostics
    owner(client)
    assert client.get("/api/v1/admin/acquisition-status").status_code == 403
