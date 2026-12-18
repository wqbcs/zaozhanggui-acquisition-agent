# 抖音真实商家接入 · Tasks

对应 `spec.md`。每项完成后必须验证，再进入下一项。

## T1 迁移与模型

文件：

- 新增 `backend/alembic/versions/0013_douyin_oauth.py`
- 新增 `backend/app/douyin/oauth_models.py`
- 修改 `backend/app/models.py`（注册两张表）
- 修改 `backend/tests/test_migrations.py`（`TABLES` 增加 `connection_credentials`、`connection_oauth_states`）

内容：

- `connection_credentials`：唯一 `connection_id`、密文列、`credential_version`、`status`、过期时间；
- `connection_oauth_states`：`state_hash` 唯一、`expires_at = created_at + 10 min`、`consumed_at`；
- 双向 FK 使用 `(tenant_id, store_id, connection_id)` 复合键，与 `source_scopes` 一致。

验证：

```bash
cd backend && .venv/bin/python -m pytest tests/test_migrations.py -q
```

## T2 凭据加密

文件：新增 `backend/app/douyin/credentials.py`

- `fernet(settings)`：`CREDENTIAL_ENCRYPTION_KEY` → `MODEL_CONFIG_ENCRYPTION_KEY` → 409；
- `encrypt_secret` / `decrypt_secret`；异常不含密文。

验证：新增 `tests/test_douyin_credentials.py`（往返、篡改、缺密钥）。

## T3 OAuth 客户端

文件：新增 `backend/app/douyin/oauth.py`

- `authorize_url` / `exchange` / `refresh`；固定 base、禁重定向、超时、响应大小限制；
- 错误类型中文可读，不携带平台原文/密钥。

验证：`tests/test_douyin_oauth.py` 使用假 `opener`，断言 URL 参数、错误映射、无 token 泄漏。

## T4 服务层

文件：新增 `backend/app/services/douyin_oauth.py`

- `authorization_json` / `start_authorization` / `complete_authorization`（state 单次、TTL、轮换版本）
- `merchant_pois` / `bind_poi` / `run_account_acceptance` / `accept_contract` / `revoke`
- `MerchantTokenCache`（临期刷新、`REVOKED` 报错、写回密文）
- `effective_credential_version(connection, credential, settings)`

验证：单测 state 单次/过期、绑定清空真实源、验收失败不写 PASSED、审计记录。

## T5 阻塞逻辑

文件：修改 `backend/app/services/connections.py`

- `live_blockers` 按 Spec 4.5 顺序重写；
- `connection_json` 增加 `douyin_authorization`；
- `register()` 变更账号时撤销旧凭据（`REVOKED` + 版本轮换），避免账号与 token 错配。

验证：`tests/test_connection_blockers.py` 覆盖 9 类阻塞与“全通过才 ready”。

## T6 执行器与传输

文件：

- 修改 `backend/app/douyin/transport.py`：`HttpTransport(..., verified=False)`，实例 `live_ready`/`live_blockers`；类级默认 `False`。
- 修改 `backend/app/runtime/executor.py`：真实分支改用 `MerchantTokenCache`，未验收直接抛错。
- 修改 `backend/app/services/connections.py` 的 `check_connection` 任务：无 blocker 时做真实 POI 探测。

验证：`tests/test_douyin.py` 既有用例不回归；新增“未 verified 拒绝执行”“verified 但无凭据报 MERCHANT_AUTH_REQUIRED”。

## T7 路由

文件：新增 `backend/app/douyin/routes.py`，修改 `backend/app/main.py` 注册 router，修改 `backend/app/web_schemas.py`（`BindPoi`、`ContractAcceptance`）。

7 个端点见 Spec 4.7；回调 302 不带 token；全部写审计（不含密钥）。

验证：`tests/test_connection_api.py` 使用 TestClient + 依赖覆盖，断言 401/403/409 语义与响应无 token。

## T8 配置

文件：修改 `backend/app/config.py`、`.env.example`、`交付与部署说明.md`、`README.md`。

5 个新配置项 + `validate_runtime` 校验；文档写明“无资质时页面应显示阻塞项”。

验证：`tests/test_config.py` 增补非法回调地址/生产 HTTP 用例。

## T9 前端

文件：

- 修改 `frontend/src/api.ts`、`frontend/src/types.ts`
- 修改 `frontend/src/pages/ConnectionPage.tsx`
- 需要时在 `frontend/src/styles.css` 增加少量样式

授权状态、去授权、回调提示、门店下拉与绑定、运行验收、撤销授权；错误走现有 `ErrorBox`。

验证：`cd frontend && npm run build`；`npm run test`（`node --test`）。

## T10 端到端与交付

1. 启动 API/worker/Vite，浏览器走通：
   - 无凭据：授权按钮报 `DOUYIN_APP_NOT_CONFIGURED`，阻塞项完整；
   - 页面无 token；
   - 演示店流程不受影响。
2. 运行全量 `pytest`、`npm run build`、`node --test`。
3. 更新 `docs/接手评估与实施计划-2026-11-30.md` 的实施状态，并输出“仍需平台授权/密钥才能启用”的清单。
4. 打包源码 zip（排除 `.env`、`.venv`、`node_modules`）。

验证命令：

```bash
cd backend && .venv/bin/python -m pytest
cd ../frontend && npm run build && npm run test
```

## 完成定义

- Spec 第 6 节全部通过；
- 页面明确区分“已授权 / 未授权 / 已验收 / 未验收”；
- 无凭据环境绝不显示 `live_ready=true`；
- 所有新增响应与日志不含 token/secret。