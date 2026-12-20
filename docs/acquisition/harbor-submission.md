# 灶掌柜 (ZaoZhangGui) · Acquisition Agent with ME Network Reward Settlement

**Harbor Hackathon 2026 submission · Track 1 — On-chain Finance & Transactions**

| Field | Value |
|---|---|
| Project | 灶掌柜 · 实体商家获客 AI 运营 Agent (Acquisition Agent for offline merchants) |
| Team / Captain ME ID | `reset` · `me199vde5f0mhhmtdneamyyla63ju2ca8u0sxfzt5` |
| Track | 1 · 链上金融与交易 (On-chain Finance & Transactions) |
| Track fit | The merchant escrows a reward budget on ME Network, pays one confirmed visit at a time, and gets the unused budget back. The acquisition agent is the business layer that creates the settlement demand. |
| Repository | <https://github.com/wqbcs/zaozhanggui-acquisition-agent> (public), default branch `main` (feature work also on `feature/acquisition-agent-me`) |
| Baseline commit (before this feature) | `8a9c671` |
| Head commit | Annotated tag `submission-20261221` on `main`, re-pointed to the final submission commit and pushed together with `main` and the feature branch; verify with `git show --no-patch submission-20261221`. A ready-to-upload source archive is produced with `git archive`. |
| English landing page | [`README.md`](../../README.md) (English) · [`README.zh-CN.md`](../../README.zh-CN.md) (Chinese operational manual) |
| English project summary (PDF) | [`zaozhanggui-harbor-submission-en.pdf`](zaozhanggui-harbor-submission-en.pdf) — 4-page formatted submission document (this content plus commit, test and run summary) |

---

## 1. What we built

Small restaurants already use 灶掌柜 as a multi-platform operations workbench (sales analytics, package costing, content studio, AI customer service). **Acquisition Agent** adds the part that was missing: a campaign draft, a merchant approval step, an anonymous claim page, and a smart contract that holds the reward budget and pays confirmed visits.

1. **Store profile → campaign draft** — the merchant enters industry, region, services, brand tone, audience and constraints. The agent generates a structured campaign draft (title, goal, audience, offer, offer conditions, channel copy, execution steps, success metrics, assumptions, risks) using the store's configured LLM planner, and **falls back to a deterministic template** with explicit `missing_fields / assumptions / risks` when no model is configured or the draft fails schema validation. A draft is never treated as approved.
2. **Human approval gate** — the merchant reviews and edits the draft, then explicitly approves the exact version (`expected_version` + `approved_content_hash`). Any edit after approval revokes approval and bumps the version. Active campaigns freeze reward/budget/time fields.
3. **Public acquisition page `/c/{token}`** — a mobile-first anonymous page (no login, zero PII) shows the approved offer, conditions, validity window and privacy notice. Visits and "claim" events are recorded with an anonymous cookie scoped by `Path` to that campaign and hashed identifiers only. Links can carry a referral code per channel (own QR / promoter address).
4. **Merchant confirms real conversions** — each anonymous claim appears in the merchant's conversion list; the merchant confirms (a real in-store redemption) or rejects with a reason. Confirmation freezes a `conversion_hash = keccak(campaign_key, conversion_id, promoter)` and the reward snapshot.
5. **On-chain reward settlement on ME Network (EVM chain id `400`)** —
   - Merchant funds the campaign budget through a browser wallet (EIP-1193) calling `CampaignRewardVault.createCampaign` with `value = rewardPerConversion × maxConversions`.
   - For each confirmed conversion with a promoter, the backend builds the `settle(campaignKey, conversionHash, promoter)` calldata; the merchant signs it in the wallet; the contract pays the promoter and emits `RewardPaid`.
   - **The worker checks the chain itself**: every 15 s it reads the ME EVM RPC, fetches the transaction, receipt and logs, and only marks a settlement `SETTLED` (or a budget `CONFIRMED`) after checking chain id, `to` address, function selector, event topic, campaign key / conversion hash / promoter / amount, and confirmations. Reverts, event mismatches and wrong-chain transactions become `FAILED` with specific error codes; missing receipts become `UNKNOWN` and are checked again later.
   - After a campaign ends, the merchant can reclaim unspent budget (`withdrawRemainder`).
