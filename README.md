# 全球变量金融平台（Variable-Global）

全球变量金融平台覆盖 Research、Market Data、Strategy、Trading、Execution、Risk、Accounting、Reconciliation、User & Access、Member Portfolio 与 Operations。`Platform`仅作为工程简称。

The maintained deployable subjects are:

- `platform-web` — Vue frontend;
- `platform-api` — modular-monolith business API;
- `execution-runtime` — isolated execution runtime and venue boundary.

## Local startup

From Windows PowerShell at the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev-platform.ps1
```

Operating details and safety defaults are in `docs/operations/RUNBOOK.md`.

## 日常使用

Windows 下可双击根目录的 `启动平台.bat`，启动成功后打开 [本地平台](http://127.0.0.1:4373)，使用已有账号登录。停止平台使用 `关闭平台.bat`；启动或恢复异常按[运行手册](docs/operations/RUNBOOK.md)定位。

- 看行情、宏观及市场研究：进入「对冲基金看板」。
- 看账户、策略和执行记录：进入「策略 → 策略管理」；研究分析与执行操作分开。
- 在「风险管理 → 数据质量中心」按来源、任务或看板查找指标，点「查看证据」核对观测日期、缺口和关联页面。

研究页的计算与统计不代表已成交；交易操作仍以明确账户、方向、数量和实际回执为准。显示缺数或更新失败时，不把旧数据当作最新值，也不把缺失当零。

## 本地验证

在已安装依赖的工作区，从仓库根目录按改动选择一条 PowerShell 命令。

```powershell
.\scripts\test-platform.ps1 -Scope Docs
.\scripts\test-platform.ps1 -Scope Data -SkipInstall
.\scripts\test-platform.ps1 -Scope Web -SkipInstall
.\scripts\test-platform.ps1 -Scope Api -Tests tests/test_research_etf_tracking.py -SkipInstall
```

`Docs` 检查仓库结构、版本和文档，`Data` 检查数据质量、ETF、个人工作台和页面接口归属，`Web` 运行策略范围和完整类型检查，以及本机代理隔离测试。`Api` 和 `Runtime` 可用 `-Tests` 指定模块内测试文件，仅运行这些用例。省略 `-Tests` 时运行该模块的 Ruff 和 pytest。全量入口为 `.\scripts\test-platform.ps1 -SkipInstall`。本机切换、回退与恢复见[运行手册](docs/operations/RUNBOOK.md)。

## Authorities

| Need | Authority |
|---|---|
| What is being done now, next and later | `docs/PROJECT.md` |
| How an active multi-task stage continues | `docs/workstreams/<stage-slug>.md` when that stage exists |
| Stable engineering baseline and known external limits | `docs/BASELINE.md` |
| Documentation navigation | `docs/README.md` |
| AI and engineering rules | `AGENTS.md` |
| Service and data-flow boundaries | `docs/architecture/SYSTEM_MAP.md` |
| Code and data ownership | `docs/architecture/OWNERSHIP.md` |
| Domain contracts | `docs/contracts/README.md` |
| Database and migration rules | `docs/database/README.md` |
