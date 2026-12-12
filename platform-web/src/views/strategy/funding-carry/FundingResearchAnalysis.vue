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
              ><th scope="col">结算频率</th><th>下次结算（北京时间）</th></tr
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
                reading(row.rate) === null
                  ? '缺失'
                  : indicationFresh(row)
                  ? percent(row.rate, 4)
                  : '已过期'
              }}</td>
              <td>{{ settlementCadence(row) }}</td>
              <td>{{
                indicationFresh(row) && row.nextFundingTime
                  ? formatDate(Number(row.nextFundingTime))
                  : '—'
              }}</td>
            </tr>
            <tr v-if="!filtered.length"><td colspan="6">暂无符合条件的标的</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="funding-research-controls">
      <label
        >研究标的
        <select v-model="selected" aria-label="研究标的">
          <option v-for="symbol in optionSymbols" :key="symbol">{{ symbol }}</option>
        </select></label
      >
    </div>
    <section class="funding-card">
      <header class="card-bar">
        <div
          ><h3>标的价与资费走势</h3><span>{{ selected }}USDT 永续 · Bybit</span></div
        >
        <div class="history-controls">
          <ResearchRangeTabs
            :model-value="trendWindow"
            label="价格和资费范围"
            @update:model-value="selectTrendWindow"
          />
          <ResearchResolutionSelect
            v-model="trendResolution"
            label="标的价与资费时间级别"
            include-eight-hours
          />
          <button
            v-if="settledRows.length"
            type="button"
            class="history-data-toggle"
            :aria-pressed="showSettlements"
            @click="showSettlements = !showSettlements"
            >{{ showSettlements ? '返回图表' : '查看数据' }}</button
          >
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
      <template v-else-if="showSettlements && settledRows.length">
        <div class="funding-market-scroll">
          <table class="funding-data-table" aria-label="已结算资费明细">
            <thead
              ><tr
                ><th scope="col">时间（北京时间）</th><th scope="col">已结算资费</th
                ><th scope="col">结算次数</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="[at, rate, count] in settlementPageRows" :key="at">
                <th scope="row">{{ formatDate(at) }}</th
                ><td>{{ percent(rate, 6) }}</td
                ><td>{{ count }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div
          v-if="settledRows.length > historyPageSize"
          class="history-controls settlement-pagination"
        >
          <button type="button" :disabled="settlementPage === 0" @click="settlementPage--"
            >上一页</button
          >
          <span
            >{{ settlementPage + 1 }} / {{ Math.ceil(settledRows.length / historyPageSize) }}</span
          >
          <button
            type="button"
            :disabled="(settlementPage + 1) * historyPageSize >= settledRows.length"
            @click="settlementPage++"
            >下一页</button
          >
        </div>
      </template>
      <FundingAnalysisChart
        v-else-if="trendSeries.length"
        label="永续收盘价与已结算资费走势"
        unit="已结算资费 (%)"
        secondary-unit="永续收盘价 (USDT)"
        :series="trendSeries"
        :bucket-ms="trend.data?.bucketMs ?? day"
      />
      <p v-else class="funding-empty">所选范围暂无已核验记录。</p>
      <p v-if="!trend.loading && trend.data" class="chart-unit">
        <template v-if="settlementCount"
          >{{ settlementCount }} 笔已结算 · 灰色短线为 0%，无结算记录的时段留空。</template
        >
        <template v-else>所选范围暂无已结算资费记录。</template>
      </p>
    </section>
    <div class="funding-history-grid">
      <section v-for="panel in panels" :key="panel.id" class="funding-card">
        <header class="card-bar"
          ><div
            ><h3>{{ panel.title }}</h3
            ><span>{{ panel.subtitle }}</span></div
          ></header
        >
        <div class="history-controls">
          <ResearchRangeTabs
            :model-value="historyWindows[panel.id]"
            :label="panel.title + '范围'"
            @update:model-value="selectHistoryWindow(panel.id, $event)"
          />
          <ResearchResolutionSelect
            v-model="historyResolutions[panel.id]"
            :label="panel.title + '时间级别'"
            include-eight-hours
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
        <p v-else-if="panel.loading" class="funding-empty" role="status">读取{{ panel.title }}…</p>
        <p v-else-if="!panel.rows.length" class="funding-empty">{{ panel.empty }}</p>
        <FundingAnalysisChart
          v-else-if="historyModes[panel.id] === 'chart'"
          :label="panel.title"
          :unit="panel.unit"
          :series="panel.series"
          :bucket-ms="panel.bucket"
          :spread-scale="panel.id === 'basis'"
          :typical-range="panel.id === 'basis' ? typicalBasisRange : undefined"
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
        <section
          v-if="panel.id === 'basis' && !panel.loading && !panel.error"
          class="basis-statistics"
          aria-label="基差统计分析"
        >
          <header class="card-bar">
            <h4>基差统计分析</h4>
            <span v-if="basisStats.length">{{ basisStats.length }} 个样本 · USDT</span>
          </header>
          <dl v-if="basisStats.length" class="funding-metrics">
            <div v-for="item in basisPercentiles" :key="item.label">
              <dt>{{ item.label }}</dt
              ><dd>{{ formatNumber(String(item.value)) }}</dd>
            </div>
          </dl>
          <p v-else class="funding-empty">所选范围暂无可统计的收盘基差。</p>
        </section>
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
          <ResearchRangeTabs v-model="oiWindow" label="价格与持仓量范围" />
          <ResearchResolutionSelect
            v-model="oiResolution"
            label="价格与持仓量时间级别"
            include-eight-hours
          />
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
    <section class="funding-card">
      <FundingCarryBudget
        :symbol="selected"
        :price="scenarioPrice"
        :spot-verified="spotVerified"
        :indicated-rate="currentRate"
        :interval="interval"
      />
    </section>
  </div>
</template>

<script setup lang="ts">
  import { computed, onUnmounted, reactive, ref, shallowReactive, watch } from 'vue';
  import {
    researchFundingAnalysis,
    type FundingAnalysisView,
    type FundingAnalysisWindow,
    type FundingResearchResolution,
  } from '@/api/platform/strategyResearch';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import FundingAnalysisChart from './components/FundingAnalysisChart.vue';
  import FundingCarryBudget from './components/FundingCarryBudget.vue';
  import ResearchRangeTabs from '../shared/ResearchRangeTabs.vue';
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
  };
  type Basis = {
    bucketMs: number;
    basis: BasisPoint[];
    emptyReason?: string | null;
  };
  type OpenInterest = {
    bucketMs: number;
    price: [number, string][];
    openInterest: [number, string, string | null][];
  };
  type Borrow = { bucketMs: number; borrow: { at: string; rate: string }[] };

  const day = 86_400_000;
  const selected = ref('BTC');
  const group = ref('all');
  const search = ref('');
  const sort = ref('default');
  const trendWindow = ref<FundingAnalysisWindow>('90d');
  const trendResolution = ref<FundingResearchResolution>('15m');
  const showSettlements = ref(false);
  const settlementPage = ref(0);
  let previousTrendResolution: FundingResearchResolution = '15m';
  function selectTrendWindow(window: FundingAnalysisWindow) {
    if (window === trendWindow.value) return;
    if (window === 'all') {
      previousTrendResolution = trendResolution.value;
      trendResolution.value = '1d';
    } else if (trendWindow.value === 'all') {
      trendResolution.value = previousTrendResolution;
    }
    trendWindow.value = window;
  }
  const oiWindow = ref<FundingAnalysisWindow>('90d');
  const oiResolution = ref<FundingResearchResolution>('15m');
  const historyWindows = reactive<Record<'basis' | 'borrow', FundingAnalysisWindow>>({
    basis: '90d',
    borrow: '90d',
  });
  const historyModes = reactive({ basis: 'chart', borrow: 'chart' });
  const historyPageSize = 100;
  const historyPages = reactive({ basis: 0, borrow: 0 });
  const historyResolutions = reactive<Record<'basis' | 'borrow', FundingResearchResolution>>({
    basis: '15m',
    borrow: '15m',
  });
  let previousBasisResolution: FundingResearchResolution = '15m';
  function selectHistoryWindow(panel: 'basis' | 'borrow', window: FundingAnalysisWindow) {
    const previous = historyWindows[panel];
    if (panel === 'basis' && previous !== window) {
      if (window === 'all') {
        previousBasisResolution = historyResolutions.basis;
        historyResolutions.basis = '1d';
      } else if (previous === 'all') {
        historyResolutions.basis = previousBasisResolution;
      }
    }
    historyWindows[panel] = window;
  }
  const active = useKeepAliveActive();
  const now = ref(Date.now());
  watch([selected, () => historyWindows.basis, () => historyResolutions.basis], () => {
    historyPages.basis = 0;
  });
  watch([selected, trendWindow, trendResolution], () => {
    settlementPage.value = 0;
  });
  watch([() => historyWindows.borrow, () => historyResolutions.borrow], () => {
    historyPages.borrow = 0;
  });

  function resource<T>(
    view: FundingAnalysisView,
    request: () => [string, FundingAnalysisWindow, FundingResearchResolution],
  ) {
    const state = shallowReactive({ data: undefined as T | undefined, error: '', loading: false });
    let controller: AbortController | undefined;
    let lastKey = '';
    async function refresh() {
      const params = request();
      if (!active.value) return;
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
      () => (active.value ? request().join(':') : null),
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
  const { state: trend, refresh: refreshTrend } = resource<Trend>('trend', () => [
    selected.value,
    trendWindow.value,
    trendResolution.value,
  ]);
  const { state: basis, refresh: refreshBasis } = resource<Basis>('basis', () => [
    selected.value,
    historyWindows.basis,
    historyResolutions.basis,
  ]);
  const { state: borrow, refresh: refreshBorrow } = resource<Borrow>('borrow', () => [
    'BTC',
    historyWindows.borrow,
    historyResolutions.borrow,
  ]);
  const { state: oi, refresh: refreshOi } = resource<OpenInterest>('oi', () => [
    selected.value,
    oiWindow.value,
    oiResolution.value,
  ]);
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
  function settlementHours(row?: RateRow) {
    const hours = reading(row?.fundingIntervalHours);
    return hours !== null && hours > 0 ? hours : null;
  }
  function settlementCadence(row: RateRow) {
    const hours = settlementHours(row);
    return hours === null ? '缺失' : `每 ${hours} 小时`;
  }
  const interval = computed(() => settlementHours(selectedRow.value));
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
        (row) => reading(row.closeBasis) !== null && row.at >= now.value - 7 * day,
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
      const left = indicationFresh(a) ? reading(a.rate) : null;
      const right = indicationFresh(b) ? reading(b.rate) : null;
      if (left === null || right === null) return Number(left === null) - Number(right === null);
      return sort.value === 'high' ? right - left : left - right;
    });
  });

  type ChartSeries = InstanceType<typeof FundingAnalysisChart>['$props']['series'];
  function point(at: number, value: string | number | null | undefined): [number, number][] {
    const number = reading(value);
    return number === null ? [] : [[at, number]];
  }
  const settledRows = computed(() => (trend.data?.funding ?? []).slice().reverse());
  const settlementCount = computed(() => settledRows.value.reduce((sum, row) => sum + row[2], 0));
  const settlementPageRows = computed(() => {
    const start = settlementPage.value * historyPageSize;
    return settledRows.value.slice(start, start + historyPageSize);
  });
  const trendSeries = computed<ChartSeries>(() => {
    const price = trend.data?.price.flatMap(([at, value]) => point(at, value)) ?? [];
    const funding =
      trend.data?.funding.flatMap(([at, value]) => {
        const rate = reading(value);
        return rate === null ? [] : point(at, rate * 100);
      }) ?? [];
    return [
      { name: '已结算资费', points: funding, bars: true, color: '#22856b' },
      { name: '永续收盘价', points: price, secondary: true, color: '#d09328' },
    ].filter((item) => item.points.length);
  });
  const basisColumns = [{ key: 'closeBasis', name: 'K线收盘基差', color: '#c48a30' }] as const;
  const basisStats = computed(() =>
    (basis.data?.basis ?? [])
      .flatMap((row) => {
        const value = reading(row.closeBasis);
        return value === null ? [] : [value];
      })
      .sort((left, right) => left - right),
  );
  const basisPercentiles = computed(() => {
    const values = basisStats.value;
    if (!values.length) return [];
    return [10, 25, 50, 75, 90].map((percentile) => {
      const index = ((values.length - 1) * percentile) / 100;
      const lower = Math.floor(index);
      const value = values[lower] + (values[Math.ceil(index)] - values[lower]) * (index - lower);
      return {
        label: percentile === 50 ? '中位数' : `${percentile}% 分位`,
        value,
      };
    });
  });
  const typicalBasisRange = computed<[number, number] | undefined>(() => {
    const items = basisPercentiles.value;
    return items.length && items[0].value < items[4].value
      ? [items[0].value, items[4].value]
      : undefined;
  });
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
      empty:
        basis.data?.emptyReason === 'no_spot_history'
          ? '暂无同标的 Bybit 现货历史，无法计算收盘基差。'
          : '所选范围暂无同期现货和永续收盘价。',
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
    return reading(value)?.toLocaleString('zh-CN', { maximumFractionDigits: 8 }) ?? '—';
  }
  function percent(value: string | null | undefined, precision: number) {
    const number = reading(value);
    if (number === null) return '缺失';
    const pct = number * 100;
    const rounded = pct.toFixed(precision);
    return `${pct !== 0 && Number(rounded) === 0 ? pct.toPrecision(2) : rounded}%`;
  }
  function reading(value: string | number | null | undefined): number | null {
    if (value == null || (typeof value === 'string' && !value.trim())) return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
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
