# ME Network 测试网实测事实（A 组门禁）

- 实测日期：2026-12-18（UTC+8）；**2026-12-20 更新：领水成功，ME 测试网真实部署与全链路已完成，见 §9。**
- 执行环境：Windows 本机，工具 `cast` / `curl`（foundry 1.7.1）
- 结论（2026-12-18 阶段）：只读 RPC、签名交易广播、本地合约冒烟可用；当时测试网真实部署与交易被「领水」阻塞，需人工在浏览器完成 faucet 验证。未绕过任何验证码/风控，未编造任何交易哈希。**该阻塞已于 2026-12-20 解除。**

## 1. 只读 RPC

| 项 | 命令 | 结果 |
|---|---|---|
| RPC 地址 | `http://118.175.0.249:8545` | 可达 |
| chain id | `cast chain-id --rpc-url http://118.175.0.249:8545` | `400`（`eth_chainId = 0x190`） |
| gas price | `cast gas-price --rpc-url ...` | `0x7`（7 wei） |
| 预置账户 | `eth_accounts` | 返回 11 个有余额账户 |
| 未充值新地址余额 | `cast balance 0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5 --rpc-url ...` | `0` |

对应配置：`ME_EVM_CHAIN_ID=400`，`ME_EVM_RPC_URL=http://118.175.0.249:8545`（服务端只读 RPC）。

### 1.1 后端链模块对 ME 测试网的只读实测（2026-12-18）

脚本：`scripts/me_testnet_readonly_probe.py`；结果：`docs/acquisition/evidence/me-testnet-readonly-probe.json`。脚本直接导入 `backend/app/acquisition/chain.py`（worker 使用的同一套 RPC 客户端与解析器），不发送任何交易、不需要钱包或余额：

| 项 | 结果 |
|---|---|
| `fetch_chain_id` | `400`（与期望一致） |
| 区块高度（间隔 2 s 两次采样） | `5,910,051 → 5,910,051`（本次 2 s 窗口内未出新块；紧随其后的最新块为 `5,910,052`，此前一次探针亦观察到 `5,910,040 → 5,910,041`，链在持续出块、间隔非严格固定） |
| `eth_gasPrice` | `7 wei` |
| 最新区块（落盘时） | number `5,910,052`，hash `0x84bf…a007`，`tx_count = 1`（测试网确有交易） |
| 不存在交易哈希（`0xabab…ab`） | `fetch_transaction` / `fetch_receipt` 均返回 `None`，`explorer_tx_url` 正常拼接 ME 浏览器链接 |

说明：这是只读网络证据，证明链上读取/回执缺失处理对真实 ME RPC 可用；**不包含任何由本团队发起的交易**。

## 2. 交易发送能力

| 方法 | 结果 | 结论 |
|---|---|---|
| `eth_sendTransaction`（`cast send --unlocked` 与原始 JSON-RPC 均试过，含预置账户） | 一律返回 `-32000 method handler crashed` | **不可用**：不能借预置账户代发 |
| `eth_sendRawTransaction`（本地 `cast wallet new` 生成的新密钥签名） | RPC 正常受理，返回 `insufficient funds for gas * price + value` | **可用**：领水到新地址后即可部署/发交易 |
| 常见测试助记词（anvil 默认等）解锁预置账户 | 推导地址与 `eth_accounts` 不匹配 | 无法复用预置账户余额 |
| 预置账户余额复核（2026-12-18） | 11 个账户中 8 个有余额（如 `0xca53…e6d3` ≈ 10,010 MEC、`0x5e61…7915` ≈ 9,806 MEC），但均非本机密钥 | 只能看不能用 |
| 其它节点端签名方法：`eth_signTransaction`、`eth_sign`、`personal_sign`、`personal_listAccounts`、`personal_unlockAccount` | `-32601 method does not exist` 或 `-32000 method handler crashed`；`rpc_modules` 仅 `eth/net/rpc/web3`，`web3_clientVersion` 为 Go 开发构建 | **不可用**：节点未开放任何代签能力；用完整字段（legacy 与 EIP-1559、带 nonce/chainId）重试 `eth_sendTransaction` 仍崩溃 |

