# Database Schema and Migration Guide

SQLite remains the approved local Platform database. This document owns persistence rules; domain meaning belongs to the relevant contract.

## Authority classes

| Class | Examples |
|---|---|
| Reference/master | legal entity, fund, strategy, venue, account, instrument |
| Identity/access | users, sessions and recovery tickets |
| Command/execution | trade commands, orders, batches and Runtime evidence |
| Operational projection | monitoring positions, PnL and exit plans |
| Immutable financial fact | `financial_facts` |
| Formal projection | formal positions, PnL and NAV |
| Risk/approval | Kill Switch, execution risk and Live Trading Session |
| Reconciliation/operations | differences, reports, alerts and recovery evidence |

A table has one owner and one authority class.

## Shared infrastructure

- `app/database_connection.py` — configured path and transaction-managed connection;
- `app/database_bootstrap.py` — core bootstrap schema;
- `app/database_seeds.py` — fixed reference data;
- `app/database.py` — single application/CLI/test initializer: bootstrap and reference seed, then all Platform and user-product migrations in numeric order;
- `app/schema_migrations.py` — ordered, additive, checksum-protected migrations.

## Domain persistence owners

| Owner | Responsibility |
|---|---|
| `app/execution_risk_repository.py` | Kill Switch, risk policy, batch-risk snapshots and risk actions |
| `app/financial_fact_repository.py` | immutable financial facts and formal projections |
| `app/venue_reconciliation_repository.py` | venue reconciliation |
| `app/eod_reconciliation_repository.py` | EOD reports and reviews |
| `app/live_trading_sessions.py` | two-person Live session state |
| `app/cross_spread_exit_repository.py` | exit plans and lifecycle persistence |
| `app/strategies/funding_exit_repository.py` | Funding per-opening exit configuration, revision, one-shot claim, original close link and audit |
| dedicated identity repositories | users, sessions, notes and holdings |
| `app/research_a_share_repository.py` | collected A-share snapshots/history and shared core-pool configuration; personal focus remains in `user_research_watchlists` |
| `app/research_market_layout_repository.py` | account-scoped market-table groups, row identities and ordering; no quote or return facts |
| `app/live_venue_snapshot_sync.py` | atomic account monitoring frames, risk, synchronization status and append-only native venue events; the `positions` projection carries venue-reported derivative legs plus a balance-derived spot inventory leg for coins held on the account (spot inventory has no venue cost basis, so `average_price` stays null, and a reverse-signed spot leg reported mid-settlement is replaced by the balance rather than persisted) |
| `app/venue_identity_repository.py` | exact native order identity and legacy alias resolution shared by monitoring, management and Funding account checks; no new ledger |
| `app/strategy_financial_readmodel.py` | read-only management PnL derived from canonical fills and native events; no formal accounting writes |
| `app/strategy_research_database.py` | configured research SQLite connections and explicit offline copy; preserves legacy business tables and manifest rowids |
| `app/strategy_research_repository.py`, `app/strategy_research_projection.py` | research catalog, cursors, private experiments/drafts and rebuildable serving projections; no execution or formal accounting authority |
| Runtime journal/store owners | Runtime command, event and venue snapshots |

Router and pure-policy modules must not contain direct SQL. Services with a dedicated repository use that owner. Existing colocated transactional and read-model owners are explicitly bounded in `docs/architecture/non-repository-sql-allowlist.json`; this registry does not override stricter domain rules. The architecture check examines executable string constants recursively, excluding comments and docstrings. Venue reconciliation writes, including accepted-absence resolution and native-fill persistence, belong to `venue_reconciliation_repository.py`.

Strategy instruction planning reads native specifications before reserving the SQLite
writer. The short publication transaction rechecks the idempotency fingerprint and
Funding close capacity and original account/instrument identities, then commits the frozen plan, batch and legs together. A
concurrent identical request returns the winning persisted plan; it cannot publish a
second batch. This changes transaction duration, not schema or financial facts.

