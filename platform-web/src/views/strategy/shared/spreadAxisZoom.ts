import type { EChartsType } from 'echarts/core';

type Bounds = [number, number];
const tickFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 7 });

export const formatSpreadAxisTick = (value: number) => tickFormat.format(value);

export function useSpreadAxisRange(getChart: () => EChartsType | null) {
  let bounds: Bounds | undefined;
  const options = () => ({ min: bounds?.[0], max: bounds?.[1] });

  function setRange(next?: Bounds) {
    if (next && (!next.every(Number.isFinite) || next[0] >= next[1])) return;
    bounds = next;
    const yAxis = next ? options() : { min: null, max: null };
    getChart()?.setOption({ yAxis }, { silent: true });
  }

  function visibleRange(top: number, bottom: number): Bounds | undefined {
    const chart = getChart();
    if (!chart) return;
    const max = Number(chart.convertFromPixel({ yAxisIndex: 0 }, top));
    const min = Number(chart.convertFromPixel({ yAxisIndex: 0 }, bottom));
    if (Number.isFinite(min) && Number.isFinite(max) && min < max) return [min, max];
  }

  function zoom([min, max]: Bounds, factor: number, anchor = 0.5) {
    const pivot = min + (max - min) * anchor;
    setRange([pivot + (min - pivot) * factor, pivot + (max - pivot) * factor]);
  }

  return { options, setRange, visibleRange, zoom };
}
