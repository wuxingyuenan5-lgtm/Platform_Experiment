# Active Technical Debt

This register contains only unresolved work with a concrete risk and trigger. Completed refactor history belongs in GitHub.

## TD-003 — Operational projection retirement

- **Status:** accepted
- **Risk:** consumers may treat low-latency `positions` or `pnl_results` as formal accounting truth.
- **Protected rule:** formal accounting never reads operational projections as inputs.
- **Trigger:** every consumer is inventoried and a replacement latency SLA is proven.

## TD-004 — Frontend inherited lint debt

- **Status:** typecheck cleared (268 → 0 on `vue-tsc --noEmit`). ESLint now resolves and parses every source file: 957 files linted, 0 parse failures, ~1 minute. What remains is the findings themselves.
- **Fixed — configuration:** the inherited `parserOptions.project: './tsconfig.*?.json'` could not match `tsconfig.json` (shared components are listed only there), so those files failed with "was not found by the project service". It also built several overlapping TypeScript programs (a full run took 14 minutes and still reported 59 parse failures). Type information is unusable here in principle: `tsc` has no `.vue` extension support, so no `.vue` file belongs to any project. No enabled rule needs types (`@typescript-eslint/recommended`, not the type-checked variant), so `project` is now `null`.
- **Fixed — one real parse failure:** `src/views/strategy/execution-history/detail.vue` used a generic arrow `<T>(…) =>`. The parser enables JSX for every `.vue` script (most use `lang="tsx"`), so it read as a tag. It is now a function declaration, which is not ambiguous in either parse.
- **Remaining:** 232 errors / 22 warnings — 225 are `prettier/prettier` (the tree was never formatted to this `.prettierrc`; only 19 are line-ending noise), 22 are unused declarations, plus 3 `import/newline-after-import` and a few vue template rules.
- **Risk:** burning these down means a mass reformat touching ~145 files, so it stays out of scope until the Owner asks for it. Nothing here masks a behavior bug.
- **Trigger:** adopt lint as a CI gate only after the formatting baseline is accepted and the per-module unused declarations are removed.
- **Protected rule:** no mass-formatting or behavior-changing cleanup PR. The typecheck cleanup only removed declarations TypeScript had already proven unread (no runtime path touched) and was verified by `vite build`.

## TD-007 — VxeTable component folder excluded from typecheck

- **Status:** accepted.
- **Risk:** `src/components/VxeTable/**` depends on vxe-table 4.4 type names that no longer exist (`FormItemContentRenderParams`, `RenderEmptyOptions`, `InterceptorClearActivedParams`). The folder is dead code: its only references in `registerGlobComp.ts` and `main.ts` are commented out.
- **Protected rule:** keep it out of `tsconfig.json` `include` until the component is either adopted or deleted; do not "fix" the types by guessing the new vxe-table API.
- **Trigger:** someone actually enables VXE tables, or the folder is removed.

## TD-005 — Progressive Python typing

- **Status:** active.
- **Risk:** legacy untyped rows and payloads may drift outside selected critical modules.
- **Trigger:** add a module to Pyright when it receives material work and its public boundary is clear.
- **Protected rule:** do not change runtime behavior solely to satisfy typing.

## TD-006 — Real production evidence

- **Status:** active, Issue #39.
- **Risk:** CI cannot prove Broker timing, private-stream behavior, partial fills or recovery.
- **Trigger:** controlled Windows host, approved accounts and minimum-size checklist are ready.
- **Protected rule:** Live Write remains disabled by default.

## TD-007 — Repository branch protection

- **Status:** administrator verification pending, Issue #38.
- **Risk:** repository settings may allow bypass even when code-level checks exist.
- **Trigger:** verify required Platform CI and Secret Scan checks, block direct/force pushes and enable merged-branch cleanup in GitHub Settings.
## TD-008 — Deferred production and external capability closure

- **Status:** active and protected.
- **Risk:** repository-level contracts may be mistaken for proven server, broker, database or recovery readiness.
- **Trigger:** approved production evidence for hosts, TLS, Runner, MySQL, backup/restore, credentials and minimum-size Venue execution.
- **Protected rule:** do not delete Legacy evidence, enable Live Write or replace external routes before owner acceptance.

## TD-009 — Windows local multi-service start/stop lifecycle governance

- **Status:** local managed lifecycle implemented; continuous-operation and another full-host restart acceptance remain pending.
- **Risk:** isolated recovery and short healthy samples do not prove long-running ownership, resource use or broker reconnection after a host restart.
- **Scope:** existing dev-platform/watchdog/supervisor/pulse ownership, bounded recovery and logs; operating rules belong to [Runbook](../operations/RUNBOOK.md), current acceptance to the [strategy stage](../workstreams/strategy-module-architecture.md).
- **Trigger:** extend validation when a reproduced lifecycle fault or the existing long-running acceptance requires it; do not rebuild the completed local lifecycle framework.
- **Protected rule:** do not stop unrelated Node, Python or PowerShell processes by name or port alone; verify ownership before stopping.
## TD-010 - Global risk and notification message source

- **Status:** active, deferred until a Capability or explicit backend service is available.
- **Risk:** the formal risk detail page is available, but the global risk message strip and notification center currently have no backend message source; unconditional polling would create noisy 404s and misleading product state.
- **Current behavior:** global risk and notification surfaces show empty business states without API, Provider or engineering explanations in the user interface.
- **Trigger:** restore only after a maintained Capability or explicit service configuration defines message source, permissions and failure semantics.
- **Protected rule:** do not reintroduce timer polling against nonexistent `/risk` or `/notifications` endpoints.

## TD-011 — 股票池交互与既有身份、数据边界未贯通

- **状态：** resolved，2026-09-07。
- **结果：** 统一研究会话客户端和 CSRF；共享核心池按 `research.write` 管理，个人关注复用账号 watchlist 与版本冲突保护；移除固定成功的 GitHub 同步，更新动作调用真实生产流程。
- **验证边界：** 真实 API 与隔离 SQLite 的权限、跨账号隔离、冲突、保存重载及浏览器操作通过；上游持续可用性不由夹具证明。长期行为见 [研究数据合同](../contracts/RESEARCH_DATA.md)。

## TD-012 — 研究表的重复 DDL 导致初始化顺序影响约束

- **状态：** resolved，2026-09-07。
- **结果：** 应用与 CLI 统一经过迁移初始化，研究读取不再建表；前向迁移 21 重建既有弱约束表并保留有效数据，非法记录会使升级回滚。既有迁移定义不变。
- **验证边界：** 新库、旧弱约束库、已有记录、重复迁移、CHECK/外键及 DDL 失败回滚通过；未在运行中的业务数据库执行升级。长期规则见 [数据库文档](../database/README.md)。
