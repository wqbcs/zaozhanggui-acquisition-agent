# 本地全链路实测（真实 HTTP + 真实 EVM 链 + 真实 Worker 核验）

> **2026-12-20 更新**：ME 测试网已解锁，真实测试网部署与 34/34 全链路验证已完成，见 `me-testnet-live-flow.md`；本文保留为本地 Anvil（chain 400）阶段的证据记录，其中「ME 测试网待领水」等表述是 2026-12-18 的历史状态。

- 日期：2026-12-18（UTC+8）
- **重要限定**：本条链路运行在 **本地 Anvil EVM（`--chain-id 400`）** 上，用于在 ME 测试网 faucet 无法自动领水的条件下，验证「后端生成 calldata → 钱包/私钥签名 → 链上回执与事件 → Worker 自动核验 → 前端展示」全流程真实可跑。**它不是 ME 测试网的真实交易**；ME 测试网部署与交易仍受 faucet 人工步骤阻塞（见 `me-network-facts.md`）。
- 组件：PostgreSQL（本地 55432，库 `zzg_demo`，迁移到 `0014_acquisition_campaigns`）+ FastAPI/uvicorn（`http://127.0.0.1:7891`，同时托管 `frontend/dist` 构建产物）+ worker（15s tick）+ Anvil（`http://127.0.0.1:8546`）。
- 合约：`CampaignRewardVault` 由 `forge script script/Deploy.s.sol` 部署在 Anvil，地址 `0x5FbDB2315678afecb367f032d93F642f64180aa3`（部署 tx 可在 Anvil 日志复核；字节码已用 `cast code` 确认）。
- 签名：使用 Anvil 公开测试密钥（account #2 = 商家 `0x3c44…93bc`，account #1 = 推广员 `0x7099…79c8`），通过 `cast send` 发送后端 `prepare` 接口生成的 `to/data/value`，与浏览器钱包 `eth_sendTransaction` 收到的参数完全一致。**任何私钥都未进入仓库、文档或服务端环境变量**（脚本里的默认密钥是 Anvil 公开文档值，仅本地临时链有效）。
- 服务端配置：`ACQUISITION_ENABLED=true`、`ME_EVM_CHAIN_ID=400`、`ME_REWARD_CONTRACT_ADDRESS=0x5FbDB…0aa3`、`ME_NATIVE_CURRENCY_NAME/SYMBOL=MEC`、`ME_TX_CONFIRMATIONS=1`、RPC 指向本地 Anvil。

## 1. 复现脚本与结果

脚本：`zaozhanggui/scripts/local_anvil_full_flow_smoke.py`（可用 `ACQ_DEMO_*` 环境变量覆盖 BASE/RPC/合约/密钥）。

- 第 1 轮（完整流程含结束活动）：**TOTAL=34 PASS=34 FAIL=0**，结算 tx `0xe9661441617308c6f2ba03d89067c517cf508747cdb893796fc39a3accd63ba8`，预算 tx `0x207c119b7ff7b08a5e53ad46e351a18af45984bb397e71fedd8318f988c1ba8d`。
- 第 2 轮（`--keep-active`，保留 ACTIVE 活动供浏览器验证公开页）：**TOTAL=34 PASS=34 FAIL=0**，证据摘要：

| 字段 | 值 |
|---|---|
| 活动 ID | `2fa86cea-0542-49f6-aa37-4cb85dee5fb0` |
| 公开页 URL | `http://127.0.0.1:7891/c/xbrO_pJm6me3TgVq4xY1C5l6PB-oRMqU` |
| 推广分享 URL（带 ref） | `…/c/xbrO_pJm6me3TgVq4xY1C5l6PB-oRMqU?ref=GN3YIEWQtVNs` |
| 预算创建 tx（createCampaign） | `0xde09067501d2cffeea6ba28a2b2bd655d241a697ecb0f853a5ca78e9f24e23f6` |
| 结算 tx（settle） | `0x95a38371aeb298514dcb41b0ebc07fc1269825091167f8c8e2e1478a9d089929` |
| 转化哈希 | `0x25c8b2014880309610f9278b1287be9510a04aafd28b6881929d741a674e5213` |
| 链上校验 | 推广员余额 `+1000000000000000000`（1 MEC）；`conversionUsed(conversion_hash) == true` |

