# ZaoZhangGui (灶掌柜) · Restaurant Operations Workbench + Acquisition Agent

> **MetaEarth Hackathon 2026 · HARBOR — Track 1: On-chain Finance & Transactions**
> Reviews start here → **[`SUBMISSION.md`](SUBMISSION.md)** (one-page English submission index: description, final commit/tag, run steps, demo video, live ME testnet records, evidence map).
> 中文说明见 [`README.zh-CN.md`](README.zh-CN.md)。

ZaoZhangGui is a multi-platform operations workbench for small restaurants (store analytics, package costing, business review, content studio, AI customer service). For Harbor Hackathon 2026 we added the **Acquisition Agent**: a closed loop from an AI-drafted marketing campaign to **verifiable on-chain reward escrow and per-conversion settlement on Meta Earth Network**, with a backend verifier as the single source of truth.

---

## 1. Harbor Hackathon 2026 at a glance

| Item | Value |
|---|---|
| Track | 1 — On-chain Finance & Transactions |
| Hackathon feature | Acquisition Agent + `CampaignRewardVault` reward escrow / settlement on ME Network |
| Baseline commit (before the feature) | `8a9c671` |
| Submission commit | annotated tag `submission-20261221` on `main` (`git show --no-patch submission-20261221`) |
| Network | ME Network Testnet — EVM chain id `400` (`0x190`), native currency `MEC` |
| EVM RPC | `http://118.175.0.249:8545` |
| `CampaignRewardVault` contract | `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a` (runtime 3,228 B) |
| Live transactions | deploy `0xf6153410…0e372`, `createCampaign` `0xc76addca…b07a`, `settle` `0x9cbeac17…1c2`, MetaMask `createCampaign` `0x90769b2f…4d21`, MetaMask `settle` `0x7b890cf7…ecd8` — all `status=0x1`, verifiable on `https://www.explorer-testnet.me/tx/<hash>` |
| English project summary (PDF) | [`docs/acquisition/zaozhanggui-harbor-submission-en.pdf`](docs/acquisition/zaozhanggui-harbor-submission-en.pdf) (4 pages) |
| Full English description | [`docs/acquisition/harbor-submission.md`](docs/acquisition/harbor-submission.md) |
| Demo video | [`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`](docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4) — 4:56, 1080p, English narration + burned-in English subtitles, 18 shots (also attached to the GitHub Release below) |
| Tests | 29 Foundry · 33 backend acquisition (14 e2e + 19 chain unit) · 12 migration · 43 frontend · live ME testnet full flow 34/34 checks |
| Release archive | GitHub Release [`submission-20261221`](https://github.com/wqbcs/zaozhanggui-acquisition-agent/releases/tag/submission-20261221) — permanent download links for `zaozhanggui-harbor-submission-20261218.zip` (generated with `git archive` from the tag), the English PDF and the demo video |
| Experience path | Reproducible local run (below and `harbor-submission.md §3`); the app is not permanently hosted |

---

## 2. What the Acquisition Agent does

1. **Campaign draft** — the merchant fills a store profile; the configured LLM planner drafts a structured campaign (offer, audience, copy, steps, metrics, assumptions, risks), falling back to a deterministic template with explicit missing fields / assumptions / risks when no model is configured.
2. **Human approval by content hash** — the merchant reviews and edits the draft, then approves the exact version (`expected_version` + `approved_content_hash`); any later edit revokes approval and bumps the version.
3. **Anonymous public page `/c/{token}`** — mobile-first, no login, zero PII; one claim per campaign; referral codes attribute claims to a promoter or the merchant's own QR; the public token is never stored in plaintext.
4. **Merchant confirms real conversions** — each claim appears in the merchant's list; confirming freezes `conversion_hash = keccak(campaign_key, conversion_id, promoter)` and the reward snapshot; rejection requires a reason.
5. **On-chain escrow and settlement on ME Network**
   - The merchant's browser wallet (EIP-1193 / MetaMask) calls `createCampaign(campaignId, rewardPerConversion, maxConversions, expiresAt)` with `value = rewardPerConversion × maxConversions` in native MEC.
   - For each confirmed conversion the backend prepares `settle(campaignKey, conversionHash, promoter)` calldata; the merchant signs it; the contract pays the promoter once per `conversionHash` and emits `RewardPaid`.
   - A background worker polls the ME EVM RPC, fetches the transaction, receipt and logs, and only marks a budget `CONFIRMED` or a settlement `SETTLED` after verifying chain id, contract address, function selector, event topics, decoded fields (campaign key, conversion hash, promoter, amount) and confirmations. Reverts and mismatches become `FAILED` with explicit error codes; missing receipts stay `UNKNOWN` and are re-verified. Superseded transaction hashes are preserved in `acquisition_tx_history` (`0015`).
   - After a campaign closes or expires the merchant can reclaim unspent budget (`withdrawRemainder`).
6. **Two-column dashboard** — off-chain activity metrics (views, claims, conversions, channel attribution) are shown separately from on-chain verified facts; CNY marketing budget and testnet MEC reward budget are never converted into each other.

### Why ME Network, and how deep the integration goes

| ME capability used | Where |
|---|---|
| EVM chain 400 + native MEC as the settlement asset (`CampaignRewardVault` escrow + per-conversion payout) | `contracts/src/CampaignRewardVault.sol`, `frontend/src/acquisition.ts` |
| Browser EIP-1193 wallet: connect, add/switch ME testnet, send exact backend-prepared calldata | `frontend/src/pages/AcquisitionPage.tsx`, `frontend/src/acquisition.ts` |
| Server-side read-only JSON-RPC client (no credentials in the browser) | `backend/app/acquisition/chain.py` |
| Receipt + log verification as the only source of truth (chain id, selector, topics, decoded event fields, confirmations) | `backend/app/acquisition/chain.py`, `worker.reconcile_acquisition` |
| ME explorer deep links | `ME_EXPLORER_TX_BASE_URL` |
| Real deployed contract + real transactions (including a real MetaMask 13.61.1 extension signing flow) on ME testnet | records in [`SUBMISSION.md §5`](SUBMISSION.md) |

**Honest scope note:** the hackathon build uses the EVM settlement layer of ME Network (chain 400, native MEC, EIP-1193 wallets, JSON-RPC verification). It does **not** yet integrate ME ID / DID, the `meta-earth-js-sdk`, ME Pass, Hub modules, Rollapp, or MRC-20/721 tokens — those are the natural next step for merchant identity attestation and credit credentials, and are explicitly not claimed as delivered.

---

## 3. Architecture

```mermaid
flowchart LR
    subgraph Browser
        M[Merchant workspace<br/>AcquisitionPage]
        P[Public page /c/token<br/>anonymous, mobile-first]
        W[EIP-1193 wallet]
    end
    subgraph FastAPI
        API[/api/v1/acquisition/*/]
        PUB[/public/campaigns/*/]
        SVC[acquisition.service<br/>state machine, idempotency]
        CH[acquisition.chain<br/>read-only RPC + verification]
    end
    WK[Background worker<br/>15s tick reconcile]
    DB[(PostgreSQL 15)]
    RPC[ME EVM RPC :400]
    C[CampaignRewardVault]
    M --> API
    M --> W
    P --> PUB
    API --> SVC
    PUB --> SVC
    SVC --> DB
    SVC --> CH
    CH --> RPC --> C
    WK --> DB
    WK --> CH
    W -->|eth_sendTransaction| C
```

- **Contract** (`contracts/`): Solidity 0.8.24, Foundry. No admin privileges: `createCampaign` / `settle` / `closeCampaign` / `withdrawRemainder` are authorized by the campaign merchant only; per-conversion idempotency; reentrancy guard + CEI; custom errors. 29 tests (unit, fuzz/invariant, reentrancy).
- **Backend** (`backend/app/acquisition/`): 7 tenant-scoped tables (`0014`) + tx history (`0015`), service state machines, strict DTOs, CSRF + idempotency keys, audit log, rate limits on public writes.
- **Frontend** (`frontend/src/pages/AcquisitionPage.tsx`, `PublicCampaignPage.tsx`, `acquisition.ts`): seven-section merchant workspace, QR download, mobile-first public claim page, wrong-network guidance.
- **Privacy**: zero PII for visitors (no name, phone, IP or full user-agent stored); anonymous cookie is HttpOnly, SameSite=Lax and path-scoped to one campaign; claim uniqueness on `(campaign_id, claim_hash)`; backend never holds merchant or promoter private keys.

---

## 4. Run it locally

### Option A — single container (Docker Compose, port 7860)

```powershell
Copy-Item .env.example .env   # set SESSION_SECRET (>=32 chars), POSTGRES_PASSWORD (>=16 chars)
docker compose up --build -d
# open http://localhost:7860
```

### Option B — manual stack (what the live ME testnet + MetaMask run used)

1. Start PostgreSQL 15 (e.g. local port `55432`), create an empty database, set `DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55432/zzg_demo`.
2. Copy `.env.example` to `.env`; set `APP_ENV=development`, `APP_PUBLIC_ORIGIN=http://127.0.0.1:7891`, `SESSION_SECRET`, `ACQUISITION_ENABLED=true`, `ME_EVM_CHAIN_ID=400`, `ME_REWARD_CONTRACT_ADDRESS=0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`, `ME_EVM_RPC_URL=http://118.175.0.249:8545` (all acquisition variables are pre-filled in `.env.example`).
3. `cd frontend && npm ci && npm run build`
4. `cd backend && alembic upgrade head`, then run `uvicorn app.main:app --host 127.0.0.1 --port 7891` and `python -m app.worker`.
5. Open `http://127.0.0.1:7891`, log in with the local demo account `owner / owner123`, and open **获客 Agent** (Acquisition Agent) in the left navigation.

Public claim pages live at `/c/{token}`. For MetaMask `wallet_addEthereumChain`, the RPC must be HTTPS: the local demo used a loopback self-signed HTTPS reverse proxy; a public deployment should provide a proper HTTPS RPC endpoint. Full manual steps and the Docker Compose variant are in [`docs/acquisition/harbor-submission.md §3`](docs/acquisition/harbor-submission.md).

---

## 5. Verify

```powershell
# Contracts
cd contracts && forge test && forge fmt --check && forge build --sizes   # 29 passed, runtime 3,228 B

# Backend
cd backend && pytest -q tests/test_acquisition_chain.py                    # 19 passed (pure unit)
pytest -q tests/test_acquisition.py                                        # 14 passed (needs TEST_DATABASE_URL)
pytest -q tests/test_migrations.py                                         # 12 passed (needs TEST_DATABASE_URL)

# Frontend
cd frontend && npm test && npm run build                                   # 43 passed, build ok

# Reproducible full-stack real-chain flow (local Anvil chain 400 or real ME testnet)
python scripts/local_anvil_full_flow_smoke.py
```

Evidence lives in [`docs/acquisition/evidence/`](docs/acquisition/evidence): `me-network-facts.md`, `me-testnet-live-flow.md`, `metamask-live-flow.md`, full-flow JSON records, real-browser screenshots (`screenshots-me-testnet/`, `screenshots-metamask/`), the narrated English demo video, and `secret-audit.md`.

---

## 6. Repository map

```
zaozhanggui/
├─ SUBMISSION.md                     English submission index (start here)
├─ README.md                         this file (English landing page)
├─ README.zh-CN.md                   Chinese operational manual
├─ contracts/                        Foundry project: CampaignRewardVault + tests + Deploy.s.sol
├─ backend/
│  ├─ app/acquisition/               models, schemas, service, routes, chain verifier, keccak
│  ├─ alembic/versions/0014_acquisition_campaigns.py, 0015_acquisition_tx_history.py
│  └─ tests/test_acquisition.py, test_acquisition_chain.py, test_migrations.py
├─ frontend/src/
│  ├─ acquisition.ts, acquisition.css
│  └─ pages/AcquisitionPage.tsx, PublicCampaignPage.tsx
├─ scripts/local_anvil_full_flow_smoke.py, me_testnet_readonly_probe.py
└─ docs/acquisition/                 English description, PDF, checklist, demo script, evidence/
```

The pre-existing workbench (analytics, package costing, review, content studio, customer service, Douyin OAuth) lives under the same `backend/app` and `frontend/src` trees; its operational manual is in [`README.zh-CN.md`](README.zh-CN.md).

---

## 7. Honest limitations

- All on-chain activity is on **ME Network Testnet**; MEC is a test asset, not real income, and the UI labels test data accordingly.
- The demo video is a narrated evidence walkthrough built from real product screenshots, real testnet transaction hashes and real MetaMask confirmation popups — not a continuous live screen recording.
- The application is not permanently hosted; the canonical experience path is the reproducible local run above. A temporary artifact mirror (video / PDF / source zip) is noted in `SUBMISSION.md`.
- ME integration currently covers the EVM settlement layer only (see the honest scope note in §2); ME identity / distribution layers are future work.
- Docker is not installed on the author's machine, so the single-container `docker compose` build was not executed end to end; all live verification (ME testnet, MetaMask, screenshots, 34/34 smoke) used the manual stack with PostgreSQL 15 and migrations `0014`/`0015` applied.