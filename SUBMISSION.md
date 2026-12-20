# ZaoZhangGui — Harbor Hackathon 2026 Submission

**Track 1 — On-chain Finance & Transactions**  
**Project:** 灶掌柜 · Acquisition Agent for offline merchants (实体商家获客 AI 运营 Agent)  
**Team / Captain ME ID:** [registered team name] · [captain ME ID from the official registration form] (fill before upload; the PDF cover row and this line carry the same values).

This is the top-level English index for reviewers (start here; the repository landing page [`README.md`](README.md)
gives the product and architecture overview). The full English description is in
[`docs/acquisition/harbor-submission.md`](docs/acquisition/harbor-submission.md), and the
formatted 4-page PDF is [`docs/acquisition/zaozhanggui-harbor-submission-en.pdf`](docs/acquisition/zaozhanggui-harbor-submission-en.pdf).

---

## 1. Project summary

ZaoZhangGui Acquisition Agent gives small restaurants a verifiable customer-acquisition loop:

1. The merchant enters a store profile; the configured LLM planner drafts a structured campaign, or a deterministic template with explicit assumptions/risks is used when no model is configured.
2. The merchant reviews and explicitly approves the exact campaign version (`expected_version` + content hash); later edits revoke approval.
3. Customers claim the offer on a mobile-first anonymous page `/c/{token}` with zero PII and one claim per campaign; referral codes attribute claims to a promoter or the merchant's own QR.
4. The merchant confirms a real in-store conversion (or rejects it with a reason).
5. Reward budget and per-conversion payouts are escrowed and settled on **ME Network (EVM chain id 400)** through the `CampaignRewardVault` contract using a browser EIP-1193 wallet.
6. A backend worker is the source of truth: it polls the ME EVM RPC, fetches receipts/logs, and verifies chain id, contract address, selector, `CampaignCreated`/`RewardPaid` event fields and confirmations before marking a budget `CONFIRMED` or a settlement `SETTLED`. Missing receipts stay `UNKNOWN` and are re-verified; reverts/mismatches become `FAILED` with explicit error codes.

## 2. Repository, commits and local run

