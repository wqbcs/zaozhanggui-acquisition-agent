# Public artifact mirror & preview notes (2026-12-20)

This note records the temporary public links created on 2026-12-20 and the
limits we verified. The **Filebin artifact mirror is active**; the live app
preview is **not** included as an active submission link because the free
anonymous tunnel expires, and the local run instructions in
`harbor-submission.md §3` remain the canonical way to experience the app.

## Public artifact mirror (Filebin — active until 2026-12-26)

| Artifact | URL |
|---|---|
| Bin index | `https://filebin.net/zzg-harbor-final-20261220` |
| Demo video (MP4, 4:56, 13.6 MB) | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-demo-20261220.mp4` |
| English submission PDF (4 pages) | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-submission-en.pdf` |
| Source archive (zip generated from tag `submission-20261221`) | `https://filebin.net/zzg-harbor-final-20261220/zaozhanggui-harbor-submission-20261218.zip` |

Verified 2026-12-20: the bin lists all three files with the expected byte sizes;
the video returns `video/mp4`, the PDF `application/pdf` and the zip
`application/zip` (Filebin may show a one-time "Proceed to download" warning
page on the first request in a browser; click it once). The bin expires on
**2026-12-26** (after the 2026-12-24 judging date). A permanent upload to a
public video platform is still a manual follow-up tracked in
`submission-checklist.md §B`.

## Temporary live preview attempt (expired; not an active link)

On 2026-12-20 we briefly exposed the local demo stack through two Serveo HTTPS
quick tunnels (app + a public HTTPS RPC bridge for MetaMask). While the tunnels
were alive we verified:

- `GET /health/ready` over the public URL returned 200 with
  `{"status":"ok","database":true,"migration":true,"worker":true}`.
- Headless Chrome over the public URL: login `owner / owner123` → **获客 Agent**
  workspace loaded all four checked sections; `/api/v1/acquisition/chain-config`
  returned the public HTTPS RPC URL; the anonymous mobile public page
  `/c/LodLSs9QKFUxUktcQR0zw2XcILDIcabA` loaded the settled MetaMask demo campaign.
- A browser `fetch()` from the public app origin to the public HTTPS RPC
  (`eth_chainId`) returned HTTP 200 and `{"result":"0x190"}` (chain 400).

However, Serveo's anonymous tunnels print
`Port forwarding ... expired: anonymous tunnels last 10 minutes` and begin
returning HTTP 502. Without a registered Serveo account/SSH key they cannot
provide a stable link for reviewers, so the expired URLs were **removed from
the submission materials**. The API process was restored to the local origin
`http://127.0.0.1:7891` and local HTTPS RPC `https://127.0.0.1:8548`.

For a permanent hosted preview, deploy the same Docker image to a VPS /
ModelScope / Render with the environment from `harbor-submission.md §3` and a
proper HTTPS RPC endpoint for MetaMask; this remains pending.