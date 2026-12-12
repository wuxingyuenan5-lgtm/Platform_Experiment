<template>
  <div v-if="spreadScale" class="axis-controls" role="group" aria-label="资费基差纵轴">
    <button v-if="typicalRange" type="button" @click="axis.setRange(typicalRange)">P10–P90</button>
    <button type="button" @click="axis.setRange()">重置纵轴</button>
  </div>
  <div class="funding-plot">
    <div ref="surface" class="funding-chart-surface" role="img" :aria-label="label"></div>
    <SpreadAxisGesture v-if="spreadScale" :axis="axis" />
  </div>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import type { EChartsOption, LineSeriesOption, BarSeriesOption } from 'echarts';
  import { useECharts } from '@/hooks/web/useECharts';
  import { formatSpreadAxisTick, useSpreadAxisRange } from '../../shared/spreadAxisZoom';
  import SpreadAxisGesture from '../../shared/SpreadAxisGesture.vue';

  const props = defineProps<{
    label: string;
    unit: string;
    secondaryUnit?: string;
    spreadScale?: boolean;
    typicalRange?: [number, number];
    bucketMs: number;
    series: {
      name: string;
      points: [number, number][];
      color: string;
      bars?: boolean;
      secondary?: boolean;
      bucketMs?: number;
    }[];
  }>();
  const surface = ref<HTMLDivElement>() as import('vue').Ref<HTMLDivElement>;
  const { setOptions, getInstance } = useECharts(surface);
  const axis = useSpreadAxisRange(getInstance);
  const options = computed<EChartsOption>(() => {
    const series: (LineSeriesOption | BarSeriesOption)[] = props.series.map((item) => {
      const common = {
        name: item.name,
        yAxisIndex: item.secondary ? 1 : 0,
        data: item.points,
      };
      if (item.bars) {
        return {
          ...common,
          type: 'bar',
          barMaxWidth: 12,
          barMinHeight: 2,
          itemStyle: {
            color: (point) => {
              const value = Number((point.value as number[])[1]);
              return value === 0 ? '#7b8798' : value < 0 ? '#cc504f' : '#22856b';
            },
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
        lineStyle: { width: 1.7 },
        itemStyle: { color: item.color },
      };
    });
    return {
      animation: false,
      textStyle: { color: '#5b7088', fontSize: 11 },
      legend: { top: 0, left: 'center', itemWidth: 15, itemHeight: 8 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross' },
        valueFormatter: (value) => {
          const reading = Array.isArray(value) ? value[1] : value;
          return reading == null || reading === '-'
            ? '—'
            : Number(reading).toLocaleString('zh-CN', { maximumFractionDigits: 8 });
        },
      },
      grid: {
        top: 55,
        left: 12,
        right: props.spreadScale ? 62 : 12,
        bottom: 43,
        containLabel: !props.spreadScale,
      },
      xAxis: { type: 'time', axisLine: { lineStyle: { color: '#dbe3ec' } } },
      yAxis: [
        {
          type: 'value',
          ...(props.spreadScale
            ? { position: 'right', axisLabel: { formatter: formatSpreadAxisTick } }
            : {}),
          name: props.unit,
          scale: !props.series.some((item) => item.bars && !item.secondary),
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
      ],
      dataZoom: [
        { type: 'inside', xAxisIndex: 0, zoomOnMouseWheel: 'ctrl' },
        {
          type: 'slider',
          xAxisIndex: 0,
          height: 14,
          bottom: 6,
          borderColor: '#e0e8f1',
          showDetail: false,
        },
      ],
      series,
    };
  });
  watch(
    options,
    (value) => {
      if (props.spreadScale && Array.isArray(value.yAxis)) {
        return setOptions({ ...value, yAxis: [{ ...value.yAxis[0], ...axis.options() }] }, true);
      }
      return setOptions(value, true);
    },
    { immediate: true, flush: 'post' },
  );
</script>

<style scoped>
  .funding-plot {
    --spread-axis-top: 55px;
    --spread-axis-bottom: 43px;

    position: relative;
  }

  .axis-controls {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
  }

  .funding-chart-surface {
    width: 100%;
    height: var(--funding-chart-height, 330px);
  }
</style>
