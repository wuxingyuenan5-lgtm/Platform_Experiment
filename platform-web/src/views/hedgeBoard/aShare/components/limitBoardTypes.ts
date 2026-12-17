export type SectorKind = 'industry' | 'concept' | 'region' | 'style';
export type PoolKind = 'up' | 'broken' | 'down';

export interface LimitStock {
  code: string;
  name: string;
  sector: string | null;
  pct: number | null;
  streak: number | null;
  days: number | null;
  boards: number | null;
  firstTime: string | null;
  lastTime: string | null;
  sealAmount: number | null;
  sealRatio: number | null;
  breakCount: number | null;
  amount: number | null;
  floatCap: number | null;
  turnover: number | null;
  limitPct: number | null;
  status: string | null;
  memberships?: Partial<Record<SectorKind, string[]>>;
  price?: number | null;
  groupStatus?: string | null;
  sectorTooltip?: string | null;
}

export interface LimitGroup {
  label: string;
  level: number;
  total: number | null;
  promoted: number | null;
  rate: number | null;
  stocks: LimitStock[];
}

export interface LimitBoard {
  date: string | null;
  dates: string[];
  previousDate: string | null;
  metrics: Record<string, { current: number | null; previous: number | null }>;
  metricCurves?: Record<
    string,
    {
      metricKey: string;
      today: { time: string; value: number }[];
      yesterday: { time: string; value: number }[];
    } | null
  >;
  pools: Record<PoolKind, LimitStock[] | null>;
  groups: LimitGroup[];
  history: Array<{
    date: string;
    up: number;
    down: number;
    broken: number;
    highest: number;
    consecutive: number;
    seal: number | null;
    priorReturn: number | null;
    leaders: string[];
    valid: number;
    priorCount: number;
  }>;
}

export interface SectorRow {
  codes?: string[];
  name: string;
  code: string | null;
  pct: number | null;
  leader: string | null;
  leaderPct: number | null;
  upCount: number | null;
  total: number | null;
  limitUp: number | null;
  rank?: number | null;
  hot?: number | null;
}
export interface SectorDay {
  date: string;
  /** Source arrays preserve provider tie/order semantics. */
  top: SectorRow[];
  bottom: SectorRow[];
}
export interface SectorToday {
  date: string;
  label: string | null;
  count: number | null;
  top: SectorRow[];
  bottom: SectorRow[];
}
export interface LimitSectors {
  days: SectorDay[];
  today: SectorToday | null;
  memberships?: Record<string, string[]>;
}
