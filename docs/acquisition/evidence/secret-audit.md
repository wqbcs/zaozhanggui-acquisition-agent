# 敏感信息审计（git 跟踪文件与提交历史）

- 审计时间：2026-12-18（UTC+8）
- 对象：`zaozhanggui/` 仓库 `main`（提交 `f7f8be4` 时点，17 个提交、429 个跟踪文件）
- 目的：核对规格 §8.3「日志、页面和 Git 历史中没有私钥、助记词、RPC 凭据或顾客 PII」

## 命令与结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 可疑文件名（钱包/密钥/凭据/本地目录/.env） | `git ls-files \| Select-String -Pattern 'wallets\.json\|(^\|/)\.env$\|private\|secret\|credential\|\.local'` | 仅命中 `backend/app/douyin/credentials.py`（正常业务源码，不含任何密钥值） |
| 跟踪文件中的密钥标记 | `git grep -nE 'PRIVATE_KEY=\|private_key"\|mnemonic\|助记词\|0xac0974…ff80' -- .`（完整私钥串已省略） | 仅命中部署占位符 `<deployer private key>` / `<deployer key>` 与文档中「永不索要助记词或私钥」提示；无真实密钥 |
| 秘密语境下的 64 位十六进制串 | `git grep -nE '0x[0-9a-fA-F]{64}' -- . \| Select-String -Pattern 'PRIVATE\|secret\|key=\|KEY='` | 0 条命中（其余 64 位串均为公开交易哈希/选择器/topic/测试夹具） |
| 历史上曾提交的敏感文件 | `git log --all --name-only --pretty=format: \| Sort-Object -Unique \| Select-String -Pattern 'wallets\.json\|(^\|/)\.env$\|^\.local\|private_key\|credential'` | 仅 `backend/app/douyin/credentials.py`；**无** `.env`、`wallets.json`、`.local-*` |
| 工作区 `.env` 状态 | `Test-Path .env`、`git check-ignore -v .env` | 不存在；`.gitignore:2:.env` 命中 |
| 未跟踪文件 | `git status --short` | 无输出（干净） |

## 结论与边界

- 测试钱包私钥与 `wallets.json` 仅保存在**仓库外** `D:\xinjian\比赛\MetaEarthHackathon2026\.local-testnet\wallets.json`，从未进入 Git；部署者使用独立的本地 Anvil 公开测试密钥（`0xac09…ff80`，公开已知，仅本地链使用），未写入跟踪文件。
- 文档与 `.env.example` 只含占位符/公开网络参数（`http://118.175.0.249:8545`、chain id 400、MEC），无 RPC 凭据、无模型 API Key、无顾客 PII。
- 该审计为静态文本扫描，不覆盖向量化/图片内容；仓库中的 9 张界面截图与 35 秒视频均为演示数据（灶掌柜演示店（兰州）、`owner` 账号、匿名推广员地点），不含真实顾客或员工个人信息。

## 2026-12-20 增量审计（ME 测试网部署与证据）

- 新增/修改文件仅包含公开链上信息：合约地址、部署 tx、预算 tx、结算 tx、事件 campaign key、conversion hash、公开测试钱包地址、faucet `me1...` 地址。
- 测试网真实钱包私钥只从仓库外 `.local-testnet/wallets.json` 读取到进程环境变量，用于 `forge script --private-key` / `cast send`；未写入任何脚本、文档、截图、日志或 Git 跟踪文件。
- `scripts/local_anvil_full_flow_smoke.py` 中的默认 `MERCHANT_KEY` 仍为 Anvil 公开测试密钥（仅本地临时链使用）；ME 测试网交易通过 `ACQ_DEMO_MERCHANT_KEY` 环境变量注入，不落盘。
- 新增 `docs/acquisition/evidence/screenshots-me-testnet/` 9 张真实测试网活动截图，仅含页面上的公开合约短地址、交易短哈希、演示店名与测试钱包短地址，无私钥/助记词/邮箱/验证码。
- 敏感模式复扫：新增文本中的 64 位十六进制串均为公开交易哈希/事件 campaign key/转化哈希；未发现真实私钥或凭据。

## 2026-12-20 MetaMask 真机演示增量审计

- MetaMask 新测试账户的**助记词、本地密码、profile 目录**只存仓库外 `.local-testnet/`（`mm-wallet.json`、`mm-password.txt`、`mm-profile-cdp2/`），未打印到对话/日志、未写入任何跟踪文件；文档只出现其公开地址 `0x51f9cda8cc77703ce89e5ddf9c6086267929846e`。
- 本地自签名 HTTPS RPC 代理脚本、证书私钥（`.local-testnet/tls/key.pem`、`https_proxy.py`、`gen_cert.py`）均在仓库外，未跟踪、未打包；它们只用于回环地址演示，非生产凭据。
- 新增 `metamask-live-flow.md`、`metamask-full-flow-evidence.json`、`screenshots-metamask/` 仅含公开链上交易哈希/回执/区块/余额、公开测试钱包地址、演示活动与公开页 URL、MetaMask 弹窗与界面截图；无用户真实 PII、无私钥/助记词/邮箱验证码。
- 复扫确认 `zaozhanggui` 仓库内未出现 MetaMask 助记词/密码字样或自签名证书私钥；提交压缩包仅基于 git 跟踪文件生成，不包含 `.local-testnet/`。

## 2026-12-20 正式 Demo 视频与英文 PDF 增量审计

- `docs/acquisition/evidence/demo-video/` 中的 4:06 视频、SRT 与 manifest 仅使用真实产品界面截图、公开交易哈希、公开测试钱包地址和 MetaMask 公开弹窗截图；旁白不朗读、画面不展示任何私钥、助记词、密码或 `.env` 内容。
- `docs/acquisition/zaozhanggui-harbor-submission-en.pdf` 与 `harbor-submission.md` 只含公开合约/交易信息、测试统计和本地演示步骤；示例密钥字段均为占位符，不含真实凭据。
- 最终 `zaozhanggui-harbor-submission-20261218.zip` 由 tag `submission-20261221` 的跟踪文件通过 `git archive` 生成，不包含 `.env`、`.local-testnet/`、`wallets.json`、`mm-wallet.json`、`mm-password.txt` 或证书私钥。

## 2026-12-20 仓库公开前复扫（public release re-audit）

- 在将 GitHub 仓库设为 public 之前重新扫描了全部跟踪文件与提交历史：无 `.env`（仅 `.env.example` 占位）、无 `wallets.json` / `mm-wallet.json` / `mm-password.txt`、无 SSH 私钥或证书私钥、无真实客户 PII；命中的 64 位十六进制串均为公开交易哈希、事件 topic、编译产物或已知的 Anvil 本地默认测试私钥（仅用于本地 Anvil chain 400 演练，非真实资产）。
- 仓库已设为公开（`https://github.com/wqbcs/zaozhanggui-acquisition-agent`），`main`、`feature/acquisition-agent-me` 与 tag `submission-20261221` 同步；源码 zip 由该 tag 通过 `git archive` 重新生成并作为 GitHub Release 附件分发，仅含 git 跟踪文件，不包含 `.local-testnet/`、`.local-pg/`、`node_modules/`、`.venv/` 或构建产物。