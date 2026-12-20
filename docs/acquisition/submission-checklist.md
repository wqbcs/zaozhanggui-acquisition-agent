# Harbor Hackathon 2026 — Submission Checklist

Deadline: **2026-12-21 15:59 UTC = 23:59 Beijing time**. Track: 1 · On-chain Finance & Transactions.

## A. Engineering deliverables (done in repo)

| Item | Status | Evidence |
|---|---|---|
| Foundry contract `CampaignRewardVault` + 29 tests | ✅ | `contracts/`, `forge test` |
| Local Anvil smoke: deploy → createCampaign → settle → withdrawRemainder | ✅ | session log; artifact in `docs/acquisition/evidence/` |
| Full-stack real-chain dry run (uvicorn + worker + PG + built SPA + Anvil chain 400): 34/34 checks incl. worker receipt/event verification and public claim → settle | ✅ | `scripts/local_anvil_full_flow_smoke.py`, `docs/acquisition/evidence/local-fullstack-anvil-flow.md` |
| **Live ME testnet deployment + full flow (chain 400, real MEC): 34/34 checks** | ✅ 2026-12-20 | Contract `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`; deploy tx `0xf615…e372`; budget tx `0xc76a…b07a`; settle tx `0x9cbe…b1c2`; `docs/acquisition/evidence/me-testnet-live-flow.md` + 9 real-testnet screenshots in `screenshots-me-testnet/` |
| **Live MetaMask EIP-1193 wallet extension flow (chain 400, real MEC): site connect → add/switch network → sign `createCampaign` → public claim → confirm conversion → sign `settle` → Worker verified** | ✅ 2026-12-20 | MetaMask 13.61.1 + account `0x51f9…9846e`; budget tx `0x90769b2f…724d21` (block 5940354), settle tx `0x7b890cf7…7cecd8` (block 5940382), both `status=0x1`, promoter `+0.1 MEC`; `docs/acquisition/evidence/metamask-live-flow.md`, `metamask-full-flow-evidence.json`, 10 screenshots in `screenshots-metamask/` |
| Real-browser walkthrough of merchant workspace + anonymous public page (rendered AX text; built-in browser viewport is 0×0 so no screenshots) | ✅ | `docs/acquisition/evidence/local-fullstack-anvil-flow.md §3` |
| Desktop + mobile screenshots via real headless Chrome against the local full stack (login → acquisition workspace → public page before/after claim) | ✅ | `docs/acquisition/evidence/screenshots/` (9 PNG + README) |
| Formal narrated English demo video (4:06, 1080p, H.264/AAC, English TTS narration + burned-in subtitles, 18 shots) built from real product/ME testnet/MetaMask evidence screenshots; companion SRT + shot manifest | ✅ 2026-12-20 | `docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4` (+ `.srt`, `.manifest.json`) — narrated evidence walkthrough, not a continuous screen recording |
| Silent 35 s local walkthrough screen recording (real login typing → workspace scroll → mobile public page claim), H.264, no audio — local stack only, not the final narrated demo | ✅ | `docs/acquisition/evidence/local-stack-walkthrough.mp4` + `.md` |
| Backend module (7 tables, migrations `0014` + `0015` tx history, service, routes, chain verifier, locked worker reconcile) | ✅ | `backend/app/acquisition/`, `backend/alembic/versions/0015_acquisition_tx_history.py` |
| Backend e2e tests 14 + chain pure unit tests 19 (33 total), migrations 12, ruff clean | ✅ | `backend/tests/test_acquisition_chain.py`, `test_acquisition.py`, `test_migrations.py` |
| Acquisition backend tests + migration tests on local PostgreSQL (Windows) | ✅ | 33/33 acquisition tests (14 e2e + 19 unit) and 12/12 migration tests pass; pre-existing Linux-only tests elsewhere not rerun |
| Contract fmt clean, runtime size 3,228 B (well within EIP-170 margin) | ✅ | `forge fmt --check`, `forge build --sizes` |
| Merged to default branch `main` + annotated tag `submission-20261221` | ✅ | `git log --oneline main`, `git tag -l` |
| Frontend workspace (7 sections), public page `/c/{token}`, EIP-1193 wallet flow, QR | ✅ | `frontend/src/`, commit `a685bd5` |
| Frontend build + 36 tests (9 acquisition) | ✅ | `npm run build`, `npm test` |
| Design docs updated (architecture ADR-10/11/12, routes, error codes, testnet facts) | ✅ | `docs/01-架构设计.md`, `docs/04-任务分解与里程碑.md` |
| ME testnet facts evidence (RPC chain 400, `eth_sendTransaction` / `eth_signTransaction` / `eth_sign` unavailable, prefunded accounts not usable, faucet blocker, official docs: symbol `MEC`) | ✅ | `zaozhanggui/docs/acquisition/evidence/me-network-facts.md` (2026-12-20 §9 update: faucet `me1...` mapping, deploy + live tx hashes) |
| Read-only probe of real ME testnet RPC through backend `chain.py` (chain id 400, block growth, gas price, latest block, missing-tx handling, explorer URL) — no transactions sent | ✅ | `scripts/me_testnet_readonly_probe.py`, `docs/acquisition/evidence/me-testnet-readonly-probe.json` |
| Secret audit of tracked files + full commit history (no private key / wallet file / `.env` / RPC credential / customer PII) | ✅ | `docs/acquisition/evidence/secret-audit.md` |
| English submission description | ✅ | `zaozhanggui/docs/acquisition/harbor-submission.md` |
| **English project summary PDF** (4 pages; product, ME integration, live tx record, tests, video, run steps, commits) | ✅ 2026-12-20 | `zaozhanggui/docs/acquisition/zaozhanggui-harbor-submission-en.pdf` |
| **Temporary public HTTPS preview + Filebin artifact mirror** (verified 2026-12-20; tunnel uptime not guaranteed; mirror expires 2026-12-26) | ✅ temporary | App `https://98494fce1ce1a51e-36-142-67-170.serveousercontent.com` (click Continue to Site); public RPC `https://40b9031f017cd0a9-36-142-67-170.serveousercontent.com`; mirror `https://filebin.net/zzg-harbor-final-20261220`; see `evidence/public-preview.md` |
| Demo script + produced video notes | ✅ | `zaozhanggui/docs/acquisition/demo-script.md` |

