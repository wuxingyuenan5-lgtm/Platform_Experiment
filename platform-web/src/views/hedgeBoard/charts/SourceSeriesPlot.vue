<template>
  <div
    ref="chartRef"
    class="source-series-plot"
    :class="{
      'source-series-plot--drivers': mode === 'gold-drivers',
      'source-series-plot--treasury': mode === 'treasury-comparison',
      'source-series-plot--binance': mode === 'binance',
      'source-series-plot--independent': independentAxes,
      'source-series-plot--compact-time': compactTimeAxis,
    }"
    role="img"
    :aria-label="description"
    @pointermove="syncCursor"
    @pointerleave="clearCursor"
    @click="selectObservation"
  ></div>
  <output v-if="syncTime && cursor" class="linked-reading" aria-live="off">{{
    linkedLabel
  }}</output>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, watch, type Ref } from 'vue';
  import { useResearchCursor, useResearchViewState } from '../composables/researchWorkspace';
  import type { EChartsOption } from 'echarts';
  import type { MacroDashboardSeries } from '@/api/hedgeResearch';
  import { useECharts } from '@/hooks/web/useECharts';
  import {
    buildSourceSeriesOptions,
    buildIndependentSeriesOptions,
    buildRegionalStackOptions,
    buildGoldDriversOptions,
    buildTreasuryComparisonOptions,
    buildSourceCurveOptions,
    buildDistributionOptions,
    buildBinanceOptions,
    buildStablecoinOptions,
    readableValue,
    unitText,
  } from './sourceSeriesOptions';

  const props = defineProps<{
    syncTime?: boolean;
    stateKey?: string;
    series: MacroDashboardSeries[];
    colors: string[];
    unitLabel?: string;
    independentAxes?: boolean;
    compactTimeAxis?: boolean;
    pickDate?: boolean;
    barSeriesIds?: string[];
    rightAxisSeriesIds?: string[];
    mode?:
      | 'time'
      | 'curve'
      | 'regional-stack'
      | 'gold-drivers'
      | 'treasury-comparison'
      | 'distribution'
      | 'binance'
      | 'stablecoins';
  }>();
  const savedWindow = useResearchViewState<{
    startValue?: number | string;
    endValue?: number | string;
  } | null>(
    `source-window:${props.stateKey || props.series.map((series) => series.seriesId).join(',')}`,
    null,
  );
  let observationClick: number | undefined;
  onBeforeUnmount(() => {
    window.clearTimeout(observationClick);
    const option = chart.getInstance()?.getOption() as
      | { dataZoom?: Array<{ startValue?: number | string; endValue?: number | string }> }
      | undefined;
    const zoom = option?.dataZoom?.[0];
    if (zoom) savedWindow.value = { startValue: zoom.startValue, endValue: zoom.endValue };
  });
  const chartRef = ref<HTMLDivElement | null>(null);
  const chart = useECharts(chartRef as Ref<HTMLDivElement>, 'light');
  const cursor = useResearchCursor();
  let ownsCursor = false;
  const indexed = computed(() =>
    props.series.map((s) => new Map(s.observations.map((p) => [Date.parse(p.date), p.value]))),
  );
  const linkedLabel = computed(() => {
    if (!props.syncTime || cursor?.value == null) return '';
    const stamp = cursor.value;
    const day = new Date(stamp).toISOString();
    return [
      day.endsWith('T00:00:00.000Z') ? day.slice(0, 10) : day,
      ...props.series.map(
        (s, i) =>
          s.label + ' ' + readableValue(indexed.value[i].get(stamp)) + ' ' + unitText(s.unit),
      ),
    ].join(' · ');
  });
  function clearCursor() {
    if (ownsCursor && cursor) cursor.value = undefined;
    ownsCursor = false;
  }
  onBeforeUnmount(clearCursor);
  const timeline = computed(() =>
    [...new Set(indexed.value.flatMap((map) => [...map.keys()]))]
      .filter(Number.isFinite)
      .sort((a, b) => a - b),
  );
  function syncCursor(event: PointerEvent) {
    if (!props.syncTime || !cursor || !chartRef.value) return;
    const instance = chart.getInstance();
    const rect = chartRef.value.getBoundingClientRect();
    const pixel = [event.clientX - rect.left, event.clientY - rect.top];
    if (!instance || !instance.containPixel({ seriesIndex: 'all' }, pixel)) return clearCursor();
    const x = Number(instance.convertFromPixel({ xAxisIndex: 0 }, pixel[0]));
    if (!Number.isFinite(x)) return clearCursor();
    const times = timeline.value;
    if (!times.length) return clearCursor();
    let lo = 0,
      hi = times.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (times[mid] < x) lo = mid + 1;
      else hi = mid;
    }
    ownsCursor = true;
    cursor.value = lo && x - times[lo - 1] < times[lo] - x ? times[lo - 1] : times[lo];
  }
  const emit = defineEmits<{ pick: [date: string] }>();
  function selectObservation(event: MouseEvent) {
    if (!props.pickDate || !chartRef.value) return;
    window.clearTimeout(observationClick);
    if (event.detail > 1) return;
    const instance = chart.getInstance();
    const bounds = chartRef.value.getBoundingClientRect();
    const pixel = [event.clientX - bounds.left, event.clientY - bounds.top];
    if (!instance?.containPixel({ gridIndex: 0 }, pixel)) return;
    const time = Number(instance.convertFromPixel({ xAxisIndex: 0 }, pixel[0]));
    let distance = Infinity,
      selected = '';
    for (const series of props.series)
      for (const row of series.observations) {
        const delta = Math.abs(Date.parse(row.date) - time);
        if (row.value != null && delta < distance) {
          distance = delta;
          selected = row.date;
        }
      }
    // A double-click resets the viewport before any observation is selected.
    if (selected) observationClick = window.setTimeout(() => emit('pick', selected), 300);
  }
  let renderedIdentity = '';
  const isPmi = computed(() => /pmi/i.test(props.stateKey || ''));
  const description = computed(
    () =>
      (isPmi.value ? '荣枯线 50。' : '') +
      props.series.map((s) => `${s.label}，${unitText(s.unit)}`).join('；') +
      (props.mode === 'curve' ? '。横轴为合约月份。' : ''),
  );
  watch(
    () => [
      props.series,
      props.colors,
      props.unitLabel,
      props.mode,
      props.barSeriesIds,
      props.rightAxisSeriesIds,
      props.independentAxes,
    ],
    () => {
      const identity = `${props.stateKey || props.series.map((s) => s.seriesId).join(',')}:${
        props.mode || 'time'
      }`;
      const currentZoom =
        renderedIdentity === identity
          ? (
              chart.getInstance()?.getOption().dataZoom as
                | Array<{ start?: number; end?: number }>
                | undefined
            )?.[0]
          : undefined;
      const options = (
        props.independentAxes
          ? buildIndependentSeriesOptions(props.series, props.colors, props.unitLabel)
          : props.mode === 'distribution'
          ? buildDistributionOptions(props.series)
          : props.mode === 'binance'
          ? buildBinanceOptions(props.series, props.colors)
          : props.mode === 'stablecoins'
          ? buildStablecoinOptions(props.series, props.colors)
          : props.mode === 'gold-drivers'
          ? buildGoldDriversOptions(props.series, props.colors)
          : props.mode === 'treasury-comparison'
          ? buildTreasuryComparisonOptions(props.series, props.colors)
          : props.mode === 'regional-stack'
          ? buildRegionalStackOptions(props.series)
          : props.mode === 'curve'
          ? buildSourceCurveOptions(props.series, props.colors[0], props.unitLabel)
          : buildSourceSeriesOptions(
              props.series,
              props.colors,
              props.unitLabel,
              props.barSeriesIds,
              props.rightAxisSeriesIds,
              isPmi.value,
            )
      ) as EChartsOption;
      if (props.compactTimeAxis && options.grid && !Array.isArray(options.grid)) {
        options.grid = { ...options.grid, bottom: 52 };
      }
      if (currentZoom && Array.isArray(options.dataZoom)) {
        options.dataZoom = options.dataZoom.map((zoom) => ({
          ...zoom,
          start: currentZoom.start,
          end: currentZoom.end,
          startValue: undefined,
          endValue: undefined,
        }));
      } else if (savedWindow.value && Array.isArray(options.dataZoom)) {
        options.dataZoom = options.dataZoom.map((zoom) => ({
          ...zoom,
          start: undefined,
          end: undefined,
          ...savedWindow.value,
        }));
      }
      chart.setOptions(options);
      renderedIdentity = identity;
    },
    { immediate: true },
  );
</script>

<style scoped>
  .linked-reading {
    display: block;
    min-height: 24px;
    font-size: 12px;
    line-height: 1.6;
    font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere;
  }

  .source-series-plot {
    width: 100%;
    min-width: 0;
    height: auto;
    aspect-ratio: 1.8;
    min-height: 280px;
    max-height: 420px;
  }

  .source-series-plot--drivers,
  .source-series-plot--treasury,
  .source-series-plot--binance {
    min-height: 580px;
    max-height: 700px;
  }

  .source-series-plot--independent {
    min-height: 500px;
    max-height: 500px;
  }

  .source-series-plot--compact-time {
    max-height: 380px;
  }
</style>
