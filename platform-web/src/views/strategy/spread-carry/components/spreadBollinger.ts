export function spreadBollinger(
  points: readonly { spread: string | number; breakBefore?: boolean }[],
  period: number,
  multiplier: number,
) {
  let segmentStart = 0;
  let origin = 0;
  let sum = 0;
  let sumSquares = 0;
  return points.map((point, index) => {
    const value = Number(point.spread);
    if (!index || point.breakBefore) {
      segmentStart = index;
      origin = value;
      sum = sumSquares = 0;
    }
    const delta = value - origin;
    sum += delta;
    sumSquares += delta * delta;
    if (index - segmentStart >= period) {
      const expired = Number(points[index - period].spread) - origin;
      sum -= expired;
      sumSquares -= expired * expired;
    }
    if (index - segmentStart + 1 < period) return null;
    const average = sum / period;
    const mid = origin + average;
    const width = multiplier * Math.sqrt(Math.max(0, sumSquares / period - average ** 2));
    return { lower: mid - width, mid, upper: mid + width };
  });
}