6. **Two-column dashboard** — off-chain activity metrics (views, claims, pending/confirmed/rejected, by-channel attribution) are shown **separately** from on-chain verified settlement facts, each labelled with its source. Marketing budget in CNY and reward budget in testnet native units are displayed side by side and never converted into each other.

### ME Network integration depth

| Capability | Where |
|---|---|
| Chain id check & wrong-network guard | `me_evm_chain_id`, `chain.py`, `switchWalletChain()` in frontend |
| Read-only JSON-RPC client (no credentials to browser) | `acquisition/chain.py` (`httpx`, retries, strict timeouts) |
| ABI encoding for `createCampaign` / `settle` | `chain.py` (`SELECTOR_CREATE`, `SELECTOR_SETTLE`), pure Python Keccak-256 |
| Receipt & event verification (topic0, contract, decoded fields) | `check_budget_receipt` / `check_settlement_receipt`, `worker.reconcile_acquisition` |
| Explorer deep links | `ME_EXPLORER_TX_BASE_URL` → `explorer_url` in API responses |
| Wallet flow (connect / switch or add chain / send tx) | `frontend/src/acquisition.ts`, `AcquisitionPage.tsx` |
| Graceful failure states & retries | `PENDING / UNKNOWN / FAILED`, error codes `ME_RPC_UNAVAILABLE`, `ME_TX_NOT_CONFIRMED`, `ME_TX_REVERTED`, `ME_TX_EVENT_MISMATCH`, `ME_CONTRACT_MISMATCH`, `ME_CHAIN_ID_MISMATCH`, `WALLET_ADDRESS_MISMATCH` |
| Feature flag & independent rollout | `ACQUISITION_ENABLED` (default `false`): routes return 503, migration and UI load with the feature off |

**Scope of ME integration (honest):** the hackathon build integrates the EVM settlement layer of ME Network — chain id `400`, native `MEC` as the escrowed reward asset, EIP-1193 wallet (MetaMask) signing of backend-prepared calldata, read-only JSON-RPC receipt/log verification, and ME explorer deep links, with real deployed-contract and real-transaction evidence on ME testnet. It does **not** yet integrate ME ID / DID, the `meta-earth-js-sdk`, ME Pass, Hub modules, a Rollapp, or MRC-20/721 assets; merchant identity attestation and on-chain credit credentials are the planned next layer and are not claimed as delivered.

The contract `CampaignRewardVault` lives in `zaozhanggui/contracts/` (Foundry, Solidity 0.8.24):

- write: `createCampaign`, `settle` (idempotent per `conversionHash`, checks campaign window, remaining budget, promoter address), `closeCampaign`, `withdrawRemainder`
- read: `getCampaign`, `conversionUsed`
- events: `CampaignCreated`, `RewardPaid`, `CampaignClosed`; reentrancy guard + CEI; custom errors
- **29 Foundry tests** (unit + fuzz/invariants + reentrancy) pass locally (`forge test`).

---

## 2. Architecture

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
    WK[Existing worker<br/>15s tick reconcile]
    DB[(PostgreSQL)]
    RPC[ME EVM RPC 400]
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

No new services or processes: the acquisition module is a self-contained package inside the existing FastAPI app (`backend/app/acquisition/{models,schemas,service,routes,chain,keccak}.py`), with Alembic migrations `0014_acquisition_campaigns` (7 tables) and `0015_acquisition_tx_history` (per-row history of superseded budget/settlement tx hashes). The worker reconciles every candidate hash under row locks and skips stale snapshots; the old business logic was not modified. Full design (Chinese, with ADRs, API contract, error codes, state machines): `docs/01-架构设计.md`, `docs/02-泳道图与关键流程.md`, `docs/03-开发规范.md`, `docs/04-任务分解与里程碑.md` in the project folder.

