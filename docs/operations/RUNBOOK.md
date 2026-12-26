# Runbook

## Platform data audit

### Hedge Board local data producer

The sibling `platform-data` checkout is a research-data producer for this
Platform, not an unrelated product or a trading backend. Its Windows task
`HedgeBoard-LocalData-Refresh` writes to `D:\自营数据库\hedge-board`, which
Platform API reads through `app/research_local_data.py` for the macro, commodity
and crypto providers. Do not disable this task merely because its code is in a
separate directory.

Repair its action using `platform-data/scripts/install_local_task.ps1` in
PowerShell 7. The installer preserves existing triggers, principal and settings,
pins the Python executable, and uses this repository's
`scripts/launch-platform-child.py --wait` through `pythonw.exe`; PowerShell is
created with `CREATE_NO_WINDOW`. The Platform checkout must remain available.
New tasks run at 00:15, 06:15, 12:15 and 18:15 under interactive user logon;
this does not guarantee collection while logged out or while the host is off.
Inspect `logs/refresh-*.log` and `logs/scheduled-refresh.{out,err}.log` under the
data root, together with the scheduled task result. A failed source command
returns failure even if later commands update other artifacts or the DuckDB
mirror; preserve quality failures rather than treating a fresh mirror as full
success.

The producer command `refresh-cn-equity` owns all six margin series from one Eastmoney daily report, including the published turnover ratio. Its `observationDate` is the source date. An overnight run can retrieve the prior report before the new trading-day figures are available. Verify the observed date after publication.

`refresh-research-extensions` collects the U.S. options stress inputs from the Cboe index history CSVs, Cboe Daily Market Statistics, and Nasdaq Historical Quotes. The scheduled database sync mirrors the canonical daily series into `hedge_board.duckdb`. The three put/call series accumulate from the dates returned by the exchange report. The research endpoint `GET /api/v1/research/us-options-stress` joins observations on the latest available U.S. session date and returns absent inputs as null. It calculates volatility ratios from same-date index closes.

