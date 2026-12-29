# 更新日志

## v1.0.7（2026-12-29）

- ops 请求补官方 `User-Agent: codearts-agent/5.2.0`：华为 WAF 会按 UA 拦截（非官方 UA 可能返回 403 `TM.00000001`）；UA 不参与签名，签名之后再写入请求头，不改变 `Authorization` 计算结果。
- 新增 `POST /v1/ops/invite/confirm-by-code?inviteCode=...`（`confirm_invite`）与 CLI `--invite-confirm CODE`：被邀请方注册后用邀请码确认邀请关系；路由已按官方打包产物与网关实测（无鉴权返回 401 `APIG.0301`，GET 返回 `method GET not found`）。
- 测试：新增 UA 发出、`confirm_invite` 查询串/空码回归，测试总数 28 项 + 12 subtests；`py_compile`、`pytest` 通过。

## v1.0.6（2026-11-04）

- 修复：续期 OAuth `client_id` 固定为 `vscode-codebot`。使用其他客户端首次登录得到的 refresh token 与固定值不匹配时，续期会返回 `STS5.1806`，临时凭据过期后账号即不可用。
- 行为：续期优先读取凭据中的 `oauth_context.client_id`；仅接受非空字符串，缺省、空串或非字符串回退 `vscode-codebot`。该字段会随续期后的凭据继续保存，旧凭据无需迁移。
- 测试：新增 6 项离线回归，覆盖默认值、显式值、空串、非法类型、续期请求表单和凭据存储往返；测试总数 21 项，`py_compile`、`unittest`、`git diff --check` 通过。
- 说明：本轮未使用真实账号，未发送真实续期或签到请求。

## v1.0.5（2026-10-30）

- 福利 ops 接口新增「HTTP 200 + 空 body = 会话过期」判定：CodeArts 在登录态失效时可能不回 401，而是 200 空响应；旧逻辑会在 `response.json()` 处抛解析异常，无法把账号落到终态，后续每轮继续用坏会话重试。
- 空响应现在抛 `SessionExpiredError`（`TerminalCredentialError` 子类），主流程把账号标记为 `session_expired` 并提示重新登录；401/403 仍按原逻辑处理，不误判为会话过期。
- 新增 2 项离线回归测试：200 空 body 必须终态、401 不得归类为 `SessionExpiredError`；测试总数 15 项。

## v1.0.4（2026-10-29）

- `save_store` 不再吞掉凭据写入异常：改为临时文件 + `os.replace` 原子落盘，失败时抛出 `CredentialStoreError`，避免半截文件覆盖旧凭据。
- 续期成功后若新凭据落盘失败，账号立即标记终态并抛出 `TerminalCredentialError`：服务端已消耗一次性 `refresh_token`，本地旧 token 永久失效，继续重试只会得到 `STS5.1806`，必须重新登录。
- `STS5.1806`（`error_code` / `error_msg` 两条腿）以及 `refresh token has been used` 归为终态；终态标记写入 `codearts_credentials.json`，后续运行直接跳过该账号。
- `ensure_fresh` 不再把终态异常吞成「自动续期失败后继续用旧凭据」；主流程单独报告「终态：需重新登录」。
- 成功续期路径保持不变；新增 8 项离线回归测试，覆盖写盘失败、STS5.1806 两条报文腿、成功续期与普通 5xx 非终态，测试总数 13 项。
- 实证来源：[iJetLi/dsh-providers-hub@7167acb0](https://github.com/iJetLi/dsh-providers-hub/commit/7167acb0)。

## v1.0.3（2026-10-22）

- 福利列表与领取渠道从 `IDE` 切换到桌面客户端口径 `DESKTOP`，并按桌面客户端方式签名包含 `Host`。
- 领取响应改为解析 `userBenefitId` / `user_benefit_id` / `benefitId` / `id`，不再强制要求回传 `campaignId`。
- 确认请求改为最新合同的 `{"userBenefitId": ...}`；不再用 `campaignId` 冒充确认 ID。
- 请求头语言改为 `zh-cn`，delivery 请求补充 `x-snap-traceid`；响应兼容 `code=0/200` 与 `data/result`。
- 新幂等键改为 UUID；旧台账中的 `idempotentKey` 原样复用。台账版本从 v2 自动迁移到 v3。
- 已领取但缺少 `userBenefitId` 时 fail closed，不重放 claim，不猜测确认 ID。
- 新增 5 项离线测试，覆盖桌面请求头、claim/confirm 合同、无 campaignId 响应、缺 ID 防误领和台账迁移。

## v1.0.2（2026-10-10）

- **新人注册礼接入签到链路**：与每日福利共用领取执行体，幂等键先落盘、领取后回读活动列表确认；学生认证 / 邀请好友不提供自动领取入口。
- **清单口径统一**：查询、领取、回读使用同一套筛选逻辑；任务标题按活动类映射中文（每日签到 / 用户登录送积分 / 新用户注册礼 / 学生认证 / 邀请好友），认不出的回退原文。
- **本地领取台账**：每天最多 6 次写尝试、两次间隔至少 10 分钟，新增 `--force` 可跳过限流；一次性福利结清后记本机，不再重复查询。
- **报错提示优化**：「无福利档案」类报错补充说明（官方建档后稍后重试即可）。

## v1.0.1（2026-10-09）

- Actions 工作流默认改为**仅手动触发**：上游仓库不再空跑定时任务。
- fork 后如需定时，取消 `.github/workflows/daily.yml` 里 `schedule:` 的注释即可。
- README 同步补充 fork 启用定时的说明。

## v1.0.0（2026-10-09）

- 首个公开版本
- 首个版本：CodeArts 每日福利领取 + PKCE/DPoP 登录工具，支持多账号与凭据自动续期。

> 每个版本单独发布 Release，历史版本保留可下载。
