<template>
  <section class="cross-research" aria-label="跨所价差研究">
    <article class="trend-card">
      <header class="trend-header">
        <div>
          <h3>跨所价差走势</h3>
          <p>Bybit XAUTUSDT − MT5 XAUUSD <span>·</span> U/oz（USD≈USDT）</p>
        </div>
        <div class="trend-controls">
          <div class="ranges" role="group" aria-label="价差时间范围">
            <button
              v-for="item in windows"
              :key="item.value"
              type="button"
              :aria-pressed="range === item.value"
              @click="range = item.value"
              >{{ item.label }}</button
            >
          </div>
          <ResearchResolutionSelect v-model="resolution" label="跨所价差时间级别" />
        </div>
      </header>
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
      <div class="plot-frame" :aria-busy="loading">
        <div
          ref="plotRef"
          v-show="points.length > 0 || closePoints.length > 0"
          class="trend-plot"
          role="img"
          aria-label="跨所报价与K线收盘价差时间序列"
          @click="selectPlot"
        ></div>
        <div v-if="loading" class="plot-empty" role="status">正在读取价差历史…</div>
        <div v-else-if="failed" class="plot-empty" role="alert">
          <strong>价差历史暂时无法读取</strong>
          <button type="button" @click="load">重试</button>
        </div>
        <div
          v-else-if="history && !points.length && !closePoints.length"
          class="plot-empty"
          role="status"
        >
          <strong>所选范围内没有可核验的双腿价差</strong>
          <span v-if="history.archiveThrough"
            >最近可用观测：{{ dateTime(history.archiveThrough) }}</span
          >
          <button
            v-if="history.archiveThrough && range !== 'all'"
            type="button"
            @click="range = 'all'"
            >查看全部已归档价差</button
          >
        </div>
      </div>
      <footer v-if="points.length" class="chart-foot">
        <span>样本：{{ shortDate(points[0].at) }} – {{ shortDate(lastPoint!.at) }}（UTC+8）</span>
        <span v-if="distribution?.sampleCount">
          {{ distribution.sampleCount }} 个有效样本 · 中位 {{ formatQuote(distribution.p50) }}
          <template v-if="hasBand">
            · P10–P90 {{ formatQuote(distribution.p10) }} 至
            {{ formatQuote(distribution.p90) }}</template
          >
        </span>
        <span
          >{{ intervalLabel }} · 缺口断线<span v-if="hasPartial"> · 空心菱形：部分分钟</span></span
        >
        <span v-if="coverageEndsEarly" class="coverage-gap">所选区间末段无可核验报价</span>
      </footer>
      <footer v-if="closePoints.length" class="chart-foot">
        <span
          >K线收盘价差：{{ shortDate(closePoints[0].at) }} –
          {{ shortDate(closePoints.at(-1)!.at) }}（UTC+8）</span
        >
        <span>同一时点的 XAUTUSDT 与 XAUUSD+ 收盘价之差，仅供行情研究。</span>
        <span v-if="hasTickCloses">早期 MT5 收盘值由历史报价聚合至 5 分钟。</span>
      </footer>
      <div v-if="activePoint" class="quote-row chart-quote" aria-label="图中历史报价">
        <span
          >{{ dateTime(activePoint.at) }} ·
          {{ selectedPoint ? '图中选点' : '最近有效历史点' }}</span
        >
        <template v-if="activePoint.sample !== 'partial_minute_close'">
          <button
            type="button"
            @click="useQuote('buy_spread', activePoint.buySpread, dateTime(activePoint.at))"
          >
            带入买入 {{ formatQuote(activePoint.buySpread) }}
          </button>
          <button
            type="button"
            @click="useQuote('sell_spread', activePoint.sellSpread, dateTime(activePoint.at))"
          >
            带入卖出 {{ formatQuote(activePoint.sellSpread) }}
          </button>
        </template>
        <span v-else>部分分钟，请选择有效报价带入试算</span>
      </div>
    </article>

    <article class="study-card">
      <header>
        <h3>价差统计分析</h3>
        <p v-if="loading">读取统计样本…</p>
        <p v-else-if="distribution?.sampleCount">
          中间价差 · {{ distribution.sampleCount }} 个有效抽样点 · U/oz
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
        <caption>北京时间 · 中间价差（U/oz）</caption>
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
    type CrossSpreadScenario,
    type CrossSpreadWindow,
    type ResearchResolution,
    type ResearchResponse,
  } from '@/api/platform/strategyResearch';
  import CrossSpreadScenarioCalculator from './CrossSpreadScenarioCalculator.vue';
  import ResearchResolutionSelect from '../../shared/ResearchResolutionSelect.vue';

  const windows: { value: CrossSpreadWindow; label: string }[] = [
    { value: '7d', label: '近7日' },
    { value: '30d', label: '近30日' },
    { value: '90d', label: '近90日' },
    { value: '3y', label: '近3年' },
    { value: 'all', label: '全部' },
  ];
  const metrics = [
    { key: 'midSpread', name: '中间价差', color: '#916a29' },
    { key: 'buySpread', name: '买入价差', color: '#286a98' },
    { key: 'sellSpread', name: '卖出价差', color: '#62766a' },
  ] as const;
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
  const formatQuote = (value?: string | null) => (value == null ? '—' : Number(value).toFixed(2));

  const range = ref<CrossSpreadWindow>('30d');
  const resolution = ref<ResearchResolution>('15m');
  const history = shallowRef<CrossSpreadHistory>();
  const loading = ref(false);
  const failed = ref(false);
  type Point = CrossSpreadHistory['points'][number];
  const selectedPoint = shallowRef<Point>();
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
    selectedPoint.value = undefined;
    try {
      const data = await researchCrossSpreadHistory(
        range.value,
        resolution.value,
        controller.signal,
      );
      if (!controller.signal.aborted) history.value = data;
    } catch {
      if (!controller.signal.aborted) failed.value = true;
    } finally {
      if (!controller.signal.aborted) loading.value = false;
    }
  }
  watch([range, resolution], load, { immediate: true });
  onUnmounted(() => request?.abort());

  const points = computed(() => history.value?.points ?? []);
  const closePoints = computed(() => history.value?.closePoints ?? []);
  const hasTickCloses = computed(() => closePoints.value.some((point) => point.fromTicks));
  const lastPoint = computed(() => points.value.at(-1));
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
  const activePoint = computed(
    () =>
      selectedPoint.value ??
      [...points.value].reverse().find((point) => point.sample !== 'partial_minute_close'),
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
  const hasPartial = computed(() => points.value.some((p) => p.sample === 'partial_minute_close'));
  const coverageEndsEarly = computed(
    () =>
      !!lastPoint.value &&
      history.value!.windowEnd - lastPoint.value.at >
        Math.max(86_400_000, history.value!.bucketMs * 2),
  );
  const intervalLabel = computed(() => {
    const minutes = (history.value?.bucketMs ?? 0) / 60_000;
    if (minutes >= 1440) return '每 ' + minutes / 1440 + ' 日取一个观测';
    if (minutes >= 60) return '每 ' + minutes / 60 + ' 小时取一个观测';
    return '每 ' + minutes + ' 分钟取一个观测';
  });

  const plotRef = ref<HTMLDivElement>();
  const chart = useECharts(plotRef as Ref<HTMLDivElement>);
  chart.echarts.use([MarkAreaComponent, MarkLineComponent]);
  function selectPlot(event: MouseEvent) {
    const instance = chart.getInstance();
    const bounds = plotRef.value?.getBoundingClientRect();
    if (!instance || !bounds) return;
    const x = event.clientX - bounds.left;
    const y = event.clientY - bounds.top;
    if (!instance.containPixel({ gridIndex: 0 }, [x, y])) return;
    const [at] = instance.convertFromPixel({ gridIndex: 0 }, [x, y]) as number[];
    const point = points.value.reduce<Point | undefined>(
      (nearest, item) =>
        !nearest || Math.abs(item.at - at) < Math.abs(nearest.at - at) ? item : nearest,
      undefined,
    );
    if (!point) return;
    const column = Number(instance.convertToPixel({ xAxisIndex: 0 }, point.at));
    if (Math.abs(column - x) > 14 || Math.abs(point.at - at) > (history.value?.bucketMs ?? 0))
      return;
    const legend = (instance.getOption().legend as { selected?: Record<string, boolean> }[])?.[0]
      ?.selected;
    if (
      closePoints.value.length &&
      !metrics.some(
        ({ name, key }) =>
          legend?.[name] &&
          Math.abs(Number(instance.convertToPixel({ yAxisIndex: 0 }, Number(point[key]))) - y) < 10,
      )
    )
      return;
    selectedPoint.value = point;
    if (point.sample === 'partial_minute_close') return;
    const sides = metrics
      .slice(1)
      .filter(({ name }) => legend?.[name])
      .map((side) => ({
        ...side,
        distance: Math.abs(
          Number(instance.convertToPixel({ yAxisIndex: 0 }, Number(point[side.key]))) - y,
        ),
      }))
      .sort((left, right) => left.distance - right.distance);
    const side = sides[0];
    if (side && side.distance <= 7 && side.distance !== sides[1]?.distance) {
      useQuote(
        side.key === 'buySpread' ? 'buy_spread' : 'sell_spread',
        point[side.key],
        dateTime(point.at),
      );
    }
  }
  watch(
    history,
    (value) => {
      if (!value || (!value.points.length && !closePoints.value.length)) return;
      const selected = (
        chart.getInstance()?.getOption()?.legend as
          | { selected?: Record<string, boolean> }[]
          | undefined
      )?.[0]?.selected;
      const series = metrics.map<LineSeriesOption>(({ key, name, color }) => {
        const data: { value: [number, number | '-']; symbol?: string; symbolSize?: number }[] = [];
        let previous: number | undefined;
        for (const point of value.points) {
          if (previous !== undefined && point.bucket - previous > value.bucketMs) {
            data.push({ value: [previous + value.bucketMs, '-'] });
          }
          const partial = point.sample === 'partial_minute_close';
          data.push({
            value: [point.at, Number(point[key])],
            symbol: partial ? 'emptyDiamond' : 'circle',
            symbolSize: partial ? 6 : 4,
          });
          previous = point.bucket;
        }
        const series: LineSeriesOption = {
          type: 'line' as const,
          name,
          data,
          color,
          connectNulls: false,
          lineStyle: { width: 1.6 },
          showAllSymbol: true,
        };
        if (key === 'midSpread' && value.distribution.p50 != null) {
          series.markLine = {
            silent: true,
            symbol: 'none',
            label: { show: false },
            lineStyle: { color: '#917847', type: 'dashed', opacity: 0.8 },
            data: [{ name: '历史中位数', yAxis: Number(value.distribution.p50) }],
          };
          if (hasBand.value)
            series.markArea = {
              silent: true,
              label: { show: false },
              itemStyle: { color: 'rgba(171, 130, 52, .12)' },
              data: [
                [
                  { yAxis: Number(value.distribution.p10) },
                  { yAxis: Number(value.distribution.p90) },
                ],
              ],
            };
        }
        return series;
      });
      if (closePoints.value.length) {
        const data: [number, number | '-'][] = [];
        let previous: (typeof closePoints.value)[number] | undefined;
        for (const point of closePoints.value) {
          if (previous && point.bucket - previous.bucket > value.bucketMs) {
            data.push([previous.at + 1, '-']);
          }
          data.push([point.at, Number(point.spread)]);
          previous = point;
        }
        series.push({
          type: 'line',
          name: 'K线收盘价差',
          data,
          color: '#446a96',
          showSymbol: false,
          sampling: 'lttb',
          lineStyle: { type: 'dashed', width: 1.4 },
        });
      }
      void chart.setOptions({
        animation: false,
        grid: { left: 62, right: 25, top: 38, bottom: 65 },
        legend: {
          top: 0,
          selected: selected ?? { 中间价差: true, 买入价差: false, 卖出价差: false },
        },
        tooltip: { trigger: 'axis', valueFormatter: (v) => formatQuote(String(v)) + ' U/oz' },
        xAxis: {
          type: 'time',
          axisLabel: {
            hideOverlap: true,
            formatter: (ms: number) =>
              new Intl.DateTimeFormat('zh-CN', {
                timeZone: 'Asia/Shanghai',
                month: '2-digit',
                day: '2-digit',
              }).format(ms),
          },
          axisPointer: { label: { formatter: ({ value: at }) => dateTime(Number(at)) } },
        },
        yAxis: {
          type: 'value',
          scale: true,
          splitNumber: 5,
          splitLine: { lineStyle: { opacity: 0.4 } },
        },
        dataZoom: [
          { type: 'inside', filterMode: 'none' },
          { type: 'slider', bottom: 10, height: 20, filterMode: 'none', showDataShadow: false },
        ],
        series,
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

  .chart-quote {
    padding-top: 9px;
    border-top: 1px solid var(--strategy-border);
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

  .coverage-gap {
    color: var(--strategy-text-1);
    font-weight: 700;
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
