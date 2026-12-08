import type { EquityValue, IndexValuationChart } from '@/api/equityObservatory';

export interface ValuePoint {
  date: string;
  value: EquityValue;
}
export const finiteValue = (v: unknown): number | null =>
  v == null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v);
export const RESEARCH_HISTORY_YEARS = [3, 5, 10, 15, 0] as const;
export const DEFAULT_RESEARCH_HISTORY_YEARS = 10;
export const RESEARCH_HISTORY_RANGE_KEY = 'aShareThemeResearchCalendarRanges';

export function valuationTableData(charts: IndexValuationChart[]) {
  let asOf = '';
  for (const chart of charts) {
    for (const metric of chart.metrics) {
      const day = metric.history.at(-1)?.date;
      if (day && day > asOf) asOf = day;
    }
  }
  return { chartsById: new Map(charts.map((chart) => [chart.id, chart])), asOf };
}

export function windowStart(years: number, asOf: string) {
  if (!years) return '';
  const end = new Date(asOf + 'T00:00:00Z');
  const y = end.getUTCFullYear() - years,
    month = end.getUTCMonth();
  const day = Math.min(end.getUTCDate(), new Date(Date.UTC(y, month + 1, 0)).getUTCDate());
  return new Date(Date.UTC(y, month, day)).toISOString().slice(0, 10);
}
export function valuationWindow<T extends { date: string }>(
  history: T[],
  years: number,
  asOf: string,
) {
  const start = windowStart(years, asOf);
  return [
    ...new Map(
      history.filter((p) => p.date <= asOf && p.date >= start).map((p) => [p.date, p]),
    ).values(),
  ].sort((a, b) => a.date.localeCompare(b.date));
}

export function hasShortValuationHistory(
  years: number,
  asOf: string,
  firstValid?: string,
  frequency?: 'week' | 'month',
) {
  if (!years || !firstValid) return false;
  const toleranceDays = frequency === 'month' ? 45 : 14;
  return Date.parse(firstValid) - Date.parse(windowStart(years, asOf)) > toleranceDays * 86_400_000;
}
export function valuationStats(
  history: ValuePoint[],
  years: number,
  asOf: string,
  zeroValid = false,
  frequency?: 'week' | 'month',
) {
  const observations = valuationWindow(history, years, asOf);
  const window = frequency ? valuationSample(observations, frequency) : observations;
  const valid = window.filter(
    (p) => finiteValue(p.value) != null && (zeroValid ? Number(p.value) >= 0 : Number(p.value) > 0),
  );
  const latest = window.at(-1);
  const value = finiteValue(latest?.value);
  const eligible = value != null && (zeroValid ? value >= 0 : value > 0);
  const values = valid.map((p) => Number(p.value)).sort((a, b) => a - b);
  const mean = values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : null;
  const standardDeviation =
    values.length > 1 && mean != null
      ? Math.sqrt(values.reduce((sum, v) => sum + (v - mean) ** 2, 0) / (values.length - 1))
      : null;
  const standardScore =
    eligible && mean != null && standardDeviation != null && standardDeviation > 0
      ? (value - mean) / standardDeviation
      : null;
  const quantile = (p: number) => {
    if (!values.length) return null;
    const k = (values.length - 1) * p,
      i = Math.floor(k);
    return values[i] + (values[Math.ceil(k)] - values[i]) * (k - i);
  };
  const gaps = valid
    .slice(1)
    .map((p, i) => (Date.parse(p.date) - Date.parse(valid[i].date)) / 86400000)
    .sort((a, b) => a - b);
  const gap = gaps[Math.floor(gaps.length / 2)] || 1;
  const minimum =
    frequency === 'week'
      ? 104
      : frequency === 'month'
      ? 36
      : gap <= 7
      ? 252
      : gap <= 45
      ? 36
      : gap <= 120
      ? 12
      : 5;
  const rank =
    eligible && values.length >= minimum
      ? ((values.filter((v) => v < value!).length + values.filter((v) => v === value).length / 2) /
          values.length) *
        100
      : null;
  return {
    latest,
    value,
    rank,
    count: values.length,
    minimum,
    start: valid[0]?.date,
    end: valid.at(-1)?.date,
    min: values[0] ?? null,
    max: values.at(-1) ?? null,
    p20: quantile(0.2),
    median: quantile(0.5),
    p80: quantile(0.8),
    mean,
    standardDeviation,
    standardScore,
  };
}

export type ValuationCadence = 'observation' | 'week' | 'month';
// Display sampling only. Statistics always use the original observations.
export function valuationSample(history: ValuePoint[], cadence: ValuationCadence) {
  const rows = [...history].sort((a, b) => a.date.localeCompare(b.date));
  if (cadence === 'observation') return rows;
  const buckets = new Map<string, ValuePoint>();
  for (const point of rows) {
    const day = new Date(point.date + 'T00:00:00Z');
    if (cadence === 'week') day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
    const key = cadence === 'month' ? point.date.slice(0, 7) : day.toISOString().slice(0, 10);
    buckets.set(key, point);
  }
  return [...buckets.values()];
}
