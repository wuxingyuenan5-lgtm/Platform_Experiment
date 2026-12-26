# Secrets and Redaction

状态：`active operational reference`

## 1. 安全边界

```text
Repository / Database / API / Audit
        只保存 Reference 与 Metadata
                    ↓
             Platform Execution Runtime
                    ↓
        SecretProvider.resolve（内部）
                    ↓
             Venue Client
```

Secret 值不得越过 Runtime Gateway 内部边界。Platform 只管理引用、Provider、版本与轮换元数据。

### Git 隐私检查

Husky 在 lint-staged 完成后运行 `scripts/scan-secrets.py --staged`，读取 Git 暂存区的实际内容。推送前从 Git 提供的引用计算新增提交，逐次检查变更，包括后来删除的文件。新分支排除同一远端已知历史，未知目标检查全部引入历史。已有分支缺少远端基线时先同步远端引用再重试。不得在日志中打印凭据原文。

本地发布和 CI 保留工作区扫描。运行库、备份、凭据及账户导出保留在仓库外或既有私有数据目录。前端公开配置和测试样本仍检查内容。检测到真实凭据时应停止共享并按本手册处理，不要仅删除工作区中的文件。

## 2. Reference Grammar

```text
secret://<provider>/<secret-name>
```

当前 Provider：

- `environment`
- `windows-credential-manager`

Secret Name 不允许为空或包含 `..` 路径段。未知 Provider 不允许回退到 Environment。

Legacy `secret://<name>` 仅用于迁移兼容，等价于 Environment Provider，并显式标记为 legacy。

## 3. Environment Provider

Reference：

```text
secret://environment/bybit-live-001
```

字段：

```text
VG_SECRET_BYBIT_LIVE_001_API_KEY
VG_SECRET_BYBIT_LIVE_001_SECRET
VG_SECRET_BYBIT_LIVE_001_VERSION
```

MT5 使用 LOGIN、PASSWORD、SERVER 和 VERSION。`inspect` 只报告字段是否存在；`resolve` 才读取值。

## 4. Windows Credential Manager Provider

Reference：

```text
secret://windows-credential-manager/bybit-live-001
```

Generic Credential Target：

```text
VariableGlobal/bybit-live-001/API_KEY
VariableGlobal/bybit-live-001/SECRET
VariableGlobal/bybit-live-001/VERSION
```

约束：

- 仅 Windows 主机可用。
- 默认实现依赖可选 `pywin32`。
- 非 Windows、依赖缺失和字段缺失全部 fail-closed。
- Test 使用注入 Reader，不访问真实 Credential Manager。

贝塔新增 Bybit 监控账户时，在网页仅填写账户别名。由 Runtime 在同一 Windows 用户会话打开独立窗口，用户本人输入只读 API Key 和 Secret 并确认。未提交的窗口 3 分钟后关闭。需安装 Runtime 的 Bybit 依赖（含 Windows 上的 `pywin32`）与 Tk。

校验通过后，凭据目标为 `VariableGlobal/bybit-beta-<标识>/API_KEY` 和同目录的 `SECRET`，平台仅保存 `secret://windows-credential-manager/bybit-beta-<标识>` 引用。绑定不会覆盖已有凭据。如果本机已保存但网页未收到结果，先刷新账户列表，仍未出现时可用原来两项凭据重新完成绑定。不得把凭据填入别名、日志或聊天。

排查绑定失败时，先看本机窗口提示的步骤和数字错误码。别名不参与鉴权。已有账户核对失败时，先检查原账户。新密钥校验返回 [Bybit 10010](https://bybit-exchange.github.io/docs/v5/error) 时才有明确的 IP 不匹配证据。窗口只显示预设说明和可用的数字码，不回显 SDK 原始异常或请求内容。反馈问题时只需提供提示文字。

## 5. Inspection

Inspection 可返回：

- credentialRef
- provider
- secretName
- version
- configured
- availableFields
- missingFields
- legacyReference
- Environment Provider 的 envPrefix

Inspection 不得返回值、长度、哈希、前后缀或可用于推断 Secret 的信息。

## 6. Resolution

`resolve` 只允许由 Runtime Gateway Adapter 调用。调用方必须明确 required fields：

- Bybit：API_KEY、SECRET。
- MT5：LOGIN、PASSWORD、SERVER。

Provider 返回的 dict 不得被写入日志、异常详情、API Response、AuditEvent 或数据库。

## 7. Rotation Metadata

Platform 表 `credential_rotation_records` 只保存：

- idempotency key
- payload hash
- credential reference
- provider
- version
- rotatedAt
- rotatedBy
- reason
- createdAt

同一幂等键或同一 Reference/Provider/Version 只允许相同载荷重放；不同载荷返回 409。Actor 来自认证 Principal。

Rotation Record 不代表 Secret 已经在外部 Provider 中成功写入。运维必须先在受控主机完成 Provider 变更，再记录元数据并重启/重载 Runtime。

## 8. Redaction

递归 Redactor 识别：

- Sensitive Key 名称及后缀。
- Bearer Token。
- 私钥块。
- `api_key=...`、`password:...` 等文本赋值。
- URL UserInfo 中的密码。
- Exception Message。

统一替换为 `[REDACTED]`。非敏感业务字段保持原值，以便对账和排障。

## 9. Failure Semantics

- Unknown Provider：配置错误，拒绝。
- Invalid Reference：配置错误，拒绝。
- Provider Unavailable：拒绝，不回退。
- Missing Field：拒绝，错误只列字段名。
- Rotation Provider 与 Reference 不一致：422。
- Rotation Identity Payload Conflict：409。

## 10. 运营要求

- Real Secret 不进入 Git、Markdown、Issue、PR、截图或聊天记录。
- Windows Credential Manager Target 建立和轮换由受控主机人工执行。
- 每次轮换保留版本、操作人、时间和原因。
- Runtime 轮换后重启或显式 Reload；不允许无限期使用旧 Client Cache。
- Live Write 在轮换和验证期间保持关闭。
- 只读 Preflight、Venue Readiness 与 EOD 必须在轮换后重新执行。

## 11. Financial AI 本机配置

Financial AI Provider API Key 是 Platform API 主机上的共享机器密密，由服务端保存到 `platform-api/data/financial_ai_connection.json`，该目录必须被 Git 忽略。写入使用同目录临时文件原子替换，并在操作系统支持时限制为运行账号可读写。

只有 `settings.write` 可保存、替换或删除该文件。响应和状态读取永不回传 Key，日志、异常、截图、聊天和测试证据必须脱敏。替换是显式的非空 Key 覆盖；留空保留原 Key；删除只能由明确清除操作触发。该文件不得被当作部署完成或 Provider 可用的证据。
