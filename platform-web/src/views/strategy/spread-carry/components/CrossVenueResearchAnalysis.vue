<template>
  <section class="cross-research" aria-label="跨所价差研究">
    <article class="trend-card">
      <header class="trend-header">
        <div>
          <h3>跨所价差走势</h3>
          <p>Bybit XAUTUSDT − MT5 XAUUSD+ <span>·</span> U/oz（USD≈USDT）</p>
        </div>
        <div class="trend-controls">
          <div class="ranges" role="group" aria-label="价差模式">
            <button
              v-for="item in modes"
              :key="item.value"
              type="button"
              :aria-pressed="mode === item.value"
              @click="mode = item.value"
              >{{ item.label }}</button
            >
          </div>
          <div class="ranges" role="group" aria-label="价差时间范围">
            <button
              v-for="item in windows"
              :key="item.value"
              type="button"
              :aria-pressed="range === item.value"
              @click="selectWindow(item.value)"
              >{{ item.label }}</button
            >
          </div>
          <ResearchResolutionSelect v-model="resolution" label="跨所价差时间级别" />
          <template v-if="closePoints.length">
            <button v-if="hasBand" type="button" @click="focusBand">P10–P90</button>
            <button type="button" @click="axis.setRange()">重置纵轴</button>
          </template>
        </div>
      </header>
      <div class="plot-frame" :aria-busy="loading">
        <div
          ref="plotRef"
          v-show="closePoints.length > 0"
          class="trend-plot"
          role="img"
          aria-label="跨所K线收盘价差时间序列"
        ></div>
        <SpreadAxisGesture v-if="closePoints.length && !loading" :axis="axis" />
        <div v-if="loading" class="plot-empty" role="status">正在读取价差历史…</div>
        <div v-else-if="failed" class="plot-empty" role="alert">
          <strong>价差历史暂时无法读取</strong>
          <button type="button" @click="load">重试</button>
        </div>
        <div v-else-if="history && !closePoints.length" class="plot-empty" role="status">
          <strong>所选范围内没有可核验的双腿价差</strong>
          <span v-if="history.archiveThrough"
            >最近可用观测：{{ dateTime(history.archiveThrough) }}</span
          >
          <button
            v-if="history.archiveThrough && range !== 'all'"
            type="button"
            @click="selectWindow('all')"
            >查看全部已归档价差</button
          >
        </div>
      </div>
      <footer v-if="closePoints.length" class="chart-foot">
        <span
          >K线收盘价差：{{ shortDate(closePoints[0].at) }} –
          {{ shortDate(closePoints.at(-1)!.at) }}（UTC+8）</span
        >
        <span v-if="mode === 'raw'"
          >{{ carryCount }} 个休市估算点 · 沿用最后 MT5 收盘价，仅供风控参考。</span
        >
        <span v-else-if="mode === 'filtered'">压缩休市时段，并剔除开盘后、收盘前各 5 分钟。</span>
        <span v-else>双腿同期收盘价差，横轴压缩 MT5 休市时段。</span>
        <span v-if="hasTickCloses">早期 MT5 收盘值由历史报价聚合至 5 分钟。</span>
      </footer>
    </article>

    <article class="study-card">
      <header>
        <h3>价差统计分析</h3>
        <p v-if="loading">读取统计样本…</p>
        <p v-else-if="distribution?.sampleCount">
          {{ modeLabel }} · {{ distribution.sampleCount }}
          {{ mode === 'raw' ? '个风控观测点' : '个有效抽样点' }} · U/oz
        </p>
        <p v-else>所选范围暂无可用统计样本。</p>
      </header>
      <dl>
        <div v-for="item in percentiles" :key="item.key">
          <dt>{{ item.label }}</dt>
          <dd>{{ formatQuote(distribution?.[item.key]) }}</dd>
        </div>
      </dl>
      <table v-if="history?.sessionDistribution && distribution?.sampleCount">
        <caption>北京时间 · {{ modeLabel }}（U/oz）</caption>
        <thead
          ><tr
            ><th scope="col">时段</th><th scope="col">样本</th><th scope="col">P10</th
            ><th scope="col">中位</th><th scope="col">P90</th></tr
          ></thead
        >
        <tbody>
          <tr v-for="row in sessionRows" :key="row.key">
            <th scope="row"
              >{{ row.label }}<small>{{ row.hours }}</small></th
            >
            <td>{{ row.stats?.sampleCount ?? 0 }}</td>
            <td>{{ formatQuote(row.stats?.p10) }}</td>
            <td>{{ formatQuote(row.stats?.p50) }}</td>
            <td>{{ formatQuote(row.stats?.p90) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="distribution?.sampleCount">请选择一小时或更细的时间级别比较盘中时段。</p>
    </article>

    <CrossSpreadCarryTables />
    <div class="quote-row" aria-label="最新配对报价">
      <template v-if="liveQuote">
        <span>{{ liveQuote.time }} 北京时间 · {{ liveQuote.status }}</span>
        <button type="button" @click="useQuote('buy_spread', liveQuote.buy, liveQuote.time)">
          买入价差 <strong>{{ formatQuote(liveQuote.buy) }}</strong>
        </button>
        <button type="button" @click="useQuote('sell_spread', liveQuote.sell, liveQuote.time)">
          卖出价差 <strong>{{ formatQuote(liveQuote.sell) }}</strong>
        </button>
      </template>
      <span v-else>{{ quotePending ? '正在读取最新配对报价…' : '暂无有效的最新配对报价' }}</span>
    </div>
    <CrossSpreadScenarioCalculator ref="calculator" />
  </section>
</template>

<script setup lang="ts">
  import { computed, onUnmounted, ref, shallowRef, watch, type Ref } from 'vue';
  import type { LineSeriesOption } from 'echarts';
  import { MarkAreaComponent, MarkLineComponent } from 'echarts/components';
  import { useECharts } from '@/hooks/web/useECharts';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import {
    researchCrossSpreadHistory,
    researchLatest,
    type CrossSpreadHistory,
    type CrossSpreadMode,
    type CrossSpreadScenario,
    type CrossSpreadWindow,
    type ResearchResolution,
    type ResearchResponse,
  } from '@/api/platform/strategyResearch';
  import CrossSpreadScenarioCalculator from './CrossSpreadScenarioCalculator.vue';
  import CrossSpreadCarryTables from './CrossSpreadCarryTables.vue';
  import ResearchResolutionSelect from '../../shared/ResearchResolutionSelect.vue';
  import { formatSpreadAxisTick, useSpreadAxisRange } from '../../shared/spreadAxisZoom';
  import SpreadAxisGesture from '../../shared/SpreadAxisGesture.vue';

  const modes: { value: CrossSpreadMode; label: string }[] = [
    { value: 'raw', label: '原始价差' },
    { value: 'initial', label: '初始价差' },
    { value: 'filtered', label: '过滤价差' },
  ];
  const mode = ref<CrossSpreadMode>('initial');
  const modeLabel = computed(() => modes.find((item) => item.value === mode.value)!.label);
  const windows: { value: CrossSpreadWindow; label: string }[] = [
    { value: '7d', label: '近7日' },
    { value: '30d', label: '近30日' },
    { value: '90d', label: '近90日' },
    { value: '3y', label: '近3年' },
    { value: 'all', label: '全部' },
  ];
  const percentiles = [
    { key: 'p10', label: '10% 分位' },
    { key: 'p25', label: '25% 分位' },
    { key: 'p50', label: '50% 分位（中位数）' },
    { key: 'p75', label: '75% 分位' },
    { key: 'p90', label: '90% 分位' },
  ] as const;
  const sessions = [
    { key: 'asia', label: '亚洲', hours: '08–16' },
    { key: 'europe', label: '欧洲', hours: '16–21' },
    { key: 'us', label: '美国', hours: '21–08' },
  ];
  const dateFmt = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  });
  const timeFmt = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  });
  const shortDate = (at: number) => dateFmt.format(at);
  const dateTime = (at: number) => shortDate(at) + ' ' + timeFmt.format(at);
  const axisDate = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
  });
  const formatQuote = (value?: string | null) => (value == null ? '—' : Number(value).toFixed(2));

  const range = ref<CrossSpreadWindow>('90d');
  const resolution = ref<ResearchResolution>('15m');
  let previousResolution: ResearchResolution = '15m';
  function selectWindow(window: CrossSpreadWindow) {
    if (range.value === window) return;
    if (window === 'all') {
      previousResolution = resolution.value;
      resolution.value = '1d';
    } else if (range.value === 'all') {
      resolution.value = previousResolution;
    }
    range.value = window;
  }
  const history = shallowRef<CrossSpreadHistory>();
  const loading = ref(false);
  const failed = ref(false);
  const calculator = ref<InstanceType<typeof CrossSpreadScenarioCalculator>>();
  function useQuote(direction: CrossSpreadScenario['direction'], value: string, time: string) {
    calculator.value?.useQuote(direction, value, time);
  }
  let request: AbortController | undefined;
  async function load() {
    request?.abort();
    const controller = new AbortController();
    request = controller;
    loading.value = true;
    failed.value = false;
    history.value = undefined;
    try {
      const data = await researchCrossSpreadHistory(
        range.value,
        resolution.value,
        mode.value,
        controller.signal,
      );
      if (!controller.signal.aborted) history.value = data;
    } catch {
      if (!controller.signal.aborted) failed.value = true;
    } finally {
      if (!controller.signal.aborted) loading.value = false;
    }
  }
  watch([range, resolution, mode], load, { immediate: true });
  onUnmounted(() => request?.abort());

  const closePoints = computed(() => history.value?.closePoints ?? []);
  const carryCount = computed(
    () => closePoints.value.filter((point) => point.mt5CarryAt != null).length,
  );
  const hasTickCloses = computed(() => closePoints.value.some((point) => point.fromTicks));
  const distribution = computed(() => history.value?.distribution);
  const hasBand = computed(() => {
    const d = distribution.value;
    return !!(d?.p10 != null && d.p90 != null && Number(d.p10) < Number(d.p90));
  });
  const sessionRows = computed(() =>
    sessions.map((session) => ({
      ...session,
      stats: history.value?.sessionDistribution?.[session.key],
    })),
  );
  const latest = shallowRef<ResearchResponse>();
  const quotePending = ref(true);
  const pageActive = useKeepAliveActive();
  watch(pageActive, (active, _, onCleanup) => {
    if (!active) return;
    const controller = new AbortController();
    let timer: number;
    async function update() {
      try {
        if (!document.hidden) latest.value = await researchLatest('cross-gold', controller.signal);
      } catch {
        if (!controller.signal.aborted) latest.value = undefined;
      } finally {
        if (!controller.signal.aborted) {
          quotePending.value = false;
          timer = window.setTimeout(update, 15_000);
        }
      }
    }
    void update();
    onCleanup(() => {
      controller.abort();
      window.clearTimeout(timer);
    });
  });
  const liveQuote = computed(() => {
    const response = latest.value;
    const data = response?.data;
    if (
      !response ||
      response.stale ||
      !['available', 'provisional'].includes(response.status) ||
      !data ||
      data.quality?.length ||
      !response.receivedAt
    )
      return;
    const at = Date.parse(response.receivedAt);
    const { buySpread: buy, sellSpread: sell } = data;
    if (
      !Number.isFinite(at) ||
      typeof buy !== 'string' ||
      typeof sell !== 'string' ||
      !Number.isFinite(Number(buy)) ||
      !Number.isFinite(Number(sell))
    )
      return;
    return {
      buy,
      sell,
      time: dateTime(at),
      status: response.status === 'provisional' ? '待归档' : '已归档',
    };
  });
  const plotRef = ref<HTMLDivElement>();
  const chart = useECharts(plotRef as Ref<HTMLDivElement>);
  const axis = useSpreadAxisRange(chart.getInstance);
  function focusBand() {
    const d = distribution.value;
    if (d?.p10 == null || d.p90 == null) return;
    axis.setRange([Number(d.p10), Number(d.p90)]);
  }
  chart.echarts.use([MarkAreaComponent, MarkLineComponent]);
  watch(
    history,
    (value) => {
      if (!value || !value.closePoints?.length) return;
      const raw = mode.value === 'raw';
      const data: [string | number, number | '-'][] = [];
      const categories: string[] = [];
      const carried = new Map<number, number>();
      for (const point of closePoints.value) {
        if (point.breakBefore) {
          const gap = raw ? point.at - 1 : `gap-${point.at}`;
          data.push([gap, '-']);
          if (!raw) categories.push(String(gap));
        }
        data.push([raw ? point.at : String(point.at), Number(point.spread)]);
        if (!raw) categories.push(String(point.at));
        if (point.mt5CarryAt != null) carried.set(point.at, point.mt5CarryAt);
      }
      const series: LineSeriesOption = {
        type: 'line',
        name: modeLabel.value,
        data,
        color: '#446a96',
        showSymbol: false,
        connectNulls: false,
        sampling: 'lttb',
        lineStyle: { width: 1.6 },
      };
      const stats = value.distribution;
      if (stats.p50 != null) {
        series.markLine = {
          silent: true,
          symbol: 'none',
          label: { show: false },
          lineStyle: { color: '#917847', type: 'dashed' },
          data: [{ name: '历史中位数', yAxis: Number(stats.p50) }],
        };
      }
      if (hasBand.value) {
        series.markArea = {
          silent: true,
          label: { show: false },
          itemStyle: { color: 'rgba(171, 130, 52, .12)' },
          data: [[{ yAxis: Number(stats.p10) }, { yAxis: Number(stats.p90) }]],
        };
      }
      void chart.setOptions({
        animation: false,
        grid: { left: 62, right: 62, top: 38, bottom: 65 },
        legend: { top: 0 },
        tooltip: {
          trigger: 'axis',
          formatter: (params) => {
            const item = Array.isArray(params) ? params[0] : params;
            if (!Array.isArray(item?.value)) return '';
            const [stamp, spread] = item.value;
            const at = Number(stamp);
            if (!Number.isFinite(at) || spread === '-') return '';
            const mt5At = carried.get(at);
            return `${dateTime(at)}<br/>${modeLabel.value} ${formatQuote(String(spread))} U/oz${
              mt5At === undefined ? '' : `<br/>MT5 休市 · 沿用 ${dateTime(mt5At)} 收盘价`
            }`;
          },
        },
        xAxis: {
          ...(raw
            ? { type: 'time' as const }
            : { type: 'category' as const, data: categories, boundaryGap: false }),
          axisLabel: {
            hideOverlap: true,
            formatter: (stamp: number | string) => {
              const at = Number(stamp);
              if (!Number.isFinite(at)) return '';
              const day = axisDate.format(at);
              return !raw && value.bucketMs <= 3_600_000 ? `${day} ${timeFmt.format(at)}` : day;
            },
          },
          axisPointer: {
            label: {
              formatter: ({ value: at }) =>
                Number.isFinite(Number(at)) ? dateTime(Number(at)) : '',
            },
          },
        },
        yAxis: {
          type: 'value',
          position: 'right',
          axisLabel: { formatter: formatSpreadAxisTick },
          ...axis.options(),
          scale: true,
          splitNumber: 5,
          splitLine: { lineStyle: { opacity: 0.4 } },
        },
        dataZoom: [
          { type: 'inside', xAxisIndex: 0, filterMode: 'none', zoomOnMouseWheel: 'ctrl' },
          {
            type: 'slider',
            xAxisIndex: 0,
            bottom: 10,
            height: 20,
            filterMode: 'none',
            showDataShadow: false,
          },
        ],
        series: [series],
      });
    },
    { flush: 'post' },
  );