### Data model (7 tables)

`acquisition_profiles`, `acquisition_campaigns`, `acquisition_campaign_versions`, `acquisition_referral_links`, `acquisition_events`, `acquisition_conversions`, `acquisition_settlements` — all tenant/store scoped, all hashes/tx hashes constrained by DB `CHECK`, uuid ids, UTC timestamps.

### Security & privacy highlights

- Zero PII: no name, phone, IP or full user-agent is stored for visitors; anonymous cookie `zzg_anon` is `HttpOnly`, `SameSite=Lax`, path-scoped to the single campaign URL; claim uniqueness on `(campaign_id, claim_hash)`.
- Public token is never stored in plaintext: derived with HMAC-SHA256 over the campaign key and stored as SHA-256 only.
- Backend never holds merchant or promoter private keys; calldata is generated only server-side; the frontend only forwards `{from,to,data,value}` to the wallet and never encodes ABI itself (no `viem` dependency).
- Rate limiting on public writes; strict DTOs (`extra=forbid`); CSRF + idempotency keys for every merchant write; cross-tenant access returns 404; audit log on every state change.
- `is_test_data` marks testnet data; UI shows "ME 测试网资产，非真实收入".

---

## 3. How to run / verify

### Automated checks (all reproducible locally)

| Check | Command | Result (2026-12-20) |
|---|---|---|
| Contract tests | `cd contracts && forge test` (+ `forge fmt --check`, `forge build --sizes`) | 29 passed; fmt clean; runtime size 3,228 B (margin 21,348 B) |
| Backend pure unit tests (ABI selectors/topics, calldata layout, conversion hash, all receipt verdict branches, RPC transport retries/errors) | `cd backend && pytest -q tests/test_acquisition_chain.py` | 19 passed |
| Backend e2e (acquisition) | `cd backend && pytest -q tests/test_acquisition.py` (needs PostgreSQL, `TEST_DATABASE_URL`) | 14 passed |
| Backend migration tests | `cd backend && pytest -q tests/test_migrations.py` (needs PostgreSQL, `TEST_DATABASE_URL`) | 12 passed |
| Lint | `uvx ruff check backend/app/acquisition backend/tests/test_acquisition.py backend/tests/test_acquisition_chain.py` | All checks passed |
| Frontend build | `cd frontend && npm run build` (`tsc -b && vite build`) | passed |
| Frontend tests | `cd frontend && npm test` (`node --test src/*.test.mjs src/lib/*.test.mjs`) | 43 passed (including 9 acquisition helpers) |
| Backend lint | `ruff check backend/app deploy --select F,E9,B` | All checks passed |
| Full-stack real-chain dry run (local Anvil, chain id 400) | `python scripts/local_anvil_full_flow_smoke.py` against uvicorn + worker + PostgreSQL + built SPA | **34 / 34 checks passed** (see below) |
| **Live ME testnet deployment + full flow (2026-12-20)** | Contract deployed on ME testnet chain 400; same script against the real ME RPC | **34 / 34 checks passed**; deploy tx `0xf615…e372`, budget tx `0xc76a…b07a`, settle tx `0x9cbe…b1c2` (`docs/acquisition/evidence/me-testnet-live-flow.md`) |

The acquisition e2e tests create isolated schemas per test and monkeypatch only the read-only RPC calls; they cover: feature flag off, template fallback drafting, approval invalidation after edits, idempotent replay, budget prepare→submit→FAILED→re-prepare→CONFIRMED→activate, UNKNOWN tx preserved across re-prepare and later confirmed from hash history, stale worker snapshot skipped after a concurrent retry, claim/view dedupe and rate limiting, claim before start, settlement unique tx and duplicate 409, receipt/event mismatch → FAILED → retry → SETTLED, wrong-chain → UNKNOWN → RPC outage → recovery → SETTLED, role and cross-tenant isolation.

