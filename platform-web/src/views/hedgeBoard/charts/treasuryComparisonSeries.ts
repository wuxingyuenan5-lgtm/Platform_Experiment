import type { MacroDashboardSeries } from '@/api/hedgeResearch';

const TREASURY_LABELS = [
  ['dff', '联邦基金有效利率'],
  ['us_treasury_2y', '2年期收益率'],
  ['us_treasury_10y', '10年期收益率'],
  ['us_treasury_30y', '30年期收益率'],
  ['ust_10y_2y_spread', '10年−2年利差'],
  ['ust_30y_10y_pct', '30年−10年利差'],
  ['us_treasury_3m', '3个月期收益率'],
  ['ust_2y_3m_pct', '2年−3个月利差'],
  ['ust_10y_3m_spread', '10年−3个月利差'],
  ['ust_30y_5y_spread', '30年−5年利差'],
] as const;

export const TREASURY_HIDDEN_SERIES = TREASURY_LABELS.slice(6).map(([id]) => id);

function percentagePointsToBp(value: string | number | null | undefined) {
  if (value == null || String(value).trim() === '' || !Number.isFinite(Number(value))) return null;
  return Number((Number(value) * 100).toFixed(6));
}

export function treasuryComparisonSeries(series: MacroDashboardSeries[]) {
  const byId = new Map(series.map((item) => [item.seriesId, item]));
  const treasuryDates = new Set(
    series
      .filter((item) => item.seriesId.startsWith('us_treasury_'))
      .flatMap((item) => item.observations.map(({ date }) => date)),
  );
  return TREASURY_LABELS.flatMap(([id, label]) => {
    const item = byId.get(id);
    if (!item) return [];
    const convert = id.startsWith('ust_') && item.unit !== 'basis_points';
    const observations =
      id === 'dff'
        ? item.observations.filter(({ date }) => treasuryDates.has(date))
        : item.observations;
    return [
      {
        ...item,
        label,
        unit: convert ? 'basis_points' : item.unit,
        latestValue: convert ? percentagePointsToBp(item.latestValue) : item.latestValue,
        observations: convert
          ? observations.map(({ date, value }) => ({ date, value: percentagePointsToBp(value) }))
          : observations,
      },
    ];
  });
}
