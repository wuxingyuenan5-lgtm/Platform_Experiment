<template>
  <div class="halving-panel">
    <p v-if="loading" role="status">正在读取减半周期数据…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <template v-else>
      <div class="halving-controls">
        <div role="group" aria-label="减半周期范围">
          <button
            v-for="days in [365, 730, 1095, 0]"
            :key="days"
            :aria-pressed="windowDays === days"
            @click="selectWindow(days)"
          >
            {{ days === 1095 ? '3年' : days ? `${days}天` : '全部' }}
          </button>
        </div>
        <button v-if="ongoingPoint" @click="compareOngoing"
          >本轮第 {{ ongoingPoint.day }} 天</button
        >
        <button :aria-pressed="logScale" @click="logScale = !logScale">{{
          logScale ? '对数坐标' : '线性坐标'
        }}</button>
      </div>
      <p class="halving-note"
        >减半日 = 100 · UTC 日度价格（多交易所均价） · Blockchain.com · 资料截至 {{ cutoff
        }}{{ stale ? ' · 待更新' : '' }}</p
      >
      <div class="halving-layout">
        <div ref="plotHost" class="halving-main">
          <div class="halving-legend" role="group" aria-label="显示减半周期">
            <button
              v-for="(cycle, index) in cycles"
              :key="cycle.seriesId"
              :aria-pressed="!hiddenCycles.has(cycle.seriesId)"
              :disabled="visibleCycles.length === 1 && !hiddenCycles.has(cycle.seriesId)"
              @click="toggleCycle(cycle.seriesId)"
            >
              <span :style="{ background: colors[index] }" aria-hidden="true"></span>
              {{ cycle.label }}
            </button>
          </div>
          <svg
            ref="motionPlot"
            :viewBox="`0 0 ${chartWidth} ${chartHeight}`"
            :style="{ height: `${chartHeight}px` }"
            role="img"
            aria-label="BTC 减半后的价格表现，使用左右方向键逐日查看"
            tabindex="0"
            v-on="navigation"
            @pointermove="onChartPointerMove"
            @click="moveCursor"
            @keydown.left.prevent="moveCursorBy(-1)"
            @keydown.right.prevent="moveCursorBy(1)"
          >
            <g v-for="tick in ticks" :key="tick">
              <line
                x1="60"
                :x2="rightEdge"
                :y1="y(tick)"
                :y2="y(tick)"
                stroke="#e2e8f0"
                stroke-dasharray="3 4"
              />
              <text x="52" :y="y(tick) + 4" text-anchor="end" class="axis">
                {{ tick.toLocaleString('en-US', { maximumFractionDigits: 0 }) }}
              </text>
            </g>
            <g v-for="day in dayTicks" :key="day">
              <line :x1="x(day)" :x2="x(day)" y1="20" :y2="plotBottom" stroke="#f1f5f9" />
              <text :x="x(day)" :y="plotBottom + 22" text-anchor="middle" class="axis">
                {{ day }}
              </text>
            </g>
            <text x="60" y="12" class="axis">价格指数</text>
            <defs>
              <clipPath :id="clipId">
                <rect x="60" y="20" :width="rightEdge - 60" :height="plotBottom - 20" />
              </clipPath>
            </defs>
            <g data-chart-kind="line" :clip-path="`url(#${clipId})`">
              <path
                v-for="(cycle, index) in cycles"
                :key="cycle.seriesId"
                v-show="!hiddenCycles.has(cycle.seriesId)"
                :d="path(cycle)"
                fill="none"
                :stroke="colors[index]"
                stroke-width="2"
              />
            </g>
            <line
              :x1="x(cursorDay)"
              :x2="x(cursorDay)"
              y1="20"
              :y2="plotBottom"
              stroke="#64748b"
              stroke-dasharray="4 4"
            />
            <template v-for="(cycle, index) in cycles" :key="`${cycle.seriesId}-cursor`">
              <circle
                v-if="
                  !hiddenCycles.has(cycle.seriesId) &&
                  pointAt(cycle)?.value != null &&
                  y(Number(pointAt(cycle)?.value)) >= 20 &&
                  y(Number(pointAt(cycle)?.value)) <= plotBottom
                "
                :cx="x(cursorDay)"
                :cy="y(Number(pointAt(cycle)?.value))"
                r="4"
                :fill="colors[index]"
                stroke="white"
                stroke-width="1.5"
              />
            </template>
            <text :x="rightEdge" :y="chartHeight - 12" text-anchor="end" class="axis">
              减半后天数
            </text>
          </svg>
          <div class="halving-range" role="group" aria-label="减半周期显示区间">
            <ChartRangeSelector />
          </div>
        </div>
        <div class="halving-table"
          ><table>
            <caption>减半后第 {{ cursorDay }} 天</caption>
            <thead
              ><tr><th>减半周期</th><th>对应日期</th><th>累计涨跌</th><th>最大回撤</th></tr></thead
            >
            <tbody>
              <tr
                v-for="(cycle, index) in cycles"
                :key="cycle.seriesId"
                v-show="!hiddenCycles.has(cycle.seriesId)"
              >
                <td
                  ><a
                    :href="cycle.blockUrl"
                    target="_blank"
                    rel="noopener noreferrer"
                    :style="{ color: colors[index] }"
                    >{{ cycle.label }}</a
                  ></td
                >
                <td data-label="对应日期">{{ pointAt(cycle)?.date ?? '—' }}</td>
                <td data-label="累计涨跌">{{
                  pointAt(cycle)?.value == null
                    ? '—'
                    : `${(Number(pointAt(cycle)?.value) - 100).toFixed(2)}%`
                }}</td>
                <td data-label="最大回撤" title="减半日到所选日，历史高点至随后低点的最深跌幅">{{
                  formatPercent(pointAt(cycle)?.maxDrawdown)
                }}</td>
              </tr>
            </tbody>
          </table></div
        >
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
  import { useDashboardRefresh } from '../useDashboardRefresh';

  import { useElementSize } from '@vueuse/core';
  import { useChartReveal } from '@/hooks/web/chartMotion';
  import { computed, ref, shallowRef, useId, watch } from 'vue';
  import { useSvgChartNavigation } from '@/utils/lib/svgChartNavigation';
  import { getCryptoDashboardV1, type MacroDashboardSeries } from '@/api/hedgeResearch';
  import { renderChartRangeSelector } from '../charts/chartRange';

  interface CyclePoint {
    date: string;
    day: number;
    value: number | null;
    maxDrawdown: number | null;
  }
  interface Cycle extends MacroDashboardSeries {
    points: CyclePoint[];
    byDay: Map<number, CyclePoint>;
    blockUrl: string;
  }
  const plotHost = ref<HTMLElement | null>(null);
  const { width } = useElementSize(plotHost);
  const chartWidth = computed(() => Math.max(300, width.value));
  const chartHeight = computed(() =>
    Math.round(Math.max(280, Math.min(420, chartWidth.value / 1.8))),
  );
  const plotBottom = computed(() => chartHeight.value - 60);
  const rightEdge = computed(() => chartWidth.value - 22);
  const cycles = shallowRef<Cycle[]>([]);
  const loading = ref(true),
    error = ref(''),
    windowDays = ref(1095),
    cursorDay = ref(365),
    logScale = ref(true);
  const colors = ['#20a5a5', '#369dc3', '#a14fba', '#cf8adb'];
  const hiddenCycles = ref(new Set(['btc_halving_2012']));
  const visibleCycles = computed(() =>
    cycles.value.filter((cycle) => !hiddenCycles.value.has(cycle.seriesId)),
  );
  function toggleCycle(id: string) {
    const next = new Set(hiddenCycles.value);
    if (next.has(id)) next.delete(id);
    else if (visibleCycles.value.length > 1) next.add(id);
    hiddenCycles.value = next;
  }
  const maxDay = computed(() =>
    Math.max(
      1,
      Math.min(
        windowDays.value || Infinity,
        Math.max(...cycles.value.flatMap((c) => c.points.map((p) => p.day)), 1),
      ),
    ),
  );
  const rangeStart = ref(0),
    rangeEnd = ref(1);
  const clamp = (value: number, min: number, max: number) =>
    Math.max(min, Math.min(max, Math.round(value)));
  function setRangeStart(value: number) {
    reveal.cancel();
    rangeStart.value = clamp(value, 0, maxDay.value - 1);
  }
  function setRangeEnd(value: number) {
    reveal.cancel();
    rangeEnd.value = clamp(value, rangeStart.value + 1, maxDay.value);
  }
  function selectWindow(days: number) {
    windowDays.value = days;
    rangeStart.value = 0;
    rangeEnd.value = maxDay.value;
  }
  watch(
    maxDay,
    (days, previous) => {
      const wasFullRange = rangeStart.value === 0 && rangeEnd.value === previous;
      rangeStart.value = clamp(rangeStart.value, 0, days - 1);
      rangeEnd.value = wasFullRange ? days : clamp(rangeEnd.value, rangeStart.value + 1, days);
    },
    { flush: 'sync' },
  );
  watch([rangeStart, rangeEnd], () => {
    cursorDay.value = Math.max(rangeStart.value, Math.min(rangeEnd.value, cursorDay.value));
  });
  const dayTicks = computed(() =>
    Array.from(
      new Set(
        [0, 0.25, 0.5, 0.75, 1].map((fraction) =>
          Math.round(rangeStart.value + (rangeEnd.value - rangeStart.value) * fraction),
        ),
      ),
    ),
  );
  const motionPlot = ref<SVGElement>();
  const reveal = useChartReveal(motionPlot);
  watch(
    [cycles, hiddenCycles, windowDays, logScale],
    () => void reveal(cycles.value.reduce((sum, cycle) => sum + cycle.points.length, 0)),
    { flush: 'post' },
  );
  const cutoff = computed(
    () =>
      cycles.value
        .map((c) => c.asOf ?? '')
        .sort()
        .at(-1) || '—',
  );
  const stale = computed(() => cycles.value.some((c) => c.isStale));
  const ongoingPoint = computed(() =>
    cycles.value
      .find((cycle) => cycle.seriesId === 'btc_halving_2024')
      ?.points.findLast(({ value }) => value != null),
  );
  function compareOngoing() {
    const point = ongoingPoint.value;
    if (!point) return;
    if (point.day > maxDay.value) selectWindow(point.day <= 1095 ? 1095 : 0);
    else if (point.day < rangeStart.value || point.day > rangeEnd.value)
      selectWindow(windowDays.value);
    cursorDay.value = point.day;
  }
  const values = computed(() =>
    visibleCycles.value
      .flatMap((c) =>
        c.points
          .filter((p) => p.day >= rangeStart.value && p.day <= rangeEnd.value && p.value !== null)
          .map((p) => Number(p.value)),
      )
      .filter((v) => v > 0),
  );
  const transform = (value: number) => (logScale.value ? Math.log10(value) : value);
  const clipId = useId();
  const manualScale = ref<[number, number] | null>(null);
  watch(logScale, () => {
    manualScale.value = null;
  });
  const bounds = computed(() => {
    if (manualScale.value)
      return { low: manualScale.value[0], span: manualScale.value[1] - manualScale.value[0] };
    const all = [...values.value, 100].map(transform);
    const minimum = Math.min(...all),
      maximum = Math.max(...all);
    const step = 10 ** Math.floor(Math.log10(Math.max(maximum, 1)));
    const low = logScale.value ? Math.floor(minimum) : 0;
    const high = logScale.value ? Math.ceil(maximum) : Math.ceil(maximum / step) * step;
    return { low, span: high - low || 1 };
  });
  const ticks = computed(() =>
    manualScale.value
      ? [0, 0.25, 0.5, 0.75, 1].map((fraction) => {
          const value = bounds.value.low + fraction * bounds.value.span;
          return logScale.value ? 10 ** value : value;
        })
      : logScale.value
      ? Array.from(
          { length: Math.round(bounds.value.span) + 1 },
          (_, index) => 10 ** (bounds.value.low + index),
        )
      : [0, 0.25, 0.5, 0.75, 1].map((fraction) => fraction * bounds.value.span),
  );
  const x = (day: number) =>
    60 + ((day - rangeStart.value) / (rangeEnd.value - rangeStart.value)) * (rightEdge.value - 60);
  const y = (value: number) =>
    plotBottom.value -
    ((transform(value) - bounds.value.low) / bounds.value.span) * (plotBottom.value - 20);
  const navigation = useSvgChartNavigation({
    plot: () => ({ left: 60, right: rightEdge.value, top: 20, bottom: plotBottom.value }),
    x: () => [rangeStart.value, rangeEnd.value],
    setX: ([start, end]) => {
      rangeStart.value = Math.round(start);
      rangeEnd.value = Math.round(end);
    },
    xLimit: () => [0, maxDay.value],
    left: {
      get: () => [bounds.value.low, bounds.value.low + bounds.value.span],
      set: (range) => {
        manualScale.value = range;
      },
    },
    onChange: () => reveal.cancel(),
  });
  function linePath(
    points: CyclePoint[],
    projectX: (day: number) => number,
    projectY: (value: number) => number,
  ) {
    let previous = -2;
    return points
      .map((point) => {
        if (point.value === null || point.value <= 0) {
          previous = -2;
          return '';
        }
        const command = point.day === previous + 1 ? 'L' : 'M';
        previous = point.day;
        return `${command}${projectX(point.day).toFixed(2)},${projectY(point.value).toFixed(2)}`;
      })
      .join(' ');
  }
  const path = (cycle: Cycle) =>
    linePath(
      cycle.points.filter((p) => p.day >= rangeStart.value && p.day <= rangeEnd.value),
      x,
      y,
    );
  const rangeLabels = computed(() =>
    Array.from({ length: maxDay.value + 1 }, (_, day) => `第 ${day} 天`),
  );
  const rangeTimeline = computed(() => {
    const points = (visibleCycles.value.at(-1)?.points ?? []).filter((p) => p.day <= maxDay.value);
    const previewValues = points.flatMap((p) =>
      p.value != null && p.value > 0 ? [transform(p.value)] : [],
    );
    const low = Math.min(...previewValues, transform(100));
    const span = Math.max(...previewValues, transform(100)) - low || 1;
    return {
      positions: rangeLabels.value.map((_, day) => day / maxDay.value),
      previewPath: linePath(
        points,
        (day) => (day / maxDay.value) * 360,
        (value) => 18 - ((transform(value) - low) / span) * 12,
      ),
    };
  });
  const ChartRangeSelector = () =>
    renderChartRangeSelector({
      labels: rangeLabels.value,
      values: [],
      startIndex: rangeStart.value,
      endIndex: rangeEnd.value,
      minWindowSize: 2,
      timeline: rangeTimeline.value,
      onStartChange: setRangeStart,
      onEndChange: setRangeEnd,
    });
  const pointAt = (cycle: Cycle) => cycle.byDay.get(cursorDay.value);
  const formatPercent = (value: number | null | undefined) =>
    value == null ? '—' : `${value.toFixed(2)}%`;
  function moveCursor(event: MouseEvent) {
    const rect = (event.currentTarget as SVGElement).getBoundingClientRect();
    cursorDay.value = Math.round(
      Math.max(
        0,
        Math.min(
          1,
          (((event.clientX - rect.left) / rect.width) * chartWidth.value - 60) /
            (rightEdge.value - 60),
        ),
      ) *
        (rangeEnd.value - rangeStart.value) +
        rangeStart.value,
    );
  }
  function onChartPointerMove(event: PointerEvent) {
    if (event.pointerType !== 'touch') moveCursor(event);
  }
  function moveCursorBy(days: number) {
    cursorDay.value = clamp(cursorDay.value + days, rangeStart.value, rangeEnd.value);
  }
  useDashboardRefresh(async () => {
    try {
      const result = await getCryptoDashboardV1(['halvingCycles']);
      error.value = '';
      const group = result.groups.halvingCycles ?? [];
      if (group.length !== 4) throw new Error('incomplete cycles');
      const firstLoad = cycles.value.length === 0;
      cycles.value = group.map((series) => {
        const baseDate = series.qualityFlags
          .find((flag) => flag.startsWith('base_date:'))
          ?.slice(10);
        const height = series.qualityFlags
          .find((flag) => flag.startsWith('halving_block:'))
          ?.slice(14);
        const start = Date.parse(`${baseDate}T00:00:00Z`);
        if (!Number.isFinite(start) || !height) throw new Error('missing cycle identity');
        let peak = 100;
        let maximumLoss = 0;
        const points = series.observations.map((point) => {
          const price = Number(point.value);
          const value = Number.isFinite(price) && price > 0 ? price : null;
          if (value != null) {
            peak = Math.max(peak, value);
            maximumLoss = Math.min(maximumLoss, 100 * (value / peak - 1));
          }
          return {
            date: point.date,
            day: Math.round((Date.parse(`${point.date}T00:00:00Z`) - start) / 86400000),
            value,
            maxDrawdown: value == null ? null : maximumLoss,
          };
        });
        return {
          ...series,
          label: `${baseDate?.slice(0, 4)} 周期`,
          points,
          byDay: new Map(points.map((point) => [point.day, point])),
          blockUrl: `https://www.blockchain.com/explorer/blocks/btc/${height}`,
        };
      });
      if (firstLoad && ongoingPoint.value) {
        cursorDay.value = clamp(ongoingPoint.value.day, rangeStart.value, rangeEnd.value);
      }
    } catch {
      error.value = '减半周期数据暂不可用。';
    } finally {
      loading.value = false;
    }
  });
