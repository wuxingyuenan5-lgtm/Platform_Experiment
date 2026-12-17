<template>
  <div
    class="funding-plot"
    :class="{ 'funding-plot--stacked': lowerPanels.length }"
    :style="{ '--funding-chart-height': `${330 + lowerPanels.length * 235}px` }"
  >
    <div
      v-for="(panel, index) in lowerPanels"
      :key="panel.title"
      class="lower-pane-header"
      :style="{ top: `${panelTop(index) - 49}px` }"
    >
      <h4>{{ panel.title }}</h4>
      <span v-if="panel.note" class="lower-pane-note">{{ panel.note }}</span>
      <slot name="panel-controls" :index="index"></slot>
    </div>
    <div ref="surface" class="funding-chart-surface" role="img" :aria-label="label"></div>
    <SpreadRateAxis ref="rateAxis" name="基差率" reference-label="最近配对现货收盘价" />
  </div>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import type { CustomSeriesOption, EChartsOption, LineSeriesOption } from 'echarts';
  import type { EChartsType } from 'echarts/core';
  import { CustomChart } from 'echarts/charts';
  import { useECharts } from '@/hooks/web/useECharts';
  import echarts from '@/utils/lib/echarts';
  import { spreadBollinger } from '../../spread-carry/components/spreadBollinger';
  import SpreadRateAxis from '../../shared/SpreadRateAxis.vue';

  echarts.use([CustomChart]);
  type Series = {
    name: string;
    points: [number, number][];
    color: string;
    bars?: boolean;
    secondary?: boolean;
    bucketMs?: number;
    width?: number;
  };
  type Bollinger = { enabled: boolean; period: number; multiplier: number };
  type Panel = {
    title: string;
    unit: string;
    series: Series[];
    note?: string;
    bollinger?: Bollinger;
    basisRateReference?: number;
  };

  const props = withDefaults(
    defineProps<{
      label: string;
      unit: string;
      secondaryUnit?: string;
      basisRateReference?: number;
      bollinger?: Bollinger;
      lowerPanels?: Panel[];
      bucketMs: number;
      series: Series[];
    }>(),
    { lowerPanels: () => [] },
  );
  const panelTop = (index: number) => 322 + index * 235;
  const clock = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    dateStyle: 'short',
    timeStyle: 'medium',
    hour12: false,
  });
  const numberFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 8 });
  const axisTickFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 7 });
  const basisAxisLabel = {
    formatter: (value: number) => axisTickFormat.format(value),
    showMinLabel: false,
    showMaxLabel: false,
  };
  const rightAxisReference = computed(() => {
    const references = [
      props.basisRateReference,
      ...props.lowerPanels.map((panel) => panel.basisRateReference),
    ];
    const gridIndex = references.findIndex((value) => value !== undefined && value > 0);
    return gridIndex < 0 ? undefined : { gridIndex, spot: references[gridIndex]! };
  });
  const rateAxis = ref<InstanceType<typeof SpreadRateAxis>>();
  function syncRateAxis(chart: EChartsType) {
    const gridIndex = rightAxisReference.value?.gridIndex ?? 0;
    const yAxisIndex = gridIndex ? gridIndex + Number(!!props.secondaryUnit) : 0;
    rateAxis.value?.sync(chart, gridIndex, yAxisIndex, rightAxisReference.value?.spot);
  }

  function readingAt(points: Series['points'], at: number) {
    let first = 0;
    let end = points.length;
    while (first < end) {
      const middle = Math.floor((first + end) / 2);
      if (points[middle][0] < at) first = middle + 1;
      else end = middle;
    }
    return points[first]?.[0] === at ? points[first][1] : undefined;
  }
  const surface = ref<HTMLDivElement>() as import('vue').Ref<HTMLDivElement>;
  const { getInstance, setOptions } = useECharts(surface, 'default', syncRateAxis);

  function bandSeries(
    source: Series,
    indicator: Bollinger | undefined,
    index: number,
  ): LineSeriesOption[] {
    if (!indicator?.enabled || !source || source.points.length < indicator.period) return [];
    const interval = source.bucketMs ?? props.bucketMs;
    const inputs = source.points.map(([at, spread], i) => ({
      spread,
      breakBefore: i > 0 && at - source.points[i - 1][0] > interval * 1.5,
    }));
    const bands = spreadBollinger(inputs, indicator.period, indicator.multiplier);
    if (!bands.some(Boolean)) return [];

    const lower: [number, number | '-'][] = [];
    const width: typeof lower = [];
    const middle: typeof lower = [];
    source.points.forEach(([at], i) => {
      const band = bands[i];
      lower.push([at, band?.lower ?? '-']);
      width.push([at, band ? band.upper - band.lower : '-']);
      middle.push([at, band?.mid ?? '-']);
    });
    const base: LineSeriesOption = {
      type: 'line',
      xAxisIndex: index,
      yAxisIndex: index ? index + Number(!!props.secondaryUnit) : 0,
      showSymbol: false,
      connectNulls: false,
      silent: true,
      z: 1,
    };
    const boundary = { color: 'rgba(171, 130, 52, .28)', width: 1 };
    const stack = `bollinger-${index}`;
    return [
      { ...base, name: '布林下轨', data: lower, stack, stackStrategy: 'all', lineStyle: boundary },
      {
        ...base,
        name: '布林上轨',
        data: width,
        stack,
        stackStrategy: 'all',
        lineStyle: boundary,
        areaStyle: { color: 'rgba(171, 130, 52, .12)', opacity: 1 },
      },
      {
        ...base,
        name: '布林中轨',
        data: middle,
        lineStyle: { color: 'rgba(145, 120, 71, .32)', width: 1, type: 'dashed' },
      },
    ];
  }

  const options = computed<EChartsOption>(() => {
    const stacked = props.lowerPanels.length > 0;
    const exactTooltip = stacked || !!props.bollinger;
    const groups = [props.series, ...props.lowerPanels.map((item) => item.series)];
    const indicators = [props.bollinger, ...props.lowerPanels.map((item) => item.bollinger)];
    const series: (LineSeriesOption | CustomSeriesOption)[] = groups.flatMap((items, gridIndex) =>
      items.map((item) => {
        const common = {
          name: item.name,
          xAxisIndex: gridIndex,
          yAxisIndex: gridIndex
            ? gridIndex + Number(!!props.secondaryUnit)
            : item.secondary
            ? 1
            : 0,
          data: item.points,
        };
        if (item.bars) {
          // Native time-axis bars introduce hidden padding on just their own axis.
          // Draw the settlement marks on the shared domain without changing its scale.
          return {
            ...common,
            type: 'custom',
            encode: { x: 0, y: 1 },
            clip: true,
            itemStyle: { color: item.color },
            renderItem: (_, api) => {
              const at = Number(api.value(0));
              const rate = Number(api.value(1));
              const [x, y] = api.coord([at, rate]);
              const baseline = api.coord([at, 0])[1];
              const size = api.size?.([3_600_000, 0], [at, rate]);
              const width = Math.max(1, Math.min(10, Array.isArray(size) ? size[0] : 6));
              const height = Math.max(2, Math.abs(y - baseline));
              return {
                type: 'rect',
                shape: {
                  x: x - width / 2,
                  y: rate === 0 ? baseline - 1 : rate < 0 ? baseline : baseline - height,
                  width,
                  height,
                },
                style: { fill: rate === 0 ? '#7b8798' : rate < 0 ? '#b4232c' : '#087457' },
              };
            },
          };
        }
        const data: NonNullable<LineSeriesOption['data']> = [];
        const interval = item.bucketMs ?? props.bucketMs;
        item.points.forEach(([at, value], index) => {
          const previous = item.points[index - 1]?.[0];
          const next = item.points[index + 1]?.[0];
          const starts = previous === undefined || at - previous > interval * 1.5;
          const ends = next === undefined || next - at > interval * 1.5;
          if (starts && previous !== undefined) {
            data.push([previous + interval, '-']);
          }
          data.push(starts && ends ? { value: [at, value], symbol: 'circle' } : [at, value]);
        });
        return {
          ...common,
          type: 'line',
          data,
          symbol: 'none',
          sampling: 'lttb',
          symbolSize: 5,
          lineStyle: { width: item.width ?? 1.7 },
          itemStyle: { color: item.color },
        };
      }),
    );
    const xAxisIndices = groups.map((_, index) => index);
    const streams = groups.flat();
    let first = Infinity;
    let last = -Infinity;
    if (stacked) {
      for (const item of streams) {
        if (!item.points.length) continue;
        first = Math.min(first, item.points[0][0]);
        last = Math.max(last, item.points[item.points.length - 1][0]);
      }
      if (first === last) {
        first -= props.bucketMs;
        last += props.bucketMs;
      }
    }
    return {
      animation: false,
      textStyle: { color: '#5b7088', fontSize: 11 },
      legend: {
        top: 0,
        left: 'center',
        itemWidth: 15,
        itemHeight: 8,
        ...(exactTooltip
          ? { data: props.series.map((item) => item.name), selectedMode: false }
          : {}),
      },
      axisPointer: stacked ? { link: [{ xAxisIndex: 'all' }] } : undefined,
      tooltip: exactTooltip
        ? {
            trigger: 'axis',
            axisPointer: { type: 'line' },
            renderMode: 'richText',
            formatter: (parameters) => {
              const reading = Array.isArray(parameters) ? parameters[0] : parameters;
              const at = Number(reading && 'axisValue' in reading ? reading.axisValue : NaN);
              if (!Number.isFinite(at)) return '';
              const observed = streams.flatMap(({ points, name, bars }) => {
                const value = readingAt(points, at);
                return value === undefined
                  ? []
                  : [`${name}  ${numberFormat.format(value)}${bars ? '%' : ''}`];
              });
              return [clock.format(at), ...observed].join('\n');
            },
          }
        : {
            trigger: 'axis',
            axisPointer: { type: 'cross' },
            valueFormatter: (value) => {
              const reading = Array.isArray(value) ? value[1] : value;
              return reading == null || reading === '-'
                ? '—'
                : Number(reading).toLocaleString('zh-CN', { maximumFractionDigits: 8 });
            },
          },
      grid: stacked
        ? [
            { top: 55, height: 210, left: 76, right: 70 },
            ...props.lowerPanels.map((_, index) => ({
              top: panelTop(index),
              height: 175,
              left: 76,
              right: 70,
            })),
          ]
        : {
            top: 55,
            left: 12,
            right: rightAxisReference.value ? 76 : 12,
            bottom: 43,
            containLabel: true,
          },
      xAxis: xAxisIndices.map((gridIndex) => ({
        gridIndex,
        type: 'time',
        ...(first < last ? { min: first, max: last } : {}),
        axisLine: { lineStyle: { color: '#dbe3ec' } },
        axisLabel: { show: gridIndex === xAxisIndices.length - 1 },
      })),
      yAxis: [
        {
          type: 'value',
          name: props.unit,
          scale: !props.series.some((item) => item.bars && !item.secondary),
          axisLabel: props.unit === 'USDT' ? basisAxisLabel : undefined,
          splitLine: { lineStyle: { color: '#edf1f5' } },
        },
        ...(props.secondaryUnit
          ? [
              {
                type: 'value' as const,
                name: props.secondaryUnit,
                scale: true,
                splitLine: { show: false },
              },
            ]
          : []),
        ...props.lowerPanels.map((panel, index) => ({
          type: 'value' as const,
          gridIndex: index + 1,
          name: panel.unit,
          scale: true,
          axisLabel: panel.unit === 'USDT' ? basisAxisLabel : undefined,
          splitLine: { lineStyle: { color: '#edf1f5' } },
        })),
      ],
      dataZoom: [
        { type: 'inside', xAxisIndex: xAxisIndices, zoomOnMouseWheel: 'ctrl' },
        {
          type: 'slider',
          xAxisIndex: xAxisIndices,
          height: 14,
          bottom: 6,
          borderColor: '#e0e8f1',
          showDetail: false,
        },
      ],
      series: [
        ...series,
        ...groups.flatMap((items, index) => bandSeries(items[0], indicators[index], index)),
      ],
    };
  });
  watch(
    [options, () => props.bollinger ?? props.lowerPanels[0]?.bollinger],
    ([value, indicator], [, previous]) => {
      if (previous && previous !== indicator && Array.isArray(value.dataZoom)) {
        const zoom = (
          getInstance()?.getOption().dataZoom as { start?: number; end?: number }[] | undefined
        )?.[0];
        if (zoom)
          value = {
            ...value,
            dataZoom: value.dataZoom.map((entry) => ({
              ...entry,
              start: zoom.start,
              end: zoom.end,
            })),
          };
      }
      void setOptions(value, true);
    },
    { immediate: true, flush: 'post' },
  );
</script>

<style scoped>
  .funding-plot {
    position: relative;
  }

  .lower-pane-header {
    display: flex;
    position: absolute;
    z-index: 1;
    right: 0;
    left: 0;
    align-items: baseline;
    gap: 8px;
  }

  .lower-pane-header h4 {
    margin: 0;
    font-size: 14px;
    font-weight: 700;
  }

  .lower-pane-note {
    color: var(--funding-muted, #5b7088);
    font-size: 12px;
  }

  .funding-chart-surface {
    width: 100%;
    height: var(--funding-chart-height, 330px);
  }
</style>
