# ME 测试网真实部署与全链路实测（2026-12-20）

- 日期：2026-12-20（UTC+8）
- 网络：ME Network Testnet，EVM RPC `http://118.175.0.249:8545`，实测 `eth_chainId = 400`（`0x190`），`eth_gasPrice = 7 wei`
- 浏览器：`https://www.explorer-testnet.me/tx`
- **结论：ME 测试网真实领币、合约部署、`createCampaign`、`settle`、Worker 回执与事件核验全部完成，34 / 34 项全链路检查 PASS。**

## 1. Faucet 地址格式修正与领币结果

官方文档说明 ME Hub 用户地址采用 Bech32 `me1...` 格式；`@shipyard-me/sdk` 说明 `convertAddress("0x...") -> { me1, evm }` 指向**同一组 20 字节账户**。Hub faucet 输入 `0x...` 会报「ME 鏈地址格式錯誤」，需填同一账户的 `me1...` 地址：

| 角色 | EVM 地址（产品/合约使用） | ME Hub 地址（faucet 输入） | 领币后 EVM 余额 |
|---|---|---|---|
| deployer | `0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5` | `me16djr4m3uht3jpvnn5vx33kl7t5230fk4fyqvuj` | 4 MEC |
| merchant | `0x49e4aD879F400B112a4A904799be96024E174683` | `me1f8j2mpulgq93z2j2jpren05kqf8pw35rhjgryc` | 6 MEC |
| promoter | `0x2Ab2B4e342B59beDD90204c1294B9f47AbB560cD` | `me192etfc6zkkd7mkgzqnqjjjulg74m2cxdc6kgvr` | 0（领奖后 1 MEC） |

- 用户在官方 faucet（保留 Hub 选项）分别完成人工验证并领取 deployer、merchant；
- `cast balance` 通过 EVM RPC 查到 `4e18` / `6e18` wei，ME Hub REST `cosmos/bank/v1beta1/balances/<me1...>` 同时返回 `400000000` / `600000000 umec`，确认同一账户在 Hub 与 EVM 两侧余额同步；
- faucet 领取全程由用户在浏览器人工完成，自动化流程未绕过 Turnstile 或邮箱验证码。私钥仅保存在仓库外 `.local-testnet/wallets.json`。

## 2. 合约部署（真实 ME 测试网）

| 项 | 值 |
|---|---|
| 合约 | `CampaignRewardVault` |
| 合约地址 | `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a` |
| 部署交易 | `0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372` |
| 区块 | `5939793`（`0x5aa251`） |
| 回执状态 | `status = 0x1` |
| Gas used | `772458`（`0xbc96a`），生效 gasPrice `8 wei` |
| 部署者 | `0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5` |
| 链上运行时字节码 | 3,228 字节（`cast code` 为 6,458 个 hex 字符），与本地构建一致 |
| 浏览器 | <https://www.explorer-testnet.me/tx/0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372> |

部署命令（Foundry 1.7.1，显式 `--sender` 与 `--private-key`）：

```powershell
cd contracts
forge script script/Deploy.s.sol --rpc-url http://118.175.0.249:8545 `
  --private-key "<deployer private key>" `
  --sender 0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5 --broadcast
```

## 3. 真实 ME 测试网全流程（34 / 34 PASS）

运行栈：PostgreSQL 55432（`zzg_demo`，迁移到 `0015_acquisition_tx_history`）+ FastAPI/uvicorn（`127.0.0.1:7891`，托管构建后 `frontend/dist`）+ worker（1s 轮询、15s reconcile tick）+ **ME 测试网真实 RPC**。

- 脚本：`scripts/local_anvil_full_flow_smoke.py --keep-active`
- 环境覆盖：`ACQ_DEMO_RPC=http://118.175.0.249:8545`、`ACQ_DEMO_CONTRACT=0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`、merchant/promoter 为项目测试钱包；签名使用 `cast send` 发送后端 `prepare` 返回的 `to/data/value`（与浏览器钱包 EIP-1193 收到的参数一致）。
- 结果：**TOTAL=34 PASS=34 FAIL=0**（见 `me-testnet-full-flow-evidence.json`）。