#### Full-stack real-chain dry run (evidence: `docs/acquisition/evidence/local-fullstack-anvil-flow.md`)

Because the ME testnet faucet requires a manual Turnstile + email step, we additionally ran the **entire product stack for real** on a local Anvil EVM chain configured with `--chain-id 400` and the real `CampaignRewardVault` bytecode: uvicorn serving the built SPA + API, the worker on its 15 s reconcile loop, PostgreSQL migrated to `0015_acquisition_tx_history`, and `cast send` signing the exact `to/data/value` returned by the backend `chain/prepare` and `settlement/prepare` endpoints. The smoke script verified 34 checks end to end: store profile → template draft → create/approve/edit-revoke/re-approve → links → `createCampaign` broadcast → worker receipt + `CampaignCreated` verification → `CONFIRMED` → campaign activation → anonymous public page view/claim (with dedupe) → merchant confirms conversion → `settle` broadcast → worker receipt + `RewardPaid` verification → `SETTLED`, promoter balance `+1 MEC`, `conversionUsed(hash) == true`, duplicate settlement rejected with 409, two-column summary correct, campaign end, admin diagnostics. The merchant workspace and the anonymous `/c/{token}` page were also loaded in a real browser and their rendered states verified. Desktop screenshots, mobile screenshots (390×844) of the public page before and after claiming, a section-by-section set are stored in `docs/acquisition/evidence/screenshots/`, and a 35-second silent screen recording of the same local walkthrough is in `docs/acquisition/evidence/local-stack-walkthrough.mp4` (captured with headless Google Chrome against the same local stack — clearly labelled as local, not ME testnet, and not a substitute for the narrated wallet demo). This is clearly labelled as a **local chain** dry run, not as a ME testnet transaction.

### Artifact downloads (GitHub Release + temporary mirror)

