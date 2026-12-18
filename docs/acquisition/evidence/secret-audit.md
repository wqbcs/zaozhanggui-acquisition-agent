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