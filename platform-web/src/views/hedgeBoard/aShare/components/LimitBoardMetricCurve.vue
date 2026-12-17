<template>
  <section class="metric-curve" :aria-labelledby="titleId">
    <header class="metric-curve__head">
      <h3 :id="titleId">{{ metricKey === 'pace' ? '大盘量能同比' : label + '分时' }}</h3>
      <div class="metric-curve__legend" aria-label="曲线图例">
        <span
          ><i class="legend-dot legend-dot--today"></i
          >{{ metricKey === 'pace' ? '量能同比' : '今日' }}</span
        >
        <span v-if="hasYesterday"><i class="legend-dot legend-dot--yesterday"></i>上一交易日</span>
        <span v-if="hasIndex"><i class="legend-dot legend-dot--index"></i>上证分时</span>
      </div>
    </header>

    <div v-if="!hasToday" class="metric-curve__empty" role="status">
      {{ emptyText }}
    </div>
    <div
      v-else
      class="metric-curve__plot-wrap"
      :class="{ 'has-index': hasIndex }"
      v-on="navigation"
    >
      <svg
        ref="plot"
        class="metric-curve__plot"
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        role="img"
        :aria-label="`${label}分时曲线`"
        @pointermove="movePointer"
        @click="movePointer"
        @mouseleave="hoverIndex = null"
      >
        <defs>
          <linearGradient :id="titleId + '-area'" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="currentColor" stop-opacity="0.14" />
            <stop offset="100%" stop-color="currentColor" stop-opacity="0.01" />
          </linearGradient>
        </defs>
        <line
          v-for="tick in yTicks"
          :key="tick.y"
          x1="0"
          :y1="tick.y"
          x2="100"
          :y2="tick.y"
          class="grid"
        />
        <g>
          <path v-if="today.length > 1" :d="areaPath" :fill="`url(#${titleId}-area)`" />
          <path v-if="hasYesterday" :d="yesterdayPath" class="line line--yesterday" />
          <path v-if="hasIndex" :d="indexPath" class="line line--index" />
          <path :d="todayPath" class="line line--today" />
        </g>
        <line
          v-if="hoverPoint"
          :x1="hoverPoint.x"
          y1="4"
          :x2="hoverPoint.x"
          y2="92"
          class="crosshair"
        />
      </svg>
      <i
        v-if="hoverPoint || (lastX >= 0 && lastX <= 100 && lastY >= 0 && lastY <= 100)"
        class="point"
        :style="{
          left: (hoverPoint?.x ?? lastX) + '%',
          top: (hoverPoint?.todayY ?? lastY) + '%',
        }"
      ></i>
      <i
        v-if="hoverPoint?.yesterdayY != null"
        class="point point--yesterday"
        :style="{ left: hoverPoint.x + '%', top: hoverPoint.yesterdayY + '%' }"
      ></i>
      <div class="metric-curve__y-axis" aria-hidden="true">
        <span v-for="tick in yTicks" :key="tick.y" :style="{ top: `${tick.y}%` }">{{
          tick.label
        }}</span>
      </div>
      <div v-if="hasIndex" class="metric-curve__y-axis axis-right" aria-hidden="true">
        <span
          v-for="value in [indexRange[1], (indexRange[0] + indexRange[1]) / 2, indexRange[0]]"
          :key="value"
          :style="{ top: indexY(value) + '%' }"
          >{{ value.toFixed(2) }}%</span
        >
      </div>
      <div class="metric-curve__x-axis" aria-hidden="true">
        <span v-for="(label, i) in timeTicks" :key="i">{{ label }}</span>
      </div>
      <div
        v-if="hoverPoint"
        class="metric-curve__tooltip"
        :style="{ left: `${Math.max(20, Math.min(80, hoverPoint.x))}%` }"
      >
        <strong>{{ hoverPoint.time }}</strong>
        <span
          >{{ metricKey === 'pace' ? '量能同比' : '今日' }}
          {{ formatValue(hoverPoint.todayValue) }}</span
        >
        <span v-if="hoverPoint.yesterdayValue != null"
          >上一交易日 {{ formatValue(hoverPoint.yesterdayValue) }}</span
        >
        <template v-if="hoverPoint.amounts">
          <span v-if="hoverPoint.amounts[0] != null"
            >今日成交 {{ (hoverPoint.amounts[0] / 1e8).toFixed(0) }} 亿</span
          >
          <span v-if="hoverPoint.amounts[1] != null"
            >上日同刻 {{ (hoverPoint.amounts[1] / 1e8).toFixed(0) }} 亿</span
          >
        </template>
        <span v-if="hoverPoint.indexValue != null"
          >上证 {{ hoverPoint.indexPrice ?? '' }}（{{ hoverPoint.indexValue.toFixed(2) }}%）</span
        >
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { useSvgChartNavigation } from '@/utils/lib/svgChartNavigation';

  interface LimitBoardMetricCurvePoint {
    time: string;
    value: number;
  }

  interface LimitBoardMetricCurves {
    metricKey: string;
    today: LimitBoardMetricCurvePoint[];
    yesterday?: LimitBoardMetricCurvePoint[];
    index?: LimitBoardMetricCurvePoint[];
    amounts?: Record<string, (number | null)[]>;
    indexPrices?: Record<string, number | null>;
  }

  const props = withDefaults(
    defineProps<{
      metricKey: string;
      label: string;
      curves?: LimitBoardMetricCurves | null;
    }>(),
    { curves: null },
  );

  const plot = ref<SVGSVGElement | null>(null);
  const hoverIndex = ref<number | null>(null);
  const timeRange = ref<[number, number]>([0, 100]);
  const manualRange = ref<[number, number] | null>(null);
  const manualIndex = ref<[number, number] | null>(null);
  watch(
    () => props.curves,
    () => {
      hoverIndex.value = null;
    },
  );
  const titleId = computed(() => `limit-board-metric-${props.metricKey}`);
  const today = computed(() => props.curves?.today || []);
  const yesterday = computed(() => props.curves?.yesterday || []);
  const index = computed(() => props.curves?.index || []);
  const hasToday = computed(() => today.value.length > 0);
  const hasYesterday = computed(() => yesterday.value.length > 0);
  const hasIndex = computed(() => index.value.length > 1);
  const isPercentMetric = computed(() => ['pace', 'fb', 'lj'].includes(props.metricKey));
  const allValues = computed(() =>
    [...today.value, ...yesterday.value].map((point) => point.value),
  );
  const bounds = computed(() => {
    if (!allValues.value.length) return { min: 0, max: 1 };
    let min = Math.min(...allValues.value);
    let max = Math.max(...allValues.value);
    if (props.metricKey === 'pace') {
      min = Math.min(0, min);
      max = Math.max(0, max);
    }
    if (max === min) {
      const padding = ['fb', 'lj'].includes(props.metricKey) ? 0.005 : 0.5;
      min -= padding;
      max += padding;
    }
    const padding = (max - min) * 0.1;
    return { min: min - padding, max: max + padding };
  });

  function sessionPosition(time: string): number {
    const [hour, minute] = String(time).split(':').map(Number);
    if (!Number.isFinite(hour) || !Number.isFinite(minute)) return 0;
    const total = hour * 60 + minute;
    if (total <= 690) return Math.max(0, (total - 570) / 120) * 50;
    if (total < 780) return 50;
    return Math.min(100, 50 + ((total - 780) / 120) * 50);
  }
  function xFor(time: string): number {
    const [lo, hi] = timeRange.value;
    return ((sessionPosition(time) - lo) / (hi - lo)) * 100;
  }
  const timeTicks = computed(() => {
    const [lo, hi] = timeRange.value;
    return [0, 0.25, 0.5, 0.75, 1].map((fraction) => {
      const elapsed = Math.round((lo + (hi - lo) * fraction) * 2.4);
      if (elapsed === 120) return '11:30 / 13:00';
      const time = elapsed + (elapsed < 120 ? 570 : 660);
      return `${String(Math.floor(time / 60)).padStart(2, '0')}:${String(time % 60).padStart(
        2,
        '0',
      )}`;
    });
  });

  function yFor(value: number): number {
    const [min, max] = valueRange.value;
    return 92 - ((value - min) / (max - min)) * 88;
  }

  function pathFor(points: LimitBoardMetricCurvePoint[]): string {
    let path = '';
    points.forEach((point, index) => {
      const command = index === 0 ? 'M' : 'L';
      path += `${command}${xFor(point.time).toFixed(2)} ${yFor(point.value).toFixed(2)} `;
    });
    return path.trim();
  }

  const indexMagnitude = computed(
    () => Math.max(0.2, ...index.value.map((point) => Math.abs(point.value))) * 1.15,
  );
  const valueRange = computed<[number, number]>(
    () => manualRange.value ?? [bounds.value.min, bounds.value.max],
  );
  const indexRange = computed<[number, number]>(
    () => manualIndex.value ?? [-indexMagnitude.value, indexMagnitude.value],
  );
  const navigation = useSvgChartNavigation({
    element: () => plot.value,
    plot: () => ({ left: 0, right: 100, top: 4, bottom: 92 }),
    x: () => timeRange.value,
    setX: (range) => {
      timeRange.value = range;
    },
    xLimit: () => [0, 100],
    minSpan: () => 3,
    left: {
      get: () => valueRange.value,
      set: (range) => {
        manualRange.value = range;
      },
    },
    right: {
      get: () => indexRange.value,
      set: (range) => {
        manualIndex.value = range;
      },
    },
    onChange: () => {
      hoverIndex.value = null;
    },
  });
  function indexY(value: number): number {
    const [min, max] = indexRange.value;
    return 92 - ((value - min) / (max - min)) * 88;
  }

  function indexPathFor(points: LimitBoardMetricCurvePoint[]): string {
    return points
      .map(
        (point, itemIndex) =>
          `${itemIndex === 0 ? 'M' : 'L'}${xFor(point.time).toFixed(2)} ${indexY(
            point.value,
          ).toFixed(2)}`,
      )
      .join(' ');
  }

  const todayPath = computed(() => pathFor(today.value));
  const lastPoint = computed(() => today.value[today.value.length - 1]);
  const lastX = computed(() => xFor(lastPoint.value.time));
  const lastY = computed(() => yFor(lastPoint.value.value));
  const areaPath = computed(
    () => `${todayPath.value} L${xFor(lastPoint.value.time)} 92 L${xFor(today.value[0].time)} 92 Z`,
  );
  const yesterdayPath = computed(() => pathFor(yesterday.value));
  const indexPath = computed(() => indexPathFor(index.value));
  const yTicks = computed(() => {
    const [min, max] = valueRange.value;
    return [0, 1, 2, 3, 4].map((index) => {
      const value = max - ((max - min) * index) / 4;
      return { y: 4 + index * 22, label: formatValue(value) };
    });
  });
  const hoverPoint = computed(() => {
    if (hoverIndex.value == null || !today.value[hoverIndex.value]) return null;
    const point = today.value[hoverIndex.value];
    const x = xFor(point.time);
    const prior = yesterday.value.find((candidate) => candidate.time === point.time);
    return {
      x,
      time: point.time,
      todayY: yFor(point.value),
      todayValue: point.value,
      yesterdayY: prior ? yFor(prior.value) : undefined,
      yesterdayValue: prior?.value,
      amounts: props.curves?.amounts?.[point.time],
      indexPrice: props.curves?.indexPrices?.[point.time],
      indexValue: index.value.find((p) => p.time === point.time)?.value,
    };
  });

  function formatValue(value: number): string {
    const display = ['fb', 'lj'].includes(props.metricKey) ? value * 100 : value;
    const suffix = isPercentMetric.value ? '%' : '';
    return `${
      Number.isInteger(display)
        ? String(display)
        : display.toFixed(2).replace(/0+$/, '').replace(/\.$/, '')
    }${suffix}`;
  }

  function movePointer(event: MouseEvent) {
    if (!today.value.length || !plot.value) return;
    const rect = plot.value.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    let best: number | null = null;
    let distance = Infinity;
    today.value.forEach((point, index) => {
      const position = xFor(point.time) / 100;
      if (position < 0 || position > 1) return;
      const candidate = Math.abs(position - ratio);
      if (candidate < distance) {
        best = index;
        distance = candidate;
      }
    });
    hoverIndex.value = best;
  }

  const emptyText = computed(() => `暂无${props.label}分时数据`);
