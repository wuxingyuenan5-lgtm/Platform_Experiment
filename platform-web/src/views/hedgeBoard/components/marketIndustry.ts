import type { MarketDetailRow } from '@/api/hedgeResearch';

import { industryGroups, type IndustryMarket } from './marketIndustryCatalog';

export const industryPeriods = [1, 5, 20] as const;
export type IndustryPeriod = (typeof industryPeriods)[number];

export function numeric(value: string | number | null | undefined) {
  return value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value);
}

export function performance(values: Array<number | null>, period: IndustryPeriod) {
  const last = values.at(-1);
  const previous = values.at(-period - 1);
  return last == null || previous == null || previous <= 0 ? null : (last / previous - 1) * 100;
}

export function industryReadout(market: IndustryMarket, rows: MarketDetailRow[]) {
  const quotes = new Map(rows.map((row) => [row.id, row]));
  const groups = industryGroups[market].map((group) => ({
    ...group,
    quotes: group.members.map(([id, name, code]) => {
      const row = quotes.get(id);
      const points = new Map<string, number>();
      for (const point of row?.history ?? []) {
        const value = numeric(point.value);
        if (value != null && value > 0) points.set(point.date, value);
      }
      const date = Array.from(points.keys()).sort().at(-1);
      const volume = numeric(row?.closedVolume);
      const average = numeric(row?.volumeAverage20);
      return {
        id,
        name,
        code,
        points,
        date,
        activity:
          row?.closedVolumeDate === date && volume != null && average != null && average > 0
            ? volume / average
            : null,
      };
    }),
  }));
  const all = groups.flatMap((group) => group.quotes);
  const date = all
    .flatMap((quote) => (quote.date ? [quote.date] : []))
    .sort()
    .at(-1);
  const active = all.filter((quote) => date && quote.date === date && quote.points.size >= 2);
  const dates = active.length
    ? Array.from(active[0].points.keys())
        .filter((day) => active.every((quote) => quote.points.has(day)))
        .sort()
    : [];
  const activeIds = new Set(active.map((quote) => quote.id));
  const sections = groups.map((group) => {
    const members = group.quotes.map((quote) => {
      const values = dates.map((day) =>
        activeIds.has(quote.id) ? quote.points.get(day) ?? null : null,
      );
      const base = values[0];
      const normalized = values.map((value) =>
        base != null && value != null ? (value / base) * 100 : null,
      );
      return { ...quote, values, normalized };
    });
    function summarize(basket: typeof members) {
      const included = basket.filter((member) => activeIds.has(member.id));
      let index = 100;
      const values = dates.map((_, i) => {
        if (!included.length) return null;
        if (!i) return index;
        // Equal-weight each shared session, keeping membership fixed throughout the window.
        const ratio = included.reduce(
          (sum, member) => sum + member.values[i]! / member.values[i - 1]!,
          0,
        );
        index *= ratio / included.length;
        return index;
      });
      const breadth = included.filter((member) => performance(member.values, 20) != null);
      const up = breadth.filter((member) => (performance(member.values, 20) ?? 0) > 0).length;
      return { members: basket, covered: included.length, up, breadth: breadth.length, values };
    }
    return {
      ...group,
      ...summarize(members),
      segments: group.segments.map((segment) => ({
        ...segment,
        ...summarize(members.filter((member) => segment.members.some(([id]) => id === member.id))),
      })),
    };
  });
  return { date, dates, sections };
}
