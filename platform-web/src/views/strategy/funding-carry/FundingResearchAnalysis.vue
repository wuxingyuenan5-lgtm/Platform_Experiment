<template>
  <div class="funding-research" data-testid="funding-research">
    <section class="funding-card">
      <header class="card-bar">
        <div><h3>资金费率</h3><span>Bybit · 当前指示</span></div>
        <span v-if="boardTime" class="chart-unit">更新于 {{ formatDate(boardTime) }}</span>
      </header>
      <div class="market-filters">
        <div class="funding-segment" aria-label="标的分类">
          <button type="button" :aria-pressed="group === 'all'" @click="group = 'all'">全部</button>
          <button
            v-for="item in board.data?.groups ?? []"
            :key="item.id"
            type="button"
            :aria-pressed="item.id === group"
            @click="group = item.id"
            >{{ item.label }}</button
          >
        </div>
        <input v-model="search" aria-label="搜索资费标的" placeholder="搜索标的" />
        <select v-model="sort" aria-label="排序">
          <option value="default">分类顺序</option
          ><option value="high">资费从高到低</option>
          <option value="low">资费从低到高</option>
        </select>
      </div>
      <p v-if="board.error" class="funding-empty" role="alert"
        >{{ board.error }} <button type="button" @click="refreshBoard">重试</button></p
      >
      <p v-else-if="board.loading && !board.data" class="funding-empty" role="status"
        >读取资金费率…</p
      >
      <div v-else class="funding-market-scroll">
        <table class="funding-data-table">
          <thead
            ><tr
              ><th>标的</th><th>分类</th><th>永续标记价（USDT）</th><th>指示费率</th
              ><th>下次结算</th></tr
            ></thead
          >
          <tbody>
            <tr
              v-for="row in filtered"
              :key="row.symbol"
              :class="{ 'row-current': selected === row.symbol }"
              @click="selected = row.symbol"
            >
              <th scope="row"
                ><button
                  type="button"
                  :aria-pressed="selected === row.symbol"
                  @click="selected = row.symbol"
                  >{{ row.symbol }} <small>/ USDT</small></button
                ></th
              >
              <td>{{ row.category }}</td>
              <td>{{ indicationFresh(row) ? formatNumber(row.markPrice) : '—' }}</td>
              <td :class="rateClass(indicationFresh(row) ? row.rate : null)">{{
                indicationFresh(row) ? percent(row.rate, 4) : '—'
              }}</td>
              <td>{{
                indicationFresh(row) && row.nextFundingTime
                  ? formatDate(Number(row.nextFundingTime))
                  : '—'
              }}</td>
            </tr>
            <tr v-if="!filtered.length"><td colspan="5">暂无符合条件的标的</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <nav class="funding-research-tabs" aria-label="资费研究维度">
      <button type="button" :aria-pressed="tab === 'carry'" @click="tab = 'carry'"
        >资费与收益</button
      >
      <button type="button" :aria-pressed="tab === 'basis'" @click="tab = 'basis'"
        >基差与拥挤</button
      >
      <label
        >研究标的
        <select v-model="selected" aria-label="研究标的">
          <option v-for="symbol in optionSymbols" :key="symbol">{{ symbol }}</option>
        </select></label
      >
    </nav>
    <template v-if="tab === 'carry'">
      <section class="funding-card">
        <header class="card-bar">
          <div
            ><h3>标的价与资费走势</h3><span>{{ selected }}USDT 永续 · Bybit</span></div
          >
          <div class="history-controls">
            <div class="funding-segment" aria-label="价格和资费范围">
              <button
                v-for="range in ranges"
                :key="range.id"
                type="button"
                :aria-pressed="trendWindow === range.id"
                @click="trendWindow = range.id"
                >{{ range.label }}</button
              >
            </div>
            <ResearchResolutionSelect v-model="trendResolution" label="标的价与资费时间级别" />
          </div>
        </header>
        <dl class="funding-metrics">
          <div
            ><dt>30日累计已结算</dt><dd>{{ percent(trend.data?.stats.total, 4) }}</dd></div
          >
          <div
            ><dt>连续正资费</dt
            ><dd>{{
              trend.data?.stats.streak == null ? '—' : `${trend.data.stats.streak} 期`
            }}</dd></div
          >
          <div
            ><dt>最高 10% 周期占正资费收入</dt
            ><dd>{{ percent(trend.data?.stats.concentration, 1) }}</dd></div
          >
        </dl>
        <p v-if="trend.error" class="funding-empty" role="alert"
          >{{ trend.error }} <button type="button" @click="refreshTrend">重试</button></p
        >
        <p v-else-if="trend.loading" class="funding-empty" role="status">读取价格和资费…</p>
        <FundingAnalysisChart
          v-else-if="trendSeries.length"
          label="永续收盘价与已结算资费走势"
          unit="已结算资费 (%)"
          secondary-unit="永续收盘价 (USDT)"
          :series="trendSeries"
          :bucket-ms="trend.data?.bucketMs ?? day"
        />
        <p v-else class="funding-empty">所选范围暂无已核验记录。</p>
        <p v-if="trendSeries.length" class="chart-unit"
          >资费柱为区间已结算费率之和。价格按可用 K 线收盘显示，细级别覆盖随标的和历史区间而异。</p
        >
      </section>
      <section class="funding-card">
        <FundingCarryBudget
          :symbol="selected"
          :price="scenarioPrice"
          :spot-verified="spotVerified"
          :indicated-rate="currentRate"
          :interval="interval"
        />
      </section>
    </template>

    <template v-else>
      <div class="funding-history-grid">
        <section v-for="panel in panels" :key="panel.id" class="funding-card">
          <header class="card-bar"
            ><div
              ><h3>{{ panel.title }}</h3
              ><span>{{ panel.subtitle }}</span></div
            ></header
          >
          <div class="history-controls">
            <div class="funding-segment" :aria-label="panel.title + '范围'">
              <button
                v-for="range in ranges"
                :key="range.id"
                type="button"
                :aria-pressed="historyWindows[panel.id] === range.id"
                @click="historyWindows[panel.id] = range.id"
                >{{ range.label }}</button
              >
            </div>
            <ResearchResolutionSelect
              v-model="historyResolutions[panel.id]"
              :label="panel.title + '时间级别'"
            />
            <div class="funding-segment" :aria-label="panel.title + '展示方式'">
              <button
                type="button"
                :aria-pressed="historyModes[panel.id] === 'chart'"
                @click="historyModes[panel.id] = 'chart'"
                >曲线</button
              >
              <button
                type="button"
                :aria-pressed="historyModes[panel.id] === 'table'"
                @click="historyModes[panel.id] = 'table'"
                >明细</button
              >
            </div>
          </div>
          <p v-if="panel.error" class="funding-empty" role="alert"
            >{{ panel.error }} <button type="button" @click="panel.retry">重试</button></p
          >
          <p v-else-if="panel.loading" class="funding-empty" role="status"
            >读取{{ panel.title }}…</p
          >
          <p v-else-if="!panel.rows.length" class="funding-empty">{{ panel.empty }}</p>
          <FundingAnalysisChart
            v-else-if="historyModes[panel.id] === 'chart'"
            :label="panel.title"
            :unit="panel.unit"
            :series="panel.series"
            :bucket-ms="panel.bucket"
          />
          <div v-else class="table-scroll">
            <table class="funding-data-table">
              <thead
                ><tr
                  ><th>时间</th
                  ><th v-for="heading in panel.columns" :key="heading">{{ heading }}</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="row in historyPageRows(panel)" :key="row.at">
                  <td>{{ formatDate(row.at) }}</td
                  ><td v-for="(value, i) in row.values" :key="i">{{
                    panel.id === 'borrow' ? percent(value, 8) : formatNumber(value)
                  }}</td>
                </tr></tbody
              >
            </table>
          </div>
          <footer
            v-if="historyModes[panel.id] === 'table' && panel.rows.length > historyPageSize"
            class="history-controls history-pager"
          >
            <button
              type="button"
              :disabled="historyPages[panel.id] === 0"
              @click="historyPages[panel.id]--"
              >上一页</button
            >
            <span
              >{{ historyPages[panel.id] + 1 }} /
              {{ Math.ceil(panel.rows.length / historyPageSize) }}</span
            >
            <button
              type="button"
              :disabled="(historyPages[panel.id] + 1) * historyPageSize >= panel.rows.length"
              @click="historyPages[panel.id]++"
              >下一页</button
            >
          </footer>
        </section>
      </div>
      <section class="funding-card">
        <header class="card-bar">
          <div
            ><h3>价格与持仓量</h3><span>{{ selected }}USDT 永续 · Bybit</span></div
          >
          <div class="history-controls">
            <div class="funding-segment" aria-label="价格与持仓量范围">
              <button
                v-for="range in ranges"
                :key="range.id"
                type="button"
                :aria-pressed="oiWindow === range.id"
                @click="oiWindow = range.id"
                >{{ range.label }}</button
              >
            </div>
            <ResearchResolutionSelect v-model="oiResolution" label="价格与持仓量时间级别" />
          </div>
        </header>
        <p v-if="oi.error" class="funding-empty" role="alert"
          >{{ oi.error }} <button type="button" @click="refreshOi">重试</button></p
        >
        <p v-else-if="oi.loading" class="funding-empty" role="status">读取价格与持仓量…</p>
        <FundingAnalysisChart
          v-else-if="oiSeries.length"
          label="价格、OI 数量与估算名义 OI"
          unit="起点 = 100"
          :series="oiSeries"
          :bucket-ms="oi.data?.bucketMs ?? day"
        />
        <p v-else class="funding-empty">所选范围暂无价格与持仓量观测。</p>
        <p v-if="oiSeries.length" class="chart-unit"
          >永续价格按所选级别显示。持仓量使用原生每日观测，名义持仓量按匹配时点的永续收盘价估算。</p
        >
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
  import { computed, onUnmounted, reactive, ref, shallowReactive, watch } from 'vue';
  import {
    researchFundingAnalysis,
    type FundingAnalysisView,
    type FundingAnalysisWindow,
    type ResearchResolution,
  } from '@/api/platform/strategyResearch';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import FundingAnalysisChart from './components/FundingAnalysisChart.vue';
  import FundingCarryBudget from './components/FundingCarryBudget.vue';
  import ResearchResolutionSelect from '../shared/ResearchResolutionSelect.vue';

  type RateRow = {
    symbol: string;
    rate: string | null;
    observedAt: string | null;
    nextFundingTime: string | null;
    markPrice: string | null;
    fundingIntervalHours: number | string | null;
  };
  type Board = { groups: { id: string; label: string; symbols: RateRow[] }[] };
  type Trend = {
    price: [number, string][];
    funding: [number, string, number][];
    latestPrice: string | null;
    latestPriceAt: number | null;
    bucketMs: number;
    stats: {
      count: number;
      total: string | null;
      streak: number | null;
      concentration: string | null;
    };
  };
  type BasisPoint = {
    at: number;
    closeBasis?: string;
    midSpread?: string;
    buySpread?: string;
    sellSpread?: string;
    spotIndex?: string;
    perpIndex?: string;
  };
  type Basis = {
    bucketMs: number;
    basis: BasisPoint[];
  };
  type OpenInterest = {
    bucketMs: number;
    price: [number, string][];
    openInterest: [number, string, string | null][];
  };
  type Borrow = { bucketMs: number; borrow: { at: string; rate: string }[] };

  const ranges: { id: FundingAnalysisWindow; label: string }[] = [
    { id: '7d', label: '近7日' },
    { id: '30d', label: '近30日' },
    { id: '90d', label: '近90日' },
    { id: '3y', label: '近3年' },
    { id: 'all', label: '全部' },
  ];
  const day = 86_400_000;
  const selected = ref('BTC');
  const group = ref('all');
  const search = ref('');
  const sort = ref('default');
  const tab = ref<'carry' | 'basis'>('carry');
  const trendWindow = ref<FundingAnalysisWindow>('30d');
  const trendResolution = ref<ResearchResolution>('15m');
  const oiWindow = ref<FundingAnalysisWindow>('30d');
  const oiResolution = ref<ResearchResolution>('15m');
  const historyWindows = reactive<Record<'basis' | 'borrow', FundingAnalysisWindow>>({
    basis: '30d',
    borrow: '30d',
  });
  const historyModes = reactive({ basis: 'chart', borrow: 'chart' });
  const historyPageSize = 100;
  const historyPages = reactive({ basis: 0, borrow: 0 });
  const historyResolutions = reactive<Record<'basis' | 'borrow', ResearchResolution>>({
    basis: '15m',
    borrow: '15m',
  });
  const active = useKeepAliveActive();
  const now = ref(Date.now());
  watch([selected, () => historyWindows.basis, () => historyResolutions.basis], () => {
    historyPages.basis = 0;
  });
  watch([() => historyWindows.borrow, () => historyResolutions.borrow], () => {
    historyPages.borrow = 0;
  });

  function resource<T>(
    view: FundingAnalysisView,
    request: () => [string, FundingAnalysisWindow, ResearchResolution] | null,
  ) {
    const state = shallowReactive({ data: undefined as T | undefined, error: '', loading: false });
    let controller: AbortController | undefined;
    let lastKey = '';
    async function refresh() {
      const params = request();
      if (!params || !active.value) return;
      controller?.abort();
      const current = new AbortController();
      controller = current;
      const key = params.join(':');
      if (key !== lastKey) state.data = undefined;
      lastKey = key;
      state.error = '';
      state.loading = true;
      try {
        const response = await researchFundingAnalysis(view, ...params, current.signal);
        if (!current.signal.aborted) state.data = response.data as typeof state.data;
      } catch {
        if (!current.signal.aborted) state.error = '行情暂不可用。';
      } finally {
        if (!current.signal.aborted) state.loading = false;
      }
    }
    watch(
      () => (active.value ? request()?.join(':') : null),
      (key) => {
        if (key) void refresh();
        else {
          controller?.abort();
          state.loading = false;
        }
      },
      { immediate: true },
    );
    onUnmounted(() => controller?.abort());
    return { state, refresh };
  }
  const { state: board, refresh: refreshBoard } = resource<Board>('board', () => [
    'BTC',
    '30d',
    '15m',
  ]);
  const { state: trend, refresh: refreshTrend } = resource<Trend>('trend', () =>
    tab.value === 'carry' ? [selected.value, trendWindow.value, trendResolution.value] : null,
  );
  const { state: basis, refresh: refreshBasis } = resource<Basis>('basis', () => [
    selected.value,
    historyWindows.basis,
    historyResolutions.basis,
  ]);
  const { state: borrow, refresh: refreshBorrow } = resource<Borrow>('borrow', () =>
    tab.value === 'basis' ? ['BTC', historyWindows.borrow, historyResolutions.borrow] : null,
  );
  const { state: oi, refresh: refreshOi } = resource<OpenInterest>('oi', () =>
    tab.value === 'basis' ? [selected.value, oiWindow.value, oiResolution.value] : null,
  );
  const timer = window.setInterval(() => {
    now.value = Date.now();
    if (!document.hidden && active.value) void refreshBoard();
  }, 60_000);
  onUnmounted(() => window.clearInterval(timer));

  const allRows = computed(() =>
    (board.data?.groups ?? []).flatMap((item) =>
      item.symbols.map((row) => ({ ...row, category: item.label, group: item.id })),
    ),
  );
  const optionSymbols = computed(() =>
    allRows.value.length ? allRows.value.map((row) => row.symbol) : [selected.value],
  );
  const selectedRow = computed(() => allRows.value.find((row) => row.symbol === selected.value));
  function indicationFresh(row: RateRow) {
    return (
      !!row.observedAt &&
      now.value - Date.parse(row.observedAt) <= 5 * 60_000 &&
      Number(row.nextFundingTime) > now.value
    );
  }
  const boardTime = computed(() =>
    allRows.value
      .map((row) => row.observedAt ?? '')
      .sort()
      .at(-1),
  );
  const currentRate = computed(() =>
    selectedRow.value && indicationFresh(selectedRow.value) ? selectedRow.value.rate : null,
  );
  const interval = computed(() => {
    const hours = Number(selectedRow.value?.fundingIntervalHours);
    return Number.isFinite(hours) && hours > 0 ? hours : null;
  });
  const scenarioPrice = computed(() =>
    selectedRow.value && indicationFresh(selectedRow.value) && selectedRow.value.markPrice
      ? selectedRow.value.markPrice
      : (trend.data?.latestPriceAt ?? 0) >= now.value - day
      ? trend.data?.latestPrice
      : null,
  );
  const spotVerified = computed(
    () =>
      basis.data?.basis.some(
        (row) => row.closeBasis !== undefined && row.at >= now.value - 7 * day,
      ) ?? false,
  );
  const filtered = computed(() => {
    const query = search.value.trim().toUpperCase();
    const rows = allRows.value.filter(
      (row) =>
        (group.value === 'all' || row.group === group.value) &&
        (row.symbol + 'USDT').includes(query),
    );
    if (sort.value === 'default') return rows;
    return rows.sort((a, b) => {
      const left = indicationFresh(a) && a.rate !== null ? Number(a.rate) : null;
      const right = indicationFresh(b) && b.rate !== null ? Number(b.rate) : null;
      if (left === null || right === null) return Number(left === null) - Number(right === null);
      return sort.value === 'high' ? right - left : left - right;
    });
  });

  type ChartSeries = InstanceType<typeof FundingAnalysisChart>['$props']['series'];
  function point(at: number, value: string | number | null | undefined): [number, number][] {
    if (value == null || !Number.isFinite(Number(value))) return [];
    return [[at, Number(value)]];
  }
  const trendSeries = computed<ChartSeries>(() => {
    const price = trend.data?.price.flatMap(([at, value]) => point(at, value)) ?? [];
    const funding =
      trend.data?.funding.flatMap(([at, value]) => point(at, Number(value) * 100)) ?? [];
    return [
      { name: '已结算资费', points: funding, bars: true, color: '#22856b' },
      { name: '永续收盘价', points: price, secondary: true, color: '#d09328' },
    ].filter((item) => item.points.length);
  });
  const basisColumns = [
    { key: 'closeBasis', name: 'K线收盘基差', color: '#c48a30' },
    { key: 'midSpread', name: '报价中间基差', color: '#376f9c' },
    { key: 'buySpread', name: '买基差', color: '#217e66' },
    { key: 'sellSpread', name: '卖基差', color: '#b85575' },
    { key: 'spotIndex', name: '现货－指数', color: '#7162a7' },
    { key: 'perpIndex', name: '永续－指数', color: '#8a98a7' },
  ] as const;
  const basisSeries = computed<ChartSeries>(() =>
    basisColumns
      .map((item) => ({
        name: item.name,
        color: item.color,
        points: basis.data?.basis.flatMap((row) => point(row.at, row[item.key])) ?? [],
      }))
      .filter((item) => item.points.length),
  );
  const borrowSeries = computed<ChartSeries>(() => [
    {
      name: '小时借贷费率',
      color: '#376f9c',
      bucketMs: Math.max(3_600_000, borrow.data?.bucketMs ?? 0),
      points:
        borrow.data?.borrow.flatMap((row) => point(Date.parse(row.at), Number(row.rate) * 100)) ??
        [],
    },
  ]);
  const oiSeries = computed<ChartSeries>(() => {
    const rows = oi.data?.openInterest ?? [];
    const prices = oi.data?.price ?? [];
    const first = rows.find(
      ([, size, price]) => Number(size) > 0 && price !== null && Number(price) > 0,
    );
    const size = Number(first?.[1] ?? rows.find(([, value]) => Number(value) > 0)?.[1]);
    const price = Number(first?.[2] ?? prices[0]?.[1]);
    return [
      {
        name: '永续收盘价',
        color: '#d09328',
        points: prices.flatMap(([at, value]) => point(at, (Number(value) / price) * 100)),
      },
      {
        name: '持仓量',
        color: '#376f9c',
        bucketMs: day,
        points: rows.flatMap(([at, value]) => point(at, (Number(value) / size) * 100)),
      },
      {
        name: '估算名义持仓量',
        color: '#217e66',
        bucketMs: day,
        points: rows.flatMap(([at, quantity, value]) =>
          !first || value == null
            ? []
            : point(at, ((Number(quantity) * Number(value)) / (size * price)) * 100),
        ),
      },
    ].filter((item) => item.points.length);
  });
  const panels = computed(() => [
    {
      id: 'basis' as const,
      title: '资费基差',
      subtitle: `${selected.value} · 现货 − 永续`,
      unit: 'USDT',
      bucket: basis.data?.bucketMs ?? day,
      rows: (basis.data?.basis ?? [])
        .map((row) => ({
          at: row.at,
          values: basisColumns.map(({ key }) => row[key]),
        }))
        .reverse(),
      columns: basisColumns.map((item) => item.name),
      series: basisSeries.value,
      error: basis.error,
      loading: basis.loading,
      retry: refreshBasis,
      empty: '所选范围暂无同标的配对价格或有效报价。',
    },
    {
      id: 'borrow' as const,
      title: '借贷费率',
      subtitle: 'Bybit · USDT · VIP 0',
      unit: '% / 小时',
      bucket: borrow.data?.bucketMs ?? day,
      rows: (borrow.data?.borrow ?? [])
        .map((row) => ({ at: row.at, values: [row.rate] }))
        .reverse(),
      columns: ['小时利率'],
      series: borrowSeries.value,
      error: borrow.error,
      loading: borrow.loading,
      retry: refreshBorrow,
      empty: '所选范围暂无公开借贷费率观测。',
    },
  ]);

  function historyPageRows(panel: (typeof panels.value)[number]) {
    const start = historyPages[panel.id] * historyPageSize;
    return panel.rows.slice(start, start + historyPageSize);
  }

  function formatDate(value: string | number) {
    return new Date(value).toLocaleString('zh-CN', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  }
  function formatNumber(value?: string | null) {
    return value == null
      ? '—'
      : Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 8 });
  }
  function percent(value: string | null | undefined, precision: number) {
    return value == null ? '—' : `${(Number(value) * 100).toFixed(precision)}%`;
  }
  function rateClass(value: string | null) {
    return value === null
      ? ''
      : Number(value) > 0
      ? 'positive'
      : Number(value) < 0
      ? 'negative'
      : '';
  }
</script>

<style lang="less" src="./fundingResearch.less"></style>