| 字段 | 值 |
|---|---|
| 活动 ID | `efad7264-9abc-4260-a3fe-58e9b82d3854` |
| 活动标题 | `灶掌柜演示店（兰州）·提升工作日午市客流（改）`（v2，已审批，ACTIVE） |
| 公开页 URL | `http://127.0.0.1:7891/c/Nx85XEvIYn48JAKlq1MnmSv1PeqmJZdm` |
| 推广分享 URL | `http://127.0.0.1:7891/c/Nx85XEvIYn48JAKlq1MnmSv1PeqmJZdm?ref=ZSuBl5I98eRL` |
| 预算 | `5 MEC`（`reward_per_conversion = 1 MEC` × `max_conversions = 5`） |
| 预算创建 tx | `0xc76addca9bfdf74631d38bab0b697a6758b3d68105298db2d81b623e73cab07a` |
| 预算 tx 区块 / gas | `5939818`（`0x5aa26a`） / `116069`（`0x1c565`），`status = 0x1` |
| `CampaignCreated` 事件 | `campaignKey = 0x221ed2383f75634eb171400b29d2a1c3f8d08e208fa3bee9ffab21d417209223`，merchant = `0x49e4…4683` |
| 转化哈希 | `0xe7a8efb042e7c9be5685c509fc065c3a7f23b2d7b069ab5e1b48325b1c3ed392` |
| 结算 tx | `0x9cbeac176f0e8b6b5f9b42bd31cc51750ef48db77ce473ae8afb7ef27d29b1c2` |
| 结算 tx 区块 / gas | `5939824`（`0x5aa270`） / `102955`（`0x1922b`），`status = 0x1` |
| `RewardPaid` 事件 | campaign key 匹配，conversion hash 匹配，promoter = `0x2ab2…60cd`，amount = `1 MEC` |
| 结算后推广员余额 | `1 MEC`（`1000000000000000000` wei，`+1 MEC`） |
| 结算后 merchant 余额 | `0.99999998 MEC`（`999999980000000000` wei，预算 5 MEC + 极少量 gas 已扣除） |
| 合约幂等读回 | `conversionUsed(0xe7a8…d392) == true` |
| 重复结算 | `POST settlement/prepare` 返回 `409 CONVERSION_ALREADY_SETTLED` |
| Worker 核验 | `budget_tx_status = CONFIRMED`、`settlement.tx_status = SETTLED`、`receipt_status = 1`，均由 Worker 通过 ME RPC 回执 + 事件自动翻转（无人工改状态） |
| 浏览器交易页 | <https://www.explorer-testnet.me/tx/0xc76addca9bfdf74631d38bab0b697a6758b3d68105298db2d81b623e73cab07a> / <https://www.explorer-testnet.me/tx/0x9cbeac176f0e8b6b5f9b42bd31cc51750ef48db77ce473ae8afb7ef27d29b1c2> |

### 34 项检查覆盖

1. `/health/live`、`/health/ready`（DB + 迁移 head + worker 心跳）、SPA `/c/{token}` fallback、`chain-config`（`enabled=true, chain_id=400, contract=0x67ec…672a, currency=MEC`）；
2. 商家登录、门店档案保存、模板草案生成（无模型配置时降级）、创建活动 + 幂等重放、审批 v1 → 编辑撤销 → 审批 v2；
3. 生成门店链接与带推广员地址链接、`chain/prepare` 返回 `createCampaign` calldata/value、真实广播、`chain/submit` → Worker 自动 `CONFIRMED` → `activate`；
4. 匿名公开页 GET（无内部字段泄露）、VIEW、CLAIM 一次 + 重复领取幂等；商家转化列表、确认转化、`settlement/prepare` → 真实广播 → `submit` → Worker 核验 receipt + `RewardPaid` → `SETTLED`；
5. 链上 `conversionUsed == true`、推广员余额 `+1 MEC`、重复结算 409、summary 链下/链上分栏、ADMIN 只读诊断、未登录 401。