## Migration rules

1. Never edit an applied migration.
2. Add one monotonic version with a stable name and checksum.
3. Prefer additive DDL.
4. Test fresh, existing-row, repeated-startup and checksum-drift behavior.
5. Record ownership, compatibility and rollback/forward-fix behavior.
6. Do not insert real users, credentials, holdings or secrets.
7. Do not transfer authority between operational and formal data implicitly.

Execution-risk module refactors change ownership only unless an explicit migration changes DDL or persisted semantics.

## Market layouts version 38

Migration 38 adds `user_research_market_layouts`, keyed by authenticated
`(user_id, market_id)`, with a users foreign key, JSON identities, optimistic
`row_version` and UTC update time. It changes no existing market or trading
rows. Concurrent stale replacements return 409; empty layouts persist and JSON
null means defaults. Existing applications can ignore the additive table;
rollback does not require dropping it. Forward fixes use a new migration.

Four market-detail latest snapshots reuse `research_a_share_dataset_snapshots`
under `market_detail_us`, `market_detail_global`, `market_detail_gold` and
`market_detail_crypto`. Dataset quality is persisted separately from retrieval
and source dates; failed updates keep the previous observations. They do not
duplicate the strategy raw-price archive or claim historical tick retention.

## Management history read indexes version 35

Migration 35 adds a covering index for non-null account-risk history and an
instance-scoped time index for market-spread snapshots. These accelerate the
existing management projection queries without changing rows, decimal strings,
timestamp precision, timezone, valuation windows or financial classification.
They add disk space and index-maintenance work to writes; they do not compact
the database or authorize data deletion. Existing applications can read the
upgraded schema unchanged. Apply through the normal migration owner during an
approved local service update; do not edit previously applied migrations.

## Data audit persistence version 36

Migration 36 registers `data_audit_runs` and `data_audit_calendar` with the ordered
initializer. The audit and calendar modules own their contents, not their DDL.
Fresh databases no longer depend on starting the audit router to create them;
existing reports, calendar provenance and prior migration checksums are retained.
Repeated initialization is idempotent. This additive change remains readable by
the previous application; rollback does not require deleting reports or tables.

Root `data/` is ignored local output when a relative database configuration is
resolved from the repository root. It is not a fourth service or the normal
managed business database location. Preserve unexpected files for ownership
inspection; never merge or delete them as part of a structure check.

## A-share schema version 21

Version 20 remains immutable. Version 21 rebuilds the three research tables under their status checks and refresh-run foreign keys, repairing databases originally created by the retired repository DDL guard. Valid rows are copied unchanged; invalid statuses or orphan references abort and roll back the migration rather than being discarded. Migration DDL and its ledger entry share a savepoint.

`research_a_share_pool_config` is a singleton configuration row with ordered codes, version and update time. It imports the existing core-pool membership once. Market snapshots retain their own source and observation times; membership edits do not manufacture fresh prices. Personal focus uses authenticated `user_id` and optimistic `row_version` in the existing watchlist owner. The legacy global focus snapshot is retained but is not distributed to every account.

Initialize explicitly before application/CLI use. Research GETs never create or alter tables. Forward repair is tested on fresh and legacy schemas; running databases are not reset as part of validation.

## Strategy account schema version 22

Version 22 moves account synchronization/risk DDL into the ordered initializer, adds scope and raw risk payloads, and introduces `account_venue_snapshots` plus `venue_account_events`. The first retains each account's last successful frame and declared history coverage. The second retains native fill, fee, funding, swap and realized-settlement evidence across venue windows, keyed by `(account_id, source, event_type, external_id)`. An existing identity with conflicting financial content aborts the whole refresh. These are monitoring/source facts and do not silently become formal NAV or accounting facts.

Orders gain a venue payload without replacing their command identity; synchronization uses constrained updates rather than deleting and reinserting an order. `balance_snapshots.available_balance` becomes nullable while preserving prior rows and indexes. Unknown cash availability cannot satisfy admission. Existing financial fact table definitions are frozen in this migration for fresh databases.

