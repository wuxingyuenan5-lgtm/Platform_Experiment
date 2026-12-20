import type {
  AShareDashboardResponse,
  MarketDetailResponse,
  MarketDetailRow,
} from '@/api/hedgeResearch';
import type { TerminalMarketId } from '../../nativeData/marketTerminal';

export const marketLabels: Record<TerminalMarketId, string> = {
  macro: '宏观',
  gold: '商品',
  crypto: '加密',
  aShare: 'A 股',
  us: '美股',
  global: '全球市场',
};
export const changeColumns = {
  day: '近一日',
  week: '近一周',
  month: '近一月',
  qtd: '季初至今',
  ytd: '年初至今',
  year: '近一年',
  high: '距 52 周高点',
};
export type ChangeKey = keyof typeof changeColumns;
export type MarketKey = keyof typeof marketLabels;
export function numeric(v: unknown) {
  if (typeof v !== 'number' && (typeof v !== 'string' || !v.trim())) return null;
  return Number.isFinite(Number(v)) ? Number(v) : null;
}

export function normalizeMarket(
  market: MarketKey,
  feed: MarketDetailResponse | AShareDashboardResponse,
) {
  const rows =
    'marketDetail' in feed
      ? feed.marketDetail.data?.map((r) => ({
          id: r.code,
          symbol: r.code,
          name: r.name,
          source: feed.marketDetail.meta.source,
          observationDate: r.observationDate,
          status: feed.marketDetail.meta.status,
          changeUnit: 'percent' as const,
          change1d: r.return1dPct,
          change1w: r.return1wPct,
          change1m: r.return1mPct,
          changeQtd: r.returnQtdPct,
          changeYtd: r.returnYtdPct,
          change1y: r.return1yPct,
          distance52wHigh: r.distance52wHighPct,
          signals: r.signals,
          spark: r.spark90d || r.spark,
          priceKind: 'close',
        }))
      : feed.rows.map((r: MarketDetailRow) => ({ ...r, spark: r.spark90d || r.spark30d }));
  const stale = 'marketDetail' in feed ? feed.marketDetail.meta.isStale : feed.status === 'stale';
  return (rows || [])
    .filter((r) => r.changeUnit !== 'absolute' && r.status !== 'error' && r.status !== 'no_data')
    .map((r) => ({
      id: market + ':' + r.id,
      rowId: r.id,
      market,
      symbol: r.symbol,
      name: r.name,
      source: r.source,
      date: r.observationDate || '',
      stale: stale || r.status === 'stale' || !r.observationDate,
      partial: r.status === 'partial' || r.status === 'degraded',
      intraday: r.priceKind === 'intraday',
      unit: r.changeUnit === 'basis_points' ? 'bp' : '%',
      spark: r.spark,
      day: numeric(r.change1d),
      week: numeric(r.change1w),
      month: numeric(r.change1m),
      qtd: numeric(r.changeQtd),
      ytd: numeric(r.changeYtd),
      year: numeric(r.change1y),
      high: numeric(r.distance52wHigh),
      trend: r.signals?.x2050,
      longTrend: r.signals?.x50200,
    }));
}
export type ScreenRow = ReturnType<typeof normalizeMarket>[number];
export function matchStructure(row: ScreenRow, type: string) {
  const { day, week, month, high, trend, longTrend } = row;
  switch (type) {
    case 'up':
      return day != null && week != null && month != null && day > 0 && week > 0 && month > 0;
    case 'down':
      return day != null && week != null && month != null && day < 0 && week < 0 && month < 0;
    case 'pullback':
      return week != null && month != null && week < 0 && month > 0;
    case 'rebound':
      return week != null && month != null && week > 0 && month < 0;
    case 'high':
      return high != null && high >= -5;
    case 'bull':
      return trend === '▲' && longTrend === '▲';
    case 'bear':
      return trend === '▼' && longTrend === '▼';
    default:
      return true;
  }
}
export function rankedRows<T extends ScreenRow>(rows: T[], key: ChangeKey, desc: boolean) {
  return [...rows].sort((a, b) => {
    const x = a[key],
      y = b[key];
    if (x == null || y == null) return Number(x == null) - Number(y == null);
    return desc ? y - x : x - y;
  });
}