## B. Manual steps still required (updated 2026-12-20)

1. ~~**Get testnet MEC**~~ ✅ Done 2026-12-20. Hub faucet needs the Bech32 `me1...` form of the same 20-byte account (an `0x...` input shows 「ME 鏈地址格式錯誤」): deployer `me16djr4m3uht3jpvnn5vx33kl7t5230fk4fyqvuj`, merchant `me1f8j2mpulgq93z2j2jpren05kqf8pw35rhjgryc`. EVM RPC now shows deployer 4 MEC (after deploy 3.99999999 MEC) and merchant 6 MEC (after 5 MEC budget + 1 MEC settlement left ~1 MEC). Faucet claim was completed manually by the user; Turnstile/email verification was never bypassed.
2. ~~**Deploy contract**~~ ✅ Done 2026-12-20. `CampaignRewardVault = 0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`; deploy tx `0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372` (block 5939793, status 0x1, runtime 3,228 B). `ME_REWARD_CONTRACT_ADDRESS` filled in `.env.example` and `me-network-facts.md §9`.
3. **Temporary public preview active; permanent hosting optional** — a Serveo HTTPS tunnel exposes the local demo host with a public HTTPS RPC proxy, verified via `/health/ready`, chain-config, headless Chrome login/workspace and public mobile page (`evidence/public-preview.md`). It has no uptime SLA; for permanent hosting, deploy the Docker image on a VPS / ModelScope / Render with env from `harbor-submission.md §3` and `ACQUISITION_ENABLED=true`. Verify `/health/ready` returns 200 and `/api/v1/acquisition/chain-config` shows `enabled: true, chain_id: 400, contract_address: 0x67ec…672a`. **Permanent host still pending.**
4. ~~**Run the full flow with a live EIP-1193 browser wallet extension**~~ ✅ Done 2026-12-20: MetaMask 13.61.1 extension in a dedicated Chromium profile connected to `http://127.0.0.1:7891`, added/switched to ME testnet chain 400 and confirmed both `createCampaign` and `settle` popups; Worker verified `CONFIRMED` / `SETTLED` (`metamask-live-flow.md`, 10 screenshots). Local demo used a loopback self-signed HTTPS RPC proxy because MetaMask rejects HTTP RPC URLs (`-32602`); all proxy/cert/wallet secrets are outside the repository. MetaMask popup evidence is also included in the formal video.
5. ~~**Record the demo video** (3–5 min)~~ ✅ Done 2026-12-20: English narrated 4:06 video (`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`, 1080p, burned-in subtitles, SRT + manifest). **Public mirror active (expires 2026-12-26):** `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4` (one click Proceed to download). **Still pending:** permanent upload to YouTube/Loom/Bilibili unlisted and its link in the submission form.
6. **Publish repo access** — make the repository public or grant reviewers read access; retag `submission-20261221` on the final commit and confirm `.env`, `wallets.json`, `.local-*` are not tracked. **Zip/tag updated (523 entries); pending repo upload/access.**
7. **Fill the submission form** with: project name, track 1, repo link + `base_commit` `8a9c671` + `head_commit` (tag), demo video link (`https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4`), live demo URL (`https://98494fce1ce1a51e-36-142-67-170.serveousercontent.com`, note first-visit Continue to Site + temporary tunnel; local run instructions in `harbor-submission.md §3`), brief description (reuse `harbor-submission.md §1`), and upload the English PDF `docs/acquisition/zaozhanggui-harbor-submission-en.pdf`; add the registered team name and Captain ME ID in the PDF/form. **Pending.**
8. **Optional polish if time allows** — short GIF/screenshot of the real ME testnet settlement in the final reply / submission page.

## C. Scoring self-check (100)

| Criterion | Pts | Where we stand |
|---|---|---|
| Technical implementation (30) | 30 | Contract 29 tests, backend 14 e2e + 19 unit + 12 migration tests, frontend build + 36 tests, locked worker reconciliation with tx-history retries, **live ME testnet deploy + 34/34 full flow + live MetaMask EIP-1193 signing** |
| ME application (25) | 25 | Real chain 400 RPC, deployed `CampaignRewardVault` escrow + payout, receipt/event verification, explorer links, wallet chain switch/add, configurable network & currency; real deploy/budget/settle tx hashes recorded |
| Product value (20) | 20 | Real merchant acquisition loop (draft → approve → share → redeem → pay promoter); two-column off-chain vs on-chain dashboard; no CNY↔token confusion |
| Innovation (15) | 15 | Agent-drafted campaign with human-approved hash, privacy-first anonymous attribution, server-verified on-chain payout, failure-state machine (PENDING/UNKNOWN/FAILED) |
| UX (10) | 10 | Mobile-first public page, QR download, guided 7-section workspace, wrong-network guidance, inline error messages in Chinese |

Live ME testnet chain evidence (including real MetaMask EIP-1193 signing and settlement), the narrated English demo video, a temporary public HTTPS preview with public wallet RPC, and a temporary Filebin mirror are now complete; remaining gaps are **permanent hosting / permanent public video upload, repo access, and submission form**.