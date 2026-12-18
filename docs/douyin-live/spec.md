# 灶掌柜 · 抖音真实商家接入 Spec

版本：2026-11-30  
范围：`DOUYIN_LIFE`（抖音生活服务·餐饮到店）真实商家授权与只读数据接入  
不在范围：美团/淘宝闪购真实接入、改名、全面转型

---

## 1. 目标

让商家可在「商家连接」页完成：

1. 点击「去抖音授权」跳转抖音官方授权页；
2. 授权回调后，系统用商家 token 拉取该账号下的门店（POI）；
3. 选择并绑定**单店**；
4. 运行「账号范围验收」，用真实只读请求核验账户/门店/四类数据权限；
5. 验收通过后，管理员登记「官方契约验收」，才能切换为真实数据源。

同时保证：

- 没有平台资质时，页面明确显示「未配置应用凭据 / 未授权」，**不得**出现“已接入”；
- 任何接口、日志、页面都不返回 access_token / refresh_token / client_secret；
- 真实链路失败时**不回退 Mock**，直接报错。

---

## 2. 现状核查结论（已读代码）

| 位置 | 现状 |
| --- | --- |
| `backend/app/config.py` L19 | `demo_only=True`；L25-27 已有 `douyin_client_key/secret/credential_version` |
| `backend/app/services/connections.py` L12-39 | `live_blockers()` 只校验应用凭据、登记账号、POI、两项 `ConnectionVerification`，并**无条件**追加 `HttpTransport.live_blockers` |
| `backend/app/douyin/transport.py` L207-223 | `HttpTransport` 固定 `live_ready=False`，4 条 blocker |
| `backend/app/douyin/transport.py` L266-275 | 只申请**应用级 client_token**，没有商家授权 token |
| `backend/app/runtime/executor.py` L75-81 | 真实源要求 `platform==DOUYIN_LIFE and HttpTransport.live_ready`，否则抛错（不回退 Mock） |
| `backend/app/domain_models/schema.py` L158-166 | 只有 `connection_verifications`，**没有凭据/授权状态表** |
| `backend/app/main.py` L118-156 | 只有登记/演示/连接检查/模式切换，**没有 OAuth 授权、POI 拉取、门店绑定、验收入口** |
| `frontend/src/pages/ConnectionPage.tsx` | 只有“登记账户 ID + 检查连接”，无授权按钮/门店选择/验收操作 |

结论：代码层当前**不可能**接真实商家，缺三块：商家授权凭据、门店绑定入口、验收证据写入入口。

---

## 3. 真实接入的硬前提（非代码可解决）

1. 抖音开放平台「生活服务」应用审核通过，拿到 `client_key` / `client_secret`；
2. 应用开通商品、订单、核销、售后四类只读权限；
3. 商家在抖音来客完成对该服务方应用的授权；
4. 生产环境 HTTPS 且回调地址已在开放平台登记；
5. 管理员在官方环境完成传输层验收（token 编码、poi_ids 编码、分页、退款跨日边界），并把 `DOUYIN_TRANSPORT_VERIFIED` 置为 `true`。

未满足 1-3 时，页面与接口一律显示阻塞项，不允许伪造就绪。

---

## 4. 设计

### 4.1 数据模型（迁移 `0013_douyin_oauth`）

新增两张表（沿用现有 `scope + FK` 风格，`tenant_id/store_id` 必须外键到 `stores`）：

**`connection_credentials`**（每个连接最多一条）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | uuid PK | |
| `tenant_id`, `store_id` | uuid | 作用域，FK stores |
| `connection_id` | uuid | FK `platform_connections(tenant_id,store_id,id)`，**UNIQUE** |
| `access_token_ciphertext` | text | Fernet 密文 |
| `refresh_token_ciphertext` | text | Fernet 密文 |
| `open_id` | varchar(128) | 抖音 open_id，非密钥 |
| `scope` | varchar(512) | 平台返回的授权范围 |
| `access_expires_at` / `refresh_expires_at` | timestamptz | |
| `credential_version` | varchar(64) | 随机 hex，每次重新授权轮换 |
| `status` | varchar(16) | `ACTIVE` / `REVOKED` |
| `authorized_at` / `last_refreshed_at` | timestamptz | |
| `created_at` / `updated_at` / `row_version` | | 与现有 mutable 表一致 |

**`connection_oauth_states`**（一次性 state）