Schema initialization precedes services and reads; management GETs perform no DDL. A successful frame, current positions, native events and last-success time commit together. Validation or persistence failure retains the previous frame and marks the attempt failed. Backward, foreign-account or malformed snapshots cannot clear positions. Old account-risk scope is `unspecified`, so old points cannot silently join a newly defined USD/UTA curve. Validation includes a read-only copy of the existing version-21 business database: upgrade to 22 and repeated initialization preserve execution-row counts and strategy bindings, with SQLite integrity check passing. Applying 22 to the original database is a separate deployment operation.

## Operational fill provenance version 23

Version 23 only adds `fills.origin`, `fills.source` and `fills.external_fill_id`. Existing rows default to `origin=legacy` with unknown source/native ID; their identifiers, quantities, prices and timestamps are unchanged. New execution confirmations use `runtime_confirmation`; native imports and monitor projections use `venue_execution`. Both represent increments within their own source stream. Runtime V1 wire fields and the execution ceiling remain unchanged.

Legacy aliases are resolved from existing order/account/instrument/native-order evidence, without renaming rows or creating a parallel alias ledger. Monitoring synthetic order IDs include account and instrument; monitoring fill IDs include account, source and native fill identity. A replay can reuse an old fill ID only with matching evidence. Command confirmations may have a different confirmation time from the native execution time: the immutable native event owns native replay validation, and monitoring does not rewrite the command confirmation.

An isolated copy of the existing version-22 backup passed upgrade to 23, two initializations and `integrity_check`. All original fields of 313 orders, 429 fills, 60 commands, 14 bindings, six positions and 222 native events were preserved. Four stored account frames replayed twice without inserting duplicate orders, fills or native events.

The Owner-authorized local maintenance on 2026-09-08 subsequently backed up both stores and upgraded the business database from 22 to 23. Backup and business integrity checks passed. Existing identities, bindings and external positions were retained; all original command, fill, instruction and batch fields matched the backup. Runtime commands, events and order routes were unchanged. Four configured accounts resumed successful read-only synchronization with both live-write gates disabled. Evidence is retained in `platform-api/data/backups/strategy-maintenance-20260908T115443Z/`, outside Git. This establishes this local installation's migration and read-only compatibility; it does not establish complete historical provenance, financial coverage or real-trading acceptance. Future upgrades use authorized maintenance; rollback uses the pre-upgrade backup or a forward repair, never relabeling or deleting historical financial facts.

## Capital monitoring schema versions 24–25

Version 24 adds `account_capital_movements` (native evidence, scope and nullable classified amount), `account_capital_coverage` (successful bounded reads), `account_capital_sync` (independent attempt/error state), and `account_valuation_rates` (timestamped USD rates). Version 25 records valuation source provenance. Amounts/rates remain decimal strings and timestamps UTC; unknown classification is null. Additive migrations preserve existing account, execution and accounting rows. Bybit UTA/Funding and MT5 history backfill starts at the earliest local equity observation. These tables support monitoring only; calculation semantics belong to `../contracts/LIVE_ACCOUNT_OBSERVABILITY.md`.


## Strategy research schema version 30

Migration 30 is additive under the existing initializer and checksum ledger. `strategy_research_repository.py` owns `research_strategy_parts`, `research_strategy_capture`, `research_strategy_experiments` and `research_strategy_drafts`. They are research metadata, not financial facts, commands or a second trading ledger. Runtime never opens the Platform database.

