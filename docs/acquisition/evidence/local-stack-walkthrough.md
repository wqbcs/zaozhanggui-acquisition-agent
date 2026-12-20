# 本地完整栈静音演练视频（非最终参赛 Demo）

- 文件：`local-stack-walkthrough.mp4`（H.264 / 35.2 s / 1440×900 / 约 1.4 MB / 无音轨）
- 采集时间：2026-12-18（UTC+8）
- 采集方式：Playwright 驱动本机 Google Chrome（无头）访问本地演示后端 `http://127.0.0.1:7891`（构建后 SPA + `zzg_demo` 库），`recordVideo` 原生录制两段浏览器会话，再用本机 ffmpeg 拼接：
  1. 桌面 1440×900（约 27 s）：登录页真实键入 `owner/owner123` 并提交 → 进入工作台 → 点击「获客 Agent」→ 缓慢滚动浏览七个区块。
  2. 移动端 390×844（约 8 s，居中嵌入浅色画布）：打开 `/c/{token}?ref=…` 匿名公开页 → 点击「领取演示优惠」→ 展示领取成功态与隐私说明。

> **诚实标注**：视频展示的是**本地完整产品栈**（本地 Anvil EVM chain id 400 合约 `0x5FbDB2315678afecb367f032d93F642f64180aa3`），不是 ME 测试网交易；无旁白、无钱包签名画面。
> 它用于直观预览已实现的商家工作台与移动端公开页，**不能替代**正式英文 Demo 视频。正式视频已于 2026-12-20 产出：`docs/acquisition/evidence/demo-video/zaozhanggui-harbor-demo-20261220.mp4`（4:06，英文旁白 + 英文字幕，基于真实产品/ME 测试网/MetaMask 证据截图制作的旁白走查，非连续录屏）；ME 测试网真实链上交易见 `me-testnet-live-flow.md`。

重新生成：启动本地演示后端后，用仓库外 `.local-testnet/shots/record.mjs` 录制两段 webm，并用 ffmpeg `concat` 合成 MP4（脚本与原始 webm 均不纳入版本库）。