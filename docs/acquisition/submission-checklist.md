# Harbor Hackathon 2026 — Submission Checklist

Deadline: **2026-12-21 15:59 UTC = 23:59 Beijing time**. Track: 1 · On-chain Finance & Transactions.

## A. Engineering deliverables (done in repo)

| Item | Status | Evidence |
|---|---|---|
| Foundry contract `CampaignRewardVault` + 29 tests | ✅ | `contracts/`, `forge test` |
| Local Anvil smoke: deploy → createCampaign → settle → withdrawRemainder | ✅ | session log; artifact in `docs/acquisition/evidence/` |
| Full-stack real-chain dry run (uvicorn + worker + PG + built SPA + Anvil chain 400): 34/34 checks incl. worker receipt/event verification and public claim → settle | ✅ | `scripts/local_anvil_full_flow_smoke.py`, `docs/acquisition/evidence/local-fullstack-anvil-flow.md` |
| Real-browser walkthrough of merchant workspace + anonymous public page (rendered AX text; built-in browser viewport is 0×0 so no screenshots) | ✅ | `docs/acquisition/evidence/local-fullstack-anvil-flow.md §3` |
| Desktop + mobile screenshots via real headless Chrome against the local full stack (login → acquisition workspace → public page before/after claim) | ✅ | `docs/acquisition/evidence/screenshots/` (9 PNG + README) |
| Silent 35 s local walkthrough screen recording (real login typing → workspace scroll → mobile public page claim), H.264, no audio — local stack only, not the final narrated demo | ✅ | `docs/acquisition/evidence/local-stack-walkthrough.mp4` + `.md` |
| Backend module (7 tables, migrations `0014` + `0015` tx history, service, routes, chain verifier, locked worker reconcile) | ✅ | `backend/app/acquisition/`, `backend/alembic/versions/0015_acquisition_tx_history.py` |
| Backend e2e tests 14 + chain pure unit tests 19 (33 total), migrations 12, ruff clean | ✅ | `backend/tests/test_acquisition_chain.py`, `test_acquisition.py`, `test_migrations.py` |
| Acquisition backend tests + migration tests on local PostgreSQL (Windows) | ✅ | 33/33 acquisition tests (14 e2e + 19 unit) and 12/12 migration tests pass; pre-existing Linux-only tests elsewhere not rerun |
| Contract fmt clean, runtime size 3,228 B (well within EIP-170 margin) | ✅ | `forge fmt --check`, `forge build --sizes` |
| Merged to default branch `main` + annotated tag `submission-20261221` | ✅ | `git log --oneline main`, `git tag -l` |
| Frontend workspace (7 sections), public page `/c/{token}`, EIP-1193 wallet flow, QR | ✅ | `frontend/src/`, commit `a685bd5` |
| Frontend build + 35 tests (8 acquisition) | ✅ | `npm run build`, `npm test` |
| Design docs updated (architecture ADR-10/11/12, routes, error codes, testnet facts) | ✅ | `docs/01-架构设计.md`, `docs/04-任务分解与里程碑.md` |
| ME testnet facts evidence (RPC chain 400, `eth_sendTransaction` / `eth_signTransaction` / `eth_sign` unavailable, prefunded accounts not usable, faucet blocker, official docs: symbol `MEC`) | ✅ | `zaozhanggui/docs/acquisition/evidence/me-network-facts.md` |
| Read-only probe of real ME testnet RPC through backend `chain.py` (chain id 400, block growth, gas price, latest block, missing-tx handling, explorer URL) — no transactions sent | ✅ | `scripts/me_testnet_readonly_probe.py`, `docs/acquisition/evidence/me-testnet-readonly-probe.json` |
| Secret audit of tracked files + full commit history (no private key / wallet file / `.env` / RPC credential / customer PII) | ✅ | `docs/acquisition/evidence/secret-audit.md` |
| English submission description | ✅ | `zaozhanggui/docs/acquisition/harbor-submission.md` |
| Demo script | ✅ | `zaozhanggui/docs/acquisition/demo-script.md` |

