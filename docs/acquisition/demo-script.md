# Demo Video Script (3–5 minutes, English narration + burned-in English subtitles)

## Produced video (rebuilt 2026-12-20)

- **File**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4)
- **SRT**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.srt`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.srt)
- **Shot manifest**: [`evidence/demo-video/zaozhanggui-harbor-demo-20261220.manifest.json`](evidence/demo-video/zaozhanggui-harbor-demo-20261220.manifest.json)
- **Format**: 1920×1080, 30 fps, H.264 video + AAC stereo audio (normalised to about −16 LUFS), **295.8 s (4:56)**, 18 shots, English narration (`en-US-AndrewNeural`, +6%) with burned-in English subtitles.
- **Look**: deep pine ground, paper ledger sheets, clear green and burner orange taken from the product UI; flat paper mats and hard offset shadows instead of glass cards; the title uses the product's own `campaign-hero.webp` illustration.
- **What it is (honest labelling)**: a narrated evidence walkthrough built from **real product screenshots, live ME testnet transaction hashes and real MetaMask popup screenshots**; it is **not** a continuous screen recording. Every transaction shown is a real ME Network Testnet transaction (`createCampaign` block 5,940,354; `settle` block 5,940,382). The wallet-extension flow was separately proven live on `127.0.0.1:7891` with a loopback HTTPS RPC proxy.
- **Still to do**: upload the MP4 to a public video host (YouTube/Loom/Bilibili unlisted) and put the link in the submission form. The file is also included inside the submission zip under `docs/acquisition/evidence/demo-video/`.

## Shot list (as produced)

| # | Time | Shot | Narration (EN) |
|---|---|---|---|
| 1 | 0:00–0:14 | Title card with `campaign-hero.webp` | "This is ZaoZhangGui Acquisition Agent. It takes a restaurant promotion from a rough idea to a payout on ME Network, and the owner approves each step before money moves. Team reset. Harbor Hackathon 2026, track one." |
| 2 | 0:13–0:31 | Problem: storefront illustration | "Small restaurants run promotions the usual way: a poster in the window, a message in a group chat, maybe a friend who brings in a few customers. The owner can count the coupons. What they can't see is which promoter actually sent someone in. At payday, that becomes an argument over a spreadsheet." |
| 3 | 0:30–0:49 | What it does: acquisition workspace | "ZaoZhangGui already handles sales, package costs and customer messages for small restaurants. Acquisition Agent adds the missing part: a campaign workspace, a public claim page, and a smart contract that holds the reward budget. The merchant confirms a real visit, and the contract pays the promoter." |
| 4 | 0:48–1:08 | Step 1 · Draft | "The owner starts with the basics: store, location, offer, tone, and who the campaign is for. The agent turns that into a structured draft with title, conditions, channel copy, steps, metrics and risks. With no language model configured, the same fields come from a template, and the UI says so." |
| 5 | 1:08–1:24 | Step 2 · Approve | "Nothing goes live yet. The owner reads the copy, edits what they want, and approves that exact version. Approval stores a content hash. If anything changes later, the approval is revoked and the version number goes up. The campaign can't be activated until it's approved again." |
| 6 | 1:24–1:40 | Step 3 · Share | "Next, links. There's one public link for the store's own channel, and one for each promoter. A promoter link carries that promoter's wallet address, so claims are attributed without asking the customer anything. The promoter's private key stays in their wallet. It never touches the link." |
| 7 | 1:40–1:52 | Customer page · before claim | "Here's the customer page. It opens on a phone without a login, and shows the approved offer, conditions and end date. There's a short privacy note at the bottom. No name field, no phone field." |
| 8 | 1:52–2:07 | Customer page · claim | "When the customer taps claim, the server records an anonymous event and opens a pending conversion. One browser can't claim the same campaign twice. The owner gets a short claim code to match with the visit at the counter, and still no customer identity." |
| 9 | 2:06–2:21 | Step 4 · Confirm | "Back in the workspace, the owner confirms the visit, or rejects it. Confirming freezes the reward and writes a settlement digest: a hash of the campaign, the conversion and the promoter. That digest is what both sides can check against the chain later." |
| 10 | 2:21–2:39 | Step 5 · Wallet | "Now the wallet. This demo uses the real MetaMask extension, version 13.61.1, switched to ME Network Testnet, chain ID 400. MetaMask only accepts an HTTPS RPC address, so the local demo goes through a loopback HTTPS proxy." |
| 11 | 2:38–2:57 | Step 5 · Budget transaction | "For the first transaction, the backend prepares createCampaign. It encodes the call, but holds no key. The merchant checks the contract and the zero point one MEC budget in the MetaMask popup, then confirms. The receipt lands in block five million, nine hundred forty thousand, three hundred fifty-four." |
| 12 | 2:57–3:15 | Worker verification | "A wallet confirmation isn't final for the backend. A server worker polls the ME RPC and checks the receipt: recipient, function selector, status, confirmation count, and the decoded CampaignCreated event. Only when those match does the budget become confirmed and the campaign go live." |
| 13 | 3:14–3:29 | Step 5 · Settlement transaction | "After a confirmed conversion, the owner prepares settle and signs a second MetaMask transaction. It pays zero point one MEC from the vault to the promoter. The receipt is in block five million, nine hundred forty thousand, three hundred eighty-two." |
| 14 | 3:28–3:48 | Result: settled proof | "The row turns SETTLED only after the worker decodes RewardPaid and matches the campaign, conversion hash, promoter and amount. Try to settle the same conversion again and the contract rejects it; the API returns HTTP 409. The promoter's balance goes from one point zero to one point one MEC." |
| 15 | 3:47–4:07 | Step 6 · Review | "The last screen keeps two ledgers apart. On the left, off-chain counts: views, claims, confirmed visits. On the right, on-chain facts: budget, settled amount, transaction hashes. The CNY marketing estimate is what the owner typed in; it's never converted into MEC or counted as revenue." |
| 16 | 4:06–4:26 | Architecture & tests | "The code is one optional module inside the existing FastAPI app. Two migrations add seven tables. A small Foundry contract runs the vault, with twenty-nine tests. The backend has thirty-three acquisition tests and twelve migration tests, the frontend has forty-three, and the live testnet smoke run passed all thirty-four checks." |
| 17 | 4:26–4:44 | Failure handling | "What happens when the RPC drops or a receipt is slow? The row stays PENDING or UNKNOWN, and the worker retries every fifteen seconds. A revert, a wrong contract, or a mismatched event becomes FAILED with an error code. If a transaction is replaced, the earlier hash stays in the history." |
| 18 | 4:43–4:56 | Closing | "Every number here comes from the testnet run on December twentieth. The repository, the four-page summary and the transaction list are linked from the README. We're team reset, and this is our entry for track one." |

## Recording and review checklist

- [x] Wallet shows the ME testnet network name and chain id 400 on screen.
- [x] `createCampaign` value equals `rewardPerConversion × maxConversions` (0.1 MEC in the wallet confirmation).
- [x] Settlement reaches `SETTLED` and the explorer hash matches `0x7b890cf7…7cecd8`.
- [x] Public page shown in a narrow window (390 × 844) with the privacy notice.
- [x] No private keys, seed phrases, `.env` values or RPC credentials appear anywhere in the video.
- [x] English subtitles burned in; companion `.srt` and manifest match the narration.
- [ ] Upload to a public video host and copy the link into the submission form (if the form does not accept the GitHub Release MP4 link directly).