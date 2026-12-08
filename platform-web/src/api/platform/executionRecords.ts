import { createStrategyClient } from './strategyClient';
import type { ExecutionTimeline } from './executionSteps';

/**
 * Durable open/close records. The list is a projection; the detail re-reads the
 * underlying batch, legs, orders, fills and steps every time it is opened.
 */
const client = createStrategyClient(20_000);

export type ExecutionAction = 'open' | 'close' | 'risk_disposition' | string;

/**
 * One fee currency on a record or leg. `quoteAmount` values a fee charged in the
 * base asset (e.g. a spot buy paying in BTC) at the price of its fill, so the
 * header total is the sum of the legs instead of only the quote-asset part.
 */
export interface ExecutionFeeBreakdownEntry {
  currency: string;
  amount: string;
  quoteAmount?: string;
  estimated?: boolean;
}

export interface ExecutionLegDetail {
  role: string | null;
  accountId: string | null;
  symbol: string | null;
  side: string | null;
  requestedQuantity: string | null;
  filledQuantity: string;
  averagePrice: string | null;
  notional: string | null;
  status: string | null;
  orderId: string | null;
  externalOrderId: string | null;
  fees: string | null;
  feeCurrency: string | null;
  feeBreakdown?: ExecutionFeeBreakdownEntry[];
  fillCount: number;
  failureReason: string | null;
}