因此产品路径固定为 **浏览器钱包（EIP-1193）签名 + 后端只读 RPC 核验**（ADR-02）；服务端不持有商家/推广员私钥。唯一解锁路径是官方 faucet / Discord / 开发团队领 MEC 到自有地址。

## 3. 区块浏览器

- `https://www.explorer-testnet.me` 可达，但为 React SPA，未发现公开 Blockscout 兼容 REST API（`/api?module=...` 不可用）。
- 处理：交易核验只走 JSON-RPC（`eth_getTransactionReceipt` 等）+ `eth_getTransactionByHash`；浏览器仅用于拼接 `ME_EXPLORER_TX_BASE_URL` 外链给用户查看。`public_chain_config()` 已同时返回 `explorer_tx_base_url` 供前端拼接。

## 4. Faucet（阻塞点）

- 页面：`https://www.mec.me/en-US/faucet`
- 官方规则（页面 2026-12-18 抓取）：**每个地址每天（UTC+0 重置）限领 1 次，每次 2 MEC**；仅测试网、无实际价值。
- 机制：Cloudflare Turnstile（sitekey `0x4AAAAAACNltceAyGWkpeCj`）+ 邮箱验证码；API base `https://mex0xzfdsaofficiagw1.meapi.live/faucet`；`GET /kyc/info?address=<addr>` 返回 `authLevel: "UNVERIFIED_AUTH"`。
- 未绕过 Turnstile/邮箱验证。内置浏览器打开 faucet 快照超时，已放弃自动领水。

## 5. 本地生成的测试钱包（仓库外 `.local-testnet/wallets.json`，勿入库）

| 角色 | 地址 | 当前余额 |
|---|---|---|
| deployer（部署合约） | `0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5` | 0 |
| merchant（商家钱包，绑定活动预算） | `0x49e4aD879F400B112a4A904799be96024E174683` | 0 |
| promoter（推广员钱包，接收结算） | `0x2Ab2B4e342B59beDD90204c1294B9f47AbB560cD` | 0 |

私钥仅保存在仓库外 `.local-testnet/wallets.json`，未写入仓库/文档/日志。

## 6. 解除阻塞所需的人工操作（二选一）

1. 在浏览器打开 faucet，向 `deployer` 地址领测试币（部署 `CampaignRewardVault` 需要）；向 `merchant` 地址领测试币（`createCampaign` 的 `value = 单笔奖励 × 最大次数`）；向 `promoter` 或商家操作钱包领少量 gas（`settle` 的 gas 由商家/调用者支付）。随后执行 `contracts/script/Deploy.s.sol`，写入 `ME_REWARD_CONTRACT_ADDRESS` 并开启 `ACQUISITION_ENABLED=true`。
   - **额度提示（重要）**：faucet 每地址每日 1 次、每次 **2 MEC**；当前 gasPrice 仅 7 wei，部署 + 数笔交易的 gas 可忽略。商家单日领到的 2 MEC **足够**创建预算 ≤ 1 MEC 的演示活动（例如在创建活动时把单笔奖励设为 `0.1 MEC`、最大次数 `5`，或 `1 MEC × 1`），无需等 3 天攒 5 MEC；若沿用冒烟脚本默认的 `1 MEC × 5 = 5 MEC` 预算，则需多日/多地址领币，不建议作为首次演示配置。
2. 或提供一个已有测试网余额的私钥给部署者，仅用于部署与发测试交易（不进仓库）。

## 7. 官方文档补充（2026-12-18 抓取）

来源：<https://docs.mec.me/docs/development-guides/for-developers/>（ME Hub Development Guide，文档版本 v2.0.0，更新于 2026-02-09）与 <https://www.mec.me/zh-TW/developer-center>（开发者中心）。