</script>

<style scoped>
  .metric-curve {
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 4px 4px 4px 0;
  }

  .metric-curve__head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 5px 12px;
  }

  h3 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 15px;
    font-weight: 600;
  }

  .metric-curve__legend {
    display: flex;
    gap: 14px;
    color: var(--strategy-text-3);
    font-size: 12px;
    white-space: nowrap;
  }

  .metric-curve__legend span {
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }

  .legend-dot {
    display: inline-block;
    width: 14px;
    height: 2px;
    background: var(--strategy-accent-strong);
  }

  .legend-dot--yesterday {
    border-top: 2px dashed var(--strategy-text-3);
    background: transparent;
  }

  .legend-dot--index {
    background: #c58b2a;
  }

  .metric-curve__plot-wrap {
    position: relative;
    flex: 1;
    min-height: 164px;
    margin: 15px 4px 22px 48px;
  }

  .metric-curve__plot-wrap.has-index {
    margin-right: 44px;
  }

  .metric-curve__plot {
    position: absolute;
    width: 100%;
    height: 100%;
    overflow: hidden;
    color: var(--strategy-accent);
    cursor: crosshair;
    inset: 0;
  }

  .grid {
    stroke-width: 0.8;
    stroke-dasharray: 3 3;
    stroke: var(--strategy-border);
    vector-effect: non-scaling-stroke;
  }

  .line {
    stroke-width: 2;
    stroke-linecap: round;
    fill: none;
    vector-effect: non-scaling-stroke;
    stroke-linejoin: round;
  }

  .line--today {
    stroke: var(--strategy-accent-strong);
  }

  .line--yesterday {
    stroke-dasharray: 4 3;
    stroke: var(--strategy-text-3);
  }

  .line--index {
    stroke-width: 1.4;
    stroke: #c58b2a;
  }

  .crosshair {
    stroke-width: 0.6;
    stroke-dasharray: 2 2;
    stroke: var(--strategy-text-3);
    vector-effect: non-scaling-stroke;
  }

  .point {
    position: absolute;
    width: 8px;
    height: 8px;
    transform: translate(-50%, -50%);
    border: 1.5px solid var(--strategy-surface);
    border-radius: 50%;
    background: var(--strategy-accent);
    box-shadow: 0 0 0 3px var(--strategy-accent-ring);
    pointer-events: none;
  }

  .point--yesterday {
    background: var(--strategy-text-3);
    box-shadow: none;
  }

  .metric-curve__y-axis {
    position: absolute;
    inset: 0 auto 0 -51px;
    width: 44px;
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .metric-curve__y-axis span {
    position: absolute;
    right: 0;
    transform: translateY(-50%);
  }

  .axis-right {
    inset: 0 -46px 0 auto;
    width: 40px;
    color: #926717;
  }

  .axis-right span {
    right: auto;
    left: 0;
  }

  .metric-curve__x-axis {
    display: grid;
    position: absolute;
    right: 0;
    bottom: -20px;
    left: 0;
    grid-template-columns: 1fr 2fr 2fr 2fr 1fr;
    color: var(--strategy-text-3);
    font-size: 11px;
    text-align: center;
    white-space: nowrap;
  }

  .metric-curve__x-axis span:first-child {
    text-align: left;
  }

  .metric-curve__x-axis span:last-child {
    text-align: right;
  }

  .metric-curve__tooltip {
    display: grid;
    position: absolute;
    top: 6px;
    min-width: 118px;
    padding: 7px 9px;
    transform: translateX(-50%);
    border: 1px solid var(--strategy-border);
    border-radius: 7px;
    background: var(--strategy-surface);
    box-shadow: 0 5px 18px rgb(0 0 0 / 12%);
    color: var(--strategy-text-2);
    font-size: 12px;
    white-space: nowrap;
    pointer-events: none;
    gap: 3px;
  }

  .metric-curve__tooltip strong {
    color: var(--strategy-text-1);
  }

  .metric-curve__empty {
    display: grid;
    flex: 1;
    min-height: 164px;
    place-items: center;
    color: var(--strategy-text-3);
    font-size: 13px;
  }

  @container board (max-width: 480px) {
    .metric-curve__legend {
      font-size: 11px;
      gap: 8px;
    }

    .metric-curve__x-axis {
      display: flex;
      justify-content: space-between;
    }

    .metric-curve__x-axis span:nth-child(even) {
      display: none;
    }
  }
</style>