## 2. 34 项检查（全部 PASS，节选关键项）

1. `/health/live` 200；`/health/ready` 200（`database: true, migration: true, worker: true`）；`/c/{token}` 返回 SPA `index.html`；`chain-config` 返回 `enabled=true, chain_id=400, currency=MEC, contract=0x5fbd…0aa3`。
2. 商家登录 → 保存门店档案（`MERCHANT_INPUT`，`model_configured=false`）→ 模板模式生成草案（返回风险条数）→ 创建草案 v1（预算 `5 MEC = 1 × 5`）→ 同 `Idempotency-Key` 重放返回同一活动 ID。
3. 审批 v1 → 审批后编辑撤销审批并升到 v2（`DRAFT v2`）→ 重新审批 v2。生成商家自有链接 + 带推广员地址的链接（`has_reward=true`）。
4. `chain/prepare` 返回 `createCampaign` 的 `to/data/value=5000000000000000000` → `cast send` 广播上链 → `chain/submit` 202 → **worker 通过 RPC 核验 receipt + `CampaignCreated` 事件 → `budget_tx_status=CONFIRMED`**（约 15s 内，无人工干预）。
5. `activate` 200 → `public_url` 生成；链接 `share_url` 在启用后可用且带 `?ref=`。
6. 匿名客户端：`GET public campaign` 200（标题/门店/优惠/归因正确；响应不含 `tenant_id/store_id/approved_content_hash/wallet_address/promoter_address/campaign_key`）→ `VIEW` recorded → `CLAIM` 首次 `claimed=true, duplicate=false`，重复 `duplicate=true` 幂等。
7. 商家转化列表 1 条 `PENDING`（推广员、渠道备注正确）→ `confirm` → `CONFIRMED`，固化 `conversion_hash` 与 `reward_units=1 MEC`。
8. `settlement/prepare` 返回 `settle` calldata（`promoter == to_promoter`，`amount=1000000000000000000`）→ `cast send` 广播 → `submit` 202 → **worker 核验 receipt status=1 + `RewardPaid` 事件（campaign key、conversion hash、promoter、amount 全匹配）→ `tx_status=SETTLED`**。
9. 对已结算转化再次 `settlement/prepare` → 409 `CONVERSION_ALREADY_SETTLED`。
10. `summary` 分栏正确：`views=1, claims=1, confirmed=1, settled=1, settled_amount=1000000000000000000`；`end` 活动 → `ENDED`（第 2 轮保留 ACTIVE）。
11. ADMIN 只读诊断 `/api/v1/admin/acquisition-status` 返回 `enabled=true, contract_configured=true, rpc_configured=true, settlements:{SETTLED:n}`；未登录访问商家接口 401。

## 3. 浏览器（内置浏览器，真实页面）验证

内置浏览器环境 `viewport=0x0`（无头渲染限制），无法截屏或鼠标点击，因此通过 DOM/AX 文本与 DOM 点击验证；AX 状态如下（节选）。

**商家工作台「获客 Agent」**（登录 owner 后导航进入，活动 2 的 ACTIVE 状态）：

- 顶部：`演示数据 · 非真实收入`、`Local Anvil (chain 400) · chainId 400`；7 个区块导航全部渲染。
- ① 总览：活动数 2；`访问 / 参与 2 / 2`；`待确认转化 1`；表格两行分别为「进行中 v2 · 已批准」与「已结束 v2 · 已批准」，访问/参与 2/2 与 1/1，已结算各 1 笔。
- ④ 推广渠道：`公开活动页（启用中）…/c/xbrO…`；两个来源卡片（`推广员小王 有效 参考码 GN3YIEWQtVNs 奖励归属 推广员 0x7099…79c8`、`门店二维码 有效 参考码 Ukh0iEt41NGR 商家自有`），各有「复制 / 下载二维码 / 撤销」与渲染出的二维码 `<img>`。
- ⑤ 转化确认：表格含「匿名 claim 短码（无个人信息）、来源、推广员、状态、奖励、链上核验（tx 短哈希 + 浏览器查看链接）」。
- ⑥ 钱包与结算：显示网络/Chain ID/合约/测试币 MEC/确认数/公开 RPC；`未检测到浏览器钱包（window.ethereum）` 提示文案正确（本机无扩展）；预算上链状态「已确认」+ 交易哈希 + 浏览器链接。
- ⑦ 复盘：链下（浏览 1/参与 1/已确认 1）与链上（预算 5 MEC、已结算 1 笔、合计 1 MEC）分栏；永久提示「人民币与测试网奖励分开核算，不能互相换算」。