| 字段 | 说明 |
| --- | --- |
| `id` uuid PK | |
| `tenant_id`, `store_id`, `connection_id` | 作用域与目标连接 |
| `state_hash` char(64) | 只存 SHA-256，**不存明文 state** |
| `return_path` varchar(200) | 固定允许值（默认 `/connection`） |
| `expires_at` | `created_at + 10 minutes`（CHECK 约束） |
| `consumed_at` | 使用后写入，二次使用直接拒绝 |
| `created_at` | |

索引：`state_hash` UNIQUE；`expires_at` 普通索引。  
迁移 `downgrade()` 按依赖顺序删表；`backend/app/models.py` 注册两张表，`tests/test_migrations.py` 的 `TABLES` 集合同步。

### 4.2 凭据加密

新增 `backend/app/douyin/credentials.py`：

- `fernet(settings)`：优先 `CREDENTIAL_ENCRYPTION_KEY`，缺失回退 `MODEL_CONFIG_ENCRYPTION_KEY`；两者都没有 → `fail("CREDENTIAL_KEY_MISSING", "管理员尚未配置凭据加密密钥", 409)`。必须是合法 Fernet key，非法直接报错，不做弱派生。
- `encrypt(value)` / `decrypt(token)`：只接受非空字符串；异常统一抛 `DouyinError("CREDENTIAL_DECRYPT_FAILED")`，不打印密文。
- 任何 `__repr__` / JSON 序列化都不包含明文。

### 4.3 OAuth 客户端

新增 `backend/app/douyin/oauth.py`：

```python
class DouyinOAuth:
    def __init__(self, client_key, client_secret, *, base="https://open.douyin.com",
                 opener=None, timeout=10.0): ...
    def authorize_url(self, state: str, redirect_uri: str, scope: str) -> str
    def exchange(self, code: str, redirect_uri: str) -> dict   # -> access_token, refresh_token, expires_in, refresh_expires_in, open_id, scope
    def refresh(self, refresh_token: str) -> dict
```

- 授权页：`GET /platform/oauth/connect/?client_key=&response_type=code&scope=&redirect_uri=&state=`
- 换 token：`POST /oauth/access_token/`，JSON `{client_key, client_secret, code, grant_type:"authorization_code"}`
- 刷新：`POST /oauth/refresh_token/`，JSON `{client_key, grant_type:"refresh_token", refresh_token}`
- 复用 `transport._NoRedirect` 语义：禁止 3xx 跟随；超时 10s；响应 ≤ 64KB；
- 错误映射：`error_code != 0` → `DouyinError("OAUTH_DENIED"|"OAUTH_EXPIRED"|"OAUTH_REQUEST_FAILED", 可读中文)`，**不把响应原文**塞进 message；
- 文档里明确标注：请求/响应编码需在官方环境验收，代码通过不等于已授权。

### 4.4 服务层

新增 `backend/app/services/douyin_oauth.py`：

- `authorization_json(session, connection, settings)`：返回
  `{"authorized": bool, "status": "NONE|ACTIVE|EXPIRED|REVOKED", "open_id_masked": "ab***yz", "scope": str, "expires_at": iso|None, "credential_version": str|None}`，**永不返回 token**。
- `start_authorization(session, actor, settings, return_path)`：
  校验 `demo_only`、`douyin_client_key/secret`、回调地址；生成 `secrets.token_urlsafe(32)` state，存 hash + 10 分钟 TTL；返回 `{"authorize_url", "expires_at"}`。
- `complete_authorization(session, settings, code, state)`：
  对 `state` 求 hash → `SELECT ... FOR UPDATE` → 校验未用/未过期/连接存在 → 标记 `consumed_at` → 调 `exchange` → 写/更新凭据（轮换 `credential_version`，`status=ACTIVE`）→ 返回 `(return_path, ok)`。
  回调是浏览器跨站 GET，**不依赖会话 Cookie**，安全边界完全由 state 承担。
