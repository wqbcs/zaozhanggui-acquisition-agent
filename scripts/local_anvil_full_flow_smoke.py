"""Real full-stack, real-chain smoke test against a locally running demo instance.

Stack: uvicorn (built SPA + API) + worker + PostgreSQL + an EVM chain configured as chain id 400.
Works against local Anvil (default) or a real ME testnet deployment via `ACQ_DEMO_*` overrides.
Transactions are signed with the configured merchant key using `cast send` — the same calldata the
browser wallet would receive from the backend `prepare` endpoints.
"""
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx

BASE = os.environ.get("ACQ_DEMO_BASE", "http://127.0.0.1:7891")
API = BASE + "/api/v1"
RPC = os.environ.get("ACQ_DEMO_RPC", "http://127.0.0.1:8546")
CAST = os.environ.get("CAST_BIN", "cast")
CONTRACT = os.environ.get("ACQ_DEMO_CONTRACT", "0x5FbDB2315678afecb367f032d93F642f64180aa3")
CHAIN_LABEL = os.environ.get(
    "ACQ_DEMO_CHAIN_LABEL", "local Anvil EVM, chain id 400 (NOT ME testnet)"
)
EVIDENCE_PATH = os.environ.get(
    "ACQ_DEMO_EVIDENCE_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "local-anvil-flow-evidence.json"),
)
# Anvil default accounts (public test keys, local ephemeral chain only)
MERCHANT_KEY = os.environ.get("ACQ_DEMO_MERCHANT_KEY", "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a")
MERCHANT = os.environ.get("ACQ_DEMO_MERCHANT", "0x3c44cdddb6a900fa2b585dd299e03d12fa4293bc").lower()  # anvil account #2
PROMOTER = os.environ.get("ACQ_DEMO_PROMOTER", "0x70997970c51812dc3a010c7d01b50e0d17dc79c8").lower()  # anvil account #1
ONE_MEC = 10**18
RESULTS = []


