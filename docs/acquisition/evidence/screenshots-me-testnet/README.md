# ME 测试网真实活动截图（真实浏览器渲染）

- 采集时间：2026-12-20（UTC+8）
- 采集方式：Playwright 驱动本机 Google Chrome（无头）加载运行在 `http://127.0.0.1:7891` 的完整产品栈；后端连接 **ME Network Testnet EVM RPC（chain id 400）**，合约 `CampaignRewardVault = 0x67ecf7bDCa9Fc466b24fb2444696a053a568672a`。
- 对应活动：`efad7264-9abc-4260-a3fe-58e9b82d3854`（ACTIVE；预算 5 MEC × 已结算 1 笔 1 MEC），公开页 token `Nx85XEvIYn48JAKlq1MnmSv1PeqmJZdm`，推广参考码 `ZSuBl5I98eRL`。
- 区块链数据为**真实 ME 测试网**交易与回执（部署 tx `0xf615…e372`、预算 tx `0xc76a…b07a`、结算 tx `0x9cbe…b1c2`）；页面 URL 为本机演示后端，尚未公网托管。

| 文件 | 内容 |
|---|---|
| `01-login.png` | 登录页（桌面 1440×1000） |
| `02-merchant-workspace-viewport.png` | 获客工作台首屏（桌面） |
| `03-merchant-workspace-full.png` | 获客工作台整页（桌面，全页截图） |
| `04-section-1-overview.png` | ① 活动总览：测试网活动与链上结算统计 |
| `05-section-5-conversions.png` | ⑤ 转化确认：匿名领取记录与链上核验短哈希 |
| `06-section-6-wallet-settlement.png` | ⑥ 钱包与链上结算：合约 `0x67ec…672a`、预算 tx 已确认 + ME 浏览器入口、无钱包扩展提示 |
| `07-section-7-summary.png` | ⑦ 活动复盘：链下记录与链上核验（5 MEC 预算 / 1 笔已结算 1 MEC）分栏 |
| `08-public-campaign-mobile.png` | 匿名公开页移动端（390×844，全页） |
| `09-public-campaign-claimed-mobile.png` | 移动端领取成功态（本次截图操作新增 1 条待确认转化，不影响已结算记录） |

> 页面字体、布局与本地截图一致；区别在于本组截图读取的是真实 ME 测试网合约地址与交易哈希。记录见 `../me-testnet-live-flow.md`。