## 4. 真实浏览器截图（同一 ME 测试网活动）

使用 Playwright 驱动本机 Chrome 无头浏览器加载同一本地产品栈（其后端连接 ME 测试网，活动为上述 `efad7264…`），截图存于 `docs/acquisition/evidence/screenshots-me-testnet/`（9 张）：

- 商家工作台：活动总览、转化确认、钱包与链上结算（合约 `0x67ec…672a`、预算 tx `0xc76addca…cab07a` 已确认 + ME 浏览器链接）、活动复盘（链上预算 5 MEC、已结算 1 笔 1 MEC）；
- 移动端 390×844 匿名公开页 `/c/Nx85…` 领取前后；领取操作在真实浏览器中再产生 1 条待商家确认的转化（不影响已验证的预算/结算记录）。

> 说明：截图中的「本地演示栈」是运行产品后端的前端页面，**页面读取的链上数据来自真实 ME 测试网**；页面尚未部署到公网，URL 为 `127.0.0.1:7891`。

## 5. 尚未完成（如实标注）

- ~~**浏览器 EIP-1193 钱包扩展的真实签名弹窗**~~ ✅ Done 2026-12-20：已在独立 Chromium + MetaMask 13.61.1 扩展完成站点授权、添加/切换 ME 测试网（chainId 400）、`createCampaign` 与 `settle` 两笔交易的真实钱包弹窗确认，Worker 核验为 `CONFIRMED` / `SETTLED`；记录见 `metamask-live-flow.md`、`metamask-full-flow-evidence.json` 与 `screenshots-metamask/`（10 张）。说明：MetaMask 要求 HTTPS RPC，本轮用本地自签名 HTTPS 反向代理 `https://127.0.0.1:8548` 做本机演示，代理脚本与证书在仓库外。
- **公网托管的在线 Demo 入口**：尚未部署公开服务器/容器；当前可通过本地栈复现（命令见 `harbor-submission.md`）。
- ~~**正式英文 Demo 视频**~~ ✅ Done 2026-12-20：`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`（4:56，1080p，英文旁白 + 烧录字幕，18 镜头，附 SRT 与 manifest），基于真实产品/ME 测试网/MetaMask 证据截图制作；`local-stack-walkthrough.mp4` 仍为本地静音走查，不是最终提交视频。视频尚未上传到公开视频平台。
- **公开仓库与提交表单**：本机无 git remote，待上传或提供源码压缩包后填写。

## 6. 复跑方式（不含私钥）

```powershell
$env:ACQ_DEMO_BASE='http://127.0.0.1:7891'
$env:ACQ_DEMO_RPC='http://118.175.0.249:8545'
$env:ACQ_DEMO_CONTRACT='0x67ecf7bDCa9Fc466b24fb2444696a053a568672a'
$env:ACQ_DEMO_MERCHANT='0x49e4aD879F400B112a4A904799be96024E174683'
$env:ACQ_DEMO_PROMOTER='0x2Ab2B4e342B59beDD90204c1294B9f47AbB560cD'
$env:ACQ_DEMO_CHAIN_LABEL='ME Network Testnet, chain id 400'
$env:ACQ_DEMO_EVIDENCE_PATH='docs/acquisition/evidence/me-testnet-full-flow-evidence.json'
$env:ACQ_DEMO_MERCHANT_KEY='<local merchant test key>'
$env:CAST_BIN='C:\Users\gwc\.foundry\bin\cast.exe'
backend\.venv\Scripts\python.exe scripts\local_anvil_full_flow_smoke.py --keep-active
```

> 默认脚本预算为 5 MEC；merchant 当前剩余约 1 MEC，复跑前需重新领币或调整预算。