## B. Manual steps still required (blocked on faucet / user action)

1. **Get testnet MEC** — open `https://www.mec.me/en-US/faucet` in a browser, complete Turnstile + email (official docs also list joining the community Discord or contacting the dev team), request funds for:
   - deployer `0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5` (contract deployment gas)
   - merchant `0x49e4aD879F400B112a4A904799be96024E174683` (budget `value` + gas)
   - optionally promoter `0x2Ab2B4e342B59beDD90204c1294B9f47AbB560cD` (not required; payout arrives from vault)
   - **Faucet rules (2026-12-18): 2 MEC per address per day (UTC reset).** Gas is negligible (gasPrice 7 wei), so one claim to the merchant is enough when the demo campaign budget is ≤ 1 MEC — create it with e.g. reward `0.1 MEC` × `5` conversions or `1 MEC` × `1`. Do not use the smoke-test default `1 MEC × 5 = 5 MEC` on the first live demo; it would take multiple days/addresses.
2. **Deploy contract** — `cd contracts; forge script script/Deploy.s.sol --rpc-url http://118.175.0.249:8545 --private-key "<deployer key>" --sender 0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5 --broadcast`（Foundry 1.7+ 需显式 `--sender` 与 `--private-key`，仅设 `$env:PRIVATE_KEY` 会报 default sender 错误）。Record contract address + tx hash into `docs/acquisition/evidence/me-network-facts.md` and fill `ME_REWARD_CONTRACT_ADDRESS`.
3. **Deploy / host the app** (choose one): Docker image on a VPS / ModelScope / Render, with env from `harbor-submission.md §3` and `ACQUISITION_ENABLED=true`. Verify `/health/ready` returns 200 and `/api/v1/acquisition/chain-config` shows `enabled: true, chain_id: 400, contract_address: 0x…`.
4. **Run the full flow in a browser with an EIP-1193 wallet** (MetaMask etc.): approve → link → claim on phone → confirm conversion → budget tx CONFIRMED → activate → settlement SETTLED. Archive screenshots + tx hashes in `docs/acquisition/evidence/`.
5. **Record the demo video** (3–5 min) following `demo-script.md`; upload (YouTube/Loom/Bilibili unlisted) and put the link in the submission form.
6. **Publish repo access** — make the repository public or grant reviewers read access; create tag `submission-20261221`; confirm `.env`, `wallets.json`, `.local-*` are not tracked.
7. **Fill the submission form** with: project name, track 1, repo link + `base_commit` `8a9c671` + `head_commit` (tag), demo video link, live demo URL (or local run instructions), brief description (reuse `harbor-submission.md §1`).
8. **Optional polish if time allows** — short GIF/screenshot of the public page and the confirmed settlement in the final reply / submission page; English subtitles on the video.

## C. Scoring self-check (100)

| Criterion | Pts | Where we stand |
|---|---|---|
| Technical implementation (30) | 30 | Contract 29 tests, backend 14 e2e + 19 unit + 12 migration tests, frontend build + 35 tests, locked worker reconciliation with tx-history retries — full code complete; live testnet tx pending faucet |
| ME application (25) | 25 | Real chain 400 RPC, contract escrow + payout, receipt/event verification, explorer links, wallet chain switch/add, configurable network & currency; live deployment address pending |
| Product value (20) | 20 | Real merchant acquisition loop (draft → approve → share → redeem → pay promoter); two-column off-chain vs on-chain dashboard; no CNY↔token confusion |
| Innovation (15) | 15 | Agent-drafted campaign with human-approved hash, privacy-first anonymous attribution, server-verified on-chain payout, failure-state machine (PENDING/UNKNOWN/FAILED) |
| UX (10) | 10 | Mobile-first public page, QR download, guided 7-section workspace, wrong-network guidance, inline error messages in Chinese |

The only scoring gap left is the **live on-chain evidence on ME testnet** (items B1–B4); everything else is ready.