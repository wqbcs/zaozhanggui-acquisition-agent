# Public preview & artifact mirror (temporary, 2026-12-20)

These links were created on 2026-12-20 to give reviewers an immediately clickable
preview while the final submission form is being completed. They are **temporary**
and do not replace the canonical local run instructions in `harbor-submission.md §3`.

## Live preview (Serveo HTTPS tunnel → local demo host)

| Item | URL / value |
|---|---|
| App | `https://98494fce1ce1a51e-36-142-67-170.serveousercontent.com` |
| Login | `owner` / `owner123` (demo account) |
| Public HTTPS wallet RPC (ME testnet chain 400) | `https://40b9031f017cd0a9-36-142-67-170.serveousercontent.com` |
| Health check | `GET https://98494fce1ce1a51e-36-142-67-170.serveousercontent.com/health/ready` → `{"status":"ok","database":true,"migration":true,"worker":true}` |
| Chain config | `GET /api/v1/acquisition/chain-config` → `enabled:true`, `chain_id:400`, `contract_address:0x67ecf7bdca9fc466b24fb2444696a053a568672a`, `public_rpc_url` = the HTTPS RPC above |

Browser note: Serveo's free tunnel shows a one-time warning page ("Continue to Site")
on the first visit in a normal browser; click it once, then the app loads normally.
The app origin and wallet RPC URL are both HTTPS; the RPC proxy returns
`Access-Control-Allow-Origin: *`, and `eth_chainId` returns `0x190` (400).

### Verification performed 2026-12-20

- `GET /health/ready` over the public URL → 200 with database/migration/worker ready.
- Headless Chrome over the public URL: login `owner / owner123` → **获客 Agent**
  workspace loads all four checked sections (活动总览与当前活动 / 转化确认 /
  钱包与链上结算 / 活动复盘); `/api/v1/acquisition/chain-config` returns the public
  HTTPS RPC; anonymous mobile public page `/c/LodLSs9QKFUxUktcQR0zw2XcILDIcabA`
  loads the settled MetaMask demo campaign.
- Browser `fetch()` from the public app origin to the public HTTPS RPC
  (`eth_chainId`) returns HTTP 200 and `{"result":"0x190"}`.

### Caveats

- The tunnel forwards to the local demo host. It stays available only while that
  host and its SSH tunnel processes are running; there is **no uptime SLA**, and a
  reconnect may change the random Serveo subdomain.
- If the preview is unavailable, use the reproducible local run instructions in
  `harbor-submission.md §3` or the source archive below.
- Temporary tunnel processes / command logs live outside the repository in
  `.local-testnet/` and are not part of the submission archive.

## Public artifact mirror (Filebin, expires 2026-12-26)

| Artifact | URL |
|---|---|
| Bin index | `https://filebin.net/zzg-harbor-final-20261220` |
| Demo video (MP4, 4:06) | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4` |
| English submission PDF | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-submission-en.pdf` |
| Source archive (zip) | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-submission-20261218.zip` |

Filebin shows a one-time "Proceed to download" warning page for the video; PDF and
zip download directly. The bin expires on 2026-12-26 (after the 2026-12-24 judging
date). A permanent upload to a public video platform and public repository access
are still manual follow-ups tracked in `submission-checklist.md §B`.