| 项 | 官方文档值 | 与实测的关系 |
|---|---|---|
| 测试网 Chain ID（Cosmos 侧） | `mechain_400-1` | EVM 数值 chain id 实测为 `400`，配置使用 `ME_EVM_CHAIN_ID=400` |
| 测试网原生币符号 | `MEC` | 已写入 `.env.example` 的 `ME_NATIVE_CURRENCY_NAME/SYMBOL=MEC` |
| Explorer | `https://www.explorer-testnet.me/`（文档标注「Feature under development」） | 与实测「React SPA，无公开 Blockscout API」一致 |
| ME Hub 节点（Cosmos） | RPC `https://beta-hub-26657.explorer-testnet.me`、REST `https://beta-hub-1317.explorer-testnet.me`、gRPC `https://beta-da-9090.explorer-testnet.me:9090` | 非 EVM RPC；EVM 交易仍用实测的 `http://118.175.0.249:8545` |
| 测试币获取方式 | 官方 faucet 网站（开发中）、加入社区 Discord 申请、联系开发团队；每地址 24h 一次、限量、仅测试 | 与实测 faucet 需 Turnstile + 邮箱一致；自动领水不可行 |
| 钱包集成 | 官方推荐 MetaMask 集成与 Web3.js/Ethers.js 等以太坊兼容工具 | 产品采用 EIP-1193 `window.ethereum`，与官方推荐路径一致 |

> 官方文档同时说明测试网/浏览器功能仍在建设中；如评审前仍无法自动领水，可在本仓库证据中同时提交本地 Anvil（chain 400）全链路实测记录（`local-fullstack-anvil-flow.md`）作为可核验的补充证据，但不会将其冒充为 ME 测试网交易。

## 8. 本地已验证（不依赖测试网余额）

- 本地 anvil（127.0.0.1:8546，`--chain-id 400`）部署 `CampaignRewardVault` 并完成 `createCampaign → settle → withdrawRemainder` 冒烟通过；随后又以完整产品栈（uvicorn + worker + PG + 构建后前端）跑通 34 项真实 HTTP/真实链上交易核验，见 `local-fullstack-anvil-flow.md`。Foundry 单测 29 项全部通过。
- 后端 `tests/test_acquisition.py` 11 项端到端测试全部通过（monkeypatch 只读 RPC 回执），覆盖预算提交/失败重试/确认、转化确认/拒绝、结算核验/事件不匹配/错链恢复等。
- 前端 `npm run build` 通过；`npm test` 35 项通过（含获客纯函数 8 项）。
- 后端全量 `pytest` 回归（本地 PostgreSQL）：获客相关 30 项全部通过；Windows 上仅有 9 项既有 Linux 专用用例失败（`test_modelscope_compatibility.py` 依赖 `fcntl` / `os.chown`，与本次改动无关）。`test_chat_provider.py` 计时用例出现过一次偶发失败，单独重跑通过。

## 9. 2026-12-20 更新：ME 测试网真实部署与全链路完成

### 9.1 Faucet 地址格式修正

- Hub faucet 不接受 `0x...` EVM 地址（页面报「ME 鏈地址格式錯誤」），需要同一账户的 ME Hub Bech32 地址 `me1...`。官方文档确认 ME Hub 用户地址前缀为 `me`；`@shipyard-me/sdk` 说明 `convertAddress("0x...") -> { me1, evm }` 对应同一组 20 字节。
- 实际领币地址映射：
  - deployer：`0xD3643aEE3cBaE320b273A30d18dbfe5D1517A6D5` ↔ `me16djr4m3uht3jpvnn5vx33kl7t5230fk4fyqvuj`
  - merchant：`0x49e4aD879F400B112a4A904799be96024E174683` ↔ `me1f8j2mpulgq93z2j2jpren05kqf8pw35rhjgryc`
  - promoter：`0x2Ab2B4e342B59beDD90204c1294B9f47AbB560cD` ↔ `me192etfc6zkkd7mkgzqnqjjjulg74m2cxdc6kgvr`
