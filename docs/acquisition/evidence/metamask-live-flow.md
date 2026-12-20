# MetaMask 真机 EIP-1193 钱包签名全链路（ME 测试网，2026-12-20）

- 日期：2026-12-20（UTC+8）
- 网络：ME Network Testnet（chain id `400`），合约 `CampaignRewardVault = 0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`
- 钱包：MetaMask Chrome 扩展 `13.61.1`（从 GitHub Release 下载的 unpacked 测试构建），独立 Chromium profile 加载；**不是 `cast send` 代签**，两笔交易都由 MetaMask 弹窗确认后经 EIP-1193 发出
- 演示账户：`0x51f9cda8cc77703ce89e5ddf9c6086267929846e`（Account 1，本轮新建的本地测试账户；助记词/密码只存仓库外 `.local-testnet/`，未输出、未入库）
- **结论：真实浏览器扩展钱包连接 → 添加/切换 ME 网络 → 预算 `createCampaign` 签名 → 公开页领取 → 商家确认转化 → 结算 `settle` 签名 → Worker 回执/事件核验，全链路跑通并完成结算。**

## 1. 为什么需要 HTTPS 本地 RPC 代理

MetaMask 13.61.1 对 `wallet_addEthereumChain` 强制校验 RPC 必须为 `https://`：直接传 ME 测试网官方只读 HTTP RPC `http://118.175.0.249:8545` 时返回 `-32602: Expected an array with at least one valid string HTTPS url 'rpcUrls'`。

为完成本地真机演示，使用仅监听回环地址的自签名 HTTPS JSON-RPC 反向代理：

- 代理地址：`https://127.0.0.1:8548` → 上游 `http://118.175.0.249:8545`
- 本地自签名证书（SAN 包含 `127.0.0.1` / `localhost`），仅用于本机测试 profile；Chromium 启动时加 `--ignore-certificate-errors`
- 服务端 `ME_PUBLIC_RPC_URL=https://127.0.0.1:8548` 下发给钱包；服务端只读校验仍直连官方 HTTP RPC
- 相关脚本/证书均在仓库外 `.local-testnet/`（`https_proxy.py`、`gen_cert.py`、`tls/`），**未提交**

> 生产/公网演示应直接配置正规 HTTPS RPC 入口，不需要自签名代理。

## 2. 钱包连接与授权

1. 初始化 MetaMask 测试 profile：设置本地密码、保存助记词、跳过 passkey/metrics，生成 Account 1 `0x51f9…9846e`；
2. 用旧 merchant 测试钱包给该账户转入 `0.35 MEC`（转账 tx `0xb260769f8cdcf42153878472689f4b11732c6e5369f9b374e582d7d52d59`）；
3. 打开 `http://127.0.0.1:7891` 商家工作台 → 连接钱包 → MetaMask 弹窗批准站点连接 → 自动触发「添加 ME Network Testnet」通知并确认；
4. 应用显示账户 `0x51f9cda8…9846e`、钱包网络 `chainId 400`、网络正确。

> 实测注意：MetaMask 浏览器重启后站点连接状态可能仍在但交易请求返回 `4100`；在扩展中撤销并重新连接站点（弹窗点「连接」）后恢复。该行为已记录为真实钱包兼容性边界。

## 3. 真实链上交易

| 步骤 | 交易 / 事件 | 值 |
|---|---|---|
| 活动 | 活动 ID / 标题 | `1631d4f7-7d2d-468c-bf95-5918eb92403a` / `MetaMask 真机演示 · 工作日午市尝鲜`（v1） |
| 活动 | 公开页 token | `LodLSs9QKFUxUktcQR0zw2XcILDIcabA` |
| 活动 | 公开页 URL | `http://127.0.0.1:7891/c/LodLSs9QKFUxUktcQR0zw2XcILDIcabA` |
| 活动 | 推广分享 URL | `http://127.0.0.1:7891/c/LodLSs9QKFUxUktcQR0zw2XcILDIcabA?ref=hIkj_-DTqW2P` |
| 预算 | 金额 / 次数 | `0.1 MEC × 1`（`budget_chain_units = 100000000000000000`） |
| 预算 | 发起钱包 / 推广员 | `0x51f9…9846e` / `0x2ab2…60cd` |
| 预算 tx | `createCampaign` | `0x90769b2fd0c36f80c5ea5ee3ee6c0539a6780e49c86ef30bf07b92da1e724d21` |
| 预算回执 | 区块 / gas / 状态 | `5940354`（`0x5aa482`） / `116069`（`0x1c565`） / `0x1`，logs = 1 |
| 转化 | 匿名领取短码 / conversion id | `851353886ce3` / `0280e4c5-11d7-4b46-92f0-72cb32ba6d2b` |
| 转化 | conversion hash | `0x573e2a33ff18aac2a343ff60dc624f46b1b9586fa9694a2c2f7626d11e25bae5` |
| 结算 | settlement id | `bb694128-edff-478b-aeeb-3ca780b733e8` |
| 结算 tx | `settle` | `0x7b890cf7fbf39885dc28425ef2f7db6c02dfa1fe2991270248ce5133a27cecd8` |
| 结算回执 | 区块 / gas / 状态 | `5940382`（`0x5aa49e`） / `77955`（`0x13083`） / `0x1`，logs = 1 |
| Worker 核验 | 预算 / 结算 | `budget_tx_status = CONFIRMED`；`settlement.tx_status = SETTLED`，`receipt_status = 1`，`verified = true` |
| 幂等读回 | `conversionUsed(0x573e…bae5)` | `true` |
| 余额 | 推广员结算后 | `1.1 MEC`（结算前 `1.0 MEC`，`+0.1 MEC`） |
| 余额 | 商家演示账户结算后 | `0.24999998 MEC`（初始 `0.35 MEC`，预算 `0.1 MEC` + 极少量 gas） |

浏览器交易页：

- <https://www.explorer-testnet.me/tx/0x90769b2fd0c36f80c5ea5ee3ee6c0539a6780e49c86ef30bf07b92da1e724d21>
- <https://www.explorer-testnet.me/tx/0x7b890cf7fbf39885dc28425ef2f7db6c02dfa1fe2991270248ce5133a27cecd8>

结构化数据见 `metamask-full-flow-evidence.json`。

## 4. 真实浏览器截图

目录：`docs/acquisition/evidence/screenshots-metamask/`（10 张，清单见该目录 `README.md`）：

- MetaMask 账户页：Account 1、ME Network Testnet、0.250 MEC；
- MetaMask 浏览器扩展确认弹窗：预算交易（0.1 MEC）与结算交易（0 gas 费）；
- 获客工作台：活动总览、转化确认（已结算 + 结算 tx 短哈希）、钱包与链上结算（预算已确认 + 合约地址）、活动复盘；
- 移动端公开页 390×844 领取前后。

> 截图中的页面运行在 `http://127.0.0.1:7891` 本地产品栈，读取的是真实 ME 测试网数据；MetaMask 弹窗截图为扩展真实渲染。

## 5. 关联记录

- 合约部署与 `cast send` 全链路 34 / 34 PASS：`me-testnet-live-flow.md`
- 网络事实：`me-network-facts.md`
- 提交清单与说明：`../submission-checklist.md`、`../harbor-submission.md`
- 密钥审计：`secret-audit.md`