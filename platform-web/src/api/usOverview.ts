import type { EquityObservatory } from './equityObservatory';

export interface OverviewSeries {
  key: string;
  label: string;
  unit: string;
  value: string | null;
  change: string | null;
  changeUnit: string;
  date: string | null;
  source: string | null;
  sourceUrl: string | null;
  status: string;
  history: Array<{ date: string; value: string }>;
}

export interface OverviewStock extends OverviewSeries {
  symbol: string;
  return5: string | null;
  return20: string | null;
  volume: string | null;
  volumeMultiple: string | null;
}

export interface UsOverview {
  indicators: OverviewSeries[];
  breadth: NonNullable<EquityObservatory['breadth']>;
  breadthHistory: Array<{
    date: string;
    netPct: string | null;
    above20Pct: string | null;
    valid: number;
    maValid: number;
  }>;
  stocks: {
    gainers: OverviewStock[];
    decliners: OverviewStock[];
    active: OverviewStock[];
    volumeCoverage: number;
  };
}
