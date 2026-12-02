import { researchRequest } from './hedgeResearch';
import type { UsOverview } from './usOverview';

export type UsMarketPeriod = 'd1' | 'd5' | 'd20' | 'm1' | 'm3' | 'ytd';
export type UsMarketSeries = Record<UsMarketPeriod, string | null>;
export interface UsMarketInstrument {
  symbol: string;
  name: string;
  unit: string;
  status: string;
  observationDate: string | null;
  close: string | null;
  periodReturns: UsMarketSeries;
  excessReturns: UsMarketSeries;
  movingAverages: Record<'d20' | 'd50' | 'd200', string | null>;
  movingAverageDistancePct: Record<'d20' | 'd50' | 'd200', string | null>;
  high52w: string | null;
  low52w: string | null;
  distanceFrom52wHighPct: string | null;
  oneYearReturnPct: string | null;
  qualityFlags: string[];
  history: Array<{ date: string; value: string }>;
  source: string | null;
  sourceUrl: string | null;
}
export interface UsMarketData {
  market: 'us';
  status: string;
  asOf: string | null;
  retrievedAt: string | null;
  source: string;
  overview: UsOverview | null;
  benchmarks: UsMarketInstrument[];
  sectors: UsMarketInstrument[];
  styles: UsMarketInstrument[];
  leadership: Partial<Record<UsMarketPeriod, { symbol: string; name: string; return: string }[]>>;
  participation: Partial<
    Record<
      UsMarketPeriod,
      { positive: number; negative: number; available: number; expected: number }
    >
  >;
  movingAverageParticipation: Partial<
    Record<'d50' | 'd200', { above: number; available: number; expected: number }>
  >;
}
export const getUsMarket = (signal?: AbortSignal) =>
  researchRequest<UsMarketData>({ method: 'GET', url: '/research/us-market', signal });

export const getUsPriceHistory = (symbol: string, signal?: AbortSignal) =>
  researchRequest<UsMarketInstrument['history']>({
    method: 'GET',
    url: `/research/us-price-history/${encodeURIComponent(symbol)}`,
    signal,
  });
