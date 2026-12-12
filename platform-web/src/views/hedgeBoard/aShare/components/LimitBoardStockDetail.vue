<template>
  <Drawer
    :open="Boolean(stock)"
    :title="title"
    width="min(680px, 100vw)"
    :destroy-on-close="true"
    @close="emit('close')"
  >
    <div class="stock-detail" role="dialog" aria-modal="true" :aria-label="title">
      <template v-if="stock">
        <div class="detail-status"
          ><span class="status" :class="statusTone">{{ statusLabel }}</span></div
        >
        <div class="facts"
          ><span v-if="stock.sector"
            >归属 <strong>{{ stock.sector }}</strong></span
          ><span v-if="stock.streak != null"
            >连板 <strong>{{ stock.streak }}板</strong></span
          ></div
        >
        <div class="metrics"
          ><div v-for="metric in metrics" :key="metric.label"
            ><span>{{ metric.label }}</span
            ><strong :class="metric.tone">{{ metric.value }}</strong></div
          ></div
        >
        <div class="history-head"
          ><div
            ><h3>{{ view === 'day' ? '前复权日K与成交量（手）' : '分时走势与成交量（手）' }}</h3
            ><small>{{ date || '最近交易日' }}</small></div
          ><div class="switch"
            ><button type="button" :class="{ active: view === 'day' }" @click="view = 'day'"
              >日K线</button
            ><button type="button" :class="{ active: view === 'minute' }" @click="view = 'minute'"
              >分时图</button
            ></div
          ></div
        >
        <template v-if="view === 'day'">
          <div class="range"
            ><button
              v-for="value in ranges"
              :key="value"
              type="button"
              :class="{ active: range === value }"
              @click="range = value"
              >近{{ value }}日</button
            ></div
          >
          <div v-if="loadingDay" class="state" role="status">正在读取 {{ stock.code }} 日线…</div
          ><div v-else-if="dayError" class="state error" role="alert">{{ dayError }}</div>
          <template v-else-if="chartRows.length"
            ><div class="chart"
              ><svg viewBox="0 0 640 330" role="img" :aria-label="title + '前复权日K与成交量'">
                <line x1="42" y1="24" x2="628" y2="24" class="grid" />
                <line x1="42" y1="206" x2="628" y2="206" class="grid" />
                <line x1="42" y1="264" x2="628" y2="264" class="grid" />
                <text x="45" y="18" class="axis">{{ formatNumber(priceMax) }}</text>
                <text x="45" y="258" class="axis">{{ formatNumber(priceMin) }}</text>
                <text x="45" y="318" class="axis">成交量（手）</text>
                <polyline
                  v-for="line in movingAverageLines"
                  :key="line.window"
                  :points="line.points"
                  class="ma-line"
                  :style="{ stroke: line.color }"
                />
                <g
                  v-for="(row, index) in chartRows"
                  :key="row.date"
                  @mouseenter="hoveredIndex = index"
                  @mouseleave="hoveredIndex = null"
                >
                  <line
                    :x1="x(index)"
                    :x2="x(index)"
                    :y1="priceY(row.high)"
                    :y2="priceY(row.low)"
                    :class="candleTone(row)"
                  />
                  <rect
                    :x="x(index) - candleWidth / 2"
                    :y="bodyY(row)"
                    :width="candleWidth"
                    :height="bodyHeight(row)"
                    :class="candleTone(row)"
                  />
                  <rect
                    :x="x(index) - candleWidth / 2"
                    :y="volumeY(row.volume)"
                    :width="candleWidth"
                    :height="volumeHeight(row.volume)"
                    :class="candleTone(row) + ' volume'"
                  />
                  <rect :x="x(index) - 5" y="24" width="10" height="240" class="hit" />
                </g>
                <g v-if="hoveredRow">
                  <line
                    :x1="x(hoveredIndex!)"
                    y1="24"
                    :x2="x(hoveredIndex!)"
                    y2="264"
                    class="hover"
                  />
                  <circle
                    :cx="x(hoveredIndex!)"
                    :cy="priceY(hoveredRow.close)"
                    r="3.5"
                    class="dot"
                  />
                </g>
                <text v-if="chartRows[0]" x="42" y="314" class="axis">
                  {{ shortDate(chartRows[0].date) }}
                </text>
                <text v-if="chartRows.at(-1)" x="628" y="314" text-anchor="end" class="axis">
                  {{ shortDate(chartRows.at(-1)!.date) }}
                </text></svg
              ><div v-if="hoveredRow" class="tooltip" :style="tooltipStyle"
                ><strong>{{ hoveredRow.date }}</strong
                ><span
                  >开 {{ formatNumber(hoveredRow.open) }} · 高
                  {{ formatNumber(hoveredRow.high) }}</span
                ><span
                  >低 {{ formatNumber(hoveredRow.low) }} · 收
                  {{ formatNumber(hoveredRow.close) }}</span
                ><span
                  >涨跌 {{ formatPct(hoveredRow.pct) }} · 量
                  {{ formatVolume(hoveredRow.volume) }}手</span
                ></div
              ></div
            ><div class="ma"
              ><span
                v-for="item in movingAverages"
                :key="item.window"
                :style="{ color: item.color }"
                >MA{{ item.window }} {{ formatNumber(item.value) }}</span
              ></div
            ><p class="note">历史已按复盘日期截断，不显示未来数据。</p></template
          >
          <p v-else class="state">该日期暂无可用日K数据</p>
        </template>
        <template v-else>
          <div v-if="loadingMinute" class="state" role="status">正在读取 {{ stock.code }} 分时…</div
          ><div v-else-if="minuteError" class="state error" role="alert">{{ minuteError }}</div>
          <template v-else-if="minuteRows.length"
            ><div class="chart"
              ><svg viewBox="0 0 640 260" role="img" :aria-label="title + '分时走势'">
                <line x1="42" y1="24" x2="628" y2="24" class="grid" />
                <line x1="42" y1="190" x2="628" y2="190" class="grid" />
                <line
                  v-if="previousClose != null"
                  x1="42"
                  :y1="minuteY(previousClose)"
                  x2="628"
                  :y2="minuteY(previousClose)"
                  class="previous-line"
                />
                <polyline :points="minuteLine" class="minute-line" />
                <polyline :points="averageLine" class="average-line" />
                <text x="45" y="20" class="axis">昨收 {{ formatNumber(previousClose) }}</text>
                <text x="45" y="246" class="axis">成交量（手）</text>
                <rect
                  v-for="(row, index) in minuteRows"
                  :key="row.time + '-volume'"
                  :x="minuteX(index) - 3"
                  :y="minuteVolumeY(row.volume)"
                  width="6"
                  :height="minuteVolumeHeight(row.volume)"
                  class="minute-volume"
                />
                <g v-if="minuteHover">
                  <line
                    :x1="minuteX(hoveredMinuteIndex!)"
                    y1="24"
                    :x2="minuteX(hoveredMinuteIndex!)"
                    y2="214"
                    class="hover"
                  />
                  <circle
                    :cx="minuteX(hoveredMinuteIndex!)"
                    :cy="minuteY(minuteHover.price)"
                    r="3.5"
                    class="dot"
                  />
                </g>
                <rect
                  v-for="(row, index) in minuteRows"
                  :key="row.time"
                  :x="minuteX(index) - 4"
                  y="24"
                  width="8"
                  height="190"
                  class="hit"
                  @mouseenter="hoveredMinuteIndex = index"
                  @mouseleave="hoveredMinuteIndex = null"
                />
                <text x="42" y="245" class="axis">{{ minuteRows[0]?.time }}</text>
                <text x="628" y="245" text-anchor="end" class="axis">
                  {{ minuteRows.at(-1)?.time }}
                </text></svg
              ><div v-if="minuteHover" class="tooltip" :style="minuteTooltipStyle"
                ><strong>{{ minuteHover.time }}</strong
                ><span
                  >价格 {{ formatNumber(minuteHover.price) }} · 均价
                  {{ formatNumber(minuteHover.average) }}</span
                ><span>成交量 {{ formatVolume(minuteHover.volume) }}手</span></div
              ></div
            ></template
          >
          <p v-else class="state">本日无分时存档</p>
        </template>
      </template>
    </div>
  </Drawer>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, watch } from 'vue';
  import { Drawer } from 'ant-design-vue';
  import { researchRequest } from '@/api/hedgeResearch';
  import type { LimitStock } from './limitBoardTypes';

  type AverageKey = 'ma5' | 'ma10' | 'ma20' | 'ma60';
  const averageWindows = [5, 10, 20, 60] as const;
  interface StockBar extends Record<AverageKey, number | null> {
    date: string;
    open: number | null;
    high: number | null;
    low: number | null;
    close: number | null;
    volume: number | null;
    amount: number | null;
    pct: number | null;
  }
  interface MinuteBar {
    time: string;
    price: number | null;
    average: number | null;
    volume: number | null;
  }
  interface StockHistoryResponse {
    date: string;
    code: string;
    rows: StockBar[];
  }
  interface MinuteResponse {
    rows: MinuteBar[];
    previousClose: number | null;
  }
  const props = defineProps<{ stock: LimitStock | null; date: string }>();
  const emit = defineEmits<{ close: [] }>();
  const ranges = [20, 60, 120] as const;
  const range = ref<(typeof ranges)[number]>(120);
  const view = ref<'day' | 'minute'>('day');
  const loadingDay = ref(false),
    loadingMinute = ref(false),
    dayError = ref(''),
    minuteError = ref('');
  const history = ref<StockBar[]>([]),
    minutes = ref<MinuteBar[]>([]);
  const previousClose = ref<number | null>(null);
  const hoveredIndex = ref<number | null>(null),
    hoveredMinuteIndex = ref<number | null>(null);
  let dayRequest: AbortController | null = null;
  let minuteRequest: AbortController | null = null;
  let dayRequestId = 0;
  let minuteRequestId = 0;
  const title = computed(() =>
    props.stock ? props.stock.name + ' · ' + props.stock.code : '个股详情',
  );
  const statusLabel = computed(() => props.stock?.status || '—');
  const statusTone = computed(() =>
    ['跌停', '断板'].includes(statusLabel.value)
      ? 'is-down'
      : statusLabel.value === '炸板' || statusLabel.value === '有炸板'
      ? 'is-warn'
      : 'is-up',
  );
  const metrics = computed(() => {
    const s = props.stock;
    return [
      { label: '收盘价', value: formatNumber(s?.price ?? null), tone: '' },
      { label: '涨跌幅', value: formatPct(s?.pct), tone: tone(s?.pct) },
      { label: '封单额', value: formatMoney(s?.sealAmount), tone: '' },
      {
        label: '炸板次数',
        value: formatCount(s?.breakCount),
        tone: s?.breakCount ? 'is-warn-text' : '',
      },
      { label: '成交额', value: formatMoney(s?.amount), tone: '' },
      { label: '封成比', value: formatPct(s?.sealRatio), tone: '' },
      { label: '涨跌停幅', value: formatPct(s?.limitPct), tone: '' },
    ];
  });
  const safeHistory = computed(() =>
    history.value
      .filter((row) => row.date && (!props.date || row.date <= props.date))
      .sort((a, b) => a.date.localeCompare(b.date))
      .slice(-120),
  );
  const chartRows = computed(() => safeHistory.value.slice(-range.value));
  const priceValues = computed(() =>
    chartRows.value.flatMap((row) =>
      [row.high, row.low, row.close, row.ma5, row.ma10, row.ma20, row.ma60].filter(
        (value): value is number => value != null && Number.isFinite(value),
      ),
    ),
  );
  const priceDomain = computed(() => paddedDomain(priceValues.value));
  const priceMin = computed(() => priceDomain.value[0]);
  const priceMax = computed(() => priceDomain.value[1]);
  const volumeMax = computed(() => Math.max(...chartRows.value.map((row) => row.volume || 0), 1));
  const hoveredRow = computed(() =>
    hoveredIndex.value == null ? null : chartRows.value[hoveredIndex.value] || null,
  );
  const candleWidth = computed(() =>
    Math.max(4, Math.min(14, 540 / Math.max(chartRows.value.length, 1) - 3)),
  );
  const tooltipStyle = computed(() => ({
    left:
      Math.min(
        82,
        Math.max(12, ((hoveredIndex.value || 0) / Math.max(chartRows.value.length - 1, 1)) * 100),
      ) + '%',
  }));
  const movingAverages = computed(() =>
    averageWindows
      .map((window, index) => ({
        window,
        value: safeHistory.value.at(-1)?.[`ma${window}`] ?? null,
        color: ['#2563eb', '#d97706', '#7c3aed', '#0891b2'][index],
      }))
      .filter((item) => item.value != null),
  );
  const minuteRows = computed(() => minutes.value.filter((row) => row.time && row.price != null));
  const minuteHover = computed(() =>
    hoveredMinuteIndex.value == null ? null : minuteRows.value[hoveredMinuteIndex.value] || null,
  );
  const minuteTooltipStyle = computed(() => ({
    left:
      Math.min(
        82,
        Math.max(
          12,
          ((hoveredMinuteIndex.value || 0) / Math.max(minuteRows.value.length - 1, 1)) * 100,
        ),
      ) + '%',
  }));
  const minuteValues = computed(() =>
    [...minuteRows.value.flatMap((row) => [row.price, row.average]), previousClose.value].filter(
      (value): value is number => value != null && Number.isFinite(value),
    ),
  );
  const minuteDomain = computed(() => paddedDomain(minuteValues.value));
  const minuteMin = computed(() => minuteDomain.value[0]);
  const minuteMax = computed(() => minuteDomain.value[1]);
  const minuteVolumeMax = computed(() =>
    Math.max(...minuteRows.value.map((row) => row.volume || 0), 1),
  );
  const minuteLine = computed(() =>
    minuteRows.value.map((row, index) => minuteX(index) + ',' + minuteY(row.price)).join(' '),
  );
  const averageLine = computed(() =>
    minuteRows.value
      .filter((row) => row.average != null)
      .map((row) => minuteX(minuteRows.value.indexOf(row)) + ',' + minuteY(row.average))
      .join(' '),
  );
  const movingAverageLines = computed(() =>
    averageWindows
      .map((window, index) => ({
        window,
        color: ['#2563eb', '#d97706', '#7c3aed', '#0891b2'][index],
        points: chartRows.value
          .map((row, rowIndex) => {
            const value = row[`ma${window}`];
            return value == null ? null : x(rowIndex) + ',' + priceY(value);
          })
          .filter((point): point is string => point != null)
          .join(' '),
      }))
      .filter((line) => line.points),
  );
  async function loadDay() {
    dayRequest?.abort();
    const s = props.stock;
    if (!s) {
      history.value = [];
      return;
    }
    const id = ++dayRequestId;
    const controller = (dayRequest = new AbortController());
    loadingDay.value = true;
    dayError.value = '';
    try {
      const data = await researchRequest<StockHistoryResponse>({
        method: 'GET',
        url: '/research/a-share/limit-board/stocks/' + encodeURIComponent(s.code),
        params: { date: props.date },
        signal: controller.signal,
      });
      if (id === dayRequestId) {
        history.value = Array.isArray(data.rows) ? data.rows.slice(-120).map(normalizeBar) : [];
      }
    } catch (cause) {
      if (id === dayRequestId && !controller.signal.aborted)
        dayError.value = cause instanceof Error ? cause.message : '日K读取失败';
    } finally {
      if (id === dayRequestId) loadingDay.value = false;
    }
  }
  async function loadMinute() {
    minuteRequest?.abort();
    const s = props.stock;
    if (!s) {
      minutes.value = [];
      return;
    }
    const id = ++minuteRequestId;
    const controller = (minuteRequest = new AbortController());
    loadingMinute.value = true;
    minuteError.value = '';
    try {
      const data = await researchRequest<MinuteResponse>({
        method: 'GET',
        url: '/research/a-share/limit-board/stocks/' + encodeURIComponent(s.code) + '/minutes',
        params: { date: props.date },
        signal: controller.signal,
      });
      if (id === minuteRequestId && !controller.signal.aborted) {
        minutes.value = Array.isArray(data.rows) ? data.rows.map(normalizeMinute) : [];
        previousClose.value = number(data.previousClose);
      }
    } catch (cause) {
      if (id === minuteRequestId && !controller.signal.aborted)
        minuteError.value = cause instanceof Error ? cause.message : '分时读取失败';
    } finally {
      if (id === minuteRequestId) loadingMinute.value = false;
    }
  }
  function normalizeBar(row: StockBar) {
    return {
      date: String(row.date).slice(0, 10),
      open: number(row.open),
      high: number(row.high),
      low: number(row.low),
      close: number(row.close),
      volume: number(row.volume),
      amount: number(row.amount),
      pct: number(row.pct),
      ma5: number(row.ma5),
      ma10: number(row.ma10),
      ma20: number(row.ma20),
      ma60: number(row.ma60),
    };
  }
  function normalizeMinute(row: MinuteBar) {
    return {
      time: String(row.time),
      price: number(row.price),
      average: number(row.average),
      volume: number(row.volume),
    };
  }
  function number(value: unknown) {
    const parsed = Number(value);
    return value == null || value === '' || !Number.isFinite(parsed) ? null : parsed;
  }
  function paddedDomain(values: number[]) {
    if (!values.length) return [0, 1];
    const low = Math.min(...values);
    const high = Math.max(...values);
    const span = Math.max(high - low, Math.abs(high || low) * 0.02, 0.01);
    return [low - span * 0.04, high + span * 0.04];
  }
  function formatNumber(value: unknown) {
    const parsed = number(value);
    return parsed == null ? '—' : parsed.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
  }
  function formatPct(value: unknown) {
    const parsed = number(value);
    return parsed == null ? '—' : (parsed > 0 ? '+' : '') + parsed.toFixed(2) + '%';
  }
  function formatCount(value: unknown) {
    const parsed = number(value);
    return parsed == null ? '—' : Math.round(parsed).toLocaleString('zh-CN');
  }
  function formatMoney(value: unknown) {
    const parsed = number(value);
    if (parsed == null) return '—';
    if (Math.abs(parsed) >= 100000000) return (parsed / 100000000).toFixed(2) + '亿';
    if (Math.abs(parsed) >= 10000) return (parsed / 10000).toFixed(2) + '万';
    return parsed.toLocaleString('zh-CN');
  }
  function formatVolume(value: unknown) {
    const parsed = number(value);
    return parsed == null
      ? '—'
      : parsed >= 100000000
      ? (parsed / 100000000).toFixed(2) + '亿'
      : parsed.toLocaleString('zh-CN');
  }
  function tone(value: unknown) {
    const parsed = number(value);
    return parsed == null ? '' : parsed >= 0 ? 'is-up-text' : 'is-down-text';
  }
  function shortDate(value: string) {
    return value.slice(5).replace('-', '/');
  }
  function x(index: number) {
    return 48 + (index / Math.max(chartRows.value.length - 1, 1)) * 568;
  }
  function priceY(value: number | null) {
    const parsed = value ?? priceMin.value;
    return 24 + (1 - (parsed - priceMin.value) / (priceMax.value - priceMin.value || 1)) * 182;
  }
  function bodyY(row: StockBar) {
    return Math.min(priceY(row.open), priceY(row.close));
  }
  function bodyHeight(row: StockBar) {
    return Math.max(2, Math.abs(priceY(row.open) - priceY(row.close)));
  }
  function volumeY(value: number | null) {
    return 264 - ((value || 0) / volumeMax.value) * 54;
  }
  function volumeHeight(value: number | null) {
    return Math.max(1, ((value || 0) / volumeMax.value) * 54);
  }
  function candleTone(row: StockBar) {
    return row.close != null && row.open != null && row.close >= row.open
      ? 'candle-up'
      : 'candle-down';
  }
  function minuteX(index: number) {
    return 48 + (index / Math.max(minuteRows.value.length - 1, 1)) * 568;
  }
  function minuteY(value: number | null) {
    const parsed = value ?? minuteMin.value;
    return 24 + (1 - (parsed - minuteMin.value) / (minuteMax.value - minuteMin.value || 1)) * 136;
  }
  function minuteVolumeY(value: number | null) {
    return 214 - ((value || 0) / minuteVolumeMax.value) * 34;
  }
  function minuteVolumeHeight(value: number | null) {
    return Math.max(1, ((value || 0) / minuteVolumeMax.value) * 34);
  }
  watch(
    () => [props.stock?.code, props.date],
    () => {
      minuteRequest?.abort();
      minuteRequestId++;
      minutes.value = [];
      previousClose.value = null;
      hoveredIndex.value = hoveredMinuteIndex.value = null;
      minuteError.value = '';
      loadingMinute.value = false;
      range.value = 120;
      view.value = 'day';
      void loadDay();
    },
    { immediate: true },
  );
  watch(view, (next) => {
    if (next === 'minute' && !minutes.value.length) void loadMinute();
  });
  onBeforeUnmount(() => {
    dayRequest?.abort();
    minuteRequest?.abort();
  });