Permanent downloads are attached to GitHub Release [`submission-20261221`](https://github.com/wqbcs/zaozhanggui-acquisition-agent/releases/tag/submission-20261221) on the public repository: `zaozhanggui-harbor-submission-20261218.zip` (generated with `git archive` from the tag), `zaozhanggui-harbor-submission-en.pdf` and `zaozhanggui-harbor-demo-20261220.mp4`.

A temporary Filebin mirror (until **2026-12-26**, convenience copy only — the repository and its Release are canonical and may be newer) is also available:

- **Bin**: `https://filebin.net/zzg-harbor-final-20261220` — demo video (4:56 MP4), project summary PDF, and a source zip. Filebin may show a one-time **Proceed to download** warning in a browser; click it once.
- **Direct video link**: `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4`.

The app itself is **not permanently hosted**. A brief Serveo quick-tunnel preview was verified on 2026-12-20 (public `/health/ready`, chain-config, headless Chrome login/workspace, mobile public page, and browser `eth_chainId` = `0x190` through a public HTTPS RPC bridge), but Serveo's anonymous tunnels expire after 10 minutes, so those URLs were removed; notes are in `docs/acquisition/evidence/public-preview.md`. Use the reproducible local instructions below to experience the full product.

### Run the full product locally

**Option A — single container (Docker Compose, port 7860):**

```powershell
Copy-Item .env.example .env      # fill SESSION_SECRET (>=32 chars), POSTGRES_PASSWORD (>=16 chars)
docker compose up --build -d
```

**Option B — manual local stack (no Docker; what we used for the live testnet + MetaMask run):**

1. Start PostgreSQL 15 (local port e.g. `55432`), create an empty database, and set `DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55432/zzg_demo`.
2. Fill `.env` from `.env.example` with `APP_ENV=development`, `APP_PUBLIC_ORIGIN=http://127.0.0.1:7891`, `SESSION_SECRET`, and the acquisition variables in the next section (`ACQUISITION_ENABLED=true`, `ME_EVM_CHAIN_ID=400`, `ME_REWARD_CONTRACT_ADDRESS=0x67ec…672a`, `ME_EVM_RPC_URL`, `ME_PUBLIC_RPC_URL`).
3. Install and build the frontend: `cd frontend && npm ci && npm run build` (served by FastAPI via `STATIC_FILES_DIR`).
4. Run migrations and start the API + worker from the backend virtualenv:
   `alembic upgrade head` then `uvicorn app.main:app --host 127.0.0.1 --port 7891` and `python -m app.worker`.
5. Check `GET /health/ready` returns `{"status":"ok","database":true,"migration":true,"worker":true}` and `GET /api/v1/acquisition/chain-config` shows `enabled:true, chain_id:400, contract_address:0x67ec…672a`.

Login `owner / owner123` (local demo account) → left nav **获客 Agent** → fill store profile → generate draft → save → review & approve → create links → open `/c/{token}` on a phone or second tab → claim → back in workspace confirm conversion → connect MetaMask (or any EIP-1193 wallet) on ME Network Testnet → sign `createCampaign` → wait for worker `CONFIRMED` → sign `settle` → wait for worker `SETTLED`.
Note: MetaMask rejects HTTP RPC URLs in `wallet_addEthereumChain` (`-32602`); for a local demo, expose the ME RPC over HTTPS (we used a loopback self-signed reverse proxy `https://127.0.0.1:8548` with a test Chromium profile) or provide a proper HTTPS RPC endpoint in production.

### Enable ME Network settlement

Fill `.env` (see `.env.example`) after the contract is deployed:

```dotenv
ACQUISITION_ENABLED=true
ME_NETWORK_NAME=<network display name>
ME_EVM_CHAIN_ID=400
ME_EVM_RPC_URL=http://118.175.0.249:8545
ME_PUBLIC_RPC_URL=<only if a credential-free public RPC may be given to wallets>
ME_EXPLORER_TX_BASE_URL=https://www.explorer-testnet.me/tx
ME_REWARD_CONTRACT_ADDRESS=0x67ecf7bDCa9Fc466b24fb2444696a053a568672a
ME_NATIVE_CURRENCY_NAME=MEC
ME_NATIVE_CURRENCY_SYMBOL=MEC
ME_NATIVE_CURRENCY_DECIMALS=18
ME_TX_CONFIRMATIONS=1
```

Deploy the contract (already deployed on 2026-12-20 at `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`; deploy tx `0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372`, block `5939793`, runtime 3,228 B). Requires a funded deployer key from the ME faucet. Note: the ME Hub faucet requires the Bech32 `me1...` form of the same 20-byte account, not `0x...` (deployer `0x…A6D5` ↔ `me16djr4m3uht3jpvnn5vx33kl7t5230fk4fyqvuj`, merchant `0x…4683` ↔ `me1f8j2mpulgq93z2j2jpren05kqf8pw35rhjgryc`).

```powershell
cd contracts
forge script script/Deploy.s.sol --rpc-url http://118.175.0.249:8545 --private-key "<deployer private key>" --sender 0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5 --broadcast
```

Foundry 1.7+ requires an explicit `--sender`; setting only `$env:PRIVATE_KEY` raises a default-sender error.

---

## 4. Current status, verified facts and honest limitations

**Verified on 2026-12-18** (details and commands: `docs/acquisition/evidence/me-network-facts.md`):

- ME testnet EVM RPC `http://118.175.0.249:8545` is reachable: `eth_chainId = 0x190` (400), `eth_gasPrice = 0x7`.
- `eth_sendTransaction` through the RPC crashes (`-32000 method handler crashed`) even for the pre-funded accounts returned by `eth_accounts`; therefore all transactions must be signed client-side (browser wallet) and broadcast as raw transactions — which is exactly how the product is designed.
- `eth_sendRawTransaction` works (a freshly generated, unfunded key gets the expected `insufficient funds` error).
- The explorer `https://www.explorer-testnet.me` is a single-page app without a public Blockscout-compatible API; verification therefore relies purely on JSON-RPC receipts/logs and the explorer is only used for deep links.
- The faucet (`https://www.mec.me/en-US/faucet`) requires Cloudflare Turnstile plus email verification; we did **not** bypass it.

**Live ME testnet completed on 2026-12-20** (`docs/acquisition/evidence/me-testnet-live-flow.md`):

- User manually claimed MEC via the official Hub faucet using the `me1...` addresses; EVM RPC sees deployer 4 MEC / merchant 6 MEC and Hub REST sees the same balances (same 20-byte account).
- `CampaignRewardVault` deployed at `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a` (deploy tx `0xf615…e372`, status `0x1`, runtime 3,228 B).
- Full product stack (uvicorn + worker + PostgreSQL @0015 + built SPA) pointed at the real ME RPC passed **34 / 34** checks: campaign draft/approval → `createCampaign` tx `0xc76a…b07a` → worker verified receipt + `CampaignCreated` → anonymous claim → confirm conversion → `settle` tx `0x9cbe…b1c2` → worker verified receipt + `RewardPaid` → `SETTLED`; promoter balance `+1 MEC`; `conversionUsed == true`; duplicate settlement `409`.
- 9 real-browser screenshots of the live-testnet workspace and mobile public page: `docs/acquisition/evidence/screenshots-me-testnet/`.

**Live MetaMask EIP-1193 browser-wallet signing completed on 2026-12-20** (`docs/acquisition/evidence/metamask-live-flow.md`):

- In a dedicated Chromium profile with the MetaMask `13.61.1` browser extension (`0x51f9…9846e`), the merchant connected the site, added/switched to ME Network Testnet (chain id 400), and confirmed both `createCampaign` (0.1 MEC) and `settle` transactions in real MetaMask notification popups — no `cast send` proxy signing.
- Budget tx `0x90769b2fd0c36f80c5ea5ee3ee6c0539a6780e49c86ef30bf07b92da1e724d21` (block 5940354, gas 116069, status `0x1`); settlement tx `0x7b890cf7fbf39885dc28425ef2f7db6c02dfa1fe2991270248ce5133a27cecd8` (block 5940382, gas 77955, status `0x1`). Worker verified `CONFIRMED` / `SETTLED`; promoter balance increased by `0.1 MEC` to `1.1 MEC`; `conversionUsed == true`.
- Evidence includes `metamask-full-flow-evidence.json` and 10 screenshots in `docs/acquisition/evidence/screenshots-metamask/` (MetaMask account/network, both confirmation popups, settled workspace, mobile public claim).
- MetaMask rejects HTTP RPC URLs in `wallet_addEthereumChain` (`-32602`), so this local demo pointed the wallet at a loopback self-signed HTTPS reverse proxy (`https://127.0.0.1:8548` → ME testnet RPC) with the test Chromium launched using `--ignore-certificate-errors`. The proxy/certificate and wallet secrets live outside the repository; a public deployment should expose a proper HTTPS RPC endpoint.

**Narrated English demo video produced on 2026-12-20** (`docs/acquisition/evidence/demo-video/`):

- `zaozhanggui-harbor-demo-20261220.mp4` — 1920×1080, 30 fps, H.264/AAC, 295.8 s (4:56), 18 shots, English narration (`en-US-AndrewNeural`) with burned-in English subtitles; companion `.srt` and `.manifest.json` (shot timings, narration, sources).
- Built from real product screenshots, live ME testnet transaction hashes and real MetaMask confirmation popups; it is a narrated evidence walkthrough, **not** a continuous screen recording. It avoids showing any private key, seed phrase or password.

**Limitations / pending (not claimed as done):**

- A temporary **Filebin artifact mirror** (video/PDF/zip, expires 2026-12-26) is an extra convenience copy; permanent downloads of the source zip, English PDF and demo video are attached to the public GitHub Release `submission-20261221`. The app is **not permanently hosted**. A Serveo quick-tunnel preview was verified while alive on 2026-12-20 but anonymous tunnels expire after 10 minutes, so it was withdrawn (`docs/acquisition/evidence/public-preview.md`). Permanent cloud hosting remains pending; the canonical experience path is the reproducible local stack.
- The GitHub repository is public (`https://github.com/wqbcs/zaozhanggui-acquisition-agent`) and `main`, `feature/acquisition-agent-me` and tag `submission-20261221` are synced to the final submission commit; no reviewer access grant is needed. Team name `reset` and Captain ME ID `me199vde5f0mhhmtdneamyyla63ju2ca8u0sxfzt5` are recorded in the English PDF cover, `SUBMISSION.md` and this document. The final submission form and optional permanent app hosting remain manual follow-ups before 2026-12-21 15:59 UTC. Permanent video and artifact downloads are attached to GitHub Release `submission-20261221`.

---

## 5. Repository map (new in this feature)

```
zaozhanggui/
├─ SUBMISSION.md                           top-level English reviewer index (5 submission items + evidence map)
├─ contracts/                              Foundry project (CampaignRewardVault + tests + Deploy.s.sol)
├─ backend/
│  ├─ alembic/versions/0014_acquisition_campaigns.py
│  ├─ alembic/versions/0015_acquisition_tx_history.py
│  ├─ app/acquisition/{models,schemas,service,routes,chain,keccak}.py
│  └─ tests/
│     ├─ test_acquisition.py               (14 e2e tests)
│     └─ test_acquisition_chain.py         (19 pure unit tests: ABI, keccak, receipt verdicts, RPC)
├─ frontend/
│  ├─ src/acquisition.ts                   API client, DTOs, EIP-1193 helpers, pure helpers
│  ├─ src/acquisition.test.mjs             (9 tests)
│  ├─ src/pages/AcquisitionPage.tsx        merchant workspace (7 sections)
│  ├─ src/pages/PublicCampaignPage.tsx     public /c/{token} page
│  └─ src/acquisition.css
├─ scripts/local_anvil_full_flow_smoke.py  reproducible real-HTTP + real-chain dry run (Anvil chain id 400)
├─ scripts/me_testnet_readonly_probe.py   read-only probe of the real ME testnet RPC via backend chain.py
└─ docs/acquisition/
   ├─ harbor-submission.md                 this document
   ├─ zaozhanggui-harbor-submission-en.pdf 4-page English submission PDF
   ├─ demo-script.md                       demo video shot list + produced-video notes
   ├─ submission-checklist.md              submission checklist & manual steps
   └─ evidence/
      ├─ me-network-facts.md               ME testnet facts, official docs notes, faucet `me1...` mapping & live deploy tx
      ├─ public-preview.md               Filebin artifact mirror + expired quick-tunnel preview notes (2026-12-20)
      ├─ me-testnet-readonly-probe.json    real ME RPC read-only probe via backend chain.py (no tx sent)
      ├─ secret-audit.md                  tracked-files + history secret scan results
      ├─ local-fullstack-anvil-flow.md     local Anvil chain-400 full-stack run (34/34 checks)
      ├─ screenshots/                      real-Chrome desktop & mobile UI screenshots (local stack)
      ├─ local-stack-walkthrough.mp4       35 s silent local walkthrough recording (not the final demo)
      ├─ demo-video/                       narrated English demo MP4 (4:56, 1080p) + SRT + manifest
      └─ CampaignRewardVault.artifact.json compiled ABI/bytecode
```