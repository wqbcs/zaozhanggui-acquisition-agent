# 界面截图（真实浏览器渲染）

- 采集时间：2026-12-18（UTC+8）
- 采集方式：Playwright 驱动本机 Google Chrome（无头）加载真实构建产物 `frontend/dist`，连接本地演示后端 `http://127.0.0.1:7891` 与演示库 `zzg_demo`
- 浏览器交互：登录表单真实填写 `owner/owner123` → 点击左侧导航「获客 Agent」→ 等待接口数据渲染 → 截图；移动端新开 390×844 语境访问 `/c/{token}?ref=…` 并点击「领取演示优惠」

> **诚实标注**：这些截图来自**本地完整产品栈**（uvicorn + 构建后 SPA + PostgreSQL + 本地 Anvil chain 400 合约 `0x5FbDB2315678afecb367f032d93F642f64180aa3`），
> 不是 ME 测试网交易截图。界面中出现的「ME Network Testnet · chainId 400」「ME Network 测试网 · 钱包签名」是产品配置文案，
> 预算与结算交易哈希对应的是本地 Anvil 链上的真实交易；ME 测试网真实部署与交易截图见 `../screenshots-me-testnet/`（2026-12-20 补录）。

| 文件 | 内容 |
|---|---|
| `01-login.png` | 登录页（桌面 1440×1000） |
| `02-merchant-workspace-viewport.png` | 获客工作台首屏：页头、七区块导航、活动总览卡片与活动列表（桌面） |
| `03-merchant-workspace-full.png` | 获客工作台整页（桌面，全页截图） |
| `04-section-1-overview.png` | ① 获客工作台：活动数 / 访问参与 / 待确认 / 链上已结算奖励 + 活动列表 |
| `05-section-5-conversions.png` | ⑤ 转化确认：匿名领取记录、转化确认/拒绝与链上核验短哈希 |
| `06-section-6-wallet-settlement.png` | ⑥ 钱包与链上结算：网络与合约（已脱敏）、无钱包提示、`createCampaign` 已确认哈希与浏览器入口 |
| `07-section-7-summary.png` | ⑦ 活动复盘：链下事件与链上核验分栏，人民币预算与测试币严格隔离 |
| `08-public-campaign-mobile.png` | 匿名公开页 `/c/{token}?ref=…`（移动端 390×844，全页）：演示标记、优惠条件、推荐来源、隐私提示、领取按钮 |
| `09-public-campaign-claimed-mobile.png` | 公开页领取成功态（移动端）：按钮变为「已领取（演示）」并显示成功提示 |

复跑方式：启动本地演示栈后，用 Playwright（`playwright-core` + 本机 Chrome 可执行文件）执行同样的登录/导航/截图脚本；脚本位于仓库外 `.local-testnet/shots/shoot.mjs`（不纳入版本库）。