</script>

<style scoped lang="less">
  .stock-detail {
    color: var(--strategy-text-2);
    font-variant-numeric: tabular-nums;
  }

  .history-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 20px;
    gap: 16px;
  }

  h3 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 15px;
  }

  .history-head small,
  .note {
    margin: 4px 0 0;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .status {
    padding: 5px 9px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
  }

  .detail-status {
    display: flex;
    justify-content: flex-end;
    margin-bottom: 8px;
  }

  .status.is-up {
    background: rgb(239 68 68 / 10%);
    color: var(--strategy-up, #ef4444);
  }

  .status.is-down {
    background: rgb(16 185 129 / 10%);
    color: var(--strategy-down, #10b981);
  }

  .status.is-warn {
    background: rgb(245 158 11 / 12%);
    color: #d97706;
  }

  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 7px 16px;
    margin: 14px 0;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .facts strong {
    color: var(--strategy-text-1);
  }

  .metrics {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }

  .metrics > div {
    min-width: 0;
    padding: 10px;
    border: 1px solid var(--strategy-border);
    border-radius: 9px;
    background: var(--strategy-surface-2);
  }

  .metrics span {
    display: block;
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .metrics strong {
    display: block;
    margin-top: 4px;
    color: var(--strategy-text-1);
    font-size: 16px;
  }

  .is-up-text {
    color: var(--strategy-up, #ef4444) !important;
  }

  .is-down-text {
    color: var(--strategy-down, #10b981) !important;
  }

  .is-warn-text {
    color: #d97706 !important;
  }

  .switch,
  .range {
    display: flex;
    gap: 4px;
    padding: 3px;
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
    background: var(--strategy-surface-2);
  }

  .switch button,
  .range button {
    padding: 5px 8px;
    border: 0;
    border-radius: 5px;
    background: transparent;
    color: var(--strategy-text-3);
    font-size: 11px;
    cursor: pointer;
  }

  .switch button.active,
  .range button.active {
    background: var(--strategy-accent-strong);
    color: #fff;
  }

  .range {
    width: max-content;
    margin: 10px 0 2px auto;
  }

  .state {
    padding: 34px 12px;
    color: var(--strategy-text-3);
    text-align: center;
  }

  .state.error {
    color: var(--strategy-down, #10b981);
  }

  .chart {
    position: relative;
    margin-top: 8px;
  }

  svg {
    display: block;
    width: 100%;
    min-height: 300px;
    overflow: visible;
  }

  .grid {
    stroke-dasharray: 3 3;
    stroke: var(--strategy-border);
  }

  .axis {
    fill: var(--strategy-text-4);
    font-size: 10px;
  }

  .candle-up {
    stroke-width: 1;
    stroke: var(--strategy-up, #ef4444);
    fill: rgb(239 68 68 / 70%);
  }

  .candle-down {
    stroke-width: 1;
    stroke: var(--strategy-down, #10b981);
    fill: rgb(16 185 129 / 70%);
  }

  .volume {
    opacity: 0.28;
  }

  .hit {
    stroke: none;
    fill: transparent;
    cursor: crosshair;
  }

  .hover {
    stroke-dasharray: 3 3;
    stroke: var(--strategy-accent-strong);
  }

  .dot {
    stroke-width: 2;
    stroke: var(--strategy-surface);
    fill: var(--strategy-accent-strong);
  }

  .minute-line {
    stroke-width: 2;
    stroke: var(--strategy-accent-strong);
    fill: none;
  }

  .average-line {
    stroke-width: 1.5;
    stroke-dasharray: 4 3;
    stroke: #d97706;
    fill: none;
  }

  .ma-line {
    stroke-width: 1.5;
    fill: none;
  }

  .previous-line {
    stroke-dasharray: 5 4;
    stroke: var(--strategy-text-4);
  }

  .minute-volume {
    fill: var(--strategy-accent-soft);
  }

  .tooltip {
    display: grid;
    position: absolute;
    top: 9px;
    min-width: 178px;
    padding: 8px 10px;
    transform: translateX(-50%);
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
    background: var(--strategy-surface);
    box-shadow: var(--strategy-shadow-soft);
    color: var(--strategy-text-2);
    font-size: 11px;
    pointer-events: none;
    gap: 2px;
  }

  .tooltip strong {
    color: var(--strategy-text-1);
  }

  .ma {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    padding: 0 4px;
    font-size: 11px;
  }

  .note {
    margin-top: 8px;
  }

  @media (max-width: 520px) {
    .metrics {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .history-head {
      flex-direction: column;
      align-items: flex-start;
    }

    .range {
      margin-left: 0;
    }

    .tooltip {
      min-width: 150px;
    }
  }
</style>