def step(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{(' :: ' + detail) if detail else ''}", flush=True)
    return ok


def cast(*args):
    proc = subprocess.run([CAST, *args], check=False, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"cast {' '.join(args[:3])} failed: {proc.stderr.strip()[:400]}")
    return proc.stdout.strip()


def send_tx(to, data, value):
    out = cast("send", "--rpc-url", RPC, "--private-key", MERCHANT_KEY, "--value", str(value),
               "--data", data, "--json", to)
    payload = json.loads(out)
    tx_hash = payload.get("transactionHash") or payload.get("hash")
    if not tx_hash:
        raise RuntimeError(f"unexpected cast send output: {out[:300]}")
    return tx_hash.lower()


def poll(fn, predicate, timeout=75, interval=2.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = fn()
        if predicate(last):
            return last
        time.sleep(interval)
    return last


def main():
    owner = httpx.Client(base_url=BASE, timeout=30.0)
    anon = httpx.Client(base_url=BASE, timeout=30.0)
    try:
        r = owner.get("/health/live")
        step("GET /health/live", r.status_code == 200, r.text)
        r = owner.get("/health/ready")
        step("GET /health/ready (DB + migration head + worker heartbeat)", r.status_code == 200, r.text[:200])
        r = owner.get("/c/" + "A" * 24)
        step("SPA fallback serves /c/{token}", r.status_code == 200 and 'id="root"' in r.text)
        r = owner.get(API + "/acquisition/chain-config")
        cfg = r.json()
        step("GET chain-config", r.status_code == 200 and cfg["enabled"] is True, json.dumps(cfg, ensure_ascii=False))

        r = owner.post(API + "/auth/login", headers={"Origin": BASE},
                       json={"login_name": "owner", "password": "owner123"})
        step("owner login", r.status_code == 200 and r.json().get("role") == "OWNER", r.text[:100])
        csrf = r.json()["csrf_token"]

        def h(extra=None):
            headers = {"Origin": BASE, "X-CSRF-Token": csrf, "Idempotency-Key": str(uuid.uuid4())}
            if extra:
                headers.update(extra)
            return headers

        plain = {"Origin": BASE, "X-CSRF-Token": csrf}

        profile = {
            "industry": "餐饮", "store_name": "灶掌柜演示店（兰州）", "region": "兰州城关区",
            "services": [{"service_id": "svc-1", "name": "双人牛腩套餐", "price_fen": 12800, "rules": "仅堂食", "confirmed": True}],
            "brand_tone": "亲切、实在", "target_audience": "周边上班族", "constraints": ["不夸大优惠", "不承诺虚假折扣"],
        }
        r = owner.put(API + "/acquisition/profile", headers=h(), json=profile)
        step("PUT profile", r.status_code == 200 and r.json()["profile"]["source_status"] == "MERCHANT_INPUT",
             f"model_configured={r.json()['model_status']['configured']}")

        now = datetime.now(UTC)
        r = owner.post(API + "/acquisition/campaigns/generate", headers=h(), json={
            "goal": "提升工作日午市客流", "service_id": "svc-1", "offer_hint": "双人套餐立减20元",
            "marketing_budget_fen": 100000, "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "expires_at": (now + timedelta(days=7)).isoformat(), "channels": ["QR", "PROMOTER"],
        })
        gen = r.json()
        step("POST campaigns/generate (template fallback, no model configured)",
             r.status_code == 200 and gen["generation_mode"] == "TEMPLATE",
             f"mode={gen['generation_mode']} title={gen['draft']['title']} risks={len(gen['risks'])}")

        payload = {
            "title": gen["draft"]["title"], "goal": gen["draft"]["goal"], "audience": gen["draft"]["audience"],
            "offer": {"offer_text": gen["draft"]["offer_text"], "offer_conditions": gen["draft"]["offer_conditions"]},
            "content": {"channel_copies": gen["draft"]["channel_copies"], "execution_steps": gen["draft"]["execution_steps"],
                        "success_metrics": gen["draft"]["success_metrics"], "assumptions": gen["draft"]["assumptions"],
                        "risks": gen["draft"]["risks"]},
            "channels": ["QR", "PROMOTER"], "marketing_budget_fen": 100000,
            "reward_per_conversion_units": str(ONE_MEC), "max_conversions": 5,
            "starts_at": (now - timedelta(minutes=5)).isoformat(), "expires_at": (now + timedelta(days=7)).isoformat(),
        }
        key = str(uuid.uuid4())
        r1 = owner.post(API + "/acquisition/campaigns", headers=h({"Idempotency-Key": key}), json=payload)
        r2 = owner.post(API + "/acquisition/campaigns", headers=h({"Idempotency-Key": key}), json=payload)
        created = r1.json()
        cid = created["id"]
        step("POST campaigns (201) + idempotent replay returns same campaign",
             r1.status_code == 201 and r2.status_code == 201 and r1.json()["id"] == r2.json()["id"] and created["status"] == "DRAFT",
             f"id={cid} version={created['version']} budget_units={created['budget_chain_units']}")

        r = owner.post(f"{API}/acquisition/campaigns/{cid}/approve", headers=h(), json={"expected_version": 1})
        step("POST approve v1", r.status_code == 200 and r.json()["status"] == "APPROVED",
             f"hash={(r.json().get('approved_content_hash') or '')[:18]}…")
        edited = dict(payload, expected_version=1, title=payload["title"] + "（改）")
        r = owner.put(f"{API}/acquisition/campaigns/{cid}", headers=h(), json=edited)
        step("PUT edit after approval revokes approval & bumps version",
             r.status_code == 200 and r.json()["status"] == "DRAFT" and r.json()["version"] == 2,
             f"status={r.json().get('status')} v={r.json().get('version')}")
        r = owner.post(f"{API}/acquisition/campaigns/{cid}/approve", headers=h(), json={"expected_version": 2})
        step("POST approve v2", r.status_code == 200 and r.json()["status"] == "APPROVED")

        r = owner.post(f"{API}/acquisition/campaigns/{cid}/links", headers=h(), json={"channel_label": "门店二维码"})
        r.json()
        r = owner.post(f"{API}/acquisition/campaigns/{cid}/links", headers=h(),
                       json={"channel_label": "推广员小王", "promoter_address": PROMOTER})
        promo_link = r.json()
        step("POST links (own QR + promoter with wallet)",
             r.status_code == 201 and promo_link["has_reward"] is True and promo_link["promoter_address"].lower() == PROMOTER,
             f"promoter={promo_link['promoter_address']} referral_code={promo_link['referral_code']}")

        # ----- on-chain: prepare -> sign with merchant key -> submit -> worker verifies via RPC -> activate
        r = owner.post(f"{API}/acquisition/campaigns/{cid}/chain/prepare", headers=plain, json={"wallet_address": MERCHANT})
        prep = r.json()
        step("POST chain/prepare budget", r.status_code == 200,
             json.dumps({k: prep.get(k) for k in ("chain_id", "to", "function", "value", "campaign_key", "expires_at_chain")})[:300])
        budget_tx = send_tx(prep["to"], prep["data"], prep["value"])
        step("broadcast createCampaign on chain (anvil 400, real contract)", True, f"tx={budget_tx}")
        r = owner.post(f"{API}/acquisition/campaigns/{cid}/chain/submit", headers=h(), json={"tx_hash": budget_tx})
        step("POST chain/submit budget tx (202 PENDING)", r.status_code == 202, r.text[:120])

        def campaign_state():
            return owner.get(f"{API}/acquisition/campaigns/{cid}").json()
        campaign = poll(campaign_state, lambda c: c["budget_tx_status"] == "CONFIRMED", timeout=60)
        step("worker reconciles budget tx via RPC -> CONFIRMED",
             campaign["budget_tx_status"] == "CONFIRMED",
             f"status={campaign['budget_tx_status']} error={campaign.get('budget_tx_error_code')} block={campaign.get('budget_confirmed_at')} explorer={campaign.get('budget_explorer_url')}")

        r = owner.post(f"{API}/acquisition/campaigns/{cid}/activate", headers=h())
        activated = r.json()
        step("POST activate campaign", r.status_code == 200 and activated["status"] == "ACTIVE",
             f"public_url={activated.get('public_url')}")
        token = activated["public_url"].rsplit("/c/", 1)[1]
        detail = owner.get(f"{API}/acquisition/campaigns/{cid}").json()
        links = detail.get("links") or []
        share = next((l["share_url"] for l in links if l["promoter_address"]), None)
        ref = promo_link["referral_code"]
        step("link share URLs available once active", bool(share) and f"/c/{token}" in share, share or "")

        # ----- public anonymous page + events
        r = anon.get(f"{API}/acquisition/public/campaigns/{token}?ref={ref}")
        pv = r.json()
        step("GET public campaign (whitelist fields)",
             r.status_code == 200 and pv["campaign"]["title"].endswith("（改）") and pv["attribution"]["referral_code"] == ref,
             f"title={pv['campaign']['title']} store={pv['campaign']['store']['name']} is_test_data={pv['campaign']['is_test_data']}")
        step("public response leaks no internal fields",
             all(k not in json.dumps(pv) for k in ("tenant_id", "store_id", "approved_content_hash", "wallet_address", "promoter_address", "campaign_key")))
        r = anon.post(f"{API}/acquisition/public/campaigns/{token}/events", json={"type": "VIEW", "ref": ref})
        step("POST public VIEW", r.status_code == 200, r.text[:100])
        c1 = anon.post(f"{API}/acquisition/public/campaigns/{token}/events", json={"type": "CLAIM", "ref": ref})
        c2 = anon.post(f"{API}/acquisition/public/campaigns/{token}/events", json={"type": "CLAIM", "ref": ref})
        step("POST public CLAIM once + duplicate dedupe",
             c1.status_code == 200 and c2.status_code == 200 and c1.json().get("claimed") is True,
             f"first={c1.json()} second={c2.json()}")

        # ----- owner conversions
        convs = owner.get(f"{API}/acquisition/campaigns/{cid}/conversions").json()
        step("GET conversions", len(convs) == 1 and convs[0]["status"] == "PENDING",
             f"count={len(convs)} promoter={convs[0]['promoter_address']} channel={convs[0].get('channel_label')}")
        conv = convs[0]
        r = owner.post(f"{API}/acquisition/conversions/{conv['id']}/confirm", headers=h())
        confirmed = r.json()
        step("POST confirm conversion", r.status_code == 200 and confirmed["status"] == "CONFIRMED",
             f"conversion_hash={confirmed.get('conversion_hash')} reward_units={confirmed.get('reward_units')}")
        conv_hash = confirmed["conversion_hash"]

        # ----- settlement: prepare -> sign -> submit -> worker verifies -> SETTLED
        promoter_before = int(cast("balance", PROMOTER, "--rpc-url", RPC))
        r = owner.post(f"{API}/acquisition/conversions/{conv['id']}/settlement/prepare", headers=plain)
        prep_s = r.json()
        step("POST settlement/prepare", r.status_code == 200,
             json.dumps({k: prep_s.get(k) for k in ("settlement_id", "function", "to", "promoter", "to_promoter", "amount_chain_units")})[:300])
        settle_tx = send_tx(prep_s["to"], prep_s["data"], prep_s["value"])
        step("broadcast settle on chain", True, f"tx={settle_tx}")
        r = owner.post(f"{API}/acquisition/settlements/{prep_s['settlement_id']}/submit", headers=h(), json={"tx_hash": settle_tx})
        step("POST settlements/{id}/submit (202 PENDING)", r.status_code == 202, r.text[:140])

        def settlement_state():
            return owner.get(f"{API}/acquisition/settlements/{prep_s['settlement_id']}").json()
        settled = poll(settlement_state, lambda s: s["tx_status"] in ("SETTLED", "FAILED"), timeout=60)
        step("worker reconciles settle tx via RPC (receipt + RewardPaid event) -> SETTLED",
             settled["tx_status"] == "SETTLED" and settled["receipt_status"] == 1,
             f"tx_status={settled['tx_status']} error={settled.get('error_code')} explorer={settled.get('explorer_url')}")

        promoter_after = int(cast("balance", PROMOTER, "--rpc-url", RPC))
        used = cast("call", "--rpc-url", RPC, CONTRACT, "conversionUsed(bytes32)(bool)", conv_hash)
        step("on-chain: promoter balance +1 MEC and conversionUsed(hash) == true",
             promoter_after - promoter_before == ONE_MEC and used.strip() == "true",
             f"promoter delta={promoter_after - promoter_before} conversionUsed={used.strip()}")
        dup = owner.post(f"{API}/acquisition/conversions/{conv['id']}/settlement/prepare", headers=plain)
        step("second settlement/prepare rejected (already settled)", dup.status_code == 409,
             f"status={dup.status_code} {dup.text[:120]}")

        # ----- summary two columns
        summary = owner.get(f"{API}/acquisition/campaigns/{cid}/summary").json()
        step("GET summary (off-chain vs on-chain sources kept apart)",
             summary["off_chain"]["claims"] == 1 and summary["off_chain"]["confirmed_conversions"] == 1
             and summary["on_chain"]["settled_count"] == 1
             and summary["on_chain"]["settled_amount_chain_units"] == str(ONE_MEC),
             f"views={summary['off_chain']['views']} claims={summary['off_chain']['claims']} confirmed={summary['off_chain']['confirmed_conversions']} settled={summary['on_chain']['settled_count']} settled_amount={summary['on_chain']['settled_amount_chain_units']}")

        # ----- end campaign + remainder can be withdrawn (just check end state)
        if "--keep-active" in sys.argv:
            step("campaign kept ACTIVE for live public-page verification", True, f"token={token}")
        else:
            r = owner.post(f"{API}/acquisition/campaigns/{cid}/end", headers=h())
            step("POST end campaign", r.status_code == 200 and r.json()["status"] == "ENDED", f"ended_at={r.json().get('ended_at')}")

        # ----- admin read-only diagnostic + anonymous denied
        admin = httpx.Client(base_url=BASE, timeout=20.0)
        admin.post(API + "/auth/login", headers={"Origin": BASE}, json={"login_name": "admin", "password": "admin123"})
        r = admin.get(API + "/admin/acquisition-status")
        step("GET admin/acquisition-status (ADMIN read-only)", r.status_code == 200, r.text[:260])
        admin.close()
        r = httpx.get(API + "/acquisition/campaigns", timeout=10.0)
        step("unauthenticated access rejected", r.status_code in (401, 403), f"status={r.status_code}")

        # ----- artifacts for evidence + browser screenshots
        evidence = {
            "captured_at_utc": datetime.now(UTC).isoformat(),
            "chain": {"mode": CHAIN_LABEL, "rpc": RPC, "contract": CONTRACT},
            "campaign_id": cid, "public_token": token, "referral_code": ref,
            "campaign_public_url": activated.get("public_url"), "promo_share_url": share,
            "budget_tx": budget_tx, "settle_tx": settle_tx, "conversion_hash": conv_hash,
            "promoter": PROMOTER, "merchant": MERCHANT,
            "summary_off_chain": summary["off_chain"], "summary_on_chain": summary["on_chain"],
        }
        out_path = EVIDENCE_PATH
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(evidence, fh, ensure_ascii=False, indent=2)
        print(f"evidence json -> {out_path}")
    finally:
        owner.close()
        anon.close()

    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f"\nTOTAL={len(RESULTS)} PASS={len(RESULTS) - len(failed)} FAIL={len(failed)}")
    if failed:
        print("FAILED:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())