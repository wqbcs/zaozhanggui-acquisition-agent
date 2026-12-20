# Demo Video Script (3–5 minutes, English narration or English subtitles)

## Produced video (2026-12-20)

- **File**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4)
- **SRT**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.srt`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.srt)
- **Shot manifest**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.manifest.json`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.manifest.json)
- **Format**: 1920×1080, 30 fps, H.264 video + AAC stereo audio, 246.2 s (4:06), 18 shots, English narration (`en-US-GuyNeural`) + burned-in English subtitles.
- **What it is (honest labelling)**: a narrated evidence walkthrough built from **real product screenshots, live ME testnet transaction hashes and real MetaMask popup screenshots**; it is **not** a continuous screen recording. Every transaction shown is a real ME Network Testnet transaction (`createCampaign` block 5,940,354; `settle` block 5,940,382). The wallet-extension flow was separately proven live on `127.0.0.1:7891` with a loopback HTTPS RPC proxy.
- **Still to do**: upload the MP4 to a public video host (YouTube/Loom/Bilibili unlisted) and put the link in the submission form. The file is also included inside the submission zip under `docs/acquisition/evidence/demo-video/`.

The original 8-block shot plan is kept below for reference. The produced video uses 18 shorter shots (title → problem → overview → draft → approval → channels → public page before/after → merchant confirmation → MetaMask network → budget signature → worker verification → settlement signature → on-chain proof → two-column summary → architecture → failure state machine → closing).

---

Target length: **4:00**. Resolution 1080p, browser at 1440×900 + phone emulation 390×844.
Record after the testnet contract is deployed and `ACQUISITION_ENABLED=true` (see `submission-checklist.md`).

| # | Time | Screen / action | Narration (EN) |
|---|---|---|---|
| 1 | 0:00–0:25 | Title card, then 灶掌柜 dashboard (Chinese UI) | "Small restaurants run promotions on instinct: an idea in a chat app, a discount poster, and no reliable way to know what actually brought customers in — or to pay the people who did. 灶掌柜 is an operations workbench for small restaurants. We added an **Acquisition Agent** that turns a store's profile into an approved campaign, runs it through an anonymous public page, and settles promoter rewards on-chain through ME Network." |
| 2 | 0:25–1:00 | Left nav → **获客 Agent** → fill store profile (industry, region, services, tone, audience) → Generate | "First, the merchant describes the store. The agent drafts a full campaign — offer, conditions, channel copy, execution steps, success metrics, assumptions and risks. If no LLM is configured it falls back to a transparent template instead of failing. Nothing is published until the merchant edits and explicitly approves this exact version." |
| 3 | 1:00–1:30 | Edit draft → Save → Approve (tick confirm) → create link with promoter wallet address → QR code | "The approval is bound to a content hash. Editing later invalidates it. Then the merchant creates one link per channel — here a promoter link with the promoter's wallet address — and gets a share link and a local QR code." |
| 4 | 1:30–2:00 | Open `/c/{token}` in a phone-sized window | "The customer side is a mobile-first page at `/c/{token}`. No login, no name, no phone. It shows the approved offer, its conditions, validity and a privacy notice. The view and the claim are recorded with an anonymous, path-scoped cookie and hashed identifiers only — the database never stores personal data or the raw public token." |
| 5 | 2:00–2:35 | Back in workspace → Conversions → Confirm → **链上预算** connect wallet → switch to ME testnet (chain 400) → sign `createCampaign` (show value) → tx hash → status PENDING → CONFIRMED → Activate | "When a customer actually redeems in store, the merchant confirms the conversion. Now the on-chain half. The merchant connects a browser wallet, switches to ME Network testnet — chain id 400 — and signs the `createCampaign` transaction that funds the campaign budget in the vault contract. The backend generated the calldata and never sees the private key. Crucially, the UI does not trust the wallet's success message: a worker polls the ME RPC, checks the receipt, the contract address, the event and the amount, and only then shows CONFIRMED." |
| 6 | 2:35–3:15 | Activate campaign → prepare settlement → sign `settle` → PENDING → SETTLED → click explorer link (ME explorer tx page) | "After activation, the confirmed conversion can be settled: the merchant signs a `settle` call that pays the promoter from the vault and emits `RewardPaid`. Again, the state only flips to SETTLED after server-side verification of the receipt and the decoded event — campaign key, conversion hash, promoter address and amount must all match. The explorer link opens the same transaction on the ME testnet explorer." |
| 7 | 3:15–3:40 | Show campaign summary (two columns), then wrong-network or failed-receipt state if available; then terminal with test output | "The summary keeps two sources strictly apart: off-chain activity counts and on-chain verified settlement facts. Marketing budget in CNY and testnet reward budget are shown side by side and never converted. If the RPC drops or a receipt is missing, the settlement moves to UNKNOWN and the 15-second worker reconciles it later; a revert or a mismatched event becomes FAILED with an explicit error code. The contracts have 29 Foundry tests, the backend 14 end-to-end, 19 unit and 12 migration tests, and the frontend build plus 43 unit tests all pass." |
| 8 | 3:40–4:00 | Architecture diagram + closing card | "The whole feature is a module inside the existing FastAPI app, two additive migrations, one worker hook, and a small Foundry project. It is built for real merchants: human approval, verifiable payouts, zero personal data, and no private keys on the server." |

## Recording checklist

- [ ] Wallet shows the ME testnet network name and chain id 400 on screen.
- [ ] `createCampaign` value equals `rewardPerConversion × maxConversions` (visible in wallet confirmation).
- [ ] Settlement reaches `SETTLED` and the explorer tx page opens with the same hash.
- [ ] Public page recorded in a narrow window (≤ 400 px) showing the privacy notice.
- [ ] No private keys, seed phrases, `.env` values or RPC credentials visible anywhere in the recording.
- [ ] Burn in English subtitles if narration is not recorded in English.