</script>

<style scoped>
  .halving-panel {
    width: 100%;
    min-width: 0;
    padding: 0 20px 20px;
    color: #334155;
    container: halving-panel / inline-size;
  }

  .halving-controls,
  .halving-controls > div {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .halving-controls {
    justify-content: space-between;
  }

  button {
    padding: 5px 10px;
    border: 1px solid #dbe4ea;
    border-radius: 7px;
    background: white;
    font-size: 12px;
    cursor: pointer;
  }

  button[aria-pressed='true'] {
    background: #edf4ff;
    color: #165dff;
  }

  button:focus-visible,
  svg:focus-visible {
    outline: 2px solid #165dff;
    outline-offset: 3px;
  }

  .halving-legend {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-start;
    margin: 12px 0 6px;
    gap: 6px;
  }

  .halving-legend button {
    display: inline-flex;
    align-items: center;
    border-color: transparent;
    background: transparent;
    color: #334155;
    gap: 5px;
  }

  .halving-legend button[aria-pressed='false'] {
    opacity: 0.4;
    text-decoration: line-through;
  }

  .halving-legend span {
    width: 9px;
    height: 9px;
    border-radius: 2px;
  }

  .halving-table {
    margin-top: 12px;
    padding-left: 20px;
    overflow-x: auto;
    border-left: 1px solid #e4ebf2;
  }

  .halving-note {
    margin: 12px 0 0;
    color: #64748b;
    font-size: 12px;
  }

  svg {
    display: block;
    width: 100%;
  }

  .axis {
    fill: #64748b;
    font-size: 13px;
  }

  .halving-range {
    margin: 0 22px 0 60px;
    touch-action: none;
  }

  .halving-range :deep(.chart-range__preview) {
    position: absolute;
    inset: 0;
    z-index: 1;
    height: 100%;
    stroke: #a2b9dc;
    pointer-events: none;
  }

  .halving-table caption {
    display: block;
    padding: 0 0 4px;
    color: #64748b;
    text-align: left;
    font-variant-numeric: tabular-nums;
  }

  table {
    width: 100%;
    margin-top: 10px;
    border-collapse: collapse;
    font-size: 12px;
  }

  th,
  td {
    padding: 5px 3px;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child,
  td:first-child {
    text-align: left;
  }

  .halving-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 240px;
    gap: 24px;
    align-items: start;
  }

  .halving-main {
    min-width: 0;
  }

  .halving-table table,
  .halving-table tbody {
    display: block;
    margin: 0;
  }

  .halving-table thead {
    display: none;
  }

  .halving-table tr {
    display: grid;
    grid-template-columns: 1fr;
    padding: 6px 0;
    border-bottom: 1px solid #e4ebf2;
  }

  .halving-table tr:last-child {
    border-bottom: 0;
  }

  .halving-table td {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding: 2px 0;
    line-height: 1.45;
    font-variant-numeric: tabular-nums;
  }

  .halving-table td:first-child {
    padding-bottom: 5px;
    font-weight: 700;
  }

  .halving-table td[data-label]::before {
    content: attr(data-label);
    color: #718396;
  }

  @container halving-panel (max-width: 850px) {
    .halving-layout {
      grid-template-columns: minmax(0, 1fr);
      gap: 12px;
    }

    .halving-table {
      padding-left: 0;
      border-left: 0;
    }

    .halving-table tbody {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 0 20px;
    }
  }

  @media (max-width: 600px) {
    .halving-panel {
      padding: 0 14px 16px;
    }

    .halving-table tbody {
      grid-template-columns: 1fr;
    }

    svg {
      height: auto;
    }
  }
</style>