The A-share timing radar uses `refresh-research-extensions` for CSI returns, turnover and valuation inputs, Choice index series, BIS China non-financial debt, S&P Global manufacturing PMI via MetaTrader, China 5Y CDS and the 50ETF settlement estimates. `refresh-china-macro` provides CPI month-over-month, other macro inputs and Choice long-term loans. The same task mirrors these observations into DuckDB. `GET /api/v1/research/a-share/timing-radar` reads revision-keyed canonical observations and computes daily factor scores. A missing input or warm-up window results in a null score. See the [research data contract](../contracts/RESEARCH_DATA.md#a-share-timing-radar) for assumptions and pending inputs.

在 `platform-api` 目录运行以下命令可重算 2026-11-27 的风格归因。换期时将新一期财报和权重按原格式归档到数据根目录下的 `raw/research/a-share-style-factors/<观察日>/`，并指定覆盖观察日的 `raw/equity/crowding_price_cache/<采集日>/`。计算使用对应观察日的收盘快照和行业成分，首次成功读取会保存在该期目录。通过校验后写入 `public/v1/equity/cn-style-attribution.json`。页面刷新读取已发布结果。

```powershell
.venv\Scripts\python.exe -m scripts.build_a_share_style_attribution --as-of 2026-11-27 --price-cache-date 2026-11-29
```

「华泰金工多维模型」以固定批次随 Web 发布。历史指数及 ETF 行情、中债 1 年期国债曲线存于数据根目录的 `raw/research/huatai-timing/2026-11-27/model/`，行业、A 股和宏观指标读取现有归档。在 `platform-api` 执行 `.venv\Scripts\python.exe -m scripts.build_huatai_snapshot`，生成 `platform-web/src/views/hedgeBoard/aShare/assets/huatai-timing.json`，再按本机 Web 发布流程切换。脚本调度和页面采集入口均停用。

### Persisted audit results

History coverage is checked independently from fetch freshness by
`app/research_history_coverage.py`: deduplicated macro/crypto/commodity histories,
native open/close endpoints, research producer failures and Choice EDB quota
status. Only registered 7x24 feeds have calendar-day gap expectations; long
gaps in other frequencies remain candidates for source/calendar review.
Check `public/v1/choice-edb-refresh.json` under the data root for error 10001029.
The existing collectors stop EDB retries for that Beijing day and retain old
observations; do not interpret a successful SDK login as available data quota.
Session-price holes and repair attempts are retained in
`public/v1/crypto/us-session-prices.json`; do not join chart lines across them.

`/risk/data-audit` is the internal `risk.read` view; `GET /api/v1/risk/data-audit` reads persisted results only. Platform API lifespan runs a serial audit every 300 seconds without browser activity. `GET /health/monitors` includes `dataAudit`; a report older than 900 seconds is not considered current. The header indicator reports read failures even if the API cannot answer.

The quality center groups open checks by source and shows impact, action, watch and archive filters independently of severity. P0 covers trading, accounts and platform operation, P1 covers routine research and P2 covers historical or specialist data. A missing recheck retains the original evidence and cannot close an alert. Daily session targets are distinct from age thresholds for monthly and quarterly observations.

The periodic worker records 13 core macro series in `data/audits/core-macro-vintages.json` beside the research audit snapshot. It verifies the source and observation date against the dashboard and checks the series endpoint against its last value. Identical values with unchanged metadata do not create new versions. Inspect `history.macro_versions` for missing or inconsistent inputs. This record only covers versions seen locally. Unknown source publication times stay empty.

`app/data_audit.py` owns rules and the explicit table inventory. `data_audit_runs` retains 30 days of inspection evidence; `operational_alerts` category `data_audit` retains deduplicated incidents and recovery status. Only audit-owned results are pruned. A login request timing out is not proof of session expiry: check database commit waits and background readers as well as service health. Routine research-history inventory reads indexed boundaries rather than exact full-archive counts; unknown datasets and missing latest observations remain explicit. Full database counts/integrity work must not be added to the login or periodic lightweight audit path. New tables and history datasets without classified policies are warnings. Research fetch time, observed time, source status, field missingness, per-asset derived freshness, manifest file existence, account sync and management projections are distinct checks. Monthly/quarterly/weekly sources and on-demand strategy detail do not inherit a continuous-feed deadline. Runtime data is inspected through its owner read-only status endpoints, not through direct journal writes or venue actions.

CN session coverage comes from the independent Sina calendar, fetched with an eight-second timeout and TLS verification, cached in `data_audit_calendar` for seven days. Failed refresh retries at the next scan; stale or insufficient coverage is explicit. No Vibe project file or service is a runtime dependency. Online market/hot-stock calendar and source-archive coverage checks use the latest 90 days, bounded by each dataset's first stored date. Other markets do not yet have independent session-calendar completeness guarantees.

`app/data_audit_history.py` consumes at most 500 committed history changes per cycle with a one-second query budget and short transactions. Revisions to old observation dates are included; fetch-only timestamp touches are excluded. Findings and cursor commit together; pending work, lock failures and datasets without numeric field rules stay explicit. Consumed journal entries remain available for at least seven days, then bounded pruning runs during consumption. Mainland stock-pool 5/20-session returns are independently recomputed against the stored CN calendar and the latest 21 closes. Missing inputs remain unavailable.

Incremental and full checks share field rules for the 18 current history datasets. Inspect `invalidRows` and `samples` in the full report separately from snapshot integrity. A nonpositive Yahoo USD spot close is flagged as `nonpositive_usd_spot_close`. Signed futures, adjusted stock values and net flows are allowed. Blank individual ETF flows stay missing, while a blank total fails validation. A matching source and observation date are required before correcting an archived value.

Full research checks run in a separate hidden, below-normal-priority process. The five-minute monitor launches it between 03:00 and 05:00 Beijing time when the last completed baseline is at least seven days old; a failed attempt retries on a subsequent night, at most once per local date. A process lock prevents concurrent workers. The worker copies only the six owned research/calendar/archive/provenance tables in short read batches, then replays retained history changes to a short consistent history cutoff. Other tables have individual copy windows; fetch-only metadata retains copy-time values. Busy source reads back off without holding a transaction, within a ten-minute copy budget. All full row scans, counts, quick-check and foreign-key checks then run against the private copy with a twenty-minute budget. Only a completed scan replaces the previous accepted copy. Failure retains the previous completed report and remains visible; an eight-day-old baseline is stale. These research-copy checks do not establish physical integrity of the original business database, independent upstream accuracy, or fields lacking validation rules. Original-database integrity and archive hashing remain owned by backup/restore verification.

The worker can be invoked manually from `platform-api` with `.venv/Scripts/python.exe -m app.data_audit_history --source <absolute-business-database-path> --directory <absolute-audits-directory>`. Results are `data/audits/history-full.json` and the accepted `history-full.sqlite`; the worker alone owns its unfinished `history-copy.sqlite`. The HTTP audit endpoint only reads persisted results and never starts a scan. Five-minute scans do not run upstream business refreshes, place orders, repair data, or change trading authorization. Standalone external delivery for whole-host outages is not configured by this feature; station-internal notifications require a running browser and reachable service. Use the existing watchdog and independent operational monitoring for process/host outages.

## Standard local startup

From the repository root on Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\dev-platform.ps1
```

Expected local endpoints:

- Platform Web: `http://127.0.0.1:4373/index.html`
- Platform API: `http://127.0.0.1:8000/health`
- Platform Execution Runtime: `http://127.0.0.1:8100/health` when execution integration is required

The local platform is supervised independently from the Codex or terminal shell. `Global Variable Platform Supervisor` is a Windows logon task that runs `scripts/dev-platform.ps1 -Action supervisor` under the interactive user and keeps one watchdog running. The watchdog alone recovers failed service health checks. `Global Variable Platform Supervisor Pulse` is an independent one-minute task that starts the registered supervisor task when it is absent. Live Write is read from both running backends when available and is never enabled from a saved flag. This is service lifecycle management, not the retired 72-hour notification sampling job.

After a reboot, a saved service PID may belong to another process. If the expected service port has no listener and the saved process start time does not match, watchdog recovery leaves that reused PID untouched and starts the missing service with a new managed record. A conflicting listener or changed identity on an occupied service port still blocks recovery. The existing three-recoveries-per-hour limit and Live Write restrictions remain in force. A stale PID must not consume recovery attempts solely because Windows reused its number.

Both scheduled actions enter through `pythonw.exe scripts/launch-platform-child.py --wait`, which creates the PowerShell worker with `CREATE_NO_WINDOW`, waits for it and propagates its exit code. Starting a console executable directly from an interactive scheduled task can open Windows Terminal on every pulse even while services remain healthy. `scripts/configure-platform-supervision.ps1` updates the two existing task actions to the exact repository script paths, preserving their triggers, principal and restart policy; it does not restart business services. Do not re-import obsolete XML actions from `.codex` that directly launch PowerShell. Scheduled output appends to `logs/scheduled-supervisor.*.log` and `logs/scheduled-pulse.*.log` under `.codex/dev-platform`.

The waiting launcher owns only its direct scheduled worker through a Windows Job Object with kill-on-close. Descendant watchdog/service launches break away and retain their independent lifecycle, so stopping the supervisor must end its worker without killing business services. Task stop completion is asynchronous: wait for the prior worker to exit before evaluating orphan status. Verify both the actual stop/pulse-recovery chain and visible console creation; task exit code alone is insufficient.

The 2026-09-19 outage review reproduced conflicting recovery owners, a watchdog parent-PID check invalid after detached launch, and a pulse script that failed when the supervisor was missing. The supervisor now checks the watchdog process signature, freshness and trading mode without relying on its transient launcher PID. A Windows task result of `0xC000013A` shows termination, but does not by itself prove a process crash; stopping or replacing the task during maintenance can produce it. The cause of earlier individual Caddy exits remains unproven without process-exit evidence.

Bybit read failures caused by a remote TCP reset are handled at the Runtime connection boundary: the affected account session is discarded and rebuilt before one bounded read retry. This protects account/history synchronization without retrying venue rejections or submitting duplicate writes.

Account health is per account. During this incident `account_mt5_short_term_a` separately returned `MT5 initialize failed` (`IPC initialize failed, Process create failed`) while `mt5-live-main`, `bybit-live-main`, and the Bybit monitoring account continued to answer. That is an MT5 terminal-process availability problem for the optional short-term monitoring account, not a Platform API/Web disconnect; it must remain visibly degraded until that terminal can be initialized.

### Reversible local web publication

The Windows Caddy template keeps idle Platform API connections for three seconds, below Uvicorn's five-second timeout. Keep this relationship when changing either service. A stale upstream connection can reset a login POST and return 502 while health and other API reads succeed.

For interactive performance acceptance, run `node scripts/measure-local-interactive-latency.cjs 20 5000` from `platform-web` with the configured local demo credentials. It measures real login-to-data and rates-page navigation and records the overlapping account and audit jobs. Retain measurements across two trading sessions and a normal production refresh to establish the longer-run 2-second login p95 target. Slow API requests log database call and commit durations, busy errors and active workers. SQLite call time includes any internal lock wait. A timed-out source batch logs as a background deferral. Check `managementProjection.historyPhase` in `/health/monitors` for backfill, catch-up or ready. An API restart resumes the persisted audit cadence and briefly reuses fresh management results while interactive routes become available.

The local Caddy template serves content-hashed `/assets/` files from `.codex/releases/web/shared/assets/` with a one-year immutable browser cache. Publication seeds this shared store once from retained timestamped releases, then adds each build's hashed assets there before updating the release marker; hashed assets are not copied into the new timestamped release. Ten still-active gold chart PNG originals retain their exact `/images/gold-references/<name>.png` URLs and no-cache release behavior: publication hashes each source into `.codex/releases/web/shared/gold-originals/` and creates a same-volume NTFS hard link at the original release path. Existing object bytes are hash-verified; failure to create a hard link fails publication rather than falling back to another duplicate copy. Hard links require the shared store and release root to be on the same NTFS volume and the process to have filesystem permission. Conflicting content under an existing immutable filename fails publication. Keep these assets available across release switches: an already open page can request an older lazy chart chunk later, and serving assets only from the latest release causes 404 errors and failed chart modules. HTML, runtime brand configuration and other mutable files still come from the selected release with `no-cache`. Missing hashed assets return 404 rather than the SPA index. API responses retain their existing cache policy. Verify old and current chunk responses and the served headers after publication; never apply immutable caching to the SPA index or `_app.config.js`. Run `powershell -NoProfile -File scripts/test-static-web-assets.ps1` for the retention, shared-only immutable-asset, hard-link, and immutable-content regression checks.

To build a validated, timestamped local release under `.codex/releases/web/`:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\publish-local-web.ps1
```

The script requires a verified portable Caddy at `.codex/tools/caddy/caddy.exe`, validates the candidate `deploy/Caddyfile.windows` configuration, and only then updates the local release marker. It preserves the previous marker as `previous.json`. It does not enable trading, change accounts or databases, register a service, or stop an existing web process. Activate the prepared release with `scripts/dev-platform.ps1 -Action restart-web`; the lifecycle lock serializes the Web switch with recovery. Web activation and rollback leave the watchdog and both backends running and do not require a backend mode probe. If Web later needs recovery, the watchdog reads the selected release again. `restart-api` similarly replaces only Platform API for backend maintenance, subject to the live maintenance checks in the acceptance runbook. `restart-runtime` replaces only Execution Runtime, preserving API/Web and the verified trading mode; it remains subject to the same live maintenance checks.

After a published `restart-web`, read the acceptance result printed outside the lifecycle lock. Rerun it at any time with `platform-api\.venv\Scripts\python.exe -B -X utf8 scripts/local_release.py` from the repository root. This only reads local services and the existing database preflight. It does not launch jobs or change trading mode.

- `engineering` checks Web input and entry fingerprints, version declarations against the running API and Runtime, API health, the 4373 API proxy and the migration ledger. The Web entry digest covers index HTML, runtime config and directly linked JS/CSS. It does not cover every lazy route. A changed worktree or older marker without fingerprints cannot verify as the current build. A nonzero verifier exit means engineering acceptance failed. The Web switch remains independent of backend availability.
- `monitors` compares the watchdog and worker replies with `app.monitor_health.MONITORS`. Register any new monitored worker there. A missing report, a stalled task and a disabled task have separate states. This inventory covers the API monitors, not every external scheduler.
- `data` reads the persisted audit summary. Inspect `/risk/data-audit` for affected sources, dates, disclosure or pause states and causes. Attention, stale or unavailable business evidence does not roll back a Web release. A successful process exit alone does not establish business readiness.

The published Web serves copied build artifacts on `127.0.0.1:4373`; source edits have no effect until the next publication. API routes are proxied before SPA fallback; GET `/login` is the frontend login page. When a release marker exists but its files are invalid, startup fails explicitly instead of reverting to development mode. Without a release marker, the original Vite development path remains available. For source development alongside the published Web, run `corepack pnpm dev --port 5173` in `platform-web`.

Rollback: restore `.codex/releases/web/previous.json` over `current.json`, then run `restart-web`. To return from the first publication to Vite, move the single `current.json` to `current.disabled.json` before `restart-web`; keep the release files for recovery. No bulk deletion is needed.

Each managed service start writes separate UTC timestamped stdout/stderr files under `.codex/dev-platform/logs/`. A short-lived launcher passes file handles directly to the child, so logging continues after the launcher exits and cannot block on a parent-owned pipe. Python runs unbuffered so diagnostic output appears promptly. Restarting a service does not overwrite its previous logs. Retention cleanup is a separate operator action. Account/history read failures remain visible through monitor health and do not restart healthy API/Runtime processes. Runtime omits HTTP 200 access entries for the high-frequency read-only `GET /v1/market-data/events` poll. Errors, writes, and other routes retain their access records.

Default state is Simulation/Fake Gateway with Platform and Runtime Live Write disabled.

When Live Write is already enabled, the local watchdog recovers repeated health failures only after identity checks. It reads the Runtime journal before interrupting API/Runtime: unresolved `processing` or `result_unknown` commands keep backend recovery blocked; an empty journal permits recovery because no in-flight write is present. A single probe or file/network exception is recorded as degraded and the watchdog continues its loop. Trading-mode change, missing/changed process identity, cooldown and hourly recovery limits still prevent unsafe recovery. `scripts/tests/test_platform_watchdog.py` exercises the mocked recovery branches, including Windows PowerShell 5.1 array behavior.

Account current observations and historical/financial jobs report separate health. A history error is investigated through `accountHistory` and the account financial sync fields, not by restarting a healthy observation loop. Host clock maintenance uses Windows Time; starting/configuring that service requires appropriate Windows privileges. Venue signing offset correction does not replace host clock synchronization.

For the approved host clock repair, run `powershell.exe -NoProfile -File .\scripts\enable-windows-time.ps1` from an Administrator PowerShell at the repository root. It enables the existing Windows Time service, resynchronizes using its already configured source and prints the resulting status. It does not change MT5 server timezone, trading mode or order state. An access denial or nonzero resync result is an incomplete repair, not successful synchronization.

## Safe local verification

For chart lifecycle regressions, run
`node --test scripts/test-echarts-lifecycle.cjs` from `platform-web`. The shared
ECharts hook keeps only the latest pending options while hidden, applies them
when the container gains size or its KeepAlive page reactivates, and prevents
late asynchronous results from recreating an unmounted chart. Hidden charts
must not recursively retry on a timer. These isolated lifecycle tests do not
replace actual browser navigation, resize and scrolling acceptance.

The following focused checks run from the repository root, do not start long-running services or external connections and do not require credentials or Live Write. They use repository files, temporary paths and mocked or synthetic inputs; install each package's declared development dependencies first.

Documentation links and authority consistency:

```powershell
.\platform-api\.venv\Scripts\python.exe .\scripts\check-documentation-consistency.py
```

Financial AI API contracts, local secret-file isolation and permissions:

```powershell
$previousDatabasePath = $env:VG_DATABASE_PATH
$temporaryDatabasePath = Join-Path ([System.IO.Path]::GetTempPath()) ("vg-financial-ai-test-{0}.db" -f [guid]::NewGuid())
$temporaryWalPath = "$temporaryDatabasePath-wal"
$temporaryShmPath = "$temporaryDatabasePath-shm"
$testExitCode = 0
try {
  $env:VG_DATABASE_PATH = $temporaryDatabasePath
  Push-Location .\platform-api
  try {
    .\.venv\Scripts\python.exe -m pytest tests/test_financial_ai_routes.py -q
    $testExitCode = $LASTEXITCODE
  } finally {
    Pop-Location
  }
} finally {
  if ($null -eq $previousDatabasePath) {
    Remove-Item Env:VG_DATABASE_PATH -ErrorAction SilentlyContinue
  } else {
    $env:VG_DATABASE_PATH = $previousDatabasePath
  }
  if (Test-Path -LiteralPath $temporaryDatabasePath) { Remove-Item -LiteralPath $temporaryDatabasePath }
  if (Test-Path -LiteralPath $temporaryWalPath) { Remove-Item -LiteralPath $temporaryWalPath }
  if (Test-Path -LiteralPath $temporaryShmPath) { Remove-Item -LiteralPath $temporaryShmPath }
}
if ($testExitCode -ne 0) { throw "Financial AI tests failed with exit code $testExitCode" }
```

Hedge Board research orchestration, last-known-good behavior and local-data path isolation:

```powershell
Push-Location .\platform-api
.\.venv\Scripts\python.exe -m pytest tests/test_research_service.py tests/test_research_local_data.py -q
Pop-Location
```

Hedge Board frontend market-detail transformation:

```powershell
Push-Location .\platform-web
corepack pnpm test:hedge-board-market-detail
Pop-Location
```

These checks do not prove an upstream provider is reachable or current. Provider availability and browser-level review are separate validations and must not be inferred from an isolated pass.

## Health checks

```powershell
Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:4373/index.html"
Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8000/health"
Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8100/health"
```

```powershell
Get-NetTCPConnection -LocalPort 4373,8000,8100 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,State,OwningProcess
```

## Controlled live acceptance

Normal startup and deployment do not authorize Live Write. Instruction-bounded controlled-live validation, fail-closed two-leg handling, EOD reconciliation and forced reset are governed by [`LIVE_ACCEPTANCE_RUNBOOK.md`](LIVE_ACCEPTANCE_RUNBOOK.md).

## Result Unknown

When an external result cannot be proven:

1. preserve `result_unknown`;
2. do not submit the order again;
3. inspect the Runtime journal and venue order/fill evidence;
4. reconcile Platform state only from persisted facts;
5. escalate contradictory or absent evidence;
6. keep Live Write disabled until resolved.

## Hedge Board research data

The Hedge Board is read-only research functionality. A-share data is refreshed by the Platform API lifecycle worker and committed to the SQLite `research_a_share_*` snapshot/history tables. Scheduled production refreshes are eligible only on dates present in the cached China exchange trading calendar after 15:05 Asia/Shanghai; missing calendar coverage defers the run. A successful run is not repeated for the same local trade date; a partial/error run remains eligible at the configured cadence until a complete snapshot is available. An authorized manual refresh can be used for repair. The browser reads `/api/v1/research/a-share/*` only; it must not call Vibe Research, AKShare, Eastmoney or other upstream providers.

To pause the worker for an isolated test, set `VG_RESEARCH_REFRESH_ENABLED=false`. To adjust cadence, set `VG_RESEARCH_REFRESH_INTERVAL_SECONDS` (minimum effective interval is 60 seconds). A refresh run is guarded by a process mutex and records `running`, `ready`, `partial` or `error` status in `research_a_share_refresh_runs`. Failed modules never erase an existing meaningful snapshot.

An explicitly authorized operator can trigger one refresh with `POST /api/v1/research/a-share/refresh`; normal page loads use `GET /api/v1/research/a-share/dashboard` and remain read-only. `GET /api/v1/research/a-share/refresh-status` exposes the latest run state.

Historical bootstrap is a one-time operation, not a runtime dependency:
`platform-api\.venv\Scripts\python.exe scripts\backfill_a_share_history.py --vibe-root <reference-root>`.
The imported rows are tagged `vibe-research-historical-backfill`; subsequent updates come from Platform-owned adapters.

To explicitly seed or repair the eight dashboard index series, run
`platform-api\.venv\Scripts\python.exe scripts\collect_a_share_index_history.py` from `platform-api`. The collector uses direct public Tencent daily K-lines for the four broad benchmarks and Eastmoney index K-lines for the four theme indexes, then performs one all-or-nothing SQLite upsert. If any source does not return all eight series, it writes nothing and must be retried after source availability is restored.

To seed the tracked stock-pool history used by the 5-day, 20-day and YTD views, run
`platform-api\.venv\Scripts\python.exe scripts\backfill_a_share_stock_history.py` from `platform-api`. It reads the Platform-owned pool definition and writes only after every tracked symbol has a usable Tencent adjusted daily series.

When a source is delayed or unavailable, verify the dashboard status and the local refresh logs before intervention. Preserve the last meaningful observation as explicitly stale where the data contract permits it. External research links open at their original provider and are not part of the Platform service health boundary.

## Backup and recovery

2026-12-15 下午本机将 `platform-api/data` 切换为指向 `D:\自营数据库\hedge-board\platform` 的 NTFS 目录联接。业务库、报表库、研究归档、审计、头像和新增标准备份从该目录读写。研究库仍在同级 `research`。代码、执行运行时日志和开发工具保留在 C 盘。两个入口对应同一份活动数据，禁止借清理旧路径的名义删除联接内文件。启动前核对 D 盘可用、联接指向和现有数据库，避免在错误目录初始化空库。

原 C 盘数据目录移至项目同级 `全球变量平台-数据备份\20261215`，包含下文凌晨的业务及报表回退点和旧标准备份。其父目录有同一停写窗口的 `strategy-research-20261215.db`、`transfer-hashes.json`、`archive-hashes.json` 和迁移日志。校验文件中的相对路径以原目录为准，research-copy 指独立研究库副本。旧备份单独离线保管，不计入新的标准备份目录。新增重要备份需另行跨盘保存。

恢复前先停写、留存切换后新增的数据和归档，在隔离目录校验并对账。需迁回时应将最新一致副本准备在 C 盘，停写复核后将原联接改名留存，再把已验证的目录切换为 `platform-api/data`。复核独立研究库路径、游标、服务健康及新增写入，禁止用迁移前副本覆盖后续变化。

启用研究的本地 API 在数据审计后按 24 小时间隔启动低优先级独立进程，统计结果保存在业务库旁的 `audits/storage-inventory.json`。北京时间每天保留一条完整快照，最多 31 条。分片硬链接去重，NTFS 压缩文件按占用计，部分目录读取失败时不计算增长。需要重新建立基线时，确认没有统计进程后从 platform-api 目录运行 `.\.venv\Scripts\python.exe -m app.storage_inventory`。

仅界面变更沿用现有恢复点。迁移、回填前按影响范围备份，同批操作需要独立回退才另建快照。Windows 上新建的标准 SQLite 备份优先启用透明压缩。业务及研究备份工具成功校验后记录 `.storage-verified.json`，各自最近两份有效记录标为近期保留。旧包缺凭据时不得推定已验证。迁移和交易证据、指定保留目录（`PINNED`）、整包及其共享分片继续保留。更早的普通副本仅供复核，重新校验恢复点并完成隔离演练后由用户决定是否清理。没有自动删除任务。

2026-12-15 本地维护的原件在各库同级 `storage-rollback-20261215T003525` 目录内。C 盘含原业务库和管理报表库，D 盘含原研究库。保留两个目录、对应的 SHA-256、行数记录及研究归档。它们是同机回退点，不能单独替代含分片的异地备份。需要回退时先停止写入并保全当前状态，在隔离目录核验散列、库完整性、迁移版本和分片，按下方流程验证。已产生新写入时要先对账并补齐新增记录，禁止直接覆盖或倒退采集游标。旧版报表读取器使用匹配原件，或从对应业务库重建报表库。

业务库和研究包分别核对时间。分库时，研究包的 `platform.db` 只含研究库。每次备份或迁移前核对可用恢复点，定期在独立目录演练。以下命令从仓库根目录读取既有备份，目录变量应指向各自的备份目录。

```powershell
$python = '.\platform-api\.venv\Scripts\python.exe'
$ops = '.\platform-api\scripts\strategy_research_ops.py'
& $python $ops verify-business --destination $businessBackup
& $python $ops verify-backup --destination $researchBackup
```

- 业务库用 `backup-business` 创建独立备份。`verify-business` 只读核对 `business-platform.db`、同名 SHA-256 文件、SQLite 完整性和迁移账本。缺文件、校验不符、日志未合并或迁移冲突时停止。`migrationPending` 表示启动副本前还要评估迁移。
- 另复制到空目录，核对散列与关键表行数，在副本上执行恢复安全状态处理并确认全局 Kill Switch 开启。隔离所有写入路径，禁用外联、交易和后台任务，启动隔离 API 验证健康、交易安全和历史审计读取。不得让副本指向运行中的数据库或交易运行时。
- 研究包按[研究恢复步骤](#research-database-and-acknowledged-spool-recovery-2026-10-28)独立复制并校验清单和所有分片，再从恢复目录读取目录表和样本分片。分别记录两个恢复点，演练不切换在用库。

## External deployment configuration

Repository deployment configuration uses required neutral variables and provides no server-specific defaults:

```text
PLATFORM_WEB_DEPLOY_DIR
PLATFORM_WEB_PUBLIC_URL
PLATFORM_API_DEPLOY_DIR
PLATFORM_API_PUBLIC_URL
```

Configure them in the external CI/CD or operator environment. Missing variables must fail deployment clearly. Repository files do not prove that any server, domain, proxy or external variable is configured.

## Safety

Do not reset databases, delete runtime evidence, enable Live Write, alter production routes or restart external services as routine repository maintenance. Generated dependencies and local data are ignored; do not remove them as a performance shortcut.


## Strategy research capture and archive

From the selected checkout, use `scripts/start-strategy-research.ps1 -Action check` before activation. It checks SQLite durability, the migration ledger, the configured Runtime owner and both Live Write settings. `-Action start` requires all three standard ports to be unowned and delegates to the existing managed launcher. For an up-to-date schema it starts without creating or verifying a full research backup. With pending migrations it creates and verifies the research package before launching. If research and business use separate SQLite files, it also creates and verifies `business/business-platform.db` with a SHA-256 sidecar before the managed initializer runs. Failed backup or verification stops startup and preserves the existing recovery points. The research maintenance entry explicitly enables the research worker and projection, and keeps the existing service ownership and Live Write checks.

Runtime activation is `VG_RUNTIME_RESEARCH_CAPTURE_ENABLED=true`; Platform is `VG_STRATEGY_RESEARCH_ENABLED=true`. Both default false. Configure the existing Bybit account owner via `VG_RUNTIME_RESEARCH_BYBIT_ACCOUNT_ID`; the fixed MT5 primary account and instrument mapping remain existing configuration. Capture is independent of the browser. The public Runtime batch contract is local read-only and must retain the existing Runtime network exposure policy. Research startup does not grant credentials, external deployment or trading authority.

Before an authorized owner cutover, confirm free disk, expected directories, current branch/dirty files, database path/migration, actual Bybit/MT5 owners, TLS/proxy policy and Windows/native clocks. Record `w32tm /query /status`; do not silently enable or repair OS time services. Verify native MT5 source timestamps separately from local UTC, preserving raw values and any explicitly verified conversion version. Until verified, cross-clock samples remain excluded.

2026-10-28 research storage cutover: new Bid/Ask and paired spread history is sampled once per UTC minute; execution quotes stay real-time. Historical evidence records that the old 150GB spool was moved to `execution-runtime/data/market-spool-cold-20261028` after a stopped-service directory move; the referenced cold directory is absent in the current state, so this is not a current disposal target. The original active path retains the committed consumer cursor anchor and all history cursor JSON files, with a 2GB local `.env` budget. Sealed Parquet archives and SQLite manifests stay in place. Do not point the consumer backwards or remove its anchor. Frozen catalog verification evidence is under `D:\自营数据库\hedge-board\research\recovery-20261028`; checksum/footer/cursor-chain verification and three source parity samples do not claim a full 150GB event-by-event comparison.

Minute-history maintenance evidence: `D:\自营数据库\hedge-board\research\minute-history-20261028` contains `source-manifest.json`, reproducible read-only extraction/verification scripts, `data/*.parquet`, row counts/checksums and `verification.json`. The frozen snapshot covers only its manifest cutoff; ongoing production continues separately in the existing archive. The formerly referenced 150GB cold spool is already absent; no disposal instruction applies to that nonexistent directory. Do not delete the active `market-spool`, its consumer anchor/history cursors, `strategy-research` or `platform.db`. This does not authorize deleting transaction/account facts or truncating the online research projection.

Monitor Runtime `/v1/market-data/status` and Platform `/api/v1/research/strategies/data-status` for source gaps, queue/drop count, spool/free space, last received/durable/published watermarks and capture errors. Data audit warns when spool usage reaches 80% of its configured budget and errors at the budget; raising the budget requires checking free disk and does not establish archival retention. The daily capacity estimate is extrapolated only from the measured archive window; it is not a measured full-day rate. Calendar coverage, end-to-end latency and backup status must not be inferred from a listening port. A 60-second REST scan, replay backlog and a provisional quote are separately labeled.

For local dashboard artifacts marked `daily_business_day`, the audit gives retrieval age a 72-hour weekend window and separately warns when the source observation date predates the previous weekday. A producer's explicit stale/partial state remains visible. This does not certify exchange holidays or manufacture a newer observation.

`platform-api/scripts/benchmark_strategy_research.py` runs an isolated synthetic spool-to-Parquet/SQLite pressure and concurrent-read probe. Synthetic results are not real Bybit 20ms latency, MT5 coverage, live fill quality or 24-hour acceptance. Real validation still requires native-stream continuity, MT5 same-ms batches, reconnect/reboot gaps, backlog recovery, clock checks and a full day of CPU/RSS/disk/latency evidence. Capacity pause, corrupt-tail recovery, orphan replay, manifest checksum and backup restore each need explicit evidence. Never delete old spool/shards to make a failed capacity test pass; archival retention is an operator action within the file-deletion rules.

The trading API keeps the research worker and SQLite serving projection disabled. If the projection has grown the business database, stop the managed services, create and verify an online backup with `platform-api/scripts/strategy_research_ops.py backup` and `verify-backup`, then run `platform-api/scripts/compact_research_projection.py --backup <verified-directory>`. The command checks integrity, recreates the empty projection tables, runs `VACUUM`, and reports preserved business-table counts; it never removes the Parquet catalog or backup. Start the managed services again with `scripts/dev-platform.ps1 -Action start -EnableLiveWrite:$false` and verify all three health endpoints, Runtime unresolved-command counts, and `health/monitors` before returning the platform to use. Rebuilding the projection is a separate authorized maintenance run and must not be enabled in the normal trading API.

For long-running operation, `platform-api/scripts/compact_observational_history.py --database-backup <verified-sqlite>` applies retention to market-spread and account-observation snapshots: full recent data, hourly for 14 days, and daily for 400 days. It requires a stopped service window, checks the database-only backup and SQLite integrity before changing data, preserves orders/fills/financial facts/research catalog rows, and runs `VACUUM`. A run that keeps row counts unchanged is expected when all current observations are inside the retention windows; it still establishes the policy for future growth.

The cross-spread snapshot endpoint and execution preflights do not write market history or acquire its sampling lock. Only the background market monitor requests persistence, at most once per configured `VG_CROSS_SPREAD_MARKET_SNAPSHOT_INTERVAL_SECONDS` for each strategy instance. Migration 37 supplies the covering created-time index for that sampling guard; do not substitute source observation time for ingestion time. A stale Runtime fallback remains readable but is not persisted as a new observation. Do not increase browser polling frequency as a way to collect history; high-frequency research belongs to the Runtime Parquet/archive path. `fetchLatencyMs` measures each Runtime leg's quote-plus-position read, not browser round-trip time or source quote age; an MT5 closed-session tick retains its original time and cannot authorize execution.

MT5 worker window maintenance filters process names before reading and resolving executable paths, then hides only windows belonging to the exact configured Terminal path. Do not resolve every host executable on each IPC loop: that synchronous maintenance competes with quote/account reads and consumes CPU even while idle. Process exit/access-denied races are skipped; matching another Terminal by name alone is forbidden. SDK identity verification, periodic window hiding and trading permissions remain unchanged.

Backup verification compares every sealed raw/derived shard and experiment-result artifact against the backed-up SQLite catalog before checking file checksums. A missing experiment entry in the manifest fails verification even when all listed files are intact. Native Bybit source health advances only for accepted raw callbacks; MT5 empty intervals are reported as `empty_range`, not as new tick coverage.

If a candle serving projection has internal holes but the sealed Parquet catalog
contains the missing candles, restore from that catalog before requesting another
venue backfill. `platform-api/scripts/restore_candle_projection.py` takes explicit
timezone-aware candle `--start/--end` and archive receipt `--received-start/--received-end`
bounds. Run from `platform-api` so the configured archive path resolves correctly.
It verifies each selected shard checksum, accepts only unflagged one-minute BTC/XAUT
linear trade candles, and inserts absent natural keys only. Existing observations,
archive files and collector/projection cursors remain untouched; repeat execution is
idempotent. Keep the emitted counts with the local maintenance evidence. The normal
cumulative-movement worker detects recoverable missing days and rebuilds its derived
series after the shared projection is restored; verify its API and actual chart too.
This repair does not resolve Runtime spool capacity pauses or establish retention.

Use `platform-api/scripts/backfill_funding_research.py` from `platform-api` for bounded Bybit funding-page repair. Provide a new `--backup` path for the verified research SQLite snapshot and the optional v0.18.0 `--archive` folder containing the original Bybit settlement CSV and metadata. The bootstrap fills absent keys; `--settlements-only` checks the current and earlier settlement history without scanning prices. `--five-minute-only` fills recent native five-minute trade candles and available paired-index candles. `--extend-five-minute` continues backwards from each stored stream’s first close in bounded idempotent batches. `--extend-open-interest` fills earlier native daily OI. Verify complete candles and the expected instrument identity before counting coverage. Use the normal Windows proxy and TLS settings. Browser chart requests only query the serving projection.

For historical XAUUSD+ research, `backfill_cross_spread_history.py --reference <paired-check-csv> --backup <new-snapshot>` reads only closed M5 bars from the approved local Runtime and verifies the timestamp mapping against the prior native replay. The terminal M5 capacity is independent of native tick retention. For earlier periods, `execution-runtime/scripts/export_xauusd_research_m5.py` reads the active Bybit-Live-2 account in disabled-write mode without switching the logged-in account, stores only the last bid per five-minute interval and checks each day against native M15 controls. Arguments `--native-start` and `--native-end` use the terminal's UTC-encoded native labels. Pass the verified output directory to `backfill_cross_spread_history.py --ticks-directory <folder> --backup <new-snapshot>`. Preserve source hash, native/UTC timestamps and source type. Do not transfer the fixes to live quote clock calibration.

On a market spool ownership error, verify the Runtime listener and the process that still holds the lease. Stop only a verified orphan of the same collector. Before resuming a missing checkpoint segment, verify that SQLite's last committed cursor, the last Parquet file SHA-256 and the spool's persisted ACK match. Runtime can continue from the first retained frame only from that exact, older ACK, and persists a capture-gap event before resuming. Other missing cursors remain fail-closed. A restored watermark does not recreate the missing native frames.

Historical catch-up is owned by the same Runtime lifecycle. `price-<category>-<symbol>-<type>-1m.json` in the existing spool stores the configured retention-window one-minute scan cursor (365 days by default via `VG_RUNTIME_RESEARCH_PRICE_HISTORY_DAYS`), rows returned and empty windows; five core streams take turns with at least 500ms between requests and five seconds between catch-up rounds. When the configured floor moves backwards, the cursor status becomes `backfilling` and requests the missing older windows before returning to the live tail. Once caught up, the loop checks for newly closed bars every minute. Funding and public borrowing use the separate five-minute rates loop. `mt5-history-cursor.json` resumes the initial three-day fixed-account scan; it does not change account login or native clock. Cursor publication follows spool fsync. Preserve old resolution cursors/raw shards; do not rename them to claim finer coverage. `history:*` source status distinguishes backfilling, caught-up and MT5 range-scanned; none establishes completeness across missing broker sessions. New MT5 research batches retain minute samples and native counts; legacy full-Tick archives remain unchanged. The browser history refresh reads only the local archive and cannot restart catch-up. Full historical hashing state must not grow with the warehouse: the derivation checkpoint keeps only a bounded recent-candle overlap, with raw revisions retained in immutable shards.

For a feature already integrated into the current local checkout, preserve its existing supervisor, pulse, account owner and database paths. After a verified online backup and confirming both write gates are disabled with no unresolved Runtime commands, use the existing `dev-platform.ps1 -Action restart` to load Runtime/API/Web changes; an API-only change uses `restart-api`. A different checkout or supervisor retarget is not required for ordinary research-page updates. MT5 interval queries hold their cursor until a fresh conservative UTC reference is available, preventing a fast host clock from advancing into future ranges. This query reference does not establish the broker Tick clock.


### Research database and acknowledged spool recovery (2026-10-28)

On this host, business storage remains `platform-api/data/platform.db`; active research SQL is `D:/自营数据库/hedge-board/research/strategy-research.db`, selected by `VG_STRATEGY_RESEARCH_DATABASE_PATH`. Keep both in backup scope. Before changing this path, stop API writers and use `app.strategy_research_database.migrate(source, destination)`; it refuses an existing target, preserves manifest rowids and checks copied row counts and SQLite integrity before publishing. Never point at a new empty database to cure a missing-file error. Current pre-cutover business snapshot and row-count evidence are in `D:/自营数据库/hedge-board/research/recovery-20261028/`.

Only the active research spool may now automatically recycle sealed files strictly before the verified committed consumer cursor. `archive-ack.json` is the durable receipt; Runtime status reports `acknowledgedCursor` and `reclaimedBytes`. Do not remove the cursor anchor, current writer, MT5/price-history checkpoints, Parquet or databases. If acknowledgement fails, examine the archive/cursor error; do not force advancement. Capacity failure after a prolonged consumer outage is still a capture gap requiring recovery; a finite spool is not a promise of unlimited offline recording. The old cold directory was already absent at this cutover and was not deleted by this task.

A consumer snapshot older than retained spool coverage must recover from its authoritative Parquet/catalog before resuming the current cursor. Research SQL can be rebuilt, but saved private drafts/experiments need their own database backup. The 2026-12-15 local split acceptance retired only the frozen business projection rows in an offline candidate. Preserve the pinned originals and the separate research catalog. Other installations require their own split acceptance before retirement.


Create a recovery point with `platform-api/scripts/strategy_research_ops.py backup --destination <new-backup-directory>`. Packages under the same parent can reuse checksum-addressed read-only shard objects by NTFS hard link. Older packages keep their original SQLite snapshot, manifest and shard paths. A verified duplicate at an old shard path can share the same read-only object and remains readable with `verify-backup`. Keep the package and shared objects on a filesystem that supports hard links for creation.

For an isolated restore, copy the package’s catalog, manifest and shard contents into a new independent directory as regular byte copies. Run `platform-api/scripts/strategy_research_ops.py verify-backup --destination <isolated-directory>` and point the isolated research catalog and archive paths to that copy to check actual reads. A writable restore uses its own shard files. Keep live consumers and their cursors on their configured paths during the drill.

The independent frozen backup `D:/自营数据库/hedge-board/research/recovery-20261028/isolated-research-backup` contains its research SQL snapshot (`platform.db` inside the package), `manifest.json` and 30,587 verified Parquet parts. Full checksum/catalog verification and offline research integrity passed. The archive root now resolves relative settings against `platform-api`, so maintenance commands do not silently resolve another directory when launched from the repository root. The pre-cutover business copy remains a separate backup; the research package does not replace it.

The pre-cutover business snapshot `platform-before-lifecycle-cutover.db` separately passed offline `quick_check=ok` and `foreign_key_check=0`. Online deep-check timeouts remain unverified checks; they are not database corruption and are not replaced with a false online success.


### MT5 / A-share source recovery (2026-10-28)

MT5 `mt5-cursor.json` owns live continuation; `mt5-recovery-gap.json` queues missed ranges into `mt5-history-cursor.json`. Preserve all three across restart. `mt5:clock` reports the live offset evidence and `mt5:clock_query` the actual SDK query mapping. Waiting for fresh calibration and yielding to account operations must not force a cursor advance or authorize trading. Current normalized quotes retain their native labels; historical backfill remains clock-unverified until separately supported. Never apply today's offset retrospectively.

Choice CSD returned error 10001029 (data limit exceeded) while CSS returned the exact requested daily close. The daily close worker uses CSS and validates the returned date. Do not repeatedly reauthenticate to cure a query quota limit. The 2026-10-28 Sina fallback is historical: after its same-day delay and CDR gaps were reproduced, A-share stock history switched on 2026-10-29 to Tencent native `newfqkline` forward-adjusted requests with full-window coverage and per-record provenance. Real production then reached all 143 tracked stocks for that date. Do not concatenate incompatible adjustment versions, relabel old dates or equate this scoped ready result with all-source recovery. HK production remains independent; source/date rules belong to [Research Data](../contracts/RESEARCH_DATA.md#2026-10-29-a股收盘历史主源替换).

BGeometrics' real 2026-10-28 HTML has an empty tbody; retained counts are not a fresh observation. The ETH reserve source explicitly announced wind-down; historical amounts remain flagged, not relabelled current. Neither case is fixed by suppressing validation or changing fetch timestamps. The audit resolves the archive root against platform-api when invoked from another working directory.