- **Repository (public):** <https://github.com/wqbcs/zaozhanggui-acquisition-agent>; default branch `main`; feature branch `feature/acquisition-agent-me` points at the same work.
- **Baseline commit (before the hackathon feature):** `8a9c671` (pre-existing multi-platform restaurant workbench).
- **Submission commit:** annotated tag `submission-20261221` on `main` (verify with `git show --no-patch submission-20261221`); the tag, `main` and the feature branch all point at the final submission commit.
- **Source archive & permanent artifacts:** GitHub Release [`submission-20261221`](https://github.com/wqbcs/zaozhanggui-acquisition-agent/releases/tag/submission-20261221) holds permanent downloads of `zaozhanggui-harbor-submission-20261218.zip` (generated from the tag with `git archive`), the English PDF and the demo video. A temporary Filebin copy (expires 2026-12-26, convenience only, may lag behind the repository) is at
  <https://filebin.net/zzg-harbor-final-20261220>.
- **Quick local run (no Docker):**

```powershell
# 1. PostgreSQL on 127.0.0.1:55432 with an empty database zzg_demo
# 2. Fill .env from .env.example (SESSION_SECRET, DATABASE_URL, APP_PUBLIC_ORIGIN=http://127.0.0.1:7891,
#    ACQUISITION_ENABLED=true, ME_EVM_CHAIN_ID=400, ME_EVM_RPC_URL, ME_PUBLIC_RPC_URL, ME_REWARD_CONTRACT_ADDRESS)
cd frontend && npm ci && npm run build
cd ../backend && alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 7891
python -m app.worker
```

Open <http://127.0.0.1:7891>, log in with the local demo account `owner / owner123`, and open **获客 Agent**. Full Docker Compose and manual instructions (including the HTTPS RPC note for MetaMask) are in
[`docs/acquisition/harbor-submission.md §3`](docs/acquisition/harbor-submission.md).

## 3. Demo video

- **File:** [`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`](docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4) — 4:06 (246.2 s), 1920×1080, 30 fps, H.264/AAC, English TTS narration + burned-in English subtitles, 18 shots. It shows the main features and how to use the product step by step (draft → approve → share → public claim → merchant confirm → wallet signature → verified settlement).
- **Permanent link:** attached to GitHub Release [`submission-20261221`](https://github.com/wqbcs/zaozhanggui-acquisition-agent/releases/tag/submission-20261221) (download `zaozhanggui-harbor-demo-20261220.mp4` from the Assets list).
- **Temporary mirror (expires 2026-12-26):** <https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4> (Filebin asks one click *Proceed to download*).
- **Companion files:** `.srt` subtitles and `.manifest.json` shot list in the same directory.
- **Honest format note:** it is a narrated evidence walkthrough assembled from real product screenshots, real ME testnet transaction hashes and real MetaMask confirmation popups — not a continuous live screen recording. It shows no private key, seed phrase or password.

## 4. How to experience

- The app is **not permanently hosted**; the reproducible local run instructions above (and in `harbor-submission.md §3`) are the canonical experience path.
- Permanent artifact downloads (source zip, English PDF, demo video) are attached to the public GitHub Release [`submission-20261221`](https://github.com/wqbcs/zaozhanggui-acquisition-agent/releases/tag/submission-20261221); a temporary Filebin mirror (expires 2026-12-26) is an extra convenience copy.
- A Serveo quick-tunnel preview worked while alive on 2026-12-20 but anonymous tunnels expire after 10 minutes, so those URLs were withdrawn; notes are in [`docs/acquisition/evidence/public-preview.md`](docs/acquisition/evidence/public-preview.md).

## 5. ME Network execution records (real testnet, chain id 400)

| Item | Value |
|---|---|
| Network / chain id | ME Network Testnet / `400` (`0x190`) |
| EVM RPC | `http://118.175.0.249:8545` |
| `CampaignRewardVault` contract | `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a` |
| Deploy tx | `0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372` (block `5939793`, status `0x1`, runtime 3,228 B) |
| Live full-flow `createCampaign` tx (5 MEC) | `0xc76addca9bfdf74631d38bab0b697a6758b3d68105298db2d81b623e73cab07a` (block `5939818`, status `0x1`) |
| Live full-flow `settle` tx (1 MEC) | `0x9cbeac176f0e8b6b5f9b42bd31cc51750ef48db77ce473ae8afb7ef27d29b1c2` (block `5939824`, status `0x1`) |
| MetaMask EIP-1193 `createCampaign` tx (0.1 MEC) | `0x90769b2fd0c36f80c5ea5ee3ee6c0539a6780e49c86ef30bf07b92da1e724d21` (block `5940354`, status `0x1`) |
| MetaMask EIP-1193 `settle` tx | `0x7b890cf7fbf39885dc28425ef2f7db6c02dfa1fe2991270248ce5133a27cecd8` (block `5940382`, status `0x1`) |
| Explorer | `https://www.explorer-testnet.me/tx/<hash>` |
| Worker verification | both MetaMask transactions reached `CONFIRMED` / `SETTLED`, promoter balance `+0.1 MEC` (to `1.1 MEC`), `conversionUsed == true` |

Detailed evidence: [`docs/acquisition/evidence/me-testnet-live-flow.md`](docs/acquisition/evidence/me-testnet-live-flow.md),
[`metamask-live-flow.md`](docs/acquisition/evidence/metamask-live-flow.md),
[`metamask-full-flow-evidence.json`](docs/acquisition/evidence/metamask-full-flow-evidence.json),
`me-testnet-full-flow-evidence.json`, plus screenshots in `screenshots-me-testnet/` and `screenshots-metamask/`.

## 6. Verification summary (2026-12-20)

| Check | Result |
|---|---|
| Foundry contract tests (`cd contracts && forge test`) | **29 passed**; `forge fmt --check` clean; runtime 3,228 B |
| Backend acquisition tests | **33 passed** (14 e2e + 19 chain unit) |
| Backend migration tests | **12 passed** (includes `0015` upgrade/downgrade) |
| Backend full test suite (Windows) | green (DB-backed suites need `TEST_DATABASE_URL`; Linux-only deployment tests auto-skip outside Linux) |
| Lint (`ruff check backend/app deploy --select F,E9,B`) | clean (All checks passed) |
| Frontend build / tests | `npm run build` passed; **43 tests passed** |
| Live ME testnet full-flow smoke (`scripts/local_anvil_full_flow_smoke.py --keep-active` against real ME RPC) | **34 / 34 checks passed** |
| Live ME testnet RPC re-verification (2026-12-20) | chain id `0x190`, contract code 3,228 B, vault balance 4 MEC, all 5 deploy/budget/settle/MetaMask txs `status=0x1` |

## 7. Evidence map

- `docs/acquisition/harbor-submission.md` — full English submission description.
- `docs/acquisition/zaozhanggui-harbor-submission-en.pdf` — 4-page English project summary PDF.
- `docs/acquisition/submission-checklist.md` — completed items, remaining manual steps, scoring self-check.
- `docs/acquisition/evidence/me-network-facts.md` — ME testnet facts, faucet `me1...` mapping, live deploy/tx notes.
- `docs/acquisition/evidence/screenshots-me-testnet/` (9 PNG) and `screenshots-metamask/` (10 PNG) — real Chrome screenshots.
- `docs/acquisition/evidence/secret-audit.md` — tracked-file and history secret audit (no private keys, seed phrases, `.env`, wallet files or customer PII).
- `contracts/`, `backend/app/acquisition/`, `frontend/src/acquisition.ts`, `frontend/src/pages/AcquisitionPage.tsx`, `frontend/src/pages/PublicCampaignPage.tsx` — the hackathon feature.

## 8. Honest limitations

- All on-chain transactions are on **ME Network Testnet**; MEC is a test asset, not real income, and the UI labels test data accordingly.
- MetaMask requires an HTTPS RPC URL for `wallet_addEthereumChain`; the local demo used a loopback self-signed HTTPS proxy. Production should provide a proper public HTTPS RPC endpoint.
- The app is not permanently hosted; the public artifact mirror and any quick-tunnel preview are temporary. The repository is public, so no reviewer access grant is needed; the final submission form, the registered team name / captain ME ID in the PDF and optional permanent app hosting remain manual follow-ups.
- The demo video is a narrated evidence walkthrough, not continuous screen capture.