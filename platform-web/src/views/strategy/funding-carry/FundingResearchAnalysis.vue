<template>
  <div
    class="funding-research"
    :data-testid="basisOnly ? 'funding-execution-basis' : 'funding-research'"
  >
    <section v-if="!basisOnly" class="funding-card">
      <header class="card-bar">
        <div><h3>资金费率</h3><span>Bybit</span></div>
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
              ><th>标的</th><th>分类</th><th>永续标记价（USDT）</th><th>预测费率</th
              ><th scope="col">结算频率</th><th>下次结算（北京时间）</th><th>上笔资费</th
              ><th>7日累计资费</th><th>30日累计资费</th><th>90日累计资费</th></tr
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
              <td
                :class="rateClass(row.lastSettledRate)"
                :title="row.lastSettledAt ? formatDate(row.lastSettledAt) : undefined"
                >{{ percent(row.lastSettledRate, 4) }}</td
              >
              <td :class="rateClass(row.total7d)">{{ percent(row.total7d, 4) }}</td>
              <td :class="rateClass(row.total30d)">{{ percent(row.total30d, 4) }}</td>
              <td :class="rateClass(row.total90d)">{{ percent(row.total90d, 4) }}</td>
            </tr>
            <tr v-if="!filtered.length"><td colspan="10">暂无符合条件的标的</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="funding-card">
      <header class="card-bar">
        <div>
          <h3>{{ basisOnly ? '资费基差' : '标的走势' }}</h3>
          <span v-if="basisOnly"
            >{{ basisSymbol ? basisSymbol + ' · Bybit' : 'Bybit' }} · 现货收盘价 − 永续收盘价</span
          >
        </div>
        <div class="history-controls">
          <label class="research-symbol"
            >研究标的
            <select v-model="selected" aria-label="研究标的">
              <option v-for="symbol in optionSymbols" :key="symbol">{{ symbol }}</option>
            </select></label
          >
          <ResearchRangeTabs
            :model-value="trendWindow"
            :label="basisOnly ? '资费基差时间范围' : '标的走势范围'"
            @update:model-value="selectTrendWindow"
          />
          <ResearchResolutionSelect
            v-model="trendResolution"
            :label="basisOnly ? '资费基差时间级别' : '标的走势时间级别'"
            include-eight-hours
          />
          <FundingBasisIndicator
            v-if="basisOnly && basisSymbol && basisSeries.length"
            v-model="basisBollinger"
          />
          <button
            v-if="!basisOnly && settledRows.length"
            type="button"
            class="history-data-toggle"
            :aria-pressed="showSettlements"
            @click="showSettlements = !showSettlements"
            >{{ showSettlements ? '收起数据' : '查看数据' }}</button
          >
        </div>
      </header>
      <template v-if="basisOnly">
        <p v-if="!basisSymbol" class="funding-empty" role="status">选择执行标的后显示资费基差。</p>
        <p v-else-if="basis.loading" class="funding-empty" role="status">正在读取资费基差…</p>
        <p v-else-if="!basis.error && !basisSeries.length" class="funding-empty">{{
          basisEmpty
        }}</p>
      </template>
      <template v-else>
        <p v-if="trend.error" class="funding-empty" role="alert"
          >{{ trend.error }} <button type="button" @click="refreshTrend">重试</button></p
        >
        <p v-else-if="trend.loading" class="funding-empty" role="status">读取价格和资费…</p>
        <p v-else-if="!trendSeries.length" class="funding-empty">所选范围暂无价格和资费记录。</p>
      </template>
      <FundingAnalysisChart
        v-if="
          basisOnly
            ? basisSymbol && basisSeries.length
            : basisSeries.length || trendSeries.length || oiSeries.length
        "
        :label="basisOnly ? '资费基差历史' : '标的走势三联图'"
        :unit="basisOnly ? 'USDT' : '已结算资费 (%)'"
        :secondary-unit="basisOnly ? undefined : '永续收盘价 (USDT)'"
        :basis-rate-reference="basisOnly ? basisRateReference : undefined"
        :series="basisOnly ? basisSeries : trendSeries"
        :bollinger="basisOnly ? basisBollinger : undefined"
        :lower-panels="basisOnly ? [] : lowerPanels"
        :bucket-ms="trend.data?.bucketMs ?? basis.data?.bucketMs ?? day"
      >
        <template #panel-controls="{ index }">
          <FundingBasisIndicator
            v-if="index === 0 && basisSeries.length"
            v-model="basisBollinger"
          />
        </template>
      </FundingAnalysisChart>
      <template v-else-if="!basisOnly">
        <h4>资费基差</h4>
        <h4>持仓量</h4>
      </template>
      <p v-if="basis.error && (!basisOnly || basisSymbol)" class="funding-empty" role="alert">
        {{ basis.error }} <button type="button" @click="refreshBasis">重试</button></p
      >
      <p v-if="!basisOnly && !trend.loading && trend.data" class="chart-unit"
        >已结算资费只在结算时刻显示，灰色短线为 0%。价格和基差使用实际收盘时间。</p
      >
      <template v-if="!basisOnly && showSettlements && settledRows.length">
        <div class="funding-market-scroll">
          <table class="funding-data-table" aria-label="已结算资费明细">
            <thead
              ><tr><th scope="col">时间（北京时间）</th><th scope="col">已结算资费</th></tr></thead
            >
            <tbody>
              <tr v-for="[at, rate] in settlementPageRows" :key="at">
                <th scope="row">{{ formatDate(at, true) }}</th
                ><td>{{ percent(rate, 6) }}</td>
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
    </section>
    <FundingHistoryStatistics
      v-if="!basisOnly"
      :symbol="selected"
      :window-label="windowLabel"
      :settlements="trend.data?.settlementPoints ?? []"
      :basis="basisSeries[0]?.points ?? []"
      :settlement-loading="trend.loading"
      :basis-loading="basis.loading"
      :settlement-unavailable="!!trend.error"
      :basis-unavailable="!!basis.error"
    />
    <section v-if="!basisOnly" ref="historySection" class="funding-card">
      <header class="card-bar">
        <div><h3>借贷费率</h3><span>Bybit · USDT · VIP 0</span></div>
      </header>
      <div class="history-controls">
        <ResearchRangeTabs v-model="borrowWindow" label="借贷费率范围" />
        <ResearchResolutionSelect
          v-model="borrowResolution"
          label="借贷费率时间级别"
          include-eight-hours
        />
        <div class="funding-segment" aria-label="借贷费率展示方式">
          <button
            type="button"
            :aria-pressed="!showBorrowDetails"
            @click="showBorrowDetails = false"
            >曲线</button
          >
          <button type="button" :aria-pressed="showBorrowDetails" @click="showBorrowDetails = true"
            >明细</button
          >
        </div>
      </div>
      <dl v-if="borrow.data?.totals" class="funding-metrics borrow-metrics">
        <div v-for="days in ['7d', '30d', '90d'] as const" :key="days">
          <dt>近{{ days.slice(0, -1) }}日累计</dt>
          <dd>{{ percent(borrow.data.totals[days].total, 5) }}</dd>
          <small
            >已观测 {{ borrow.data.totals[days].observedHours }} /
            {{ borrow.data.totals[days].expectedHours }} 小时</small
          >
        </div>
      </dl>
      <p v-if="borrow.error" class="funding-empty" role="alert"
        >{{ borrow.error }} <button type="button" @click="refreshBorrow">重试</button></p
      >
      <p
        v-else-if="!historyReady || borrow.loading"
        class="funding-empty deferred-chart"
        role="status"
        >读取借贷费率…</p
      >
      <p v-else-if="!borrowRows.length" class="funding-empty">所选范围暂无公开借贷费率观测。</p>
      <FundingAnalysisChart
        v-else-if="!showBorrowDetails"
        label="借贷费率"
        unit="% / 小时"
        :series="borrowSeries"
        :bucket-ms="borrow.data?.bucketMs ?? day"
      />
      <template v-else>
        <div class="table-scroll">
          <table class="funding-data-table">
            <thead
              ><tr><th scope="col">时间（北京时间）</th><th scope="col">小时利率</th></tr></thead
            >
            <tbody>
              <tr v-for="row in borrowPageRows" :key="row.at">
                <td>{{ formatDate(row.at) }}</td
                ><td>{{ percent(row.rate, 8) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer v-if="borrowRows.length > historyPageSize" class="history-controls history-pager">
          <button type="button" :disabled="borrowPage === 0" @click="borrowPage--">上一页</button>
          <span>{{ borrowPage + 1 }} / {{ Math.ceil(borrowRows.length / historyPageSize) }}</span>
          <button
            type="button"
            :disabled="(borrowPage + 1) * historyPageSize >= borrowRows.length"
            @click="borrowPage++"
            >下一页</button
          >
        </footer>
      </template>
    </section>
    <section v-if="!basisOnly" class="funding-card">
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
  import { computed, onUnmounted, ref, shallowReactive, shallowRef, watch } from 'vue';
  import { useIntersectionObserver } from '@vueuse/core';
  import { isAxiosError } from 'axios';
  import {
    researchFundingAnalysis,
    type FundingAnalysisView,
    type FundingAnalysisWindow,
    type FundingResearchResolution,
  } from '@/api/platform/strategyResearch';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';
  import FundingAnalysisChart from './components/FundingAnalysisChart.vue';
  import FundingBasisIndicator from './components/FundingBasisIndicator.vue';
  import FundingHistoryStatistics from './components/FundingHistoryStatistics.vue';
  import FundingCarryBudget from './components/FundingCarryBudget.vue';
  import ResearchRangeTabs from '../shared/ResearchRangeTabs.vue';
  import ResearchResolutionSelect from '../shared/ResearchResolutionSelect.vue';

  const props = defineProps<{ basisOnly?: boolean; basisSymbol?: string }>();

  type RateRow = {
    symbol: string;
    rate: string | null;
    observedAt: string | null;
    nextFundingTime: string | null;
    markPrice: string | null;
    fundingIntervalHours: number | string | null;
    lastSettledAt: number | null;
    lastSettledRate: string | null;
    total7d: string | null;
    total30d: string | null;
    total90d: string | null;
  };
  type Board = { groups: { id: string; label: string; symbols: RateRow[] }[] };
  type Trend = {
    price: [number, string][];
    settlementPoints: [number, string][];
    openInterest: [number, string][];
    latestPrice: string | null;
    latestPriceAt: number | null;
    bucketMs: number;
  };
  type BasisPoint = {
    at: number;
    closeBasis?: string;
  };
  type Basis = {
    bucketMs: number;
    basis: BasisPoint[];
    referenceSpotClose?: string | null;
    emptyReason?: string | null;
  };
  type BorrowTotal = { total: string | null; observedHours: number; expectedHours: number };
  type Borrow = {
    bucketMs: number;
    borrow: { at: string; rate: string }[];
    totals: Record<'7d' | '30d' | '90d', BorrowTotal>;
  };

  const day = 86_400_000;
  const selected = ref('BTC');
  const group = ref('all');
  const search = ref('');
  const sort = ref('default');
  const trendWindow = ref<FundingAnalysisWindow>('30d');
  const trendResolution = ref<FundingResearchResolution>('1h');
  const showSettlements = ref(false);
  const settlementPage = ref(0);
  let previousTrendResolution = trendResolution.value;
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
  const borrowWindow = ref<FundingAnalysisWindow>('90d');
  const borrowResolution = ref<FundingResearchResolution>('15m');
  const showBorrowDetails = ref(false);
  const historyPageSize = 100;
  const borrowPage = ref(0);
  const active = useKeepAliveActive();
  const historySection = ref<HTMLElement>();
  const historyReady = ref(typeof IntersectionObserver === 'undefined');
  const historyObserver = useIntersectionObserver(
    historySection,
    (entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      historyReady.value = true;
      historyObserver.stop();
    },
    { rootMargin: '180px 0px' },
  );
  const now = ref(Date.now());
  watch([selected, trendWindow, trendResolution], () => {
    settlementPage.value = 0;
  });
  watch([borrowWindow, borrowResolution], () => {
    borrowPage.value = 0;
  });

  function resource<T>(
    view: FundingAnalysisView,
    request: () => [string, FundingAnalysisWindow, FundingResearchResolution],
    ready = () => true,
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
      } catch (error) {
        if (!current.signal.aborted) {
          state.error =
            view === 'basis' && isAxiosError(error) && error.response?.status === 422
              ? '该执行标的暂无收盘基差历史。'
              : '行情暂不可用。';
        }
      } finally {
        if (!current.signal.aborted) state.loading = false;
      }
    }
    watch(
      () => (active.value && ready() ? request().join(':') : null),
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
  const analysisOnly = () => !props.basisOnly;
  const { state: board, refresh: refreshBoard } = resource<Board>(
    'board',
    () => ['BTC', '30d', '15m'],
    analysisOnly,
  );
  const { state: trend, refresh: refreshTrend } = resource<Trend>(
    'trend',
    () => [selected.value, trendWindow.value, trendResolution.value],
    analysisOnly,
  );
  const { state: basis, refresh: refreshBasis } = resource<Basis>(
    'basis',
    () => [
      props.basisOnly ? props.basisSymbol ?? '' : selected.value,
      trendWindow.value,
      trendResolution.value,
    ],
    () => !props.basisOnly || !!props.basisSymbol,
  );
  const { state: borrow, refresh: refreshBorrow } = resource<Borrow>(
    'borrow',
    () => ['BTC', borrowWindow.value, borrowResolution.value],
    () => !props.basisOnly && historyReady.value,
  );
  const timer = !props.basisOnly
    ? window.setInterval(() => {
        now.value = Date.now();
        if (!document.hidden && active.value) void refreshBoard();
      }, 60_000)
    : undefined;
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
  const settledRows = computed(() => (trend.data?.settlementPoints ?? []).slice().reverse());
  const settlementPageRows = computed(() => {
    const start = settlementPage.value * historyPageSize;
    return settledRows.value.slice(start, start + historyPageSize);
  });
  const trendSeries = computed<ChartSeries>(() => {
    const price = trend.data?.price.flatMap(([at, value]) => point(at, value)) ?? [];
    const funding =
      trend.data?.settlementPoints.flatMap(([at, value]) => {
        const rate = reading(value);
        return rate === null ? [] : point(at, rate * 100);
      }) ?? [];
    return [
      { name: '已结算资费', points: funding, bars: true, color: '#087457' },
      { name: '永续收盘价', points: price, secondary: true, color: '#d09328' },
    ].filter((item) => item.points.length);
  });
  const basisSeries = computed<ChartSeries>(() => {
    const points = basis.data?.basis.flatMap((row) => point(row.at, row.closeBasis)) ?? [];
    return points.length ? [{ name: '资费基差', color: '#446a96', width: 1.6, points }] : [];
  });
  const basisRateReference = computed(() => reading(basis.data?.referenceSpotClose) ?? undefined);
  const basisBollinger = shallowRef({ enabled: true, period: 20, multiplier: 2 });
  const basisEmpty = computed(() =>
    basis.data?.emptyReason === 'no_spot_history'
      ? '暂无可配对的同标的现货历史'
      : '所选范围暂无同期现货和永续收盘价',
  );
  const windowLabel = computed(
    () =>
      ({
        '7d': '近7日',
        '30d': '近30日',
        '90d': '近90日',
        '3y': '近3年',
        all: '全部',
      }[trendWindow.value]),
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
    const points = trend.data?.openInterest.flatMap(([at, value]) => point(at, value)) ?? [];
    return points.length ? [{ name: '持仓量', color: '#376f9c', bucketMs: day, points }] : [];
  });
  const lowerPanels = computed(() => [
    {
      title: '资费基差',
      unit: 'USDT',
      series: basisSeries.value,
      basisRateReference: basisRateReference.value,
      bollinger: basisBollinger.value,
      note: basis.loading
        ? '读取中…'
        : basis.data && !basisSeries.value.length
        ? basisEmpty.value
        : undefined,
    },
    {
      title: '持仓量',
      unit: selected.value,
      series: oiSeries.value,
      note: oiSeries.value.length
        ? undefined
        : trend.loading
        ? '读取中…'
        : '所选范围暂无每日持仓量观测',
    },
  ]);
  const borrowRows = computed(() => (borrow.data?.borrow ?? []).slice().reverse());
  const borrowPageRows = computed(() => {
    const start = borrowPage.value * historyPageSize;
    return borrowRows.value.slice(start, start + historyPageSize);
  });

  function formatDate(value: string | number, exact = false) {
    return new Date(value).toLocaleString('zh-CN', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      ...(exact ? { second: '2-digit' } : {}),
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