Source observations and derived events live in lossless decimal-text Parquet shards. Runtime has a checksummed append-only spool with a single-process lease; Platform has a separate publisher lease. Compression, fsync, footer/checksum checks and atomic rename occur before a short transaction atomically publishes the shard and matching derivation state/cursor. Rename-before-commit leaves a recoverable orphan; replay verifies identical content. Cursor conflicts fail. Corrupt/incomplete spool tails remain gap evidence. Current research capture retains L1 minute observations and separately labelled observed-minute OHLC; old high-frequency shards retain their original meaning. Temporal and aggregation semantics belong to [Research Data](../contracts/RESEARCH_DATA.md#2026-10-28-research-storage-lifecycle-cutover).

The 2026-10-28 approved reclamation only removes sealed active-spool segments strictly before a checksum/footer-verified, durably committed and acknowledged consumer cursor. The cursor anchor, current writer, history checkpoints, cold directories, Parquet and databases are excluded. Unacknowledged capacity exhaustion still pauses capture visibly; unlimited offline recording is not guaranteed. This is Runtime-owned acknowledged-spool recovery, not general archive deletion or permission for an agent to remove files.

SQLite journal mode and synchronous settings are not weakened. The ingest guard requires FULL or stronger; WAL additionally requires an upstream WAL-reset-fixed SQLite release (3.51.3+, the 3.50.7 branch or the 3.44.6 branch). Check the actually loaded library, not the sqlite CLI version. Existing DELETE/FULL installations need no WAL migration.

Research backup first snapshots the configured research SQLite, then copies exactly its sealed shard and experiment-artifact references with checksums. `scripts/strategy_research_ops.py verify-backup` checks integrity and manifest consistency in an isolated read-only restore. It does not copy an active spool as if it were sealed, or roll back a live trading database. Large result payloads remain in Parquet; SQLite keeps task status/summary/reference. Cancellation is checked during bounded computation; interrupted running tasks return to queued on restart. Rollback is disabling the two research lifecycle flags while preserving additive tables/files; original business database restoration requires controlled maintenance.

`VG_STRATEGY_RESEARCH_DATABASE_PATH`, when set, selects the separate research catalog, projections, cursors, private drafts and experiments through `strategy_research_database.py`; unset hosts retain their existing business-store location. A configured missing destination fails instead of creating empty history. Cutover is an explicit offline copy that preserves source tables, indexes and manifest rowids; it is not a new service or trading ledger. Business initialization still owns its ordered schema migrations; the copy does not introduce an independent migration authority. Back up both business and research databases plus referenced Parquet. The research package's legacy filename `platform.db` does not establish business backup coverage. Current host paths, verified backup locations and recovery across reclaimed spool coverage belong to the [Runbook](../operations/RUNBOOK.md#research-database-and-acknowledged-spool-recovery-2026-10-28).


## Strategy research serving projection version 31

Migration 31 adds `research_strategy_projection` and its single replay cursor under the existing migration owner. `strategy_research_projection.py` owns this rebuildable query layer: minute trade-price closes, minute funding indications, settled rates, public borrow observations, latest catalog values, and one-second spread buckets. Raw ticks/events remain in the original Parquet authority. Prices remain decimal text. No trading ledger or Runtime database access is introduced.

The existing Platform research lifecycle incrementally verifies sealed shards and upserts bounded batches of 500 derived rows, then commits the processed-part cursor and trailing spread-event state. A crash before cursor commit replays idempotent upserts. Trailing spread seconds are recomputed with the next shard, including the immediate predecessor, so split-shard durations match whole-sequence derivation. Projection progress is exposed separately; a rebuilding projection must not be described as complete coverage. HTTP reads do no projection writes, migrations, venue calls or Parquet scans for standard minute-history/one-second/chart-board requests. Explicit event-level replay and experiments retain the immutable Parquet path. Online SQLite backup includes the projection and cursor; existing DELETE/FULL durability is preserved.

## Funding exit configuration migration 39

Migration 39 adds `funding_exit_plans`, keyed by the original opening in `strategy_runs`. Decimal thresholds remain TEXT; revision compare-and-swap serializes configuration and trigger claims. A unique close key, frozen trigger quantity/quote timestamps, original account and linked close instruction preserve one business intent through restart. Configuration, trigger and close-link audit events share their owning transactions. No existing trading facts change and no plan is seeded or enabled by migration. Rollback retains this additive table or restores the authorized pre-upgrade backup; it must not erase a triggered identity. The linked instruction and existing orders/fills remain execution authority.

## Execution read performance migration 40

Migration 40 adds only the `(subject_id, event_type)` audit index used to verify batch flattening; it does not change evidence rows, journal mode, durability or transaction isolation. Native fee/financial reads load accepted timestamp corrections once per read operation and retain exact original-receipt, account, source and event identity checks. Fee lookups limit order and instrument-alias loading to the relevant accounts while retaining every competing command owner within each account. No cross-request cache is used: new receipts and correction decisions remain visible on the next read. Raw venue receipts, Decimal amounts and missingness retain their authority.

Funding 交易对目录读取先物化合格现货映射，再按标准化标的匹配永续，避免对两类完整目录做重复扫描。查询仍按场所、active 映射、complete 规格和原现货/永续类型筛选；仅优化查询，不改变目录、精度或迁移版本。

## Account observation lookup migration 41

Migration 41 adds lookup indexes for account/case-insensitive currency/current balance, account/actual observed instant/current risk scope, and account/scope/latest capital coverage. Timestamp expression indexes use the same `julianday` comparison as their existing queries, preserving offset-aware selection. No balances, capital-flow evidence, Decimal values, journal settings or scope rules change. Account performance reads restrict coverage to windows intersecting the requested points and parse each daily candidate timestamp once; missing days and unclassified flows remain unavailable.

## A-share source archive migration 42

Migration 42 adds `research_a_share_market_archive`, `research_a_share_price_history` and `research_a_share_archive_conflicts` under the existing ordered initializer. Market universe, source, definition version, industry level, raw payload, quality and observation date remain distinct; conflicting source records are retained as evidence rather than silently merged. `research_a_share_repository.py` owns persistence. This is additive research history, not a financial ledger; rollback preserves the tables and forward repair uses a new migration.

## History audit covering index migration 43

Migration 43 adds `idx_research_history_audit_cover` on `research_a_share_history(dataset, observed_at, fetched_at)` for bounded routine audits. Routine history inventory uses indexed dataset and date boundary seeks, without online full-archive COUNT/GROUP BY; unknown datasets remain discoverable and row counts are unspecified rather than estimated. Freshness uses the fetch time of the latest observation (latest fetch among rows on that observation), so an older-date backfill cannot make a stopped latest observation fresh. Per-asset/interval volatility checks seek in descending observation order instead of scanning the entire archive with MAX and JSON predicates. This reduces rollback-journal reader interference with login commits; journal mode, login deadlines and authentication protections are unchanged. It changes no source observations, timestamps, quality, Decimal values or financial facts. Audit payloads use lossless compression with existing JSON reports readable; compression does not turn a failed or timed-out audit into success. Existing SQLite durability and migration checksums remain unchanged.

## Incremental history audit migrations 44–45

Migration 44 adds date/window indexes and the audit-owned `data_audit_history_changes`, `data_audit_history_cursor` and `data_audit_history_findings` tables. Research-history insert, value/source/key revision and deletion triggers record changes in the same business transaction; fetch-only timestamp updates produce no change. The consumer validates bounded batches outside its short write transaction, then atomically commits findings and its cursor. Migration 45 timestamps the journal for retention: consumed entries are kept at least seven days for concurrent research-copy replay, with bounded pruning. Existing history predating installation is covered only by the separate full baseline, not implicitly by an empty change queue.

`data_audit_history.py` owns these rebuildable audit records and the private research-table copy/report. A failed copy or scan cannot replace the last completed snapshot; source identity and baseline age are checked when results are consumed. Full scans never open account or execution tables. The research copy is not a full business backup and its structure check does not prove original-database physical integrity. Rollback preserves additive tables and triggers or uses a forward migration; applied migration SQL/checksums must not be edited. No source observations, trading facts, authentication policies, journal mode or synchronous settings change. Scheduling and coverage boundaries are owned by the [Runbook](../operations/RUNBOOK.md#persisted-audit-results).

## Execution step timeline migration 46

Migration 46 adds `execution_steps`, an append-only table owned by `app/execution_steps.py`. One row is written per execution stage for one attempt: `trace_id`, optional `batch_id` / `order_id` / `command_id`, a per-trace `sequence`, `stage`, `status` (`passed`, `blocked`, `failed`, `info`), stable `reason_code`, original `reason_detail`, `status_code`, `duration_ms`, a small `payload_json` context and `occurred_at`. Three indexes cover trace, batch and order lookups.

The rows are diagnostic evidence, not trading state: the trading path never reads them back and the recorder is fail-open, so a failed write cannot change an order outcome. Rejected attempts are recorded even when no order row exists, which is why the table has no foreign key to `orders`. `GET /api/v1/trading/execution-steps` returns the ordered timeline; retention follows the same local maintenance window as other operational logs.

## Execution record migration 47

Migration 47 makes the full open/close chain durable and queryable instead of leaving it to be re-joined from six tables at read time.

`execution_records` holds one row per execution batch across both strategy lines. It stores the strategy key, action, direction, status, primary-leg symbol/quantity/average price, fee total and currency, the per-currency fee breakdown, notional, leg counts, ordered leg details, the batch risk row, the owning instruction, the correlated trace id and a peer record id that links a close back to its open (and vice versa). `total_fees` is always the sum of the legs: a fee charged in the base asset (a spot buy paying in BTC) is valued at its fill price and kept as `fee_breakdown_json` with the native receipt, the converted amount and an `estimated` flag. `realized_pnl`, `funding_fees` and `accounting_json` (v50) cache the bookkeeping snapshot computed by `app/funding_accounting.py`: gross fill, quote-asset fee, base-asset fee, net inventory, cash flow and all-in unit price per leg, the funding settlement (or the reason it is not known yet) and, when the counterpart exists, the open/close basis comparison with the realised result. They are a cache — the detail endpoint recomputes the same block from current evidence. A unique index on `batch_id` makes projection idempotent; `app/execution_records.py` upserts and is fail-open, so a projection error can never change an order outcome. Rows are refreshed when a batch reaches a terminal stage and again whenever the list or detail endpoint runs, which covers a crashed worker or an interrupted recovery; the detail endpoint also projects a batch that has no row yet instead of answering 404, and projecting a close refreshes the cached books of its open.

`execution_account_snapshots` is append-only and keyed by `trace_id` / `batch_id` / `instruction_id` / `account_id` / `phase`. It complements `account_venue_snapshots`, which keeps exactly one overwritten row per account and therefore cannot answer "what did the account look like when this trade was sent". The snapshot is derived from the last synced venue payload rather than a new venue call, so `quality_state` reports how fresh that source was.

`fills` gains `fee`, `fee_currency` and `fee_quality`. Per-fill fees were previously only aggregated into the account PnL ledger, which made them unrecoverable per order; the native receipt now backfills the column when the row was first created by a Runtime confirmation that carried no fee.

The tables are additive. Rollback is a forward migration, not an edit to applied SQL: projection can simply be stopped without touching trading facts.

## Funding attempt quote snapshot migration 48

Migration 48 adds `quote_bid`, `quote_ask` and `quote_at` to `funding_perpetual_attempts`. The orchestrator already read an authoritative book to price an attempt and then discarded it, so a completed chase or FOK could not be reviewed against the quote it was priced from. Each attempt now records the bid/ask and the read time in the same insert that declares the attempt, before any order is dispatched.

The columns are nullable and historical rows stay empty, which the execution-record detail reports as `unverified` rather than compliant or non-compliant. They are read-time evidence only: nothing prices, sizes, retries or reconciles from them, and the attempt's own `limit_price` remains the submitted value. Additive; rollback is a forward migration.
