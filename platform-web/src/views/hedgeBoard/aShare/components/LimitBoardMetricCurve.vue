<template>
  <section class="metric-curve" :aria-labelledby="titleId">
    <header class="metric-curve__head">
      <div>
        <h3 :id="titleId">{{ metricKey === 'pace' ? '大盘量能同比' : label + '分时' }}</h3>
      </div>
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
    <div v-else class="metric-curve__plot-wrap">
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
        <line
          v-for="tick in yTicks"
          :key="tick.label"
          x1="0"
          :y1="tick.y"
          x2="100"
          :y2="tick.y"
          class="grid"
        />
        <path v-if="hasYesterday" :d="yesterdayPath" class="line line--yesterday" />
        <path v-if="hasIndex" :d="indexPath" class="line line--index" />
        <path :d="todayPath" class="line line--today" />
        <circle
          v-if="today.length === 1"
          :cx="xFor(today[0].time)"
          :cy="yFor(today[0].value)"
          r="0.8"
          class="point--today"
        />
        <line
          v-if="hoverPoint"
          :x1="hoverPoint.x"
          y1="4"
          :x2="hoverPoint.x"
          y2="92"
          class="crosshair"
        />
        <circle
          v-if="hoverPoint"
          :cx="hoverPoint.x"
          :cy="hoverPoint.todayY"
          r="1.6"
          class="point point--today"
        />
        <circle
          v-if="hoverPoint?.yesterdayY != null"
          :cx="hoverPoint.x"
          :cy="hoverPoint.yesterdayY"
          r="1.5"
          class="point point--yesterday"
        />
      </svg>
      <div class="metric-curve__y-axis" aria-hidden="true">
        <span v-for="tick in yTicks" :key="`label-${tick.label}`" :style="{ top: `${tick.y}%` }">{{
          tick.label
        }}</span>
      </div>
      <div v-if="hasIndex" class="metric-curve__y-axis axis-right" aria-hidden="true">
        <span
          v-for="value in [indexMagnitude, 0, -indexMagnitude]"
          :key="value"
          :style="{ top: indexY(value) + '%' }"
          >{{ value.toFixed(2) }}%</span
        >
      </div>
      <div class="metric-curve__x-axis" aria-hidden="true">
        <span>09:30</span><span>10:30</span><span>11:30 / 13:00</span><span>14:00</span
        ><span>15:00</span>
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

  const plot = ref<SVGElement | null>(null);
  const hoverIndex = ref<number | null>(null);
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

  function xFor(time: string): number {
    const [hour, minute] = String(time).split(':').map(Number);
    if (!Number.isFinite(hour) || !Number.isFinite(minute)) return 0;
    const total = hour * 60 + minute;
    if (total <= 690) return Math.max(0, (total - 570) / 120) * 50;
    if (total < 780) return 50;
    return Math.min(100, 50 + ((total - 780) / 120) * 50);
  }

  function yFor(value: number): number {
    const { min, max } = bounds.value;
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
  function indexY(value: number): number {
    const magnitude = indexMagnitude.value;
    return 92 - ((value + magnitude) / (magnitude * 2)) * 88;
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
  const yesterdayPath = computed(() => pathFor(yesterday.value));
  const indexPath = computed(() => indexPathFor(index.value));
  const yTicks = computed(() => {
    const { min, max } = bounds.value;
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
    let best = 0;
    let distance = Infinity;
    today.value.forEach((point, index) => {
      const candidate = Math.abs(xFor(point.time) / 100 - ratio);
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
    min-width: 0;
    margin-top: 12px;
    padding: 14px;
    border: 1px solid var(--strategy-border);
    border-radius: 12px;
    background: var(--strategy-surface);
  }

  .metric-curve__head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  h3 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 14px;
  }

  p {
    margin: 4px 0 0;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .metric-curve__legend {
    display: flex;
    gap: 10px;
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
    width: 8px;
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
    height: 200px;
    margin: 14px 36px 22px 42px;
  }

  .metric-curve__plot {
    width: 100%;
    height: 100%;
    overflow: visible;
    cursor: crosshair;
  }

  .grid {
    stroke-width: 0.35;
    stroke: var(--strategy-border);
    vector-effect: non-scaling-stroke;
  }

  .line {
    stroke-width: 1.8;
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
    stroke-width: 1.2;
    stroke: #c58b2a;
  }

  .crosshair {
    stroke-width: 0.6;
    stroke-dasharray: 2 2;
    stroke: var(--strategy-text-3);
    vector-effect: non-scaling-stroke;
  }

  .point {
    vector-effect: non-scaling-stroke;
  }

  .point--today {
    fill: var(--strategy-accent-strong);
  }

  .point--yesterday {
    fill: var(--strategy-text-3);
  }

  .metric-curve__y-axis {
    position: absolute;
    inset: 0 auto 0 -27px;
    width: 24px;
    color: var(--strategy-text-3);
    font-size: 10px;
    pointer-events: none;
  }

  .metric-curve__y-axis span {
    position: absolute;
    right: 0;
    transform: translateY(-50%);
  }

  .axis-right {
    inset: 0 -36px 0 auto;
    width: 34px;
    color: #926717;
  }

  .metric-curve__x-axis {
    display: flex;
    position: absolute;
    right: 0;
    bottom: -20px;
    left: 0;
    justify-content: space-between;
    color: var(--strategy-text-3);
    font-size: 10px;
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
    font-size: 11px;
    pointer-events: none;
    gap: 3px;
  }

  .metric-curve__tooltip strong {
    color: var(--strategy-text-1);
  }

  .metric-curve__empty {
    display: grid;
    min-height: 230px;
    place-items: center;
    color: var(--strategy-text-3);
    font-size: 13px;
  }

  @media (max-width: 640px) {
    .metric-curve__head {
      display: block;
    }

    .metric-curve__legend {
      margin-top: 8px;
    }

    .metric-curve__plot-wrap {
      height: 190px;
    }
  }
</style>
