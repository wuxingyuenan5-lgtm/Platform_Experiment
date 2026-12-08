import { researchRequest } from './hedgeResearch';

export type UsEarningsNumber = number | null;
export interface UsEarningsGrowthRow {
  period: string;
  earningsGrowthPct?: UsEarningsNumber;
  revenueGrowthPct?: UsEarningsNumber;
}
export interface UsEarningsSectorInsight {
  sector: string;
  sectorZh?: string;
  earningsGrowthPct?: UsEarningsNumber;
  revenueGrowthPct?: UsEarningsNumber;
  earningsSurprisePct?: UsEarningsNumber;
  revenueSurprisePct?: UsEarningsNumber;
  earningsRevisionPct?: UsEarningsNumber;
  earningsPriorPct?: UsEarningsNumber;
  revenueRevisionPct?: UsEarningsNumber;
  revenuePriorPct?: UsEarningsNumber;
}
export interface UsEarningsRevision {
  period: string;
  direction?: 'increased' | 'decreased' | string;
  changePct?: UsEarningsNumber;
  baselineDate?: string | null;
}
export interface UsEarningsCohort {
  count?: number;
  epsBeatCount?: number;
  epsBeatPct?: UsEarningsNumber;
  earningsSurprisePct?: UsEarningsNumber;
  actualEarningsGrowthPct?: UsEarningsNumber;
  blendedEarningsGrowthPct?: UsEarningsNumber;
  blendedEarningsGrowthComparisonPct?: UsEarningsNumber;
  estimateEarningsGrowthPct?: UsEarningsNumber;
  priorEarningsGrowthPct?: UsEarningsNumber;
}
export interface UsEarningsReport {
  reportDate: string;
  mag7Comparison?: {
    period: string;
    mag7: UsEarningsCohort;
    other493: UsEarningsCohort;
    index: UsEarningsCohort;
  } | null;
  sourceUrl?: string;
  scorecard?: {
    period?: string;
    reportingPct?: UsEarningsNumber;
    epsBeatPct?: UsEarningsNumber;
    revenueBeatPct?: UsEarningsNumber;
    blendedEarningsGrowthPct?: UsEarningsNumber;
    blendedRevenueGrowthPct?: UsEarningsNumber;
    earningsSurprisePct?: UsEarningsNumber;
    earningsSurprise5yAvgPct?: UsEarningsNumber;
    earningsSurprise10yAvgPct?: UsEarningsNumber;
    revenueSurprisePct?: UsEarningsNumber;
    revenueSurprise5yAvgPct?: UsEarningsNumber;
    revenueSurprise10yAvgPct?: UsEarningsNumber;
  };
  growth?: UsEarningsGrowthRow[];
  sectorInsights?: UsEarningsSectorInsight[];
  valuation?: {
    forward12mPe?: UsEarningsNumber;
    forward12mPe5yAverage?: UsEarningsNumber;
    forward12mPe10yAverage?: UsEarningsNumber;
    trailing12mPe?: UsEarningsNumber;
  };
  guidance?: {
    period?: string;
    negativeCount?: number;
    positiveCount?: number;
    totalCount?: number;
  };
  revisions?: UsEarningsRevision[];
}
export interface UsEarningsRevisionHistory {
  period: string;
  fromReportDate: string;
  toReportDate: string;
  earningsGrowthChangePp?: UsEarningsNumber;
  revenueGrowthChangePp?: UsEarningsNumber;
}
export interface UsEarningsResponse {
  schemaVersion?: number;
  status?: 'ready' | 'partial' | 'stale' | 'no_data' | 'error' | string;
  isStale?: boolean;
  message?: string | null;
  sourceUrl?: string | null;
  fetchedAt?: string | null;
  reports?: UsEarningsReport[];
  revisions?: UsEarningsRevisionHistory[];
  error?: string | null;
}
export const getUsEarnings = (signal?: AbortSignal) =>
  researchRequest<UsEarningsResponse>({ method: 'GET', url: '/research/us-earnings', signal });
