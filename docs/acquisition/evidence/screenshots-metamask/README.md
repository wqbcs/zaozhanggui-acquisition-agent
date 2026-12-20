# MetaMask 真机钱包签名截图（ME 测试网）

- 采集时间：2026-12-20（UTC+8）
- 对应活动：`1631d4f7-7d2d-468c-bf95-5918eb92403a`（`MetaMask 真机演示 · 工作日午市尝鲜`，ACTIVE v1）
- 钱包：MetaMask Chrome 扩展 `13.61.1`（unpacked），账户 `0x51f9cda8cc77703ce89e5ddf9c6086267929846e`
- 真实链上交易：预算 tx `0x90769b2f…724d21`（区块 5940354）、结算 tx `0x7b890cf7…7cecd8`（区块 5940382）；均 `status = 0x1`，Worker 已核验为 `CONFIRMED` / `SETTLED`
- 说明：页面运行在本地 `http://127.0.0.1:7891` 产品栈，链上读写连接真实 ME Network Testnet（chain id 400）；MetaMask 因强制 HTTPS RPC，本轮使用本地自签名 HTTPS 反向代理做本机演示（详见 `../metamask-live-flow.md`）。

| 文件 | 内容 |
|---|---|
| `01-workspace-settled-viewport.png` | 结算完成后的获客工作台首屏（桌面） |
| `02-overview-settled.png` | ① 活动总览：链上已结算奖励统计 |
| `03-conversions-settled.png` | ⑤ 转化确认：匿名领取记录，状态「已结算」，链上核验短哈希 `0x7b890cf7…7cecd8` |
| `04-wallet-settlement-settled.png` | ⑥ 钱包与链上结算：合约、预算 tx 已确认（`0x90769b2f…724d21`）、ME 浏览器入口 |
| `05-summary-settled.png` | ⑦ 活动复盘：链下记录与链上核验分栏 |
| `06-metamask-account-me-network.png` | MetaMask 扩展账户页：Account 1、ME Network Testnet、余额 0.250 MEC |
| `07-metamask-budget-confirm.png` | MetaMask 预算交易确认弹窗：金额 0.1 MEC、网络 ME Network Testnet、合约 `0x67ec…672a` |
| `08-metamask-settle-confirm.png` | MetaMask 结算交易确认弹窗：网络 ME Network Testnet、合约 `0x67ec…672a` |
| `09-public-mobile-before.png` | 移动端 390×844 推广分享页（领取前） |
| `10-public-mobile-claimed.png` | 移动端推广分享页领取成功态（产生待确认转化，随后由商家确认并结算） |

> 截图操作没有绕过任何钱包确认：两笔交易都在 MetaMask 通知页点击「确认」后才由扩展通过 EIP-1193 签名广播。记录见 `../metamask-live-flow.md`。