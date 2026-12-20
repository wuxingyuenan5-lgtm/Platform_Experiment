import type { MacroProbabilityPoint } from '@/api/hedgeResearch';

const beijing = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});
export function formatTime(timestamp: number) {
  return beijing.format(timestamp);
}

export function probabilityValue(value: unknown) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 && parsed <= 100 ? parsed : null;
}

export function probabilityHistory(history: MacroProbabilityPoint[], days = 0) {
  const all = history
    .flatMap((point) => {
      const value = probabilityValue(point.probability);
      const time = Date.parse(point.observedAt);
      return value !== null && Number.isFinite(time) ? [{ time, value }] : [];
    })
    .sort((a, b) => a.time - b.time);
  const last = all[all.length - 1];
  const points =
    days && last ? all.filter((point) => point.time >= last.time - days * 86400000) : all;
  const first = points[0];
  const span = first && last ? last.time - first.time : 0;
  const coordinates = points.map((point) => ({
    ...point,
    x: span ? ((point.time - first.time) / span) * 220 : 110,
    y: 72 - point.value * 0.72,
  }));
  const change = (days: number) => {
    if (!last) return null;
    const cutoff = last.time - days * 86_400_000;
    const prior = all[upperBound(cutoff, all) - 1];
    // A months-old observation is not a one-day or seven-day comparison.
    return prior && cutoff - prior.time <= 86_400_000 ? last.value - prior.value : null;
  };
  function upperBound(time: number, series = points) {
    let low = 0;
    let high = series.length;
    while (low < high) {
      const mid = (low + high) >>> 1;
      if (series[mid].time <= time) low = mid + 1;
      else high = mid;
    }
    return low;
  }
  function nearest(fraction: number) {
    if (!first) return -1;
    const time = first.time + fraction * span;
    const next = upperBound(time);
    if (!next) return 0;
    if (next === points.length) return next - 1;
    return time - points[next - 1].time <= points[next].time - time ? next - 1 : next;
  }
  return {
    coordinates,
    nearest,
    points: coordinates.map((point) => `${point.x.toFixed(2)},${point.y.toFixed(2)}`).join(' '),
    single: coordinates.length === 1 ? coordinates[0] : null,
    count: points.length,
    firstAt: first?.time,
    lastAt: last?.time,
    change1d: change(1),
    change7d: change(7),
  };
}