- `merchant_pois(session, actor, settings)`：解密 access token（临期先刷新）→ 调 `GET /goodlife/v1/shop/poi/query/`（`page=1,size=50`）→ 返回 `[{poi_id, name, account_id, account_type}]`；只返回 `account_type=="Shop"` 的单店候选。
- `bind_poi(session, actor, settings, poi_id)`：先用 `merchant_pois` 实时校验 poi 属于该授权账户 → 写 `bound_poi_id/order_account_id/refund_account_id`，`binding_version += 1`，`mode_version += 1`，清空 `active_source_scope_id`（若为真实源），`status="REGISTERED"`，审计 `BIND_POI`。
- `run_account_acceptance(session, actor, settings)`：用商家 token 依次真实调用
  1. POI 列表（校验唯一单店 = 已绑定 POI、account_id = 已登记账号）
  2. 商品第一页（`count=1`）
  3. 订单第一页（最近 24h 小窗，`page_size=1`）
  4. 核销第一页（同窗，`size=1`）
  记录 `{endpoint, ok, logid, error_class}` 到 `evidence_refs`；全通过写 `ConnectionVerification(ACCOUNT_SCOPE, DOUYIN_PRODUCTION, PASSED, 当前 binding/credential/contract 版本)`，否则 `FAILED` 并返回失败原因。**不允许用 Mock 数据生成验收。**
- `accept_contract(session, actor, settings, evidence_refs, note)`：仅 `ADMIN`；要求
  - `settings.douyin_transport_verified is True`
  - 同版本 `ACCOUNT_SCOPE` 已 `PASSED`
  - `evidence_refs` 非空且为字符串列表（管理员填官方联调记录编号）
  写 `CONTRACT_ACCEPTANCE PASSED`，审计 `ACCEPT_DOUYIN_CONTRACT`。任一不满足 → 409。
- `revoke(session, actor, settings)`：`status=REVOKED`，轮换 `credential_version`，清空真实数据源，`mode_version += 1`，审计。

### 4.5 阻塞项（`live_blockers` v2）

顺序固定，全部中文：

1. 平台不支持（非 `DOUYIN_LIFE`）
2. `demo_only`
3. 未配置应用凭据
4. 未授权 / 授权已过期 / 已撤销
5. 未登记商家账号
6. 未绑定单店门店
7. 账号范围未验收（同 binding/credential/contract 版本）
8. 官方契约未验收
9. `DOUYIN_TRANSPORT_VERIFIED != true` 时追加传输层 4 条 blocker

`credential_version` 取值改为：凭据存在则用凭据的版本，否则回退 `settings.douyin_credential_version`；`ConnectionCheck.credential_version` 同步。**删除**“无条件追加传输 blocker”和任何暗含放行的分支。

### 4.6 执行器

`backend/app/runtime/executor.py` 真实分支：

```python
cache = MerchantTokenCache(session_factory, connection_id, settings)   # 解密/临期刷新/落库
transport = HttpTransport(key, secret, token_cache=cache,
                          verified=settings.douyin_transport_verified)
if not transport.live_ready:
    raise RuntimeError("抖音真实传输层尚未通过官方环境验收")
```

- `MerchantTokenCache.get(*, rejected_token=None, deadline=None)`：读凭据 → 若 `rejected_token == 当前 token` 或剩余 < 300s → `refresh` 并写回（轮换密文、更新过期时间）；`REVOKED` → `DouyinError("MERCHANT_AUTH_REQUIRED")`。
- `HttpTransport` 增加 `verified` 参数：`self.live_ready = bool(verified)`，实例级 `live_blockers`；类级默认仍 `False`（保证未显式声明时关闭）。
- `check_connection` 任务：有 blocker → `blocked`；无 blocker → 用商家 token 调 POI 列表做一次真实探测，成功 `READY`，失败 `CHECK_FAILED/NEED_AUTH`，结果写 `ConnectionCheck.capabilities`。

### 4.7 API（`backend/app/douyin/routes.py`，`APIRouter`）

| 方法/路径 | 鉴权 | 说明 |
| --- | --- | --- |
| `GET /api/v1/connection/douyin/authorize` | OWNER | 返回 `{authorize_url, expires_at}`；缺配置 → 409 `DOUYIN_APP_NOT_CONFIGURED` |
| `GET /api/v1/connection/douyin/callback?code&state` | 无（state 门禁） | 302 到 `APP_PUBLIC_ORIGIN/connection?douyin=connected` 或 `?douyin=error&reason=<code>`；**URL 不含 token** |
| `GET /api/v1/connection/douyin/pois` | OWNER | 实时拉门店；未授权 → 409 `DOUYIN_NOT_AUTHORIZED` |
| `PUT /api/v1/connection/binding` | OWNER + CSRF | `{poi_id}`，实时校验后绑定，返回 connection_json |
| `POST /api/v1/connection/acceptance/run` | OWNER + CSRF | 返回 `{result: PASSED/FAILED, checks:[...]}` |
| `POST /api/v1/connection/acceptance/contract` | ADMIN | `{evidence_refs:[...], note}` |
| `DELETE /api/v1/connection/douyin/authorization` | OWNER + CSRF | 本地撤销授权 |