- 用户在 faucet（Hub 选项）人工完成 Turnstile + 邮箱验证后：EVM RPC 查得 deployer `4 MEC`、merchant `6 MEC`；ME Hub REST `cosmos/bank/v1beta1/balances/<me1...>` 同时显示 `400000000` / `600000000 umec`，确认 Hub 与 EVM 同一账户余额同步。自动化流程未绕过任何验证码。

### 9.2 真实测试网部署

| 项 | 值 |
|---|---|
| 合约 | `CampaignRewardVault` |
| 合约地址 | `0x67ecf7bDCa9Fc466b24fb2444696a053a568672a` |
| 部署 tx | `0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372` |
| 区块 / gas | `5939793`（`0x5aa251`） / `772458`（`0xbc96a`）；`status=0x1` |
| 链上运行时字节码 | 3,228 字节（与本地构建一致） |
| Explorer | <https://www.explorer-testnet.me/tx/0xf61534106f980b3dd24259d8fa433e25c4ebfa61b3c7f63c302999083920e372> |

### 9.3 真实测试网全流程

- 本地产品栈（uvicorn 7891 + worker + PostgreSQL `zzg_demo` @0015 + 构建后 SPA）指向 ME 测试网 RPC；`scripts/local_anvil_full_flow_smoke.py --keep-active`：**34 / 34 PASS**。
- 预算 tx：`0xc76addca9bfdf74631d38bab0b697a6758b3d68105298db2d81b623e73cab07a`（区块 `5939818`，`status=0x1`，`CampaignCreated`）。
- 结算 tx：`0x9cbeac176f0e8b6b5f9b42bd31cc51750ef48db77ce473ae8afb7ef27d29b1c2`（区块 `5939824`，`status=0x1`，`RewardPaid`）。
- Worker 通过真实 ME RPC 自动核验为 `CONFIRMED` / `SETTLED`；推广员余额 `+1 MEC`；`conversionUsed == true`；重复结算 `409`。
- 详情、余额、验证步骤与真实浏览器截图：`me-testnet-live-flow.md`、`me-testnet-full-flow-evidence.json`、`screenshots-me-testnet/`。
- **MetaMask 真机 EIP-1193 签名（2026-12-20 完成）**：在独立 Chromium + MetaMask 13.61.1 扩展完成站点授权、添加/切换 ME 测试网、预算 `createCampaign` 与结算 `settle` 的真实弹窗确认；预算 tx `0x90769b2f…724d21`（区块 5940354）、结算 tx `0x7b890cf7…7cecd8`（区块 5940382）均 `status=0x1`，Worker 自动核验为 `CONFIRMED` / `SETTLED`，推广员余额 `+0.1 MEC` 至 `1.1 MEC`，`conversionUsed == true`。详情、结构化证据与钱包截图见 `metamask-live-flow.md`、`metamask-full-flow-evidence.json`、`screenshots-metamask/`。注意：MetaMask 的 `wallet_addEthereumChain` 强制 HTTPS RPC（HTTP 返回 `-32602`），本轮本地演示使用仓库外自签名 HTTPS 反向代理 `https://127.0.0.1:8548`；公网托管应提供正规 HTTPS RPC。
- 正式英文 Demo 视频已完成（2026-12-20）：`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`（4:06，1080p，H.264/AAC，英文旁白 + 烧录字幕，18 镜头；附 `.srt` 与 `.manifest.json`），基于真实产品截图、ME 测试网真实交易哈希与 MetaMask 真实确认弹窗截图制作，属于旁白证据走查而非连续录屏。仍未完成：公网托管 Demo、视频上传到公开视频平台并取得链接、公开仓库/提交表单。

### 9.4 官方资料

- Account Details：<https://docs.mec.me/docs/getting-started-for-developers/account-details>
- Account Model：<https://docs.mec.me/docs/advanced-developer-topics/account-model>
- `@shipyard-me/sdk`（`convertAddress` same 20 bytes）：<https://www.npmjs.com/package/@shipyard-me/sdk>