export interface ExecutionRecord {
  id: string;
  strategyKey: string;
  strategyInstanceId: string | null;
  batchId: string;
  instructionId: string | null;
  action: ExecutionAction;
  direction: string | null;
  status: string;
  failureReason: string | null;
  traceId: string | null;
  primarySymbol: string | null;
  primaryQuantity: string | null;
  primaryAveragePrice: string | null;
  totalFees: string | null;
  feeCurrency: string | null;
  /** Per-currency receipts behind `totalFees`; a spot fee is often paid in the
   *  base asset while the perpetual fee is paid in the settlement asset. */
  feeBreakdown?: ExecutionFeeBreakdownEntry[];
  notional: string | null;
  legCount: number;
  filledLegCount: number;
  legDetails: ExecutionLegDetail[];
  risk: Record<string, unknown> | null;
  /** Settled funding for this batch; null until the venue settles the period. */
  fundingFees?: string | null;
  /** Realised result of the round trip; null while the position is still open. */
  realizedPnl?: string | null;
  relatedRecordId: string | null;
  startedAt: string;
  finishedAt: string | null;
  durationMs: number | null;
  projectedAt?: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface ExecutionRecordPage {
  total: number;
  limit: number;
  offset: number;
  items: ExecutionRecord[];
}

export interface ExecutionAccountSnapshot {
  id: string;
  traceId: string | null;
  batchId: string | null;
  instructionId: string | null;
  accountId: string;
  phase: string;
  currency: string | null;
  balance: string | null;
  available: string | null;
  equity: string | null;
  positionCount: number | null;
  positions: Array<Record<string, unknown>>;
  payload: Record<string, unknown>;
  qualityState: string | null;
  capturedAt: string;
  /** Set when the snapshot was rebuilt from the balance series instead of the
   *  batch-time hook (`balance_snapshots`). */
  derivedFrom?: string;
}

/** Frozen plan leg as persisted on the instruction. */
export interface ExecutionPlanLegDetail {
  role: string | null;
  symbol: string | null;
  side: string | null;
  executionPolicy: string | null;
  maximumQuantity: string | null;
  limitPrice: string | null;
  reduceOnly: boolean | null;
  quantityStep: string | null;
  priceTick: string | null;
  minimumQuantity: string | null;
  ttlSeconds: number | null;
  checkIntervalSeconds: number | null;
  maxMutations: number | null;
  dependsOn: string | null;
  releaseCondition: string | null;
  releaseRatio: string | null;
  releaseCap: string | null;
}

/** One perpetual submission, kept even after a chase rewrites the order id. */
export interface ExecutionAttemptDetail {
  attemptId: string | null;
  attemptNumber: number | null;
  limitPrice: string | null;
  requestedQuantity: string | null;
  filledQuantity: string;
  averagePrice: string | null;
  fillCount: number;
  status: string | null;
  orderId: string | null;
  tradeCommandId: string | null;
  cancelRequestedAt: string | null;
  cancelTerminalAt: string | null;
  failureReason: string | null;
  quoteBid: string | null;
  quoteAsk: string | null;
  quoteAt: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

/** One incremental spot release triggered by the perpetual cumulative fill. */
export interface ExecutionSpotReleaseDetail {
  childId: string | null;
  cumulativePerpetualFill: string | null;
  releaseQuantity: string | null;
  cumulativeSpotQuantity: string | null;
  filledQuantity: string;
  averagePrice: string | null;
  fillCount: number;
  status: string | null;
  orderId: string | null;
  tradeCommandId: string | null;
  failureReason: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

export type ExecutionCheckStatus = 'pass' | 'fail' | 'unverified' | 'not_applicable';

/**
 * One leg's book. `grossQuantity` is what the venue filled, `netQuantity` is
 * what actually landed after a base-asset fee, and `allInUnitPrice` is the cash
 * paid (or received) divided by that net quantity.
 */
export interface ExecutionLegBook {
  role: string;
  symbol: string | null;
  side: string | null;
  baseCurrency: string | null;
  settlementCurrency: string;
  grossQuantity: string;
  averagePrice: string | null;
  grossNotional: string | null;
  quoteFee: string | null;
  baseFee: string | null;
  feeByCurrency?: Array<{ currency: string; amount: string }>;
  feeComplete: boolean;
  netQuantity: string;
  cashFlow: string | null;
  allInUnitPrice: string | null;
  fillCount: number;
  netQuantityStep: string | null;
  firstFillAt: string | null;
  lastFillAt: string | null;
}

/** One cash movement; an open plus its close makes a four-row ledger. */
export interface ExecutionLedgerRow {
  sequence: number;
  phase: string;
  batchId: string;
  leg: string;
  side: string | null;
  symbol: string | null;
  quantity: string | null;
  averagePrice: string | null;
  notional: string | null;
  quoteFee: string | null;
  baseFee: string | null;
  netQuantity: string | null;
  cashFlow: string | null;
  allInUnitPrice: string | null;
  settlementCurrency: string;
}

/** The open/close comparison: did basis converge, and what is left after cost. */
export interface ExecutionRoundTrip {
  openBatchId: string;
  closeBatchId: string;
  perpetualQuantity: string | null;
  settlementCurrency: string;
  basis: {
    open: string | null;
    close: string | null;
    convergence: string | null;
    convergenceNotional: string | null;
    definition: string;
  };
  result: {
    spotLeg: string | null;
    perpetualLeg: string | null;
    tradingFees: string | null;
    feesInBaseAsset: {
      quantity: string;
      currency: string | null;
      estimatedValue: string;
      note: string;
    } | null;
    funding: string | null;
    dustQuantity: string | null;
    dustValue: string | null;
    realized: string | null;
    realizedExcludingFunding: string | null;
    pnlBasis: 'complete' | 'excludes_funding' | 'structural_gap';
  };
  fundingSource: string | null;
  missing: string[];
  complete: boolean;
  ledger: ExecutionLedgerRow[];
}

export interface ExecutionAccounting {
  batchId: string;
  action: string;
  status: string | null;
  settlementCurrency: string;
  perpetual: ExecutionLegBook | null;
  spot: ExecutionLegBook | null;
  cashFlow: string | null;
  funding: { amount: string | null; source: string; events: number };
  ledger: ExecutionLedgerRow[];
  roundTrip: ExecutionRoundTrip | null;
  missing: string[];
  complete: boolean;
}

export interface ExecutionComplianceCheck {
  key: string;
  label: string;
  status: ExecutionCheckStatus;
  expected: string | null;
  actual: string | null;
  detail: string | null;
}

export interface ExecutionCompliance {
  applicable: boolean;
  checks: ExecutionComplianceCheck[];
  summary: {
    total: number;
    passed: number;
    failed: number;
    unverified: number;
    verdict: 'pass' | 'fail' | 'unverified';
  } | null;
}

export interface ExecutionRecordDetail {
  record: ExecutionRecord;
  batch: Record<string, any> | null;
  instruction: Record<string, any> | null;
  legs: Array<Record<string, any>>;
  orders: Array<Record<string, any>>;
  fills: Array<Record<string, any>>;
  accountSnapshots: ExecutionAccountSnapshot[];
  timeline: ExecutionTimeline;
  relatedRecord: ExecutionRecord | null;
  planLegs?: ExecutionPlanLegDetail[];
  attempts?: ExecutionAttemptDetail[];
  spotReleases?: ExecutionSpotReleaseDetail[];
  /** Gross -> fee -> net -> all-in for this batch, plus the round trip when the
   *  counterpart record exists. */
  accounting?: ExecutionAccounting | null;
  compliance?: ExecutionCompliance | null;
}

export interface ExecutionRecordQuery {
  strategyKey?: string;
  action?: string;
  status?: string;
  symbol?: string;
  startedFrom?: string;
  startedTo?: string;
  limit?: number;
  offset?: number;
}

export async function listExecutionRecords(
  query: ExecutionRecordQuery = {},
  signal?: AbortSignal,
): Promise<ExecutionRecordPage> {
  const params: Record<string, string | number> = {};
  if (query.strategyKey) params.strategyKey = query.strategyKey;
  if (query.action) params.action = query.action;
  if (query.status) params.status = query.status;
  if (query.symbol) params.symbol = query.symbol;
  if (query.startedFrom) params.startedFrom = query.startedFrom;
  if (query.startedTo) params.startedTo = query.startedTo;
  if (query.limit != null) params.limit = query.limit;
  if (query.offset != null) params.offset = query.offset;
  const response = await client.get<ExecutionRecordPage>('/trading/execution-records', {
    params,
    signal,
  });
  return response.data;
}

export async function getExecutionRecord(
  recordId: string,
  signal?: AbortSignal,
): Promise<ExecutionRecordDetail> {
  const response = await client.get<ExecutionRecordDetail>(
    `/trading/execution-records/${encodeURIComponent(recordId)}`,
    { signal },
  );
  return response.data;
}

/**
 * A batch parked in `manual_intervention`. It keeps its resource claims and
 * balance reservations until an operator closes it, so every other batch on the
 * same account and instrument stays blocked.
 */
export interface ManualInterventionBatch {
  batchId: string;
  strategyKey: string | null;
  accountId: string | null;
  failureReason: string | null;
  createdAt: string;
  updatedAt: string;
  /** Codes from the release gate; see `BLOCKER_LABELS`. */
  blockers: string[];
  evidence: Record<string, any>;
}

export interface ReleaseManualBatchResult {
  batchId: string;
  released: boolean;
  alreadyReleased: boolean;
  previousStatus: string | null;
  status: string;
  strategyInstructionStatus: string | null;
  releasedClaims: number;
  releasedReservations: number;
  evidence: Record<string, any> | null;
}

export async function listManualInterventionBatches(
  signal?: AbortSignal,
): Promise<ManualInterventionBatch[]> {
  const response = await client.get<ManualInterventionBatch[]>(
    '/trading/manual-intervention/batches',
    { signal },
  );
  return response.data;
}

/**
 * Release a parked batch on verified evidence rather than on the operator's
 * assertion. The server re-reads exposure, working orders, pending releases and
 * (when reachable) venue positions; a 409 carries the blockers that remain.
 */
export async function releaseManualBatch(
  batchId: string,
  reason: string,
  acknowledgeVenueUnavailable = false,
): Promise<ReleaseManualBatchResult> {
  const response = await client.post<ReleaseManualBatchResult>(
    `/trading/execution-batches/${encodeURIComponent(batchId)}/release`,
    { reason, acknowledgeVenueUnavailable },
  );
  return response.data;
}

/** Blocker code -> operator-facing label plus what to do about it. */
export const BLOCKER_LABELS: Record<string, { label: string; hint: string }> = {
  exposure_unverified: {
    label: '敞口无法核验',
    hint: '订单身份或成交回报不完整，须先补齐证据再解除。',
  },
  exposure_not_flat: {
    label: '仍有敞口',
    hint: '两腿净头寸不为零，先手动平掉或核对成交。',
  },
  orders_still_working: {
    label: '仍有在途订单',
    hint: '交易所未返回终态，撤销后重新检查。',
  },
  spot_release_pending: {
    label: '现货释放未完成',
    hint: '永续已成交但现货释放指令未终结，先确认现货是否已下单。',
  },
  venue_position_open: {
    label: '场馆仍有持仓',
    hint: '场馆回报净持仓不为零，与本地账不一致时以场馆为准。',
  },
  venue_unverified: {
    label: '场馆不可达',
    hint: '无法读取场馆持仓；确认可承担后勾选“承认场馆不可达”再解除。',
  },
};

/**
 * A 409 returns `{code, message, problems}`; surface the message and the
 * individual problems instead of a bare status code.
 */
export function describeReleaseError(error: unknown): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail === 'object') {
    const body = detail as { message?: string; problems?: string[] };
    const problems = (body.problems ?? [])
      .map((code) => BLOCKER_LABELS[code]?.label ?? code)
      .join('、');
    return [body.message, problems].filter(Boolean).join('：');
  }
  return error instanceof Error ? error.message : '解除失败';
}