</script>

<style scoped lang="less">
  .cross-research {
    display: grid;
    min-width: 0;
    color: var(--strategy-text-1);
    gap: 16px;
  }

  .trend-card,
  .study-card {
    min-width: 0;
    padding: 20px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-panel);
    background: var(--strategy-surface);
  }

  .trend-header,
  .chart-foot,
  .trend-controls,
  .quote-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }

  .trend-controls {
    justify-content: flex-end;
    gap: 8px;
  }

  .quote-row {
    justify-content: flex-start;
    gap: 6px;
    margin-top: 11px;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .quote-row > span {
    padding-right: 5px;
  }

  .quote-row button {
    border-color: var(--strategy-border);
    background: var(--strategy-surface-muted);
  }

  .quote-row button strong {
    margin-left: 4px;
    color: var(--strategy-text-1);
  }

  h3 {
    margin: 0;
    font-size: 17px;
    font-weight: 750;
  }

  p {
    margin: 5px 0 0;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  p span {
    padding: 0 3px;
  }

  .ranges {
    display: flex;
    flex-wrap: wrap;
    padding: 3px;
    gap: 2px;
    border-radius: 9px;
    background: var(--strategy-surface-muted);
  }

  button {
    min-height: 32px;
    padding: 3px 10px;
    border: 1px solid transparent;
    border-radius: 7px;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  button:hover {
    color: var(--strategy-accent-strong);
  }

  button:focus-visible,
  summary:focus-visible {
    outline: 2px solid var(--strategy-accent-strong);
  }

  .ranges button[aria-pressed='true'] {
    border-color: var(--strategy-border);
    background: var(--strategy-surface);
    color: var(--strategy-accent-strong);
    font-weight: 750;
  }

  .plot-frame {
    --spread-axis-top: 38px;
    --spread-axis-bottom: 65px;

    position: relative;
    margin-top: 19px;
  }

  .trend-plot {
    width: 100%;
    height: 380px;
  }

  .plot-empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 250px;
    border: 1px dashed var(--strategy-border);
    border-radius: 12px;
    background: var(--strategy-surface-muted);
    color: var(--strategy-text-2);
    font-size: 13px;
    text-align: center;
    gap: 9px;
  }

  .plot-empty button {
    border-color: var(--strategy-border);
    background: var(--strategy-surface);
    color: var(--strategy-accent-strong);
  }

  .chart-foot {
    justify-content: flex-start;
    margin-top: 6px;
    column-gap: 18px;
    color: var(--strategy-text-2);
    font-size: 12px;
    row-gap: 4px;
  }

  .study-card dl {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
    gap: 12px;
    margin: 12px 0;
  }

  .study-card dt {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .study-card dd {
    margin: 3px 0 0;
    font-size: 20px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  .study-card p {
    max-width: 80ch;
    margin-top: 9px;
    line-height: 1.65;
  }

  .study-card table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }

  .study-card th,
  .study-card td {
    padding: 7px 5px;
    border-bottom: 1px solid var(--strategy-border);
  }

  .study-card th:first-child,
  .study-card caption {
    text-align: left;
  }

  .study-card caption,
  .study-card small {
    color: var(--strategy-text-2);
  }

  .study-card small {
    display: block;
  }

  @media (max-width: 620px) {
    .trend-card,
    .study-card {
      padding: 14px;
    }

    .trend-plot {
      height: 300px;
    }

    .trend-controls {
      justify-content: flex-start;
    }

    .ranges button {
      padding-inline: 7px;
    }
  }
</style>