**匿名公开页 `/c/{token}?ref=…`**（新标签页、无登录）：

- 首次渲染（ACTIVE）：「演示优惠 · 测试数据」「灶掌柜演示店（兰州）· 兰州城关区」、优惠「双人套餐立减20元」+「仅堂食」、推荐语两条、活动时间/适合人群/推荐来源「推广员小王」、按钮「领取演示优惠」、隐私提示（不收集姓名电话、本机匿名标识每活动一次）。
- 通过 DOM 点击「领取演示优惠」后：按钮变为「已领取（演示）」，出现「领取成功！请向店员出示本页面（演示数据，不代表真实订单或到店核销）」。同一浏览器重复点击不会再产生转化（幂等）。
- 已结束活动（第 1 轮）访问公开页显示「暂不可用：活动不存在、尚未开始或已结束。」——不泄露内部错误。

## 4. 与 ME 测试网真实环境的差距（未做，不冒充）

| 项 | 本地 Anvil 已验证 | ME 测试网真实环境 |
|---|---|---|
| JSON-RPC 读（chainId/余额/交易/回执/logs） | ✅ | ✅ 已实测可达（chain 400，RPC `http://118.175.0.249:8545`） |
| 合约部署与 `createCampaign`/`settle` 广播 | ✅ 本地链 | ⏳ 待 faucet 领水后执行 |
| Worker 回执+事件核验（同一 `chain.py` 代码路径） | ✅ 真实 Anvil 回执 | ⏳ 待有真实 tx hash 后验证 |
| 浏览器 EIP-1193 钱包签名 | ⏳ 本机无钱包扩展；已用同参数 `cast send` 验证签名参数与链上结果 | ⏳ 待浏览器钱包录屏 |
| 手机端截图 | ⏳ 内置浏览器无法截屏（viewport 0x0） | ⏳ 待在线部署后补拍 |

> 说明：由于验证链不是 ME 测试网，本文档中的地址/哈希仅作本地证据，不填写到提交表单的「ME 测试网链上证据」栏目。

## 5. 审查修复后复跑（2026-12-18）

- 提交 `d92fc89` 引入迁移 `0015_acquisition_tx_history` 与 worker 行锁/历史哈希核验后，重新部署本地 Anvil（chain id 400，合约 `0x5FbDB2315678afecb367f032d93F642f64180aa3`），将 `zzg_demo` 升级到 `0015_acquisition_tx_history (head)`，重启 uvicorn（7891）+ worker（1s tick）后重跑 `python scripts/local_anvil_full_flow_smoke.py --keep-active`。
- 结果：**TOTAL=34 PASS=34 FAIL=0**。本轮本地临时链证据：活动 `07946f61-2128-4bb5-aad8-bd6c2a22469f`，预算 tx `0x4067222d190f873761c59079b46070cd5c7f182af00e1b884b36ad5665e855fc`，结算 tx `0x7928fa1967a70e9399f435b3e32db575968699f5606bd260a249ee787b3c86ab`，`settlement/prepare` 返回包含 `campaign_id`，worker 自动完成 `CONFIRMED` / `SETTLED`，推广员余额 `+1 MEC`、`conversionUsed == true`。
- 说明：这次复跑仍是本地 Anvil 演练，不冒充 ME 测试网真实交易；ME 测试网部署仍等待人工 faucet 领水。