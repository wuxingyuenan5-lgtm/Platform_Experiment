// Generated from FastAPI. Run pnpm generate:strategy-api; do not edit by hand.
export interface paths {
  '/api/v1/accounts': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Accounts */
    get: operations['accounts_api_v1_accounts_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Account */
    get: operations['account_api_v1_accounts__account_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}/balances/latest': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Latest Balance */
    get: operations['latest_balance_api_v1_accounts__account_id__balances_latest_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}/equity-history': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Equity History */
    get: operations['equity_history_api_v1_accounts__account_id__equity_history_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}/pnl/{instrument_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Pnl */
    get: operations['get_pnl_api_v1_accounts__account_id__pnl__instrument_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}/positions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Account Positions */
    get: operations['account_positions_api_v1_accounts__account_id__positions_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/accounts/{account_id}/positions/{instrument_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Position */
    get: operations['get_position_api_v1_accounts__account_id__positions__instrument_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/instruments': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Instruments */
    get: operations['instruments_api_v1_instruments_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/instruments/{instrument_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Instrument */
    get: operations['instrument_api_v1_instruments__instrument_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/live-trading/sessions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Live Sessions */
    get: operations['get_live_sessions_api_v1_live_trading_sessions_get'];
    put?: never;
    /** Create Live Session */
    post: operations['create_live_session_api_v1_live_trading_sessions_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/live-trading/sessions/{session_id}/approve': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Approve Session */
    post: operations['approve_session_api_v1_live_trading_sessions__session_id__approve_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/live-trading/sessions/{session_id}/revoke': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Revoke Session */
    post: operations['revoke_session_api_v1_live_trading_sessions__session_id__revoke_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/ops/reconciliation-summary': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Reconciliation Summary */
    get: operations['reconciliation_summary_api_v1_ops_reconciliation_summary_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/catalog': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Catalog */
    get: operations['catalog_api_v1_research_strategies_catalog_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/cross-spread/carry-summary': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Carry Summary */
    get: operations['cross_spread_carry_summary_api_v1_research_strategies_cross_spread_carry_summary_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/cross-spread/history': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Trend */
    get: operations['cross_spread_trend_api_v1_research_strategies_cross_spread_history_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/cross-spread/inventory-fees': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Inventory Fees */
    get: operations['cross_spread_inventory_fees_api_v1_research_strategies_cross_spread_inventory_fees_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/cross-spread/scenario': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Calculate Cross Spread Scenario */
    post: operations['calculate_cross_spread_scenario_api_v1_research_strategies_cross_spread_scenario_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/data-status': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Status */
    get: operations['status_api_v1_research_strategies_data_status_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/drafts': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Draft */
    post: operations['draft_api_v1_research_strategies_drafts_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/drafts/{draft_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Read Draft */
    get: operations['read_draft_api_v1_research_strategies_drafts__draft_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/experiments': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Create Experiment */
    post: operations['create_experiment_api_v1_research_strategies_experiments_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/experiments/{run_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Experiment */
    get: operations['experiment_api_v1_research_strategies_experiments__run_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/experiments/{run_id}/cancel': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cancel */
    post: operations['cancel_api_v1_research_strategies_experiments__run_id__cancel_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/experiments/{run_id}/events': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Events */
    get: operations['events_api_v1_research_strategies_experiments__run_id__events_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/experiments/{run_id}/events/{event_id}/replay': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Replay */
    get: operations['replay_api_v1_research_strategies_experiments__run_id__events__event_id__replay_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/funding/analysis': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Analysis */
    get: operations['funding_analysis_api_v1_research_strategies_funding_analysis_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/funding/board': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Board */
    get: operations['funding_board_api_v1_research_strategies_funding_board_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/minute-history': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Minute History */
    get: operations['minute_history_api_v1_research_strategies_minute_history_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/pairs/{pair}/distribution': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Distribution */
    get: operations['get_distribution_api_v1_research_strategies_pairs__pair__distribution_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/pairs/{pair}/history': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Historical Prices */
    get: operations['historical_prices_api_v1_research_strategies_pairs__pair__history_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/pairs/{pair}/latest': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Latest */
    get: operations['latest_api_v1_research_strategies_pairs__pair__latest_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/pairs/{pair}/series': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Series */
    get: operations['series_api_v1_research_strategies_pairs__pair__series_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/research/strategies/scenario': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Calculate */
    post: operations['calculate_api_v1_research_strategies_scenario_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/risk/kill-switches/{scope_type}/{scope_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Read Kill Switch */
    get: operations['read_kill_switch_api_v1_risk_kill_switches__scope_type___scope_id__get'];
    /** Change Kill Switch */
    put: operations['change_kill_switch_api_v1_risk_kill_switches__scope_type___scope_id__put'];
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/security/credential-references': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Credential References */
    get: operations['credential_references_api_v1_security_credential_references_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/security/credential-rotations': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Credential Rotations */
    get: operations['credential_rotations_api_v1_security_credential_rotations_get'];
    put?: never;
    /** Create Credential Rotation */
    post: operations['create_credential_rotation_api_v1_security_credential_rotations_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/security/exchange-connectivity': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Exchange Connectivity */
    get: operations['exchange_connectivity_api_v1_security_exchange_connectivity_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/security/exchange-venue-readiness': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Exchange Venue Readiness */
    get: operations['exchange_venue_readiness_api_v1_security_exchange_venue_readiness_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/security/trading-safety': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Trading Safety */
    get: operations['trading_safety_api_v1_security_trading_safety_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/definitions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategies Definitions */
    get: operations['strategies_definitions_api_v1_strategies_definitions_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategies Instances */
    get: operations['strategies_instances_api_v1_strategies_instances_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Instance */
    get: operations['strategy_instance_api_v1_strategies_instances__strategy_instance_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/account-snapshot': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Account Snapshot */
    get: operations['strategy_account_snapshot_api_v1_strategies_instances__strategy_instance_id__account_snapshot_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/accounts': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Accounts */
    get: operations['strategy_accounts_api_v1_strategies_instances__strategy_instance_id__accounts_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/execution-risk-policy': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Read Execution Risk Policy */
    get: operations['read_execution_risk_policy_api_v1_strategies_instances__strategy_instance_id__execution_risk_policy_get'];
    /** Change Execution Risk Policy */
    put: operations['change_execution_risk_policy_api_v1_strategies_instances__strategy_instance_id__execution_risk_policy_put'];
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/financials/rebuild': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Rebuild Financials */
    post: operations['rebuild_financials_api_v1_strategies_instances__strategy_instance_id__financials_rebuild_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/formal-nav-snapshots': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Formal Nav Snapshots */
    get: operations['get_formal_nav_snapshots_api_v1_strategies_instances__strategy_instance_id__formal_nav_snapshots_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/formal-nav-snapshots/run': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Run Formal Nav */
    post: operations['run_formal_nav_api_v1_strategies_instances__strategy_instance_id__formal_nav_snapshots_run_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/formal-pnl': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Formal Pnl */
    get: operations['get_formal_pnl_api_v1_strategies_instances__strategy_instance_id__formal_pnl_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/formal-positions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Formal Positions */
    get: operations['get_formal_positions_api_v1_strategies_instances__strategy_instance_id__formal_positions_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/nav-snapshots': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Nav Snapshots */
    get: operations['strategy_nav_snapshots_api_v1_strategies_instances__strategy_instance_id__nav_snapshots_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/nav-snapshots/run': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Run Strategy Nav Snapshot */
    post: operations['run_strategy_nav_snapshot_api_v1_strategies_instances__strategy_instance_id__nav_snapshots_run_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/pnl': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Pnl */
    get: operations['strategy_pnl_api_v1_strategies_instances__strategy_instance_id__pnl_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/runs': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Runs */
    get: operations['strategy_runs_api_v1_strategies_instances__strategy_instance_id__runs_get'];
    put?: never;
    /** Create Run */
    post: operations['create_run_api_v1_strategies_instances__strategy_instance_id__runs_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/instances/{strategy_instance_id}/v1-readiness': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy V1 Readiness */
    get: operations['strategy_v1_readiness_api_v1_strategies_instances__strategy_instance_id__v1_readiness_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/management-overview': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Management Overview */
    get: operations['strategy_management_overview_api_v1_strategies_management_overview_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/{strategy_instance_id}/instructions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Instructions */
    get: operations['strategy_instructions_api_v1_strategies__strategy_instance_id__instructions_get'];
    put?: never;
    /** Create Strategy Instruction */
    post: operations['create_strategy_instruction_api_v1_strategies__strategy_instance_id__instructions_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/strategies/{strategy_instance_id}/instructions/by-idempotency/{idempotency_key}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Strategy Instruction By Idempotency */
    get: operations['strategy_instruction_by_idempotency_api_v1_strategies__strategy_instance_id__instructions_by_idempotency__idempotency_key__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/system/runtime-readiness': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Runtime Readiness */
    get: operations['runtime_readiness_api_v1_system_runtime_readiness_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/commands': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Create Command */
    post: operations['create_command_api_v1_trading_commands_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/commands/{trade_command_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Trade Command */
    get: operations['trade_command_api_v1_trading_commands__trade_command_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/exit-plans': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Exit Plans */
    get: operations['exit_plans_api_v1_trading_cross_spread_exit_plans_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/exit-plans/evaluate': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Evaluate Market Exit Plans */
    post: operations['evaluate_market_exit_plans_api_v1_trading_cross_spread_exit_plans_evaluate_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/exit-plans/{plan_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    /** Update Exit Plan */
    patch: operations['update_exit_plan_api_v1_trading_cross_spread_exit_plans__plan_id__patch'];
    trace?: never;
  };
  '/api/v1/trading/cross-spread/exit-plans/{plan_id}/close': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Close Market Lifecycle */
    post: operations['close_market_lifecycle_api_v1_trading_cross_spread_exit_plans__plan_id__close_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/funding-transfer': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cross Spread Funding Transfer */
    post: operations['cross_spread_funding_transfer_api_v1_trading_cross_spread_funding_transfer_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/funding-transfer/quote': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Funding Transfer Quote */
    get: operations['cross_spread_funding_transfer_quote_api_v1_trading_cross_spread_funding_transfer_quote_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/funding-transfers/{transfer_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Funding Transfer Status */
    get: operations['cross_spread_funding_transfer_status_api_v1_trading_cross_spread_funding_transfers__transfer_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/funding-transfers/{transfer_id}/cancel': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cross Spread Funding Transfer Cancel */
    post: operations['cross_spread_funding_transfer_cancel_api_v1_trading_cross_spread_funding_transfers__transfer_id__cancel_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/history': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread History */
    get: operations['cross_spread_history_api_v1_trading_cross_spread_history_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/leverage': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Leverage */
    get: operations['cross_spread_leverage_api_v1_trading_cross_spread_leverage_get'];
    put?: never;
    /** Set Cross Spread Leverage */
    post: operations['set_cross_spread_leverage_api_v1_trading_cross_spread_leverage_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/lifecycle/open': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Open Market Lifecycle */
    post: operations['open_market_lifecycle_api_v1_trading_cross_spread_lifecycle_open_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/market-command': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cross Spread Market Command */
    post: operations['cross_spread_market_command_api_v1_trading_cross_spread_market_command_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/observability': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Observability */
    get: operations['cross_spread_observability_api_v1_trading_cross_spread_observability_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/open-triggers': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Open Triggers */
    get: operations['open_triggers_api_v1_trading_cross_spread_open_triggers_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/preflight': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Cross Spread Preflight */
    post: operations['cross_spread_preflight_api_v1_trading_cross_spread_preflight_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/snapshot': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Cross Spread Snapshot */
    get: operations['cross_spread_snapshot_api_v1_trading_cross_spread_snapshot_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/cross-spread/trading-rules': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Trading Rules */
    get: operations['trading_rules_api_v1_trading_cross_spread_trading_rules_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-batches': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Execution Batches */
    get: operations['execution_batches_api_v1_trading_execution_batches_get'];
    put?: never;
    /** Create Batch */
    post: operations['create_batch_api_v1_trading_execution_batches_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-batches/{batch_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Get Batch */
    get: operations['get_batch_api_v1_trading_execution_batches__batch_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-batches/{batch_id}/release': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Release a manual-intervention batch that provably has no exposure */
    post: operations['release_execution_batch_api_v1_trading_execution_batches__batch_id__release_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-batches/{batch_id}/risk': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Read Batch Risk */
    get: operations['read_batch_risk_api_v1_trading_execution_batches__batch_id__risk_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-batches/{batch_id}/risk-actions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Read Risk Actions */
    get: operations['read_risk_actions_api_v1_trading_execution_batches__batch_id__risk_actions_get'];
    put?: never;
    /** Create Risk Action */
    post: operations['create_risk_action_api_v1_trading_execution_batches__batch_id__risk_actions_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-records': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Durable open/close execution records across every strategy line */
    get: operations['execution_records_api_v1_trading_execution_records_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-records/{record_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Full open/close chain for one execution record */
    get: operations['execution_record_detail_api_v1_trading_execution_records__record_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/execution-steps': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Ordered execution timeline for one trace, batch or order */
    get: operations['execution_step_timeline_api_v1_trading_execution_steps_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/fills': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Fills */
    get: operations['fills_api_v1_trading_fills_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/execution-context': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Execution Context */
    get: operations['funding_execution_context_api_v1_trading_funding_execution_context_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/exit-plans/{open_instruction_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    /** Configure Funding Exit Plan */
    patch: operations['configure_funding_exit_plan_api_v1_trading_funding_exit_plans__open_instruction_id__patch'];
    trace?: never;
  };
  '/api/v1/trading/funding/instructions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Instruction By Idempotency */
    get: operations['funding_instruction_by_idempotency_api_v1_trading_funding_instructions_get'];
    put?: never;
    /** Funding Instruction Submit */
    post: operations['funding_instruction_submit_api_v1_trading_funding_instructions_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/instructions/{instruction_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Instruction Workspace */
    get: operations['funding_instruction_workspace_api_v1_trading_funding_instructions__instruction_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/instructions/{instruction_id}/recover-close': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Funding Close Recovery */
    post: operations['funding_close_recovery_api_v1_trading_funding_instructions__instruction_id__recover_close_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/market-command': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Funding Market Command */
    post: operations['funding_market_command_api_v1_trading_funding_market_command_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/positions': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Positions */
    get: operations['funding_positions_api_v1_trading_funding_positions_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/funding/quotes': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Funding Market Quotes */
    get: operations['funding_market_quotes_api_v1_trading_funding_quotes_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/manual-intervention/batches': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Batches stuck in manual intervention and why they cannot be released */
    get: operations['manual_intervention_batches_api_v1_trading_manual_intervention_batches_get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/orders': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Orders */
    get: operations['orders_api_v1_trading_orders_get'];
    put?: never;
    /**
     * Compatibility order endpoint; use TradeCommand or ExecutionBatch
     * @deprecated
     */
    post: operations['create_order_api_v1_trading_orders_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/orders/{order_id}': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    /** Order */
    get: operations['order_api_v1_trading_orders__order_id__get'];
    put?: never;
    post?: never;
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/orders/{order_id}/reconcile': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Recover an uncertain order from Runtime Journal */
    post: operations['reconcile_trading_order_api_v1_trading_orders__order_id__reconcile_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/orders/{order_id}/resolve-missing-external': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Resolve Missing External Platform Order */
    post: operations['resolve_missing_external_platform_order_api_v1_trading_orders__order_id__resolve_missing_external_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
  '/api/v1/trading/orders/{order_id}/venue-reconcile': {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    get?: never;
    put?: never;
    /** Reconcile Platform Order */
    post: operations['reconcile_platform_order_api_v1_trading_orders__order_id__venue_reconcile_post'];
    delete?: never;
    options?: never;
    head?: never;
    patch?: never;
    trace?: never;
  };
}
export type webhooks = Record<string, never>;
export interface components {
  schemas: {
    /** AccountResponse */
    AccountResponse: {
      /** Accountcode */
      accountCode: string;
      /** Accountid */
      accountId: string;
      /** Accounttype */
      accountType: string;
      /** Basecurrency */
      baseCurrency: string;
      /** Credentialref */
      credentialRef: string | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Environment */
      environment: string;
      /** Name */
      name: string;
      /** Status */
      status: string;
      /** Venuecode */
      venueCode: string;
      /** Venueid */
      venueId: string;
    };
    /** AccountRiskSnapshotResponse */
    AccountRiskSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /** Assetbreakdown */
      assetBreakdown?: components['schemas']['AssetBreakdownResponse'][];
      /** Assetoverviewasof */
      assetOverviewAsOf?: string | null;
      /**
       * Assetoverviewquality
       * @default unavailable
       */
      assetOverviewQuality: string;
      /**
       * Assetscope
       * @default unspecified
       */
      assetScope: string;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Equity */
      equity?: string | null;
      /** Freemargin */
      freeMargin?: string | null;
      /** Maintenancemargin */
      maintenanceMargin?: string | null;
      /** Margin */
      margin?: string | null;
      /** Marginbalance */
      marginBalance?: string | null;
      /** Marginlevel */
      marginLevel?: string | null;
      /** Totalassets */
      totalAssets?: string | null;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
      /** Walletbalance */
      walletBalance?: string | null;
    };
    /** AssetBreakdownResponse */
    AssetBreakdownResponse: {
      /** Accounttype */
      accountType: string;
      /**
       * Categories
       * @default []
       */
      categories: components['schemas']['AssetCategoryResponse'][];
      /** Totalequity */
      totalEquity: string | null;
      /** Valuationcurrency */
      valuationCurrency: string | null;
    } & {
      [key: string]: unknown;
    };
    /** AssetCategoryResponse */
    AssetCategoryResponse: {
      /** Category */
      category: string;
      /** Equity */
      equity: string | null;
    } & {
      [key: string]: unknown;
    };
    /** BalanceSnapshotResponse */
    BalanceSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /** Availablebalance */
      availableBalance?: string | null;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Equity */
      equity: string;
      /** Snapshotid */
      snapshotId: string;
      /** Source */
      source: string;
    };
    /** BatchLegRequest */
    BatchLegRequest: {
      /** Accountid */
      accountId?: string | null;
      /** Instrumentid */
      instrumentId: string;
      /**
       * Ordertype
       * @enum {string}
       */
      orderType: 'market' | 'limit';
      /** Price */
      price?: number | string | null;
      /** Quantity */
      quantity: number | string;
      /** Role */
      role: string;
      /**
       * Side
       * @enum {string}
       */
      side: 'buy' | 'sell';
      /** Symbol */
      symbol: string;
    };
    /** BatchLegResponse */
    BatchLegResponse: {
      /** Accountid */
      accountId?: string | null;
      /** Failurereason */
      failureReason?: string | null;
      /** Orderid */
      orderId?: string | null;
      /** Role */
      role: string;
      /** Status */
      status: string;
    };
    /** BatchRiskResponse */
    BatchRiskResponse: {
      /** Batchid */
      batchId: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /**
       * Failureaction
       * @enum {string}
       */
      failureAction: 'hold_and_escalate' | 'auto_flatten';
      /** Firstfillat */
      firstFillAt?: string | null;
      /** Lastlegat */
      lastLegAt?: string | null;
      /** Maxlegdelayseconds */
      maxLegDelaySeconds: number;
      /** Maxresidualnotional */
      maxResidualNotional: string;
      /** Residualcurrency */
      residualCurrency: string;
      /** Residualexposurenotional */
      residualExposureNotional: string;
      /** Riskreason */
      riskReason?: string | null;
      /**
       * Riskstatus
       * @enum {string}
       */
      riskStatus:
        | 'clear'
        | 'residual_exposure'
        | 'disposition_in_progress'
        | 'resolved'
        | 'escalated';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** BorrowProfile */
    BorrowProfile: {
      /**
       * Billingruleversion
       * @default bybit-uta-2026-09-03
       * @constant
       */
      billingRuleVersion: 'bybit-uta-2026-09-03';
      /**
       * Currency
       * @default USDT
       */
      currency: string;
      /** Effectivefrom */
      effectiveFrom?: string | null;
      /** Hourlyrate */
      hourlyRate?: (number | string) | null;
      /**
       * Liabilitytype
       * @default spot
       * @enum {string}
       */
      liabilityType: 'spot' | 'derivatives';
      /** Observedat */
      observedAt?: string | null;
      /**
       * Principal
       * @default 0
       */
      principal: number | string;
      /**
       * Product
       * @default self_funded
       * @enum {string}
       */
      product: 'self_funded' | 'uta_flexible';
      /**
       * Viplevel
       * @default scenario
       */
      vipLevel: string;
    };
    /** CaptureState */
    CaptureState: {
      /** Error */
      error?: string | null;
      /** Lastdurableat */
      lastDurableAt?: string | null;
      /** Lastreceivedat */
      lastReceivedAt?: string | null;
      runtime?: components['schemas']['CaptureState'] | null;
      /** Sources */
      sources?: {
        [key: string]: components['schemas']['SourceState'];
      };
      /** Status */
      status?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** CoinBalanceResponse */
    CoinBalanceResponse: {
      /** Availablebalance */
      availableBalance: string | null;
      /** Currency */
      currency: string;
      /** Equity */
      equity: string;
      /** Usdvalue */
      usdValue: string | null;
      /** Walletbalance */
      walletBalance: string | null;
    } & {
      [key: string]: unknown;
    };
    /** ContractSpecificationResponse */
    ContractSpecificationResponse: {
      /** Contractmultiplier */
      contractMultiplier: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Minorderquantity */
      minOrderQuantity: string;
      /** Pricetick */
      priceTick: string;
      /** Quantitystep */
      quantityStep: string;
      /** Version */
      version: string;
    };
    /** CreateExecutionBatchRequest */
    CreateExecutionBatchRequest: {
      /** Accountid */
      accountId?: string | null;
      /** Direction */
      direction: string;
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Legs */
      legs: components['schemas']['BatchLegRequest'][];
      /** Strategyinstanceid */
      strategyInstanceId?: string | null;
      /** Strategykey */
      strategyKey: string;
    };
    /** CreateInternalCapitalTransferRequest */
    CreateInternalCapitalTransferRequest: {
      /** Amount */
      amount: number | string;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'bybit_to_mt5' | 'mt5_to_bybit';
      /** Idempotencykey */
      idempotencyKey: string;
    };
    /** CreateOrderRequest */
    CreateOrderRequest: {
      /** Accountid */
      accountId: string;
      /** Instrumentid */
      instrumentId: string;
      /**
       * Ordertype
       * @enum {string}
       */
      orderType: 'market' | 'limit';
      /** Price */
      price?: number | string | null;
      /** Quantity */
      quantity: number | string;
      /**
       * Side
       * @enum {string}
       */
      side: 'buy' | 'sell';
      /** Symbol */
      symbol: string;
    };
    /** CreateStrategyInstructionRequest */
    CreateStrategyInstructionRequest: {
      action: components['schemas']['StrategyInstructionAction'];
      /** Idempotencykey */
      idempotencyKey: string;
      /** Parameters */
      parameters: {
        [key: string]: unknown;
      };
      /** Positiongroupid */
      positionGroupId?: string | null;
      /** Reason */
      reason?: string | null;
    };
    /** CreateStrategyRunRequest */
    CreateStrategyRunRequest: {
      /** Direction */
      direction: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Legs */
      legs: components['schemas']['BatchLegRequest'][];
      /** Reason */
      reason?: string | null;
    };
    /** CreateTradeCommandRequest */
    CreateTradeCommandRequest: {
      /** Accountid */
      accountId: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Instrumentid */
      instrumentId: string;
      /**
       * Ordertype
       * @enum {string}
       */
      orderType: 'market' | 'limit';
      /** Price */
      price?: number | string | null;
      /** Quantity */
      quantity: number | string;
      /**
       * Side
       * @enum {string}
       */
      side: 'buy' | 'sell';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Symbol */
      symbol: string;
    };
    /** CredentialReferenceResponse */
    CredentialReferenceResponse: {
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Credentialid */
      credentialId: string;
      /** Credentialref */
      credentialRef: string;
      /** Environment */
      environment: string;
      /** Purpose */
      purpose: string;
      /** Status */
      status: string;
      /** Venuecode */
      venueCode: string;
      /** Venueid */
      venueId: string;
    };
    /** CredentialRotationResponse */
    CredentialRotationResponse: {
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Credentialref */
      credentialRef: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Provider */
      provider: string;
      /** Reason */
      reason: string;
      /**
       * Rotatedat
       * Format: date-time
       */
      rotatedAt: string;
      /** Rotatedby */
      rotatedBy: string;
      /** Rotationid */
      rotationId: string;
      /** Version */
      version: string;
    };
    /** CrossSpreadAbnormalOrderResponse */
    CrossSpreadAbnormalOrderResponse: {
      /**
       * Action
       * @default reconcile
       * @enum {string}
       */
      action: 'finish_mt5' | 'close_group' | 'flatten_open' | 'reconcile';
      /** Batchid */
      batchId: string;
      /**
       * Bybitclosefilledquantity
       * @default 0
       */
      bybitCloseFilledQuantity: string;
      /** Bybitremainingquantity */
      bybitRemainingQuantity?: string | null;
      /** Closequantityoz */
      closeQuantityOz?: string | null;
      /** Direction */
      direction: string;
      /** Label */
      label: string;
      /**
       * Mt5Closefilledquantity
       * @default 0
       */
      mt5CloseFilledQuantity: string;
      /** Mt5Pendingclosequantity */
      mt5PendingCloseQuantity?: string | null;
      /** Mt5Positionid */
      mt5PositionId?: string | null;
      /** Mt5Remainingquantity */
      mt5RemainingQuantity?: string | null;
      /** Planid */
      planId?: string | null;
      /** Reason */
      reason?: string | null;
      /** Recoveryidempotencykey */
      recoveryIdempotencyKey?: string | null;
    };
    /** CrossSpreadCarryReturn */
    CrossSpreadCarryReturn: {
      /** Annualizedlong */
      annualizedLong: string | null;
      /** Annualizedshort */
      annualizedShort: string | null;
      /** Expected */
      expected: number;
      /** Long */
      long: string | null;
      /** Observed */
      observed: number;
      /** Short */
      short: string | null;
      /**
       * Status
       * @enum {string}
       */
      status: 'complete' | 'partial' | 'unavailable';
    };
    /** CrossSpreadCarrySummary */
    CrossSpreadCarrySummary: {
      /** Through */
      through: string;
      /** Windows */
      windows: components['schemas']['CrossSpreadCarryWindow'][];
    };
    /** CrossSpreadCarryWindow */
    CrossSpreadCarryWindow: {
      /** Days */
      days: number;
      funding: components['schemas']['CrossSpreadCarryReturn'];
      inventory: components['schemas']['CrossSpreadCarryReturn'];
    };
    /** CrossSpreadClosePoint */
    CrossSpreadClosePoint: {
      /** At */
      at: number;
      /**
       * Breakbefore
       * @default false
       */
      breakBefore: boolean;
      /** Bucket */
      bucket: number;
      /**
       * Fromticks
       * @default false
       */
      fromTicks: boolean;
      /** Mt5Carryat */
      mt5CarryAt?: number | null;
      /** Spread */
      spread: string;
    };
    /** CrossSpreadCloseResult */
    CrossSpreadCloseResult: {
      executionBatch: components['schemas']['ExecutionBatchResponse'];
      exitPlan: components['schemas']['CrossSpreadExitPlanResponse'];
      limitExecution?: components['schemas']['CrossSpreadLimitExecutionResponse'] | null;
      orderIntent?: components['schemas']['CrossSpreadOrderIntentResponse'] | null;
    };
    /** CrossSpreadDistribution */
    CrossSpreadDistribution: {
      /** Latestpercentile */
      latestPercentile?: string | null;
      /** Maximum */
      maximum?: string | null;
      /** Mean */
      mean?: string | null;
      /** Minimum */
      minimum?: string | null;
      /** P10 */
      p10: string | null;
      /** P25 */
      p25: string | null;
      /** P50 */
      p50: string | null;
      /** P75 */
      p75: string | null;
      /** P90 */
      p90: string | null;
      /** Samplecount */
      sampleCount: number;
      /** Stddev */
      stdDev?: string | null;
    };
    /** CrossSpreadExitEvaluationResponse */
    CrossSpreadExitEvaluationResponse: {
      /** Evaluatedcount */
      evaluatedCount: number;
      /** Skippedreason */
      skippedReason?: string | null;
      /** Triggeredcount */
      triggeredCount: number;
    };
    /** CrossSpreadExitPlanResponse */
    CrossSpreadExitPlanResponse: {
      /** Closebatchid */
      closeBatchId?: string | null;
      /** Closedat */
      closedAt?: string | null;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'LONG_SPREAD' | 'SHORT_SPREAD';
      /** Entryspread */
      entrySpread: string;
      /** Mt5Positionid */
      mt5PositionId: string;
      /** Openbatchid */
      openBatchId: string;
      /** Originlabel */
      originLabel?: string | null;
      /** Planid */
      planId: string;
      /** Quantityoz */
      quantityOz: string;
      /**
       * Status
       * @enum {string}
       */
      status: 'active' | 'triggered' | 'closing' | 'closed' | 'manual_intervention';
      /**
       * Stoplossexecutionmode
       * @default market
       * @enum {string}
       */
      stopLossExecutionMode: 'market' | 'limit';
      /**
       * Stoplosslimitstrategy
       * @default fok
       * @enum {string}
       */
      stopLossLimitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Stoplossmaxadversespread
       * @default 0
       */
      stopLossMaxAdverseSpread: string;
      /** Stoplossspread */
      stopLossSpread?: string | null;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Takeprofitexecutionmode
       * @default market
       * @enum {string}
       */
      takeProfitExecutionMode: 'market' | 'limit';
      /**
       * Takeprofitlimitstrategy
       * @default fok
       * @enum {string}
       */
      takeProfitLimitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Takeprofitmaxadversespread
       * @default 0
       */
      takeProfitMaxAdverseSpread: string;
      /** Takeprofitspread */
      takeProfitSpread?: string | null;
      /** Triggerreason */
      triggerReason?: string | null;
      /** Triggerspread */
      triggerSpread?: string | null;
      /** Triggeredat */
      triggeredAt?: string | null;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /**
     * CrossSpreadExitPlanUpdateRequest
     * @description Editable trigger settings for an already-open, still active plan.
     */
    CrossSpreadExitPlanUpdateRequest: {
      /** Stoplossexecutionmode */
      stopLossExecutionMode?: ('market' | 'limit') | null;
      /** Stoplosslimitstrategy */
      stopLossLimitStrategy?: ('fok' | 'post_only_chase' | 'market') | null;
      /** Stoplossmaxadversespread */
      stopLossMaxAdverseSpread?: number | string | null;
      /** Stoplossspread */
      stopLossSpread?: number | string | null;
      /** Takeprofitexecutionmode */
      takeProfitExecutionMode?: ('market' | 'limit') | null;
      /** Takeprofitlimitstrategy */
      takeProfitLimitStrategy?: ('fok' | 'post_only_chase' | 'market') | null;
      /** Takeprofitmaxadversespread */
      takeProfitMaxAdverseSpread?: number | string | null;
      /** Takeprofitspread */
      takeProfitSpread?: number | string | null;
    };
    /** CrossSpreadHistory */
    CrossSpreadHistory: {
      /** Archivethrough */
      archiveThrough: number | null;
      /** Bucketms */
      bucketMs: number;
      /** Closepoints */
      closePoints?: components['schemas']['CrossSpreadClosePoint'][];
      distribution: components['schemas']['CrossSpreadDistribution'];
      /** Points */
      points: components['schemas']['CrossSpreadPoint'][];
      /** Referencemt5Close */
      referenceMt5Close?: string | null;
      /** Windowend */
      windowEnd: number;
      /** Windowstart */
      windowStart: number;
    };
    /** CrossSpreadHistoryPointResponse */
    CrossSpreadHistoryPointResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /** Bybitmid */
      bybitMid?: string | null;
      /** Longspread */
      longSpread?: string | null;
      /** Mt5Mid */
      mt5Mid?: string | null;
      /** Shortspread */
      shortSpread?: string | null;
    };
    /** CrossSpreadLeverageRequest */
    CrossSpreadLeverageRequest: {
      /** Leverage */
      leverage: number | string;
    };
    /** CrossSpreadLeverageResponse */
    CrossSpreadLeverageResponse: {
      /** Accountid */
      accountId: string;
      /** Leverage */
      leverage: string | null;
      /** Source */
      source: string;
      /** Symbol */
      symbol: string;
    } & {
      [key: string]: unknown;
    };
    /** CrossSpreadLimitExecutionResponse */
    CrossSpreadLimitExecutionResponse: {
      /** Bybitlimitprice */
      bybitLimitPrice: string;
      /** Bybitticksize */
      bybitTickSize: string;
      /** Currentlyexecutable */
      currentlyExecutable: boolean;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'BUY_BYBIT_SELL_MT5' | 'SELL_BYBIT_BUY_MT5';
      /** Executablespread */
      executableSpread: string;
      /** Hedgereserve */
      hedgeReserve: string;
      /** Limitspread */
      limitSpread: string;
      /**
       * Limitstrategy
       * @enum {string}
       */
      limitStrategy: 'fok' | 'post_only_chase' | 'market';
      /** Mt5Referenceprice */
      mt5ReferencePrice: string;
      /** Rawbybitlimitprice */
      rawBybitLimitPrice: string;
      /**
       * Timeinforce
       * @enum {string}
       */
      timeInForce: 'FOK' | 'PostOnly' | 'Market';
    };
    /** CrossSpreadMarketCloseRequest */
    CrossSpreadMarketCloseRequest: {
      /**
       * Executionmode
       * @default market
       * @enum {string}
       */
      executionMode: 'market' | 'limit';
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Limitspread */
      limitSpread?: number | string | null;
      /**
       * Limitstrategy
       * @default fok
       * @enum {string}
       */
      limitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Maxadversespread
       * @default 0
       */
      maxAdverseSpread: number | string;
      /** Quantityoz */
      quantityOz?: number | string | null;
    };
    /** CrossSpreadMarketCommandRequest */
    CrossSpreadMarketCommandRequest: {
      /**
       * Action
       * @enum {string}
       */
      action: 'OPEN_LONG' | 'CLOSE_LONG' | 'OPEN_SHORT' | 'CLOSE_SHORT';
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Quantityoz */
      quantityOz: number | string;
    };
    /** CrossSpreadMarketOpenRequest */
    CrossSpreadMarketOpenRequest: {
      /**
       * Direction
       * @enum {string}
       */
      direction: 'LONG_SPREAD' | 'SHORT_SPREAD';
      /**
       * Executionmode
       * @default market
       * @enum {string}
       */
      executionMode: 'market' | 'limit';
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Limitspread */
      limitSpread?: number | string | null;
      /**
       * Limitstrategy
       * @default fok
       * @enum {string}
       */
      limitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Maxadversespread
       * @default 0
       */
      maxAdverseSpread: number | string;
      /** Quantityoz */
      quantityOz: number | string;
      /**
       * Stoplossexecutionmode
       * @default market
       * @enum {string}
       */
      stopLossExecutionMode: 'market' | 'limit';
      /**
       * Stoplosslimitstrategy
       * @default fok
       * @enum {string}
       */
      stopLossLimitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Stoplossmaxadversespread
       * @default 0
       */
      stopLossMaxAdverseSpread: number | string;
      /** Stoplossspread */
      stopLossSpread?: number | string | null;
      /**
       * Takeprofitexecutionmode
       * @default market
       * @enum {string}
       */
      takeProfitExecutionMode: 'market' | 'limit';
      /**
       * Takeprofitlimitstrategy
       * @default fok
       * @enum {string}
       */
      takeProfitLimitStrategy: 'fok' | 'post_only_chase' | 'market';
      /**
       * Takeprofitmaxadversespread
       * @default 0
       */
      takeProfitMaxAdverseSpread: number | string;
      /** Takeprofitspread */
      takeProfitSpread?: number | string | null;
    };
    /** CrossSpreadMetricsResponse */
    CrossSpreadMetricsResponse: {
      /** Buyerinventoryfee */
      buyerInventoryFee?: string | null;
      /** Fundingrate */
      fundingRate?: string | null;
      /** Sellerinventoryfee */
      sellerInventoryFee?: string | null;
      /** Usdtusd */
      usdtUsd?: string | null;
    };
    /** CrossSpreadObservabilityResponse */
    CrossSpreadObservabilityResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      bybit: components['schemas']['CrossSpreadVenueObservabilityResponse'];
      /** Historyhours */
      historyHours: number;
      mt5: components['schemas']['CrossSpreadVenueObservabilityResponse'];
      /**
       * Status
       * @enum {string}
       */
      status: 'complete' | 'partial' | 'unavailable';
      /** Warnings */
      warnings: string[];
    };
    /** CrossSpreadOpenResult */
    CrossSpreadOpenResult: {
      executionBatch?: components['schemas']['ExecutionBatchResponse'] | null;
      exitPlan?: components['schemas']['CrossSpreadExitPlanResponse'] | null;
      limitExecution?: components['schemas']['CrossSpreadLimitExecutionResponse'] | null;
      orderIntent?: components['schemas']['CrossSpreadOrderIntentResponse'] | null;
      pendingTrigger?: components['schemas']['CrossSpreadPendingOpenTriggerResponse'] | null;
    };
    /** CrossSpreadOrderIntentResponse */
    CrossSpreadOrderIntentResponse: {
      /**
       * Action
       * @enum {string}
       */
      action: 'OPEN_LONG_SPREAD' | 'CLOSE_LONG_SPREAD' | 'OPEN_SHORT_SPREAD' | 'CLOSE_SHORT_SPREAD';
      /**
       * Direction
       * @enum {string}
       */
      direction: 'LONG_SPREAD' | 'SHORT_SPREAD';
      /**
       * Executiontype
       * @enum {string}
       */
      executionType: 'MARKET' | 'LIMIT';
      /** Isopen */
      isOpen: boolean;
      /**
       * Triggerreason
       * @enum {string}
       */
      triggerReason:
        | 'MANUAL'
        | 'STRATEGY'
        | 'TAKE_PROFIT'
        | 'STOP_LOSS'
        | 'KILL_SWITCH'
        | 'RISK_REDUCTION';
    };
    /** CrossSpreadPendingOpenTriggerResponse */
    CrossSpreadPendingOpenTriggerResponse: {
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'LONG_SPREAD' | 'SHORT_SPREAD';
      /** Limitspread */
      limitSpread: string;
      /**
       * Limitstrategy
       * @enum {string}
       */
      limitStrategy: 'fok' | 'post_only_chase' | 'market';
      /** Quantityoz */
      quantityOz: string;
      /**
       * Status
       * @enum {string}
       */
      status: 'pending' | 'triggered' | 'completed' | 'failed';
      /** Triggerid */
      triggerId: string;
    };
    /** CrossSpreadPoint */
    CrossSpreadPoint: {
      /** At */
      at: number;
      /** Bucket */
      bucket: number;
      /** Buyspread */
      buySpread: string;
      /** Midspread */
      midSpread: string;
      /**
       * Sample
       * @enum {string}
       */
      sample: 'paired_sample' | 'minute_close' | 'partial_minute_close';
      /** Sellspread */
      sellSpread: string;
    };
    /** CrossSpreadPositionOverviewResponse */
    CrossSpreadPositionOverviewResponse: {
      /** Abnormalorders */
      abnormalOrders: components['schemas']['CrossSpreadAbnormalOrderResponse'][];
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /** Bybitpnlusdt */
      bybitPnlUsdt: string | null;
      /**
       * Dataqualitystate
       * @enum {string}
       */
      dataQualityState: 'complete' | 'partial' | 'unavailable';
      /** Groups */
      groups: components['schemas']['CrossSpreadPositionPnlResponse'][];
      /** Mt5Pnlusdt */
      mt5PnlUsdt: string | null;
      /** Totalpnlusdt */
      totalPnlUsdt: string | null;
      /** Unattributedpositions */
      unattributedPositions: components['schemas']['CrossSpreadUnattributedPositionResponse'][];
    };
    /** CrossSpreadPositionPnlResponse */
    CrossSpreadPositionPnlResponse: {
      /** Bybitentryprice */
      bybitEntryPrice: string | null;
      /** Bybitpnlusdt */
      bybitPnlUsdt: string | null;
      /** Bybitquantity */
      bybitQuantity: string | null;
      /**
       * Dataqualitystate
       * @enum {string}
       */
      dataQualityState: 'complete' | 'partial' | 'unavailable';
      /**
       * Direction
       * @default
       */
      direction: string;
      /** Mt5Entryprice */
      mt5EntryPrice: string | null;
      /** Mt5Pnlusdt */
      mt5PnlUsdt: string | null;
      /** Mt5Positionid */
      mt5PositionId: string | null;
      /** Mt5Quantity */
      mt5Quantity: string | null;
      /**
       * Opentime
       * Format: date-time
       */
      openTime: string;
      /** Planid */
      planId: string;
      /**
       * Planupdatedat
       * Format: date-time
       */
      planUpdatedAt: string;
      /** Quantityoz */
      quantityOz: string;
      /** Reason */
      reason: string | null;
      /** Totalpnlusdt */
      totalPnlUsdt: string | null;
    };
    /** CrossSpreadPreflightRequest */
    CrossSpreadPreflightRequest: {
      /**
       * Action
       * @enum {string}
       */
      action: 'OPEN_LONG' | 'CLOSE_LONG' | 'OPEN_SHORT' | 'CLOSE_SHORT';
      /** Exitplanid */
      exitPlanId?: string | null;
      /** Quantityoz */
      quantityOz: number | string;
    };
    /** CrossSpreadPreflightResponse */
    CrossSpreadPreflightResponse: {
      /** Preparedat */
      preparedAt: string;
      /**
       * Status
       * @constant
       */
      status: 'ready';
    };
    /** CrossSpreadScenario */
    CrossSpreadScenario: {
      /** Additionalexecutioncost */
      additionalExecutionCost?: (number | string) | null;
      /** Carrycash */
      carryCash?: number | string | null;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'buy_spread' | 'sell_spread';
      /** Entryspread */
      entrySpread: number | string;
      /** Exitspread */
      exitSpread: number | string;
      /**
       * Fxassumption
       * @constant
       */
      fxAssumption: 'explicit_1_to_1';
      /** Quantity */
      quantity: number | string;
      /** Tradingfees */
      tradingFees?: (number | string) | null;
    };
    /** CrossSpreadScenarioResult */
    CrossSpreadScenarioResult: {
      /** Breakevenexitspread */
      breakEvenExitSpread: string | null;
      /** Netpnl */
      netPnl: string | null;
      /** Pricepnl */
      pricePnl: string;
    };
    /** CrossSpreadSnapshotResponse */
    CrossSpreadSnapshotResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      bybit: components['schemas']['CrossSpreadVenueSnapshotResponse'];
      /**
       * Executionstate
       * @default unavailable
       * @enum {string}
       */
      executionState: 'executable' | 'monitor_only' | 'unavailable';
      /** Longspread */
      longSpread?: string | null;
      metrics?: components['schemas']['CrossSpreadMetricsResponse'];
      mt5: components['schemas']['CrossSpreadVenueSnapshotResponse'];
      positionOverview?: components['schemas']['CrossSpreadPositionOverviewResponse'] | null;
      /** Shortspread */
      shortSpread?: string | null;
      /** Status */
      status: string;
    };
    /** CrossSpreadTradingRulesResponse */
    CrossSpreadTradingRulesResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      bybit: components['schemas']['CrossSpreadVenueTradingRuleResponse'];
      /**
       * Executionstate
       * @enum {string}
       */
      executionState: 'executable' | 'monitor_only' | 'unavailable';
      mt5: components['schemas']['CrossSpreadVenueTradingRuleResponse'];
    };
    /** CrossSpreadUnattributedPositionResponse */
    CrossSpreadUnattributedPositionResponse: {
      /** Accountid */
      accountId?: string | null;
      /** Asof */
      asOf?: string | null;
      /** Averageprice */
      averagePrice?: string | null;
      /** Currency */
      currency?: string | null;
      /** Externalid */
      externalId?: string | null;
      /** Quantity */
      quantity: string;
      /** Side */
      side: string;
      /** Symbol */
      symbol: string;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
      /**
       * Venue
       * @enum {string}
       */
      venue: 'bybit' | 'mt5';
    };
    /** CrossSpreadVenueObservabilityResponse */
    CrossSpreadVenueObservabilityResponse: {
      /** Accountid */
      accountId: string;
      accountRisk: components['schemas']['VenueAccountRiskSnapshotResponse'] | null;
      /** Activeorders */
      activeOrders: components['schemas']['VenueOrderSnapshotResponse'][];
      /** Positions */
      positions: components['schemas']['VenuePositionSnapshotResponse'][];
      /** Recentfills */
      recentFills: components['schemas']['VenueFillSnapshotResponse'][];
      /** Recentorders */
      recentOrders: components['schemas']['VenueOrderSnapshotResponse'][];
      /** Sectionstates */
      sectionStates: {
        [key: string]: 'complete' | 'unavailable';
      };
      /**
       * Status
       * @enum {string}
       */
      status: 'complete' | 'partial' | 'unavailable';
      /** Symbol */
      symbol: string;
      /** Venue */
      venue: string;
      /** Warnings */
      warnings: string[];
    };
    /** CrossSpreadVenueSnapshotResponse */
    CrossSpreadVenueSnapshotResponse: {
      /** Asof */
      asOf?: string | null;
      /**
       * Automaticexitallowed
       * @default false
       */
      automaticExitAllowed: boolean;
      /** Automaticexitblockreason */
      automaticExitBlockReason?: string | null;
      /** Automaticexitguardminutes */
      automaticExitGuardMinutes?: number | null;
      /**
       * Closeallowed
       * @default false
       */
      closeAllowed: boolean;
      /** Executionblockreason */
      executionBlockReason?: string | null;
      /** Fetchlatencyms */
      fetchLatencyMs?: number | null;
      /**
       * Marketstatus
       * @default unknown
       * @enum {string}
       */
      marketStatus: 'open' | 'closed' | 'buffer' | 'unknown';
      /**
       * Openallowed
       * @default false
       */
      openAllowed: boolean;
      /**
       * Positions
       * @default []
       */
      positions: components['schemas']['VenuePositionResponse'][];
      quote?: components['schemas']['MarketQuoteResponse'] | null;
      /** Quotesourceasof */
      quoteSourceAsOf?: string | null;
      /** Reason */
      reason?: string | null;
      /** Status */
      status: string;
      /** Symbol */
      symbol: string;
      /** Tradinghours */
      tradingHours?: string | null;
      /** Tradingtimezone */
      tradingTimezone?: string | null;
      /** Venue */
      venue: string;
    };
    /** CrossSpreadVenueTradingRuleResponse */
    CrossSpreadVenueTradingRuleResponse: {
      /** Accesschecks */
      accessChecks?: {
        [key: string]: unknown;
      };
      /** Accountid */
      accountId: string;
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /**
       * Automaticexitallowed
       * @default false
       */
      automaticExitAllowed: boolean;
      /** Automaticexitblockreason */
      automaticExitBlockReason?: string | null;
      /** Automaticexitguardminutes */
      automaticExitGuardMinutes?: number | null;
      /** Closeallowed */
      closeAllowed: boolean;
      /** Contractsize */
      contractSize: string;
      /** Executionblockreason */
      executionBlockReason?: string | null;
      /** Fillingmode */
      fillingMode: string;
      /**
       * Marketstatus
       * @default unknown
       * @enum {string}
       */
      marketStatus: 'open' | 'closed' | 'buffer' | 'unknown';
      /** Maxmarketquantity */
      maxMarketQuantity?: string | null;
      /** Minquantity */
      minQuantity: string;
      /** Openallowed */
      openAllowed: boolean;
      /** Pricetick */
      priceTick: string;
      /** Quantitystep */
      quantityStep: string;
      /** Quotesourceasof */
      quoteSourceAsOf?: string | null;
      /** Source */
      source: string;
      /** Status */
      status: string;
      /** Symbol */
      symbol: string;
      /** Trademode */
      tradeMode: string;
      /** Tradinghours */
      tradingHours?: string | null;
      /** Tradingtimezone */
      tradingTimezone?: string | null;
      /**
       * Venue
       * @enum {string}
       */
      venue: 'bybit' | 'mt5';
    };
    /** DraftRequest */
    DraftRequest: {
      /** Costprofileid */
      costProfileId: string;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'buy_spread' | 'sell_spread';
      /** Entrythreshold */
      entryThreshold: number | string;
      /** Exittarget */
      exitTarget: number | string;
      /**
       * Methodversion
       * @constant
       */
      methodVersion: 'experiment.v1';
      /**
       * Pairid
       * @enum {string}
       */
      pairId: 'cross-gold' | 'funding-btc';
      /** Quantity */
      quantity: number | string;
    };
    /** EconomicEventResponse */
    EconomicEventResponse: {
      /** Accountid */
      accountId: string | null;
      /** Amount */
      amount: string;
      /** Batchid */
      batchId: string | null;
      /** Currency */
      currency: string;
      /** Eventtype */
      eventType: string;
      /** Externaleventid */
      externalEventId: string;
      /** Externalorderid */
      externalOrderId: string | null;
      /** Instructionid */
      instructionId: string | null;
      /** Occurredat */
      occurredAt: string;
      /** Orderid */
      orderId: string | null;
      /** Source */
      source: string | null;
      /** Symbol */
      symbol: string | null;
    } & {
      [key: string]: unknown;
    };
    /** EquityHistoryPoint */
    EquityHistoryPoint: {
      /** Asof */
      asOf: string;
      /** Equity */
      equity: string;
    };
    /** EventOutcome */
    EventOutcome: {
      /** Entryat */
      entryAt?: string | null;
      /** Exitreason */
      exitReason: string;
      /** Id */
      id: string;
      /** Netpnl */
      netPnl?: string | null;
      /** Pricemae */
      priceMAE?: string | null;
      /** Pricemfe */
      priceMFE?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** ExchangeConnectivityResponse */
    ExchangeConnectivityResponse: {
      /**
       * Configuredcredentialcount
       * @default 0
       */
      configuredCredentialCount: number;
      /**
       * Credentialcount
       * @default 0
       */
      credentialCount: number;
      /**
       * Credentials
       * @default []
       */
      credentials: components['schemas']['ExchangeCredentialInspectionResponse'][];
      /** Gateway */
      gateway?: string | null;
      /** Status */
      status: string;
    };
    /** ExchangeCredentialInspectionResponse */
    ExchangeCredentialInspectionResponse: {
      /** Availablefields */
      availableFields: string[];
      /** Configured */
      configured: boolean;
      /** Credentialref */
      credentialRef: string;
      /** Envprefix */
      envPrefix: string;
      /** Missingfields */
      missingFields: string[];
    };
    /** ExchangeVenueReadinessResponse */
    ExchangeVenueReadinessResponse: {
      /** Status */
      status: string;
      /**
       * Venues
       * @default []
       */
      venues: components['schemas']['ExchangeVenueReadinessResult'][];
    };
    /** ExchangeVenueReadinessResult */
    ExchangeVenueReadinessResult: {
      /**
       * Checks
       * @default []
       */
      checks: string[];
      /** Credentialref */
      credentialRef: string;
      /** Markettype */
      marketType?: string | null;
      /** Reason */
      reason?: string | null;
      /** Status */
      status: string;
      /** Symbol */
      symbol: string;
      /** Venue */
      venue: string;
    };
    /** ExecutionBatchResponse */
    ExecutionBatchResponse: {
      /** Accountid */
      accountId?: string | null;
      /** Batchid */
      batchId: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Direction */
      direction: string;
      /** Failurereason */
      failureReason?: string | null;
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Legs */
      legs: components['schemas']['BatchLegResponse'][];
      /** Requiresmanualintervention */
      requiresManualIntervention: boolean;
      /**
       * Status
       * @enum {string}
       */
      status:
        | 'pending'
        | 'executing'
        | 'partially_executed'
        | 'hedged'
        | 'completed'
        | 'failed'
        | 'rejected'
        | 'manual_intervention'
        | 'canceled';
      /** Strategyinstanceid */
      strategyInstanceId?: string | null;
      /** Strategykey */
      strategyKey: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** ExecutionRiskPolicyResponse */
    ExecutionRiskPolicyResponse: {
      /** Actor */
      actor: string;
      /**
       * Failureaction
       * @enum {string}
       */
      failureAction: 'hold_and_escalate' | 'auto_flatten';
      /** Maxlegdelayseconds */
      maxLegDelaySeconds: number;
      /** Maxresidualnotional */
      maxResidualNotional: string;
      /**
       * Source
       * @enum {string}
       */
      source: 'default' | 'configured';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** ExecutionRiskPolicyUpdateRequest */
    ExecutionRiskPolicyUpdateRequest: {
      /** Actor */
      actor: string;
      /**
       * Failureaction
       * @enum {string}
       */
      failureAction: 'hold_and_escalate' | 'auto_flatten';
      /** Idempotencykey */
      idempotencyKey: string;
      /** Maxlegdelayseconds */
      maxLegDelaySeconds: number;
      /** Maxresidualnotional */
      maxResidualNotional: number | string;
    };
    /** Experiment */
    Experiment: {
      /**
       * Clockbasis
       * @default observed
       * @constant
       */
      clockBasis: 'observed';
      costProfile: components['schemas']['Scenario'];
      /**
       * Cutoff
       * Format: date-time
       */
      cutoff: string;
      /**
       * Direction
       * @enum {string}
       */
      direction: 'buy_spread' | 'sell_spread';
      /** Entrythreshold */
      entryThreshold: number | string;
      /** Entrythresholds */
      entryThresholds?: (number | string)[];
      /** Exittarget */
      exitTarget: number | string;
      /** Exittargets */
      exitTargets?: (number | string)[];
      /**
       * From
       * Format: date-time
       */
      from: string;
      /**
       * Holdingseconds
       * @default [
       *       300,
       *       900,
       *       3600,
       *       14400
       *     ]
       */
      holdingSeconds: number[];
      /**
       * Latencyms
       * @default [
       *       0,
       *       100,
       *       250,
       *       500,
       *       1000
       *     ]
       */
      latencyMs: number[];
      /** Maxholdingseconds */
      maxHoldingSeconds: number;
      /**
       * Maxquoteagems
       * @default 2000
       */
      maxQuoteAgeMs: number;
      /** Mt5Slippageperunit */
      mt5SlippagePerUnit?: (number | string) | null;
      /**
       * Pairid
       * @enum {string}
       */
      pairId: 'cross-gold' | 'funding-btc';
      /**
       * Qualityprofileid
       * @default research-quality.v2
       * @constant
       */
      qualityProfileId: 'research-quality.v2';
      /** Quantities */
      quantities?: (number | string)[];
      /** Quantity */
      quantity: number | string;
      /** Riskpnl */
      riskPnl?: (number | string) | null;
      /**
       * To
       * Format: date-time
       */
      to: string;
      /**
       * Validationfrom
       * Format: date-time
       */
      validationFrom: string;
    };
    /** ExperimentResult */
    ExperimentResult: {
      /** Events */
      events: components['schemas']['EventOutcome'][];
      /** Holdingcurve */
      holdingCurve: components['schemas']['HoldingPoint'][];
      /** Latencyscenarios */
      latencyScenarios: components['schemas']['ScenarioSummary'][];
      /** Matrix */
      matrix: components['schemas']['MatrixCell'][];
      /** Quantityscenarios */
      quantityScenarios: components['schemas']['ScenarioSummary'][];
      sampleOutOfTraining: components['schemas']['OutcomeSummary'];
      summary: components['schemas']['OutcomeSummary'];
    } & {
      [key: string]: unknown;
    };
    /** FillResponse */
    FillResponse: {
      /** Accountid */
      accountId: string;
      /** Action */
      action?: string | null;
      /** Batchid */
      batchId?: string | null;
      /** Currency */
      currency?: string | null;
      /** Direction */
      direction?: string | null;
      /** Externalfillid */
      externalFillId?: string | null;
      /** Externalorderid */
      externalOrderId?: string | null;
      /** Fee */
      fee?: string | null;
      /** Fillid */
      fillId: string;
      /** Instructionid */
      instructionId?: string | null;
      /** Instrumentid */
      instrumentId: string;
      /**
       * Occurredat
       * Format: date-time
       */
      occurredAt: string;
      /** Orderconfirmedat */
      orderConfirmedAt?: string | null;
      /** Orderid */
      orderId: string;
      /**
       * Origin
       * @default legacy
       */
      origin: string;
      /** Price */
      price: string;
      /** Quantity */
      quantity: string;
      /** Realizedpnl */
      realizedPnl?: string | null;
      /** Side */
      side: string;
      /** Source */
      source?: string | null;
      /** Swap */
      swap?: string | null;
      /** Symbol */
      symbol?: string | null;
      /**
       * Timequality
       * @default legacy
       */
      timeQuality: string;
    };
    /** FinancialAmountsResponse */
    FinancialAmountsResponse: {
      /**
       * Accountid
       * @default
       */
      accountId: string;
      /** Currency */
      currency: string;
      /** Fees */
      fees: string | null;
      /** Fundingpnl */
      fundingPnl: string | null;
      /** Netpnl */
      netPnl: string | null;
      /** Realizedpnl */
      realizedPnl: string | null;
      /** Swappnl */
      swapPnl: string | null;
      /** Tradingpnl */
      tradingPnl: string | null;
    } & {
      [key: string]: unknown;
    };
    /** FinancialCoverageResponse */
    FinancialCoverageResponse: {
      /** Accountid */
      accountId: string;
      /** Asof */
      asOf: string;
      /** Historyend */
      historyEnd: string | null;
      /** Historystart */
      historyStart: string | null;
    } & {
      [key: string]: unknown;
    };
    /** FinancialProjectionRebuildResponse */
    FinancialProjectionRebuildResponse: {
      /**
       * Completedat
       * Format: date-time
       */
      completedAt: string;
      /** Factcount */
      factCount: number;
      /** Rebuiltpaircount */
      rebuiltPairCount: number;
      /** Strategyinstanceid */
      strategyInstanceId: string;
    };
    /** FinancialTimelinePointResponse */
    FinancialTimelinePointResponse: {
      /** Accountid */
      accountId: string;
      /** Asof */
      asOf: string;
      /** Currency */
      currency: string;
      /** Realizedpnl */
      realizedPnl: string;
    } & {
      [key: string]: unknown;
    };
    /** FormalNavSnapshotResponse */
    FormalNavSnapshotResponse: {
      /** Capitalbase */
      capitalBase: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Equity */
      equity?: string | null;
      /** Includedaccountcount */
      includedAccountCount: number;
      /** Missingaccountids */
      missingAccountIds: string[];
      /** Nav */
      nav?: string | null;
      /** Requiredaccountcount */
      requiredAccountCount: number;
      /** Snapshotid */
      snapshotId: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Valuationtime
       * Format: date-time
       */
      valuationTime: string;
    };
    /** FormalPnlResponse */
    FormalPnlResponse: {
      /** Accountid */
      accountId: string;
      /** Cfdspreadpnl */
      cfdSpreadPnl?: string | null;
      /** Cumulativecommission */
      cumulativeCommission?: string | null;
      /** Cumulativeslippagecost */
      cumulativeSlippageCost?: string | null;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Factcount */
      factCount: number;
      /** Feepnl */
      feePnl: string;
      /** Fundingpnl */
      fundingPnl: string;
      /** Fxpnl */
      fxPnl: string;
      /** Instrumentid */
      instrumentId: string;
      /** Perpetualbasispnl */
      perpetualBasisPnl?: string | null;
      /** Pnlattributionresidual */
      pnlAttributionResidual?: string | null;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Swappnl */
      swapPnl: string;
      /** Tokenbasispnl */
      tokenBasisPnl?: string | null;
      /** Totalpnl */
      totalPnl: string;
      /** Totalspreadchangepnl */
      totalSpreadChangePnl?: string | null;
      /** Tradingpnl */
      tradingPnl: string;
      /** Ufxpnl */
      uFxPnl?: string | null;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** FormalPositionResponse */
    FormalPositionResponse: {
      /** Accountid */
      accountId: string;
      /** Averageprice */
      averagePrice?: string | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Instrumentid */
      instrumentId: string;
      /** Netquantity */
      netQuantity: string;
      /** Quantityunit */
      quantityUnit: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** FundingActiveReservation */
    FundingActiveReservation: {
      /** Activereserved */
      activeReserved: string;
      /** Crossreserved */
      crossReserved: string;
      /** Currency */
      currency: string;
      /** Fundingavailable */
      fundingAvailable: string | null;
      /** Fundingreserved */
      fundingReserved: string;
    };
    /** FundingBalanceQuote */
    FundingBalanceQuote: {
      /** Amount */
      amount: string | null;
      /** Asof */
      asOf: string | null;
      /** Currency */
      currency: string;
      /**
       * Dataqualitystate
       * @enum {string}
       */
      dataQualityState: 'complete' | 'unavailable';
      /** Reason */
      reason?: string | null;
    };
    /** FundingCloseRecoveryRequest */
    FundingCloseRecoveryRequest: {
      /** Idempotencykey */
      idempotencyKey: string;
    };
    /** FundingEvent */
    FundingEvent: {
      /**
       * At
       * Format: date-time
       */
      at: string;
      /**
       * Currency
       * @default USDT
       */
      currency: string;
      /**
       * Kind
       * @enum {string}
       */
      kind: 'settled' | 'indicated' | 'scenario';
      /** Mark */
      mark?: (number | string) | null;
      /**
       * Markquality
       * @default missing
       * @enum {string}
       */
      markQuality: 'exact' | 'prior_estimate' | 'missing';
      /**
       * Observedat
       * Format: date-time
       */
      observedAt: string;
      /** Rate */
      rate: number | string;
    };
    /** FundingExecutionContextResponse */
    FundingExecutionContextResponse: {
      /** Accountid */
      accountId: string;
      activeReservation: components['schemas']['FundingActiveReservation'];
      /** Asof */
      asOf: string;
      /** Availablebalance */
      availableBalance: {
        [key: string]: unknown;
      } | null;
      /** Basis */
      basis: string | null;
      /** Contractmultiplier */
      contractMultiplier: {
        [key: string]: string;
      };
      /** Controlledlivereadiness */
      controlledLiveReadiness: {
        [key: string]: unknown;
      };
      /** Dataqualitystate */
      dataQualityState: string;
      /** Executablespread */
      executableSpread: {
        [key: string]: string | null;
      };
      /** Fundingrate */
      fundingRate: string | null;
      /** Minimumquantity */
      minimumQuantity: {
        [key: string]: string;
      };
      /** Nextfundingtime */
      nextFundingTime: string | null;
      openSizing?: components['schemas']['FundingOpenSizingResponse'] | null;
      /** Perpetualquote */
      perpetualQuote: {
        [key: string]: unknown;
      };
      /** Perpetualsymbol */
      perpetualSymbol: string;
      /** Quantitystep */
      quantityStep: {
        [key: string]: string;
      };
      /** Requestednotional */
      requestedNotional: string | null;
      /** Runtime */
      runtime: {
        [key: string]: unknown;
      };
      /** Sharedresourceclaims */
      sharedResourceClaims: {
        [key: string]: unknown;
      }[];
      /** Spotquote */
      spotQuote: {
        [key: string]: unknown;
      };
      /** Spotsymbol */
      spotSymbol: string;
      /** Suggestedquantity */
      suggestedQuantity: string | null;
      /** Symboloptions */
      symbolOptions: components['schemas']['FundingSymbolOption'][];
      /** Ticksize */
      tickSize: {
        [key: string]: string;
      };
      /** Venue */
      venue: string;
    };
    /** FundingExitPlanRequest */
    FundingExitPlanRequest: {
      /** Enabled */
      enabled: boolean;
      /** Expectedrevision */
      expectedRevision: number;
      /** Stoplossspread */
      stopLossSpread?: number | string | null;
      /** Takeprofitspread */
      takeProfitSpread?: number | string | null;
    };
    /** FundingExitPlanResponse */
    FundingExitPlanResponse: {
      /** Closeinstructionid */
      closeInstructionId: string | null;
      /** Enabled */
      enabled: boolean;
      /** Lasterror */
      lastError: string | null;
      /** Openinstructionid */
      openInstructionId: string;
      /** Revision */
      revision: number;
      /** Stoplossspread */
      stopLossSpread: string | null;
      /** Takeprofitspread */
      takeProfitSpread: string | null;
      /** Triggerreason */
      triggerReason: ('take_profit' | 'stop_loss') | null;
      /** Triggerspread */
      triggerSpread: string | null;
      /** Triggeredat */
      triggeredAt: string | null;
      /** Updatedat */
      updatedAt: string;
    };
    /** FundingInstructionRequest */
    FundingInstructionRequest: {
      /**
       * Action
       * @enum {string}
       */
      action: 'open' | 'close';
      /**
       * Executionpolicy
       * @default post_only_chase
       * @enum {string}
       */
      executionPolicy: 'market' | 'fok' | 'post_only_chase';
      /** Expectedperpetualquantity */
      expectedPerpetualQuantity?: number | string | null;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Perpetuallimitprice */
      perpetualLimitPrice?: number | string | null;
      /** Perpetualsymbol */
      perpetualSymbol: string;
      /** Quantity */
      quantity: number | string;
      /** Spotsymbol */
      spotSymbol: string;
      /** Targetopeninstructionid */
      targetOpenInstructionId?: string | null;
    };
    /** FundingMarketCommandRequest */
    FundingMarketCommandRequest: {
      /**
       * Action
       * @enum {string}
       */
      action: 'OPEN_SHORT_PERP_LONG_SPOT' | 'CLOSE_SHORT_PERP_LONG_SPOT';
      /** Idempotencykey */
      idempotencyKey?: string | null;
      /** Perpetualsymbol */
      perpetualSymbol: string;
      /** Quantity */
      quantity: number | string;
      /** Spotsymbol */
      spotSymbol: string;
    };
    /** FundingMarketQuoteLeg */
    FundingMarketQuoteLeg: {
      /** Ask */
      ask: string;
      /** Bid */
      bid: string;
      /** Mid */
      mid: string;
    };
    /** FundingMarketQuotesResponse */
    FundingMarketQuotesResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /** Basis */
      basis: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Executablespread */
      executableSpread: {
        [key: string]: string | null;
      };
      /** Fundingrate */
      fundingRate: string | null;
      /** Nextfundingtime */
      nextFundingTime: string | null;
      perpetualQuote: components['schemas']['FundingMarketQuoteLeg'];
      /** Perpetualsymbol */
      perpetualSymbol: string;
      spotQuote: components['schemas']['FundingMarketQuoteLeg'];
      /** Spotsymbol */
      spotSymbol: string;
      /** Symboloptions */
      symbolOptions: components['schemas']['FundingSymbolOption'][];
      /** Venue */
      venue: string;
    };
    /** FundingOpenSizingResponse */
    FundingOpenSizingResponse: {
      /** Estimatednotional */
      estimatedNotional: string | null;
      /** Expectedspotnetquantity */
      expectedSpotNetQuantity: string | null;
      /** Perpetualquantity */
      perpetualQuantity: string | null;
      /** Reason */
      reason: string | null;
      /** Roundingresidualquantity */
      roundingResidualQuantity: string | null;
      /** Spotbasefeerate */
      spotBaseFeeRate: string;
      /** Spotquantity */
      spotQuantity: string | null;
      /** Valid */
      valid: boolean;
    };
    /** FundingPayload */
    FundingPayload: {
      /** Fundingrate */
      fundingRate?: string | null;
      /** Fundingratetimestamp */
      fundingRateTimestamp?: string | null;
      /** Markprice */
      markPrice?: string | null;
      /** Nextfundingtime */
      nextFundingTime?: string | null;
      /** Symbol */
      symbol?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** FundingPositionGroupResponse */
    FundingPositionGroupResponse: {
      /**
       * Abnormalaction
       * @default reconcile
       * @enum {string}
       */
      abnormalAction: 'close_group' | 'flatten_open' | 'finish_close' | 'reconcile';
      /** Abnormalreason */
      abnormalReason?: string | null;
      /** Alreadyclosedquantity */
      alreadyClosedQuantity: string;
      /** Asof */
      asOf: string;
      /** Authoritativeclosedquantity */
      authoritativeClosedQuantity: string;
      /** Batchid */
      batchId: string;
      /** Cumulativeperpetualfill */
      cumulativePerpetualFill: string;
      /** Cumulativespotfill */
      cumulativeSpotFill: string;
      exitPlan?: components['schemas']['FundingExitPlanResponse'] | null;
      /** Fees */
      fees: string | null;
      /** Fundingfees */
      fundingFees: string | null;
      /** Hedgedquantity */
      hedgedQuantity: string;
      /** Instructionid */
      instructionId: string;
      /**
       * Isabnormal
       * @default false
       */
      isAbnormal: boolean;
      /**
       * Lifecyclestate
       * @enum {string}
       */
      lifecycleState: 'active' | 'history';
      /** Netdeltaquantity */
      netDeltaQuantity: string | null;
      /** Netspotacquired */
      netSpotAcquired: string | null;
      /** Openinstructionid */
      openInstructionId: string;
      /** Openedat */
      openedAt?: string | null;
      /** Pendingclosequantity */
      pendingCloseQuantity: string;
      /** Perpetualrequestedquantity */
      perpetualRequestedQuantity: string;
      /** Perpetualside */
      perpetualSide: string;
      /** Perpetualsymbol */
      perpetualSymbol: string;
      /** Pnl */
      pnl: string | null;
      /** Pnldetail */
      pnlDetail?: {
        [key: string]: unknown;
      } | null;
      /** Recoverycloseinstructionid */
      recoveryCloseInstructionId?: string | null;
      /** Recoveryidempotencykey */
      recoveryIdempotencyKey?: string | null;
      /** Recoveryspotquantity */
      recoverySpotQuantity?: string | null;
      /** Remainingclosablequantity */
      remainingClosableQuantity: string;
      /** Remainingperpetualquantity */
      remainingPerpetualQuantity: string;
      /** Remainingspotholding */
      remainingSpotHolding: string | null;
      /** Remainingspotquantity */
      remainingSpotQuantity: string | null;
      /** Residualquantity */
      residualQuantity: string;
      /** Resultunknownreservedquantity */
      resultUnknownReservedQuantity: string;
      /**
       * Roundingbalanced
       * @default false
       */
      roundingBalanced: boolean;
      /** Spotfeeadjusted */
      spotFeeAdjusted: boolean;
      /** Spotfeeresidualquantity */
      spotFeeResidualQuantity: string | null;
      /** Spotquantitystep */
      spotQuantityStep: string | null;
      /** Spotrequestedquantity */
      spotRequestedQuantity: string;
      /** Spotside */
      spotSide: string;
      /** Spotsymbol */
      spotSymbol: string;
      /** Status */
      status: string;
      /** Workspacestate */
      workspaceState: {
        [key: string]: unknown;
      };
    };
    /** FundingSymbolOption */
    FundingSymbolOption: {
      /** Baseasset */
      baseAsset: string;
      /** Perpetualinstrumentid */
      perpetualInstrumentId: string;
      /** Perpetualsymbol */
      perpetualSymbol: string;
      /** Quotecurrency */
      quoteCurrency: string;
      /** Spotinstrumentid */
      spotInstrumentId: string;
      /** Spotsymbol */
      spotSymbol: string;
    };
    /** FundingTransferQuoteResponse */
    FundingTransferQuoteResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      bybitTransferable: components['schemas']['FundingBalanceQuote'];
      /**
       * Mode
       * @enum {string}
       */
      mode: 'automated' | 'unavailable';
      mt5Withdrawable: components['schemas']['FundingBalanceQuote'];
      /** Officialfundingurl */
      officialFundingUrl: string;
      /** Readinessreason */
      readinessReason?: string | null;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Suggestedamount */
      suggestedAmount: string | null;
      /** Suggesteddirection */
      suggestedDirection: ('bybit_to_mt5' | 'mt5_to_bybit') | null;
    };
    /** FundingWorkspaceResponse */
    FundingWorkspaceResponse: {
      /** Executionbatch */
      executionBatch: {
        [key: string]: unknown;
      } | null;
      /** Instruction */
      instruction: {
        [key: string]: unknown;
      };
      /** Workspacestate */
      workspaceState: {
        [key: string]: unknown;
      };
    };
    /** HTTPValidationError */
    HTTPValidationError: {
      /** Detail */
      detail?: components['schemas']['ValidationError'][];
    };
    /** HistoricalCandle */
    HistoricalCandle: {
      /** Category */
      category: string;
      /** Close */
      close: string;
      /** Closetimems */
      closeTimeMs: string;
      /** Intervalms */
      intervalMs: string;
      /** Pricetype */
      priceType: string;
      /** Receivedat */
      receivedAt: string;
      /** Sourcetimems */
      sourceTimeMs: string;
      /** Symbol */
      symbol: string;
    } & {
      [key: string]: unknown;
    };
    /** HoldingPoint */
    HoldingPoint: {
      /** Entrycohortcount */
      entryCohortCount: number;
      /** P10 */
      p10?: string | null;
      /** P50 */
      p50?: string | null;
      /** P90 */
      p90?: string | null;
      /** Samplecount */
      sampleCount: number;
      /** Seconds */
      seconds: number;
      /** Unknowncount */
      unknownCount: number;
    } & {
      [key: string]: unknown;
    };
    /** InstrumentResponse */
    InstrumentResponse: {
      /** Basecurrency */
      baseCurrency: string;
      contract?: components['schemas']['ContractSpecificationResponse'] | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Instrumentcode */
      instrumentCode: string;
      /** Instrumentid */
      instrumentId: string;
      /** Instrumenttype */
      instrumentType: string;
      /** Name */
      name: string;
      /** Quantityunit */
      quantityUnit: string;
      /** Quotecurrency */
      quoteCurrency: string;
      /** Settlecurrency */
      settleCurrency: string;
    };
    /** InternalCapitalTransferResponse */
    InternalCapitalTransferResponse: {
      /** Amount */
      amount: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Currency */
      currency: string;
      /**
       * Currentlocation
       * @enum {string}
       */
      currentLocation: 'bybit_uta' | 'funding' | 'mt5' | 'unknown';
      /**
       * Direction
       * @enum {string}
       */
      direction: 'bybit_to_mt5' | 'mt5_to_bybit';
      /** Externaltransferid */
      externalTransferId: string | null;
      /** Failurereason */
      failureReason: string | null;
      /** Idempotencykey */
      idempotencyKey: string;
      /**
       * Mode
       * @enum {string}
       */
      mode: 'automated' | 'assisted';
      /** Officialfundingurl */
      officialFundingUrl: string;
      /** Requestedby */
      requestedBy: string;
      /**
       * Status
       * @enum {string}
       */
      status: 'pending' | 'completed' | 'failed' | 'result_unknown';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Transferid */
      transferId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** InventoryFeeRow */
    InventoryFeeRow: {
      /** Long */
      long: string;
      /** Mode */
      mode: number;
      /** Observedat */
      observedAt: string;
      /** Rolloverday */
      rolloverDay: number;
      /** Short */
      short: string;
    };
    /** KillSwitchResponse */
    KillSwitchResponse: {
      /** Actor */
      actor: string;
      /** Enabled */
      enabled: boolean;
      /** Reason */
      reason?: string | null;
      /** Scopeid */
      scopeId: string;
      /**
       * Scopetype
       * @enum {string}
       */
      scopeType: 'global' | 'strategy' | 'account';
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
      /** Version */
      version: number;
    };
    /** KillSwitchUpdateRequest */
    KillSwitchUpdateRequest: {
      /** Actor */
      actor: string;
      /** Enabled */
      enabled: boolean;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Reason */
      reason?: string | null;
    };
    /** LiveTradingSessionApprovalRequest */
    LiveTradingSessionApprovalRequest: {
      /** Reason */
      reason: string;
    };
    /** LiveTradingSessionRequest */
    LiveTradingSessionRequest: {
      /** Accountid */
      accountId: string;
      /**
       * Endsat
       * Format: date-time
       */
      endsAt: string;
      /** Evidencereference */
      evidenceReference: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Maxdailynotional */
      maxDailyNotional: number | string;
      /** Maxordernotional */
      maxOrderNotional: number | string;
      /** Ordertypes */
      orderTypes: ('market' | 'limit')[];
      /**
       * Readonlyverifiedat
       * Format: date-time
       */
      readOnlyVerifiedAt: string;
      /** Reason */
      reason: string;
      /**
       * Sessiontype
       * @enum {string}
       */
      sessionType: 'minimum_size_acceptance' | 'existing_limits' | 'scale_change';
      /** Sides */
      sides: ('buy' | 'sell')[];
      /**
       * Startsat
       * Format: date-time
       */
      startsAt: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Symbols */
      symbols: string[];
    };
    /** LiveTradingSessionResponse */
    LiveTradingSessionResponse: {
      /** Accountid */
      accountId: string;
      /** Applicantuserid */
      applicantUserId: string;
      /** Approvalreason */
      approvalReason?: string | null;
      /** Approvedat */
      approvedAt?: string | null;
      /** Approveruserid */
      approverUserId?: string | null;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /**
       * Endsat
       * Format: date-time
       */
      endsAt: string;
      /** Evidencereference */
      evidenceReference: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Maxdailynotional */
      maxDailyNotional: string;
      /** Maxordernotional */
      maxOrderNotional: string;
      /** Ordertypes */
      orderTypes: string[];
      /**
       * Readonlyverifiedat
       * Format: date-time
       */
      readOnlyVerifiedAt: string;
      /** Reason */
      reason: string;
      /** Revocationreason */
      revocationReason?: string | null;
      /** Revokedat */
      revokedAt?: string | null;
      /** Revokedby */
      revokedBy?: string | null;
      /** Sessionid */
      sessionId: string;
      /**
       * Sessiontype
       * @enum {string}
       */
      sessionType: 'minimum_size_acceptance' | 'existing_limits' | 'scale_change';
      /** Sides */
      sides: string[];
      /**
       * Startsat
       * Format: date-time
       */
      startsAt: string;
      /**
       * Status
       * @enum {string}
       */
      status: 'pending' | 'approved' | 'revoked' | 'expired';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Symbols */
      symbols: string[];
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** LiveTradingSessionRevocationRequest */
    LiveTradingSessionRevocationRequest: {
      /** Reason */
      reason: string;
    };
    /** ManualInterventionBatchResponse */
    ManualInterventionBatchResponse: {
      /** Accountid */
      accountId?: string | null;
      /** Batchid */
      batchId: string;
      /** Blockers */
      blockers: string[];
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Evidence */
      evidence: {
        [key: string]: unknown;
      };
      /** Failurereason */
      failureReason?: string | null;
      /** Strategykey */
      strategyKey?: string | null;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** MarketQuoteResponse */
    MarketQuoteResponse: {
      /** Ask */
      ask: string;
      /** Bid */
      bid: string;
      /** Currency */
      currency: string;
      /** Last */
      last?: string | null;
      /** Mid */
      mid: string;
    };
    /** MatrixCell */
    MatrixCell: {
      /** Entry */
      entry: string;
      /** Events */
      events: components['schemas']['EventOutcome'][];
      summary: components['schemas']['OutcomeSummary'];
      /** Target */
      target: string;
    } & {
      [key: string]: unknown;
    };
    /** OHLC */
    OHLC: {
      /** Close */
      close: string;
      /** High */
      high: string;
      /** Low */
      low: string;
      /** Open */
      open: string;
    };
    /** OrderDetailResponse */
    OrderDetailResponse: {
      /** Accountid */
      accountId: string;
      /** Action */
      action?: string | null;
      /** Averagefillprice */
      averageFillPrice?: string | null;
      /** Batchid */
      batchId?: string | null;
      /** Cancelreason */
      cancelReason?: string | null;
      /** Commandid */
      commandId: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Direction */
      direction?: string | null;
      /** Externalorderid */
      externalOrderId?: string | null;
      /** Filledquantity */
      filledQuantity?: string | null;
      /** Instructionid */
      instructionId?: string | null;
      /** Instrumentid */
      instrumentId: string;
      /** Orderid */
      orderId: string;
      /** Ordertype */
      orderType: string;
      /** Price */
      price: string | null;
      /** Quantity */
      quantity: string;
      /** Reduceonly */
      reduceOnly?: boolean | null;
      /** Rejectreason */
      rejectReason?: string | null;
      /** Side */
      side: string;
      /** Status */
      status: string;
      /** Symbol */
      symbol: string;
      /** Timeinforce */
      timeInForce?: string | null;
      /**
       * Timequality
       * @default legacy
       */
      timeQuality: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** OrderResponse */
    OrderResponse: {
      /** Commandid */
      commandId: string;
      /** Externalorderid */
      externalOrderId?: string | null;
      /** Orderid */
      orderId: string;
      /** Status */
      status: string;
    };
    /** OrderVenueReconciliationResponse */
    OrderVenueReconciliationResponse: {
      /** Commandid */
      commandId: string;
      /** Differenceids */
      differenceIds: string[];
      /** Externalorderid */
      externalOrderId?: string | null;
      /** Importedfactids */
      importedFactIds: string[];
      /** Orderid */
      orderId: string;
      /**
       * Reconciledat
       * Format: date-time
       */
      reconciledAt: string;
      /** Recovered */
      recovered: boolean;
      /** Source */
      source: string;
      /** Statusafter */
      statusAfter: string;
      /** Statusbefore */
      statusBefore: string;
    };
    /** OutcomeSummary */
    OutcomeSummary: {
      /** Independentevents */
      independentEvents: number;
      /** Netp50 */
      netP50?: string | null;
      /** Netsamplecount */
      netSampleCount: number;
      /** Unknownratio */
      unknownRatio?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** PnlResponse */
    PnlResponse: {
      /** Accountid */
      accountId: string;
      /** Fees */
      fees: string;
      /** Instrumentid */
      instrumentId: string;
      /** Realizedpnl */
      realizedPnl: string;
      /** Tradingpnl */
      tradingPnl: string;
    };
    /** PositionResponse */
    PositionResponse: {
      /** Accountid */
      accountId: string;
      /** Asof */
      asOf?: string | null;
      /** Averageprice */
      averagePrice: string | null;
      /** Category */
      category?: string | null;
      /** Currency */
      currency?: string | null;
      /** Currentprice */
      currentPrice?: string | null;
      /** Externalpositionid */
      externalPositionId?: string | null;
      /** Instrumentid */
      instrumentId: string;
      /** Instrumenttype */
      instrumentType?: string | null;
      /** Liquidationprice */
      liquidationPrice?: string | null;
      /** Netquantity */
      netQuantity: string;
      /** Positionvalue */
      positionValue?: string | null;
      /** Positionvaluecurrency */
      positionValueCurrency?: string | null;
      /** Stoplossprice */
      stopLossPrice?: string | null;
      /** Swap */
      swap?: string | null;
      /** Symbol */
      symbol?: string | null;
      /** Takeprofitprice */
      takeProfitPrice?: string | null;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
    };
    /** ReconciliationIssueResponse */
    ReconciliationIssueResponse: {
      /**
       * Detectedat
       * Format: date-time
       */
      detectedAt: string;
      /** Issuetype */
      issueType: string;
      /** Message */
      message: string;
      /**
       * Severity
       * @default action_required
       * @enum {string}
       */
      severity: 'warning' | 'action_required';
      /** Strategyinstanceid */
      strategyInstanceId?: string | null;
      /** Subjectid */
      subjectId: string;
      /** Subjecttype */
      subjectType: string;
    };
    /** ReconciliationSummaryResponse */
    ReconciliationSummaryResponse: {
      /** Issues */
      issues: components['schemas']['ReconciliationIssueResponse'][];
      /** Manualinterventionbatchcount */
      manualInterventionBatchCount: number;
      /** Resultunknownordercount */
      resultUnknownOrderCount: number;
      /**
       * Status
       * @enum {string}
       */
      status: 'ok' | 'action_required';
    };
    /** RecordCredentialRotationRequest */
    RecordCredentialRotationRequest: {
      /** Credentialref */
      credentialRef: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Provider */
      provider: string;
      /** Reason */
      reason: string;
      /**
       * Rotatedat
       * Format: date-time
       */
      rotatedAt: string;
      /** Version */
      version: string;
    };
    /** ReleaseManualBatchRequest */
    ReleaseManualBatchRequest: {
      /**
       * Acknowledgevenueunavailable
       * @default false
       */
      acknowledgeVenueUnavailable: boolean;
      /** Reason */
      reason: string;
    };
    /** ReleaseManualBatchResponse */
    ReleaseManualBatchResponse: {
      /**
       * Alreadyreleased
       * @default false
       */
      alreadyReleased: boolean;
      /** Batchid */
      batchId: string;
      /** Evidence */
      evidence?: {
        [key: string]: unknown;
      } | null;
      /** Previousstatus */
      previousStatus?: string | null;
      /** Released */
      released: boolean;
      /**
       * Releasedclaims
       * @default 0
       */
      releasedClaims: number;
      /**
       * Releasedreservations
       * @default 0
       */
      releasedReservations: number;
      /** Status */
      status: string;
      /** Strategyinstructionstatus */
      strategyInstructionStatus?: string | null;
    };
    /** ResearchData */
    ResearchData: {
      /** Backup */
      backup?: string | null;
      /** Board */
      board?: {
        [key: string]: unknown;
      } | null;
      /** Borrowcash */
      borrowCash?: string | null;
      /** Borrowobservations */
      borrowObservations?: {
        [key: string]: string;
      }[];
      /** Breakevenexitspread */
      breakEvenExitSpread?: string | null;
      /** Brokerhistory */
      brokerHistory?: components['schemas']['ResearchRow'][];
      /** Bytes */
      bytes?: string | null;
      /** Calendarcoverage */
      calendarCoverage?: string | null;
      /** Chartseries */
      chartSeries?: {
        [key: string]: unknown;
      }[];
      consumer?: components['schemas']['CaptureState'] | null;
      /** Diskfreebytes */
      diskFreeBytes?: string | null;
      /** Displayintervalms */
      displayIntervalMs?: string | null;
      /** Distribution */
      distribution?: {
        [key: string]: unknown;
      } | null;
      /** Emptyreason */
      emptyReason?: string | null;
      /** Fundingcash */
      fundingCash?: string | null;
      /** Fundingchart */
      fundingChart?: {
        [key: string]: unknown;
      } | null;
      /** History */
      history?: components['schemas']['ResearchRow'][];
      /** Id */
      id?: string | null;
      /** Inventoryfees */
      inventoryFees?: components['schemas']['InventoryFeeRow'][] | null;
      /** Netpnl */
      netPnl?: string | null;
      /** Parameters */
      parameters?: {
        [key: string]: unknown;
      } | null;
      /** Parts */
      parts?: number | null;
      /** Pricepnl */
      pricePnl?: string | null;
      /** Prices */
      prices?: components['schemas']['HistoricalCandle'][];
      /** Projectedbytesperday */
      projectedBytesPerDay?: string | null;
      /** Projection */
      projection?: {
        [key: string]: unknown;
      } | null;
      /** Quality */
      quality?: string[];
      result?: components['schemas']['ExperimentResult'] | null;
      /** Rows */
      rows?: components['schemas']['ResearchRow'][];
      /** Run Id */
      run_id?: string | null;
      runtime?: components['schemas']['CaptureState'] | null;
      /** Settlements */
      settlements?: components['schemas']['ResearchRow'][];
      /** Sourcepricecount */
      sourcePriceCount?: number | null;
      /** Swapcash */
      swapCash?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** ResearchResponse */
    ResearchResponse: {
      /** Clockbasis */
      clockBasis: string;
      /** Coverage */
      coverage: {
        [key: string]: unknown;
      };
      data?: components['schemas']['ResearchData'] | null;
      /** Dataversion */
      dataVersion?: string | null;
      /** Methodversion */
      methodVersion: string;
      /** Observedat */
      observedAt?: string | null;
      /** Parameterhash */
      parameterHash?: string | null;
      /** Publishedthrough */
      publishedThrough?: string | null;
      /** Receivedat */
      receivedAt?: string | null;
      /** Source */
      source: string;
      /** Stale */
      stale: boolean;
      /** Status */
      status: string;
      /** Warnings */
      warnings: string[];
    };
    /** ResearchRow */
    ResearchRow: {
      /** Ohlc */
      ohlc?: {
        [key: string]: components['schemas']['OHLC'];
      };
      payload?: components['schemas']['FundingPayload'];
      /** Receivedat */
      receivedAt?: string | null;
      /** Stream */
      stream?: string | null;
      /**
       * Timems
       * @default
       */
      timeMs: string;
      /**
       * Validdurationms
       * @default 0
       */
      validDurationMs: number;
    } & {
      [key: string]: unknown;
    };
    /** RiskActionRequest */
    RiskActionRequest: {
      /**
       * Action
       * @enum {string}
       */
      action: 'hold_and_escalate' | 'flatten_filled_legs' | 'cancel_open_legs' | 'substitute_hedge';
      /** Actor */
      actor: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Reason */
      reason?: string | null;
      /** Replacementaccountid */
      replacementAccountId?: string | null;
      /** Replacementinstrumentid */
      replacementInstrumentId?: string | null;
      /** Replacementprice */
      replacementPrice?: number | string | null;
      /** Replacementquantity */
      replacementQuantity?: number | string | null;
      /** Replacementside */
      replacementSide?: ('buy' | 'sell') | null;
      /** Replacementsymbol */
      replacementSymbol?: string | null;
    };
    /** RiskActionResponse */
    RiskActionResponse: {
      /**
       * Action
       * @enum {string}
       */
      action: 'hold_and_escalate' | 'flatten_filled_legs' | 'cancel_open_legs' | 'substitute_hedge';
      /** Actor */
      actor: string;
      /** Batchid */
      batchId: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Failurereason */
      failureReason?: string | null;
      /** Generatedorderids */
      generatedOrderIds: string[];
      /** Idempotencykey */
      idempotencyKey: string;
      /** Reason */
      reason?: string | null;
      /** Riskactionid */
      riskActionId: string;
      /** Status */
      status: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** RuntimeReadinessResponse */
    RuntimeReadinessResponse: {
      /** Backendstatus */
      backendStatus: string;
      /** Databasestatus */
      databaseStatus: string;
      /** Defaulttradingmode */
      defaultTradingMode: string;
      /** Runtimestatus */
      runtimeStatus: string;
    };
    /** Scenario */
    Scenario: {
      /** Additionalexecutioncost */
      additionalExecutionCost?: (number | string) | null;
      borrow?: components['schemas']['BorrowProfile'];
      /**
       * Closedat
       * Format: date-time
       */
      closedAt: string;
      /** Costprofileid */
      costProfileId: string;
      /**
       * Currency
       * @default USDT
       * @enum {string}
       */
      currency: 'USD' | 'USDT';
      /**
       * Direction
       * @enum {string}
       */
      direction: 'buy_spread' | 'sell_spread';
      /** Entryspread */
      entrySpread: number | string;
      /** Exitspread */
      exitSpread: number | string;
      /** Funding */
      funding?: components['schemas']['FundingEvent'][];
      /**
       * Fundingcoverage
       * @default unknown
       * @enum {string}
       */
      fundingCoverage: 'complete' | 'scenario' | 'unknown';
      /**
       * Fxassumption
       * @default same_currency
       * @enum {string}
       */
      fxAssumption: 'explicit_1_to_1' | 'same_currency';
      /**
       * Openedat
       * Format: date-time
       */
      openedAt: string;
      /** Owncapital */
      ownCapital?: (number | string) | null;
      /**
       * Pairid
       * @enum {string}
       */
      pairId: 'cross-gold' | 'funding-btc';
      /** Quantity */
      quantity: number | string;
      /** Swap */
      swap?: components['schemas']['SwapEvent'][];
      /**
       * Swapcoverage
       * @default unknown
       * @enum {string}
       */
      swapCoverage: 'not_applicable' | 'complete' | 'scenario' | 'unknown';
      /** Tradingfees */
      tradingFees?: (number | string) | null;
    };
    /** ScenarioSummary */
    ScenarioSummary: {
      /** Latencyms */
      latencyMs?: number | null;
      /** Quantity */
      quantity?: string | null;
      summary: components['schemas']['OutcomeSummary'];
    } & {
      [key: string]: unknown;
    };
    /** SourceState */
    SourceState: {
      /** Clock */
      clock?: string | null;
      /** Lastreadat */
      lastReadAt?: string | null;
      /** Lastreceivedat */
      lastReceivedAt?: string | null;
      /** Reason */
      reason?: string | null;
      /** Rttns */
      rttNs?: string | null;
      /** Status */
      status?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** StrategyAccountBindingResponse */
    StrategyAccountBindingResponse: {
      /** Accountcode */
      accountCode: string;
      /** Accountid */
      accountId: string;
      /** Bindingid */
      bindingId: string;
      /**
       * Capability
       * @enum {string}
       */
      capability: 'trade_and_read' | 'read_only';
      /** Maxnotional */
      maxNotional: string | null;
      /** Role */
      role: string;
      /** Status */
      status: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
    };
    /** StrategyAccountSnapshotResponse */
    StrategyAccountSnapshotResponse: {
      /** Accountcode */
      accountCode: string | null;
      /** Accountid */
      accountId: string | null;
      accountRisk: components['schemas']['AccountRiskSnapshotResponse'] | null;
      /** Asof */
      asOf: string | null;
      balance: components['schemas']['BalanceSnapshotResponse'] | null;
      /** Capability */
      capability: ('trade_and_read' | 'read_only') | null;
      /** Coinbalances */
      coinBalances: components['schemas']['CoinBalanceResponse'][];
      /** Dailypnl */
      dailyPnl: components['schemas']['StrategyDailyPnlPointResponse'][];
      /** Dataqualitystate */
      dataQualityState: string;
      /** Economicevents */
      economicEvents: components['schemas']['EconomicEventResponse'][];
      /**
       * Economiceventsquality
       * @default unavailable
       */
      economicEventsQuality: string;
      /** Equityhistory */
      equityHistory: components['schemas']['StrategyEquityHistoryPointResponse'][];
      /** Fills */
      fills: components['schemas']['FillResponse'][];
      /**
       * Fillstotal
       * @default 0
       */
      fillsTotal: number;
      finance: components['schemas']['StrategyPnlResponse'] | null;
      /** Financialsyncerrorcode */
      financialSyncErrorCode: string | null;
      /**
       * Financialsyncstatus
       * @default waiting_initial_sync
       */
      financialSyncStatus: string;
      /** Historyend */
      historyEnd: string | null;
      /** Historystart */
      historyStart: string | null;
      /**
       * Isstale
       * @default true
       */
      isStale: boolean;
      /** Lastsuccessfulfinancialsyncat */
      lastSuccessfulFinancialSyncAt: string | null;
      /** Lastsuccessfulsyncat */
      lastSuccessfulSyncAt: string | null;
      /** Leverage */
      leverage: string | null;
      /** Orders */
      orders: components['schemas']['OrderDetailResponse'][];
      /**
       * Orderstotal
       * @default 0
       */
      ordersTotal: number;
      pnl: components['schemas']['PnlResponse'] | null;
      /** Positionvalue */
      positionValue: string | null;
      /** Positionvaluecurrency */
      positionValueCurrency: string | null;
      /** Positionvaluenet */
      positionValueNet: string | null;
      /** Positions */
      positions: components['schemas']['PositionResponse'][];
      /** Sessionequityhistory */
      sessionEquityHistory: components['schemas']['StrategyEquityHistoryPointResponse'][];
      /**
       * Snapshotscope
       * @default strategy
       * @enum {string}
       */
      snapshotScope: 'account' | 'strategy';
      /** Strategydailypnl */
      strategyDailyPnl: {
        [key: string]: unknown;
      }[];
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Syncerrorcode */
      syncErrorCode: string | null;
      /** Syncstatus */
      syncStatus: string | null;
      /** Venueleverage */
      venueLeverage: string | null;
    };
    /**
     * StrategyDailyPnlPointResponse
     * @description One cash-flow-adjusted daily result of the account behind a strategy.
     *
     *     ``pnl`` is the account's equity move between two same-scope daily closings
     *     with deposits and withdrawals removed, so trading result, funding, fees,
     *     swap and the day's unrealised mark are all inside it. A day that cannot be
     *     valued carries no amount and names the reason in ``quality`` instead of
     *     reporting a zero.
     */
    StrategyDailyPnlPointResponse: {
      /** Currency */
      currency: string;
      /** Date */
      date: string;
      /** Equityclose */
      equityClose?: string | null;
      /** Equityopen */
      equityOpen?: string | null;
      /** Pnl */
      pnl?: string | null;
      /**
       * Quality
       * @default unavailable
       */
      quality: string;
      /** Returnrate */
      returnRate?: string | null;
    };
    /** StrategyDefinitionResponse */
    StrategyDefinitionResponse: {
      /** Description */
      description: string;
      /** Name */
      name: string;
      /** Status */
      status: string;
      /** Strategyid */
      strategyId: string;
      /** Strategykey */
      strategyKey: string;
      /** V1Scope */
      v1Scope: string;
    };
    /** StrategyEquityHistoryPointResponse */
    StrategyEquityHistoryPointResponse: {
      /**
       * Asof
       * Format: date-time
       */
      asOf: string;
      /**
       * Assetscope
       * @default unspecified
       */
      assetScope: string;
      /** Currency */
      currency?: string | null;
      /** Equity */
      equity: string;
      /** Equitydrawdown */
      equityDrawdown?: string | null;
      /**
       * Equitydrawdownquality
       * @default unavailable
       */
      equityDrawdownQuality: string;
      /** Totalassets */
      totalAssets?: string | null;
      /** Totalassetsdrawdown */
      totalAssetsDrawdown?: string | null;
      /**
       * Totalassetsdrawdownquality
       * @default unavailable
       */
      totalAssetsDrawdownQuality: string;
    };
    /** StrategyInstanceResponse */
    StrategyInstanceResponse: {
      /** Basecurrency */
      baseCurrency: string;
      /** Capitalbase */
      capitalBase: string | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Name */
      name: string;
      /** Status */
      status: string;
      /** Strategyid */
      strategyId: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Strategykey */
      strategyKey: string;
      /** Strategyname */
      strategyName: string;
      /** Tradingmode */
      tradingMode: string;
      /** Version */
      version: string;
    };
    /**
     * StrategyInstructionAction
     * @enum {string}
     */
    StrategyInstructionAction: 'open' | 'close' | 'risk_disposition';
    /** StrategyManagementOverviewResponse */
    StrategyManagementOverviewResponse: {
      /** Activecapability */
      activeCapability: string;
      /** Bindingcount */
      bindingCount: number;
      /** Category */
      category: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Deskkey */
      deskKey: string;
      executionReadiness?: components['schemas']['StrategyV1ReadinessResponse'] | null;
      /** Instancename */
      instanceName: string;
      /** Latestrunat */
      latestRunAt?: string | null;
      /** Latestrunstatus */
      latestRunStatus?: string | null;
      /** Operatingstatus */
      operatingStatus: string;
      /** Primaryaccountcode */
      primaryAccountCode?: string | null;
      /** Primaryaccountdataqualitystate */
      primaryAccountDataQualityState?: string | null;
      /** Primaryaccountstatus */
      primaryAccountStatus?: string | null;
      /** Sortorder */
      sortOrder: number;
      /** Strategyid */
      strategyId: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Strategykey */
      strategyKey: string;
      /** Strategyname */
      strategyName: string;
      /** Tradingmode */
      tradingMode: string;
      /** V1Scope */
      v1Scope: string;
    };
    /** StrategyNavSnapshotResponse */
    StrategyNavSnapshotResponse: {
      /** Capitalbase */
      capitalBase: string;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Equity */
      equity: string;
      /** Nav */
      nav: string;
      /** Snapshotid */
      snapshotId: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /**
       * Valuationtime
       * Format: date-time
       */
      valuationTime: string;
    };
    /** StrategyPnlResponse */
    StrategyPnlResponse: {
      /** Byaccount */
      byAccount: components['schemas']['FinancialAmountsResponse'][];
      /** Bycurrency */
      byCurrency: components['schemas']['FinancialAmountsResponse'][];
      /** Coverage */
      coverage: components['schemas']['FinancialCoverageResponse'][];
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Economicevents */
      economicEvents: components['schemas']['EconomicEventResponse'][];
      /** Fees */
      fees: string | null;
      /** Fundingpnl */
      fundingPnl: string | null;
      /** Issues */
      issues: string[];
      /** Netpnl */
      netPnl: string | null;
      /** Positions */
      positions: {
        [key: string]: unknown;
      }[];
      /** Realizedpnl */
      realizedPnl: string | null;
      /**
       * Scope
       * @default strategy
       */
      scope: string;
      /** Strategydailypnl */
      strategyDailyPnl: {
        [key: string]: unknown;
      }[];
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Swappnl */
      swapPnl: string | null;
      /** Timeline */
      timeline: components['schemas']['FinancialTimelinePointResponse'][];
      /** Tradingpnl */
      tradingPnl: string | null;
      /** Unattributedevents */
      unattributedEvents: components['schemas']['EconomicEventResponse'][];
      /** Valuationasof */
      valuationAsOf: string | null;
      /** Valuationmarketstatus */
      valuationMarketStatus: string | null;
      /**
       * Valuationpolicy
       * @default continuous
       */
      valuationPolicy: string;
    };
    /** StrategyRunResponse */
    StrategyRunResponse: {
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Direction */
      direction: string;
      executionBatch?: components['schemas']['ExecutionBatchResponse'] | null;
      /** Executionbatchid */
      executionBatchId?: string | null;
      /** Failurereason */
      failureReason?: string | null;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Reason */
      reason?: string | null;
      /**
       * Status
       * @enum {string}
       */
      status:
        | 'pending'
        | 'executing'
        | 'completed'
        | 'failed'
        | 'rejected'
        | 'manual_intervention'
        | 'canceled';
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Strategykey */
      strategyKey: string;
      /** Strategyrunid */
      strategyRunId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** StrategyV1ReadinessResponse */
    StrategyV1ReadinessResponse: {
      /** Blockers */
      blockers: string[];
      /** Latestrunstatus */
      latestRunStatus?: string | null;
      /** Manualinterventioncount */
      manualInterventionCount: number;
      /** Resultunknownordercount */
      resultUnknownOrderCount: number;
      /** Runnable */
      runnable: boolean;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Strategykey */
      strategyKey: string;
      /** Warnings */
      warnings: string[];
    };
    /** SwapEvent */
    SwapEvent: {
      /**
       * At
       * Format: date-time
       */
      at: string;
      /** Contractsize */
      contractSize: number | string;
      /** Currency */
      currency: string;
      /**
       * Effectivefrom
       * Format: date-time
       */
      effectiveFrom: string;
      /** Longrate */
      longRate?: number | string | null;
      /**
       * Mode
       * @enum {string}
       */
      mode: 'points' | 'currency_profit' | 'unsupported';
      /**
       * Observedat
       * Format: date-time
       */
      observedAt: string;
      /** Point */
      point?: (number | string) | null;
      /** Rollovermultiplier */
      rolloverMultiplier: number;
      /** Shortrate */
      shortRate?: number | string | null;
    };
    /** TradeCommandResponse */
    TradeCommandResponse: {
      /** Accountid */
      accountId: string;
      /**
       * Createdat
       * Format: date-time
       */
      createdAt: string;
      /** Idempotencykey */
      idempotencyKey: string;
      /** Instrumentid */
      instrumentId: string;
      /** Platformorderid */
      platformOrderId: string | null;
      /** Status */
      status: string;
      /** Strategyinstanceid */
      strategyInstanceId: string;
      /** Tradecommandid */
      tradeCommandId: string;
      /**
       * Updatedat
       * Format: date-time
       */
      updatedAt: string;
    };
    /** TradingSafetyResponse */
    TradingSafetyResponse: {
      /** Defaulttradingenvironment */
      defaultTradingEnvironment: string;
      /** Founderdemolocalselfapprovalenabled */
      founderDemoLocalSelfApprovalEnabled: boolean;
      /** Liveguardpolicy */
      liveGuardPolicy: string;
      /** Livetradingenabled */
      liveTradingEnabled: boolean;
      /** Secretstoragepolicy */
      secretStoragePolicy: string;
    };
    /** ValidationError */
    ValidationError: {
      /** Context */
      ctx?: Record<string, never>;
      /** Input */
      input?: unknown;
      /** Location */
      loc: (string | number)[];
      /** Message */
      msg: string;
      /** Error Type */
      type: string;
    };
    /** VenueAccountRiskSnapshotResponse */
    VenueAccountRiskSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /** Accountimrate */
      accountImRate?: string | null;
      /** Accountmmrate */
      accountMmRate?: string | null;
      /** Asof */
      asOf: string;
      /** Availablebalance */
      availableBalance?: string | null;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Equity */
      equity?: string | null;
      /** Experttradingallowed */
      expertTradingAllowed?: boolean | null;
      /** Fieldavailability */
      fieldAvailability?: {
        [key: string]: string;
      } | null;
      /** Initialmargin */
      initialMargin?: string | null;
      /** Leverage */
      leverage?: string | null;
      /** Maintenancemargin */
      maintenanceMargin?: string | null;
      /** Marginbalance */
      marginBalance?: string | null;
      /** Margincalllevel */
      marginCallLevel?: string | null;
      /** Marginlevel */
      marginLevel?: string | null;
      /** Marginmode */
      marginMode?: string | null;
      /** Marginthresholdmode */
      marginThresholdMode?: string | null;
      /** Source */
      source: string;
      /** Stopoutlevel */
      stopOutLevel?: string | null;
      /** Tradeallowed */
      tradeAllowed?: boolean | null;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
      /** Walletbalance */
      walletBalance?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** VenueFillSnapshotResponse */
    VenueFillSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /** Currency */
      currency: string;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Externalfillid */
      externalFillId: string;
      /** Externalorderid */
      externalOrderId: string;
      /** Fee */
      fee: string | null;
      /** Occurredat */
      occurredAt: string;
      /** Price */
      price: string;
      /** Quantity */
      quantity: string;
      /** Side */
      side: 'buy' | 'sell';
      /** Source */
      source: string;
      /** Symbol */
      symbol: string;
    } & {
      [key: string]: unknown;
    };
    /** VenueOrderSnapshotResponse */
    VenueOrderSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /** Asof */
      asOf: string;
      /** Averagefillprice */
      averageFillPrice?: string | null;
      /** Cancelreason */
      cancelReason?: string | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Externalorderid */
      externalOrderId: string;
      /** Filledquantity */
      filledQuantity: string;
      /** Ordertype */
      orderType: 'market' | 'limit';
      /** Platformorderid */
      platformOrderId: string;
      /** Positionid */
      positionId?: string | null;
      /** Positionindex */
      positionIndex?: number | null;
      /** Price */
      price?: string | null;
      /** Quantity */
      quantity: string;
      /** Reduceonly */
      reduceOnly?: boolean | null;
      /** Rejectreason */
      rejectReason?: string | null;
      /** Remainingquantity */
      remainingQuantity: string;
      /** Side */
      side: 'buy' | 'sell';
      /** Source */
      source: string;
      /** Status */
      status: string;
      /** Symbol */
      symbol: string;
      /** Timeinforce */
      timeInForce?: string | null;
    } & {
      [key: string]: unknown;
    };
    /** VenuePositionResponse */
    VenuePositionResponse: {
      /** Accountid */
      accountId?: string | null;
      /** Asof */
      asOf?: string | null;
      /** Averageprice */
      averagePrice?: string | null;
      /** Currency */
      currency?: string | null;
      /** Externalid */
      externalId?: string | null;
      /** Quantity */
      quantity: string;
      /** Side */
      side: string;
      /** Symbol */
      symbol: string;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
    };
    /** VenuePositionSnapshotResponse */
    VenuePositionSnapshotResponse: {
      /** Accountid */
      accountId: string;
      /** Asof */
      asOf: string;
      /** Averageprice */
      averagePrice?: string | null;
      /** Breakevenprice */
      breakEvenPrice?: string | null;
      /** Currency */
      currency: string;
      /** Currentprice */
      currentPrice?: string | null;
      /** Dataqualitystate */
      dataQualityState: string;
      /** Externalpositionid */
      externalPositionId: string;
      /** Fieldavailability */
      fieldAvailability?: {
        [key: string]: string;
      } | null;
      /** Initialmargin */
      initialMargin?: string | null;
      /** Instrumentid */
      instrumentId: string;
      /** Leverage */
      leverage?: string | null;
      /** Liquidationprice */
      liquidationPrice?: string | null;
      /** Liquidationpricesource */
      liquidationPriceSource: string;
      /** Maintenancemargin */
      maintenanceMargin?: string | null;
      /** Markprice */
      markPrice?: string | null;
      /** Netquantity */
      netQuantity: string;
      /** Opentime */
      openTime?: string | null;
      /** Positionstatus */
      positionStatus?: string | null;
      /** Positionvalue */
      positionValue?: string | null;
      /** Realizedpnl */
      realizedPnl?: string | null;
      /** Source */
      source: string;
      /** Stoplossprice */
      stopLossPrice?: string | null;
      /** Swap */
      swap?: string | null;
      /** Symbol */
      symbol: string;
      /** Takeprofitprice */
      takeProfitPrice?: string | null;
      /** Unrealizedpnl */
      unrealizedPnl?: string | null;
    } & {
      [key: string]: unknown;
    };
  };
  responses: never;
  parameters: never;
  requestBodies: never;
  headers: never;
  pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
  accounts_api_v1_accounts_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['AccountResponse'][];
        };
      };
    };
  };
  account_api_v1_accounts__account_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        account_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['AccountResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  latest_balance_api_v1_accounts__account_id__balances_latest_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        account_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['BalanceSnapshotResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  equity_history_api_v1_accounts__account_id__equity_history_get: {
    parameters: {
      query?: {
        currency?: string | null;
      };
      header?: never;
      path: {
        account_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['EquityHistoryPoint'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_pnl_api_v1_accounts__account_id__pnl__instrument_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        account_id: string;
        instrument_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['PnlResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  account_positions_api_v1_accounts__account_id__positions_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        account_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['PositionResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_position_api_v1_accounts__account_id__positions__instrument_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        account_id: string;
        instrument_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['PositionResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  instruments_api_v1_instruments_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['InstrumentResponse'][];
        };
      };
    };
  };
  instrument_api_v1_instruments__instrument_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        instrument_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['InstrumentResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_live_sessions_api_v1_live_trading_sessions_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['LiveTradingSessionResponse'][];
        };
      };
    };
  };
  create_live_session_api_v1_live_trading_sessions_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['LiveTradingSessionRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['LiveTradingSessionResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  approve_session_api_v1_live_trading_sessions__session_id__approve_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        session_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['LiveTradingSessionApprovalRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['LiveTradingSessionResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  revoke_session_api_v1_live_trading_sessions__session_id__revoke_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        session_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['LiveTradingSessionRevocationRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['LiveTradingSessionResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  reconciliation_summary_api_v1_ops_reconciliation_summary_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ReconciliationSummaryResponse'];
        };
      };
    };
  };
  catalog_api_v1_research_strategies_catalog_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
    };
  };
  cross_spread_carry_summary_api_v1_research_strategies_cross_spread_carry_summary_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadCarrySummary'];
        };
      };
    };
  };
  cross_spread_trend_api_v1_research_strategies_cross_spread_history_get: {
    parameters: {
      query?: {
        window?: '7d' | '30d' | '90d' | '3y' | 'all';
        resolution?: '5m' | '15m' | '1h' | '4h' | '1d';
        mode?: 'initial' | 'raw' | 'filtered';
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadHistory'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_inventory_fees_api_v1_research_strategies_cross_spread_inventory_fees_get: {
    parameters: {
      query?: {
        window?: '7d' | '30d' | '90d' | '3y' | 'all';
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  calculate_cross_spread_scenario_api_v1_research_strategies_cross_spread_scenario_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadScenario'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadScenarioResult'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  status_api_v1_research_strategies_data_status_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
    };
  };
  draft_api_v1_research_strategies_drafts_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['DraftRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  read_draft_api_v1_research_strategies_drafts__draft_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        draft_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_experiment_api_v1_research_strategies_experiments_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['Experiment'];
      };
    };
    responses: {
      /** @description Successful Response */
      202: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  experiment_api_v1_research_strategies_experiments__run_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cancel_api_v1_research_strategies_experiments__run_id__cancel_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  events_api_v1_research_strategies_experiments__run_id__events_get: {
    parameters: {
      query?: {
        offset?: number;
        limit?: number;
      };
      header?: never;
      path: {
        run_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  replay_api_v1_research_strategies_experiments__run_id__events__event_id__replay_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        run_id: string;
        event_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_analysis_api_v1_research_strategies_funding_analysis_get: {
    parameters: {
      query?: {
        view?: 'board' | 'trend' | 'basis' | 'borrow' | 'oi' | 'settlements';
        symbol?: string;
        window?: '7d' | '30d' | '90d' | '3y' | 'all';
        resolution?: '5m' | '15m' | '1h' | '4h' | '8h' | '1d';
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_board_api_v1_research_strategies_funding_board_get: {
    parameters: {
      query?: {
        venue?: 'Bybit';
        symbols?: string;
        search?: string;
        sort?: 'default' | 'name' | 'rate_desc' | 'rate_asc';
        resolution?: '1h' | '8h' | '1d';
        from?: string | null;
        to?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  minute_history_api_v1_research_strategies_minute_history_get: {
    parameters: {
      query: {
        entity: string;
        kind?: 'quote_minute' | 'spread_minute';
        start_ms: number;
        end_ms: number;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_distribution_api_v1_research_strategies_pairs__pair__distribution_get: {
    parameters: {
      query: {
        from: string;
        to: string;
      };
      header?: never;
      path: {
        pair: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  historical_prices_api_v1_research_strategies_pairs__pair__history_get: {
    parameters: {
      query: {
        from: string;
        to: string;
        symbol?: string;
        resolution?: '1h' | '8h' | '1d';
      };
      header?: never;
      path: {
        pair: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  latest_api_v1_research_strategies_pairs__pair__latest_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        pair: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  series_api_v1_research_strategies_pairs__pair__series_get: {
    parameters: {
      query: {
        from: string;
        to: string;
        view?: 'valid' | 'all';
        resolution?: '1m' | '1s' | '15m' | '1h' | '8h' | '1d' | 'event';
        symbol?: string;
      };
      header?: never;
      path: {
        pair: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  calculate_api_v1_research_strategies_scenario_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['Scenario'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ResearchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  read_kill_switch_api_v1_risk_kill_switches__scope_type___scope_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        scope_type: string;
        scope_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['KillSwitchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  change_kill_switch_api_v1_risk_kill_switches__scope_type___scope_id__put: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        scope_type: string;
        scope_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['KillSwitchUpdateRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['KillSwitchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  credential_references_api_v1_security_credential_references_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CredentialReferenceResponse'][];
        };
      };
    };
  };
  credential_rotations_api_v1_security_credential_rotations_get: {
    parameters: {
      query?: {
        credential_ref?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CredentialRotationResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_credential_rotation_api_v1_security_credential_rotations_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['RecordCredentialRotationRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CredentialRotationResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  exchange_connectivity_api_v1_security_exchange_connectivity_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExchangeConnectivityResponse'];
        };
      };
    };
  };
  exchange_venue_readiness_api_v1_security_exchange_venue_readiness_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExchangeVenueReadinessResponse'];
        };
      };
    };
  };
  trading_safety_api_v1_security_trading_safety_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['TradingSafetyResponse'];
        };
      };
    };
  };
  strategies_definitions_api_v1_strategies_definitions_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyDefinitionResponse'][];
        };
      };
    };
  };
  strategies_instances_api_v1_strategies_instances_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyInstanceResponse'][];
        };
      };
    };
  };
  strategy_instance_api_v1_strategies_instances__strategy_instance_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyInstanceResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_account_snapshot_api_v1_strategies_instances__strategy_instance_id__account_snapshot_get: {
    parameters: {
      query?: {
        accountId?: string | null;
        includeDetails?: boolean;
      };
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyAccountSnapshotResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_accounts_api_v1_strategies_instances__strategy_instance_id__accounts_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyAccountBindingResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  read_execution_risk_policy_api_v1_strategies_instances__strategy_instance_id__execution_risk_policy_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionRiskPolicyResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  change_execution_risk_policy_api_v1_strategies_instances__strategy_instance_id__execution_risk_policy_put: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['ExecutionRiskPolicyUpdateRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionRiskPolicyResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  rebuild_financials_api_v1_strategies_instances__strategy_instance_id__financials_rebuild_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FinancialProjectionRebuildResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_formal_nav_snapshots_api_v1_strategies_instances__strategy_instance_id__formal_nav_snapshots_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FormalNavSnapshotResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  run_formal_nav_api_v1_strategies_instances__strategy_instance_id__formal_nav_snapshots_run_post: {
    parameters: {
      query?: {
        valuationTime?: string | null;
      };
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FormalNavSnapshotResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_formal_pnl_api_v1_strategies_instances__strategy_instance_id__formal_pnl_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FormalPnlResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_formal_positions_api_v1_strategies_instances__strategy_instance_id__formal_positions_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FormalPositionResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_nav_snapshots_api_v1_strategies_instances__strategy_instance_id__nav_snapshots_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyNavSnapshotResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  run_strategy_nav_snapshot_api_v1_strategies_instances__strategy_instance_id__nav_snapshots_run_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyNavSnapshotResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_pnl_api_v1_strategies_instances__strategy_instance_id__pnl_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyPnlResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_runs_api_v1_strategies_instances__strategy_instance_id__runs_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyRunResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_run_api_v1_strategies_instances__strategy_instance_id__runs_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateStrategyRunRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyRunResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_v1_readiness_api_v1_strategies_instances__strategy_instance_id__v1_readiness_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyV1ReadinessResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_management_overview_api_v1_strategies_management_overview_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['StrategyManagementOverviewResponse'][];
        };
      };
    };
  };
  strategy_instructions_api_v1_strategies__strategy_instance_id__instructions_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          }[];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_strategy_instruction_api_v1_strategies__strategy_instance_id__instructions_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateStrategyInstructionRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          };
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  strategy_instruction_by_idempotency_api_v1_strategies__strategy_instance_id__instructions_by_idempotency__idempotency_key__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        strategy_instance_id: string;
        idempotency_key: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          };
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  runtime_readiness_api_v1_system_runtime_readiness_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['RuntimeReadinessResponse'];
        };
      };
    };
  };
  create_command_api_v1_trading_commands_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateTradeCommandRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['TradeCommandResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  trade_command_api_v1_trading_commands__trade_command_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        trade_command_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['TradeCommandResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  exit_plans_api_v1_trading_cross_spread_exit_plans_get: {
    parameters: {
      query?: {
        status?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadExitPlanResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  evaluate_market_exit_plans_api_v1_trading_cross_spread_exit_plans_evaluate_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadExitEvaluationResponse'];
        };
      };
    };
  };
  update_exit_plan_api_v1_trading_cross_spread_exit_plans__plan_id__patch: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        plan_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadExitPlanUpdateRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadExitPlanResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  close_market_lifecycle_api_v1_trading_cross_spread_exit_plans__plan_id__close_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        plan_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadMarketCloseRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadCloseResult'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_funding_transfer_api_v1_trading_cross_spread_funding_transfer_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateInternalCapitalTransferRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['InternalCapitalTransferResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_funding_transfer_quote_api_v1_trading_cross_spread_funding_transfer_quote_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingTransferQuoteResponse'];
        };
      };
    };
  };
  cross_spread_funding_transfer_status_api_v1_trading_cross_spread_funding_transfers__transfer_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        transfer_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['InternalCapitalTransferResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_funding_transfer_cancel_api_v1_trading_cross_spread_funding_transfers__transfer_id__cancel_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        transfer_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['InternalCapitalTransferResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_history_api_v1_trading_cross_spread_history_get: {
    parameters: {
      query?: {
        limit?: number;
        range?: ('1m' | '5m' | '15m' | '1h' | '4h' | '1D') | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadHistoryPointResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_leverage_api_v1_trading_cross_spread_leverage_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadLeverageResponse'];
        };
      };
    };
  };
  set_cross_spread_leverage_api_v1_trading_cross_spread_leverage_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadLeverageRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadLeverageResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  open_market_lifecycle_api_v1_trading_cross_spread_lifecycle_open_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadMarketOpenRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadOpenResult'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_market_command_api_v1_trading_cross_spread_market_command_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadMarketCommandRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionBatchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_observability_api_v1_trading_cross_spread_observability_get: {
    parameters: {
      query?: {
        historyHours?: number;
        limit?: number;
        mode?: 'fast' | 'audit';
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadObservabilityResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  open_triggers_api_v1_trading_cross_spread_open_triggers_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadPendingOpenTriggerResponse'][];
        };
      };
    };
  };
  cross_spread_preflight_api_v1_trading_cross_spread_preflight_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CrossSpreadPreflightRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadPreflightResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  cross_spread_snapshot_api_v1_trading_cross_spread_snapshot_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadSnapshotResponse'];
        };
      };
    };
  };
  trading_rules_api_v1_trading_cross_spread_trading_rules_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['CrossSpreadTradingRulesResponse'];
        };
      };
    };
  };
  execution_batches_api_v1_trading_execution_batches_get: {
    parameters: {
      query?: {
        strategyInstanceId?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionBatchResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_batch_api_v1_trading_execution_batches_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateExecutionBatchRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionBatchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  get_batch_api_v1_trading_execution_batches__batch_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        batch_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionBatchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  release_execution_batch_api_v1_trading_execution_batches__batch_id__release_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        batch_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['ReleaseManualBatchRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ReleaseManualBatchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  read_batch_risk_api_v1_trading_execution_batches__batch_id__risk_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        batch_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['BatchRiskResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  read_risk_actions_api_v1_trading_execution_batches__batch_id__risk_actions_get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        batch_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['RiskActionResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_risk_action_api_v1_trading_execution_batches__batch_id__risk_actions_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        batch_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['RiskActionRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['RiskActionResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  execution_records_api_v1_trading_execution_records_get: {
    parameters: {
      query?: {
        strategyKey?: string | null;
        action?: string | null;
        status?: string | null;
        symbol?: string | null;
        startedFrom?: string | null;
        startedTo?: string | null;
        limit?: number;
        offset?: number;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          };
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  execution_record_detail_api_v1_trading_execution_records__record_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        record_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          };
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  execution_step_timeline_api_v1_trading_execution_steps_get: {
    parameters: {
      query?: {
        traceId?: string | null;
        batchId?: string | null;
        orderId?: string | null;
        limit?: number;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': {
            [key: string]: unknown;
          };
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  fills_api_v1_trading_fills_get: {
    parameters: {
      query?: {
        strategyInstanceId?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FillResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_execution_context_api_v1_trading_funding_execution_context_get: {
    parameters: {
      query?: {
        perpetualSymbol?: string | null;
        spotSymbol?: string | null;
        notional?: number | string | null;
        quantity?: number | string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingExecutionContextResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  configure_funding_exit_plan_api_v1_trading_funding_exit_plans__open_instruction_id__patch: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        open_instruction_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['FundingExitPlanRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingExitPlanResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_instruction_by_idempotency_api_v1_trading_funding_instructions_get: {
    parameters: {
      query: {
        idempotencyKey: string;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingWorkspaceResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_instruction_submit_api_v1_trading_funding_instructions_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['FundingInstructionRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingWorkspaceResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_instruction_workspace_api_v1_trading_funding_instructions__instruction_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        instruction_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingWorkspaceResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_close_recovery_api_v1_trading_funding_instructions__instruction_id__recover_close_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        instruction_id: string;
      };
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['FundingCloseRecoveryRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingWorkspaceResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_market_command_api_v1_trading_funding_market_command_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['FundingMarketCommandRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ExecutionBatchResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_positions_api_v1_trading_funding_positions_get: {
    parameters: {
      query?: {
        scope?: string;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingPositionGroupResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  funding_market_quotes_api_v1_trading_funding_quotes_get: {
    parameters: {
      query?: {
        perpetualSymbol?: string | null;
        spotSymbol?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['FundingMarketQuotesResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  manual_intervention_batches_api_v1_trading_manual_intervention_batches_get: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['ManualInterventionBatchResponse'][];
        };
      };
    };
  };
  orders_api_v1_trading_orders_get: {
    parameters: {
      query?: {
        strategyInstanceId?: string | null;
      };
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderDetailResponse'][];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  create_order_api_v1_trading_orders_post: {
    parameters: {
      query?: never;
      header?: never;
      path?: never;
      cookie?: never;
    };
    requestBody: {
      content: {
        'application/json': components['schemas']['CreateOrderRequest'];
      };
    };
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  order_api_v1_trading_orders__order_id__get: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        order_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderDetailResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  reconcile_trading_order_api_v1_trading_orders__order_id__reconcile_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        order_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  resolve_missing_external_platform_order_api_v1_trading_orders__order_id__resolve_missing_external_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        order_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderVenueReconciliationResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
  reconcile_platform_order_api_v1_trading_orders__order_id__venue_reconcile_post: {
    parameters: {
      query?: never;
      header?: never;
      path: {
        order_id: string;
      };
      cookie?: never;
    };
    requestBody?: never;
    responses: {
      /** @description Successful Response */
      200: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['OrderVenueReconciliationResponse'];
        };
      };
      /** @description Validation Error */
      422: {
        headers: {
          [name: string]: unknown;
        };
        content: {
          'application/json': components['schemas']['HTTPValidationError'];
        };
      };
    };
  };
}
