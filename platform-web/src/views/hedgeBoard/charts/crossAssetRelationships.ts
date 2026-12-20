import { cleanPoints, dayNumber } from './cycleAnalysis';
import type { SeasonalPoint } from './seasonality';

export const relationshipAssets = [
  { id: 'us-gld', label: '黄金 GLD' },
  { id: 'us-spy', label: '美股 SPY' },
  { id: 'btc-usdt', label: 'BTC/USDT' },
] as const;

export const relationshipPairs = [
  { id: 'gold-spy', first: 0, second: 1, color: '#a77916' },
  { id: 'gold-btc', first: 0, second: 2, color: '#0e8977' },
  { id: 'spy-btc', first: 1, second: 2, color: '#3166df' },
] as const;

export type RelationshipPair = (typeof relationshipPairs)[number];
type AlignedReturn = { date: string; values: number[] | null };

export function alignCrossAssetReturns(series: readonly SeasonalPoint[][]): AlignedReturn[] {
  const prices = series.map(
    (points) => new Map(cleanPoints(points).map(({ date, value }) => [date, value])),
  );
  const usEquitySessions = series[1] ?? [];
  const dates = [...new Set(usEquitySessions.map(({ date }) => date))]
    .filter((date) => /^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(dayNumber(date)))
    .sort();
  return dates.slice(1).map((date, index) => {
    const prior = dates[index];
    const levels = prices.map((observations) => [observations.get(prior), observations.get(date)]);
    const complete =
      dayNumber(date) - dayNumber(prior) <= 7 &&
      levels.every(([previous, current]) => previous !== undefined && current !== undefined);
    return {
      date,
      values: complete ? levels.map(([previous, current]) => current! / previous! - 1) : null,
    };
  });
}

export function shiftedCorrelation(
  rows: AlignedReturn[],
  pair: RelationshipPair,
  lag = 0,
  minimum = 30,
) {
  const sample: [number, number][] = [];
  for (const [index, row] of rows.entries()) {
    const shifted = rows[index + lag];
    if (row.values && shifted?.values) {
      sample.push([row.values[pair.first], shifted.values[pair.second]]);
    }
  }
  const n = sample.length;
  if (n < minimum) return { n, value: null };
  const meanX = sample.reduce((sum, [x]) => sum + x, 0) / n;
  const meanY = sample.reduce((sum, [, y]) => sum + y, 0) / n;
  let xx = 0;
  let yy = 0;
  let xy = 0;
  for (const [x, y] of sample) {
    xx += (x - meanX) ** 2;
    yy += (y - meanY) ** 2;
    xy += (x - meanX) * (y - meanY);
  }
  const constant =
    sample.every(([x]) => x === sample[0][0]) || sample.every(([, y]) => y === sample[0][1]);
  return {
    n,
    value: constant || !xx || !yy ? null : Math.max(-1, Math.min(1, xy / Math.sqrt(xx * yy))),
  };
}

export function rollingRelationship(rows: AlignedReturn[], pair: RelationshipPair, window: number) {
  return rows.map(({ date }, index) => ({
    date,
    ...shiftedCorrelation(rows.slice(Math.max(0, index - window + 1), index + 1), pair, 0, window),
  }));
}