`connection_json()` 增加 `douyin_authorization` 字段；其余字段不变。

### 4.8 前端

`frontend/src/pages/ConnectionPage.tsx` 在「我的真实商家」卡内新增滚动区块：

1. 授权状态徽标：未授权 / 已授权（`open_id` 掩码）/ 已过期 / 已撤销；
2. 「去抖音授权」按钮 → `api.douyinAuthorize()` 后 `window.location.assign(url)`；配置缺失时展示后端中文报错；
3. 回调横幅：读取 `?douyin=connected|error`，成功提示后可移除 query；
4. 门店下拉（`api.douyinPois()`）+「绑定此门店」；
5. 「运行账号范围验收」按钮，展示每项 `endpoint/ok/logid`（失败显示原因）；
6. 原有阻塞项列表与「切换真实数据」保持，文案统一为“验收/授权完成后才可用”。

`frontend/src/api.ts` 新增 5 个方法；`types.ts` 增加 `DouyinAuthorization`、`DouyinPoi`、`AcceptanceResult`。不改动其他页面。

### 4.9 配置与文档

`config.py` 新增：

```
credential_encryption_key: SecretStr | None = None
douyin_open_base: str = "https://open.douyin.com"
douyin_oauth_redirect_uri: str | None = None   # 缺省由 APP_PUBLIC_ORIGIN 派生
douyin_oauth_scope: str = ""                    # 必填，按开放平台申请的范围填写
douyin_transport_verified: bool = False
```

`validate_runtime()`：`douyin_oauth_redirect_uri` 若配置必须是 https 且与 `APP_PUBLIC_ORIGIN` 同源（生产）；`douyin_transport_verified=true` 且 `demo_only=true` 时不报错，但 `live_blockers` 仍会拦住（演示优先）。

同步更新 `.env.example` / `交付与部署说明.md` / `README.md` 的“真实接入前置条件”章节，并写清“没有资质时页面应显示什么”。

---

## 5. 安全与合规红线

- 不索取、不显示、不落日志：`client_secret`、`access_token`、`refresh_token`、`code`；
- state 只存哈希、一次有效、10 分钟过期、绑定连接；
- 回调不信任 `return_path` 任意值，白名单固定 `/connection`；
- 凭据密文列不出现在任何 `*_json()`；测试断言响应 JSON 不含 `access_token`/`refresh_token` 键；
- 真实源失败不回退 Mock；验收必须来自真实平台响应；
- 未取得官方授权前，`live_ready` 必须为 `False`。

---

## 6. 验收标准

1. `cd backend && .venv/bin/python -m pytest`：全绿（新增 OAuth 用例；迁移用例含两新表；原 372 项不回归）。
2. `cd frontend && npm run build`：通过。
3. `GET /health/ready` 返回 `ok`；worker 正常心跳。
4. 浏览器（无平台凭据环境）：
   - 「商家连接」页显示“未配置应用凭据/未授权”阻塞项；
   - 点「去抖音授权」得到可读中文错误，不白屏；
   - 无任何 token 出现在页面、Network 响应、后端日志。
5. 配置测试用假凭据后：
   - `GET .../authorize` 返回合法 `open.douyin.com` 授权 URL，含 state 且 state 明文不落库；
   - 回调 state 二次使用返回 409；过期返回 409；
   - 凭据加密往返一致，篡改密文报错。
6. 迁移：`alembic upgrade head` / `downgrade 0012_business_analytics` / 再升级均成功；`TABLES` 断言通过。

---

## 7. 风险

| 风险 | 处理 |
| --- | --- |
| 抖音 OAuth 字段/编码与文档有差异 | 全部封装在 `oauth.py`，用官方环境验收前 `live_ready=False` |
| 无资质无法端到端联调 | 用可注入 `opener` 的假响应做单测；明确标注“未验收” |
| 已有 `HttpTransport` 测试依赖 `live_ready=False` | 保持类级默认 False，仅实例显式传 `verified=True` |
| 版本号不一致导致验收误判 | 统一 `effective_credential_version()` 单点函数 |

---

## 8. 需确认

- 是否按本 Spec 全量实现（含前端、迁移、测试、文档）；
- 是否同意新增环境变量名与默认值；
- 是否同意“管理员手工登记契约验收”这一人工闸门（而非自动放行）。