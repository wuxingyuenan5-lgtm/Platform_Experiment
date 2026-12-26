<template>
  <section class="object-card us-market" aria-label="美股行业与风格">
    <header class="object-heading">
      <div
        ><h2>{{ pool === 'sectors' ? '行业 ETF' : '风格 ETF' }}</h2
        ><p v-if="data?.asOf">{{ data.asOf }} · {{ data.source }}</p></div
      >
      <button class="refresh" type="button" :disabled="loading" @click="load">{{
        loading ? '读取中…' : '刷新'
      }}</button>
    </header>
    <p v-if="error" class="object-note" role="alert"
      >行情读取失败。<button type="button" @click="load">重试</button></p
    >
    <p v-else-if="!data || data.status === 'no_data'" class="object-note" role="status">{{
      loading ? '正在读取收盘数据…' : '暂无可用的标普500基准收盘记录'
    }}</p>
    <p
      v-else-if="data.status === 'stale' || data.status === 'partial'"
      class="object-note"
      role="status"
      >{{
        data.status === 'stale'
          ? '收盘数据待更新，保留最近一次观察。'
          : '部分标的或收益区间缺少完整收盘数据。'
      }}</p
    >
    <template v-if="data?.asOf">
      <div v-if="pool === 'styles'" class="filters">
        <div class="object-tabs" role="group" aria-label="收益口径">
          <button type="button" :aria-pressed="basis === 'absolute'" @click="basis = 'absolute'"
            >价格收益</button
          >
          <button type="button" :aria-pressed="basis === 'excess'" @click="basis = 'excess'"
            >相对 SPY</button
          >
        </div>
      </div>
      <div v-if="pool === 'sectors' && participation.length" class="sector-breadth">
        <span>行业 ETF 站上均线</span>
        <span v-for="row in participation" :key="row.period">
          {{ row.period }}日
          <strong>{{ row.value == null ? '—' : Number(row.value).toFixed(1) + '%' }}</strong>
          <small>{{ row.count }}/{{ row.expected }} 只有效</small>
        </span>
        <small v-if="participation[0].date !== data.asOf">{{ participation[0].date }}</small>
      </div>
      <p v-else-if="pool === 'sectors' && participationError" class="object-note" role="status">
        行业 ETF 均线参与率暂不可用。
      </p>
      <StrengthRankings
        :rows="rankRows"
        :label="pool === 'sectors' ? '行业 ETF 强弱排行' : '风格 ETF 强弱排行'"
        :date="data.asOf"
        :unit="relativeToSpy ? 'pp' : '%'"
        full-ranking
        @select="selectSymbol"
      />
      <ResearchScatter
        ref="scatter"
        :title="pool === 'sectors' ? '行业强弱矩阵' : '风格强弱矩阵'"
        :x-label="'近20个交易日' + (relativeToSpy ? '超额（百分点）' : '涨跌幅（%）')"
        :y-label="'当日' + (relativeToSpy ? '超额（百分点）' : '涨跌幅（%）')"
        :x-bounds="scatterStats.xBounds"
        :y-bounds="scatterStats.yBounds"
        :quadrants="scatterStats.quadrants"
        :points="scatterPoints"
        :selected="selected?.symbol"
        :x-middle="0"
        :name-label="pool === 'sectors' ? '行业 ETF' : '风格 ETF'"
        show-names
        avoid-label-overlap
        @select="selectSymbol"
      >
        <template #data>
          <div class="technical-content">
            <input
              v-model.trim="search"
              type="search"
              placeholder="名称或代码"
              aria-label="筛选标的"
            />
            <div class="object-table" tabindex="0" role="region" aria-label="标的收益排行">
              <table>
                <thead>
                  <tr>
                    <th scope="col">{{ pool === 'sectors' ? '行业' : '风格' }}</th>
                    <th
                      v-for="period in periods"
                      :key="period.key"
                      scope="col"
                      :aria-sort="
                        sort === period.key ? (descending ? 'descending' : 'ascending') : undefined
                      "
                    >
                      <button type="button" @click="sortBy(period.key)">
                        {{ period.label }} {{ sort === period.key ? (descending ? '↓' : '↑') : '' }}
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in sorted" :key="item.symbol">
                    <th scope="row">
                      <button
                        type="button"
                        class="object-button"
                        @click="selectSymbol(item.symbol)"
                        >{{ item.name }}</button
                      >
                      <small
                        >{{ item.symbol
                        }}<template v-if="item.status !== 'ready'">
                          · {{ statusLabel(item) }}</template
                        ></small
                      >
                    </th>
                    <td
                      v-for="period in periods"
                      :key="period.key"
                      :class="tone(reading(item, period.key))"
                    >
                      {{ signed(reading(item, period.key), relativeToSpy ? ' pp' : '%') }}
                    </td>
                  </tr>
                  <tr v-if="!sorted.length">
                    <td :colspan="periods.length + 1">暂无匹配标的</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </template>
      </ResearchScatter>

      <Modal
        v-if="selected"
        :open="true"
        :title="selected.name + ' · ' + selected.symbol"
        :footer="null"
        width="min(1000px, calc(100vw - 24px))"
        @cancel="closeDetail"
      >
        <section class="comparison">
          <p class="object-source"
            >{{ selected.observationDate }} · {{ selected.source }} · 收盘价（美元）</p
          >
          <div class="object-summary technical-grid"
            ><article
              ><span>收盘</span><strong>{{ quote(selected.close) }}</strong></article
            ><article
              ><span>52周区间</span
              ><strong
                >{{ quote(selected.low52w) }} — {{ quote(selected.high52w) }}</strong
              ></article
            ><article
              ><span>一年收益</span
              ><strong :class="tone(selected.oneYearReturnPct)">{{
                signed(selected.oneYearReturnPct, '%')
              }}</strong></article
            ><article
              ><span>距52周高</span
              ><strong :class="tone(selected.distanceFrom52wHighPct)">{{
                signed(selected.distanceFrom52wHighPct, '%')
              }}</strong></article
            ><article
              ><span>20日乖离</span
              ><strong :class="tone(selected.movingAverageDistancePct.d20)">{{
                signed(selected.movingAverageDistancePct.d20, '%')
              }}</strong></article
            ><article
              ><span>50日乖离</span
              ><strong :class="tone(selected.movingAverageDistancePct.d50)">{{
                signed(selected.movingAverageDistancePct.d50, '%')
              }}</strong></article
            ><article
              ><span>200日乖离</span
              ><strong :class="tone(selected.movingAverageDistancePct.d200)">{{
                signed(selected.movingAverageDistancePct.d200, '%')
              }}</strong></article
            ></div
          >
          <VibeTimeChart
            v-if="chart.dates.length"
            :key="selected.symbol"
            title="收盘走势 · 与 SPY 同期比较"
            y-label="价格指数 · 起点 = 100"
            :dates="chart.dates"
            :series="chart.series"
            compact-plot
          />
          <p v-else class="object-note">{{ selected.name }} 与 SPY 暂无共同收盘记录。</p>
        </section></Modal
      >
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, shallowRef } from 'vue';
  import { Modal } from 'ant-design-vue';
  import StrengthRankings from '../components/StrengthRankings.vue';
  import ResearchScatter from '../aShare/components/ResearchScatter.vue';
  import { strengthScatterStats } from '../aShare/components/researchFrameworkAnalysis';
  import { useRoute, useRouter } from 'vue-router';
  import {
    getUsMarket,
    type UsMarketData,
    type UsMarketInstrument,
    type UsMarketPeriod,
  } from '@/api/usMarket';
  import { getEquityObservatory, type EquityObservatory } from '@/api/equityObservatory';
  import VibeTimeChart from '../aShare/components/VibeTimeChart.vue';
  import { useResearchSnapshots, useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const props = defineProps<{ pool: 'sectors' | 'styles' }>();
  const scatter = ref<InstanceType<typeof ResearchScatter>>();

  const route = useRoute();
  const router = useRouter();
  const periods: Array<{ key: UsMarketPeriod; label: string }> = [
    { key: 'd1', label: '当日' },
    { key: 'd5', label: '5日' },
    { key: 'd20', label: '20日' },
    { key: 'm1', label: '21日' },
    { key: 'm3', label: '63日' },
    { key: 'ytd', label: '年初至今' },
  ];
  const basis = useResearchViewState<'absolute' | 'excess'>('us-theme-basis', 'absolute');
  const relativeToSpy = computed(() => props.pool === 'styles' && basis.value === 'excess');
  const sort = useResearchViewState<UsMarketPeriod>('us-rotation-sort', 'd20');
  const descending = useResearchViewState('us-rotation-descending', true);

  const snapshots = useResearchSnapshots();
  const data = shallowRef<UsMarketData | null>(snapshots.get<UsMarketData>('us-market') || null);
  const participation = shallowRef<NonNullable<EquityObservatory['participation']>>([]);
  const participationError = ref(false);
  const loading = ref(!data.value);
  const error = ref(false);
  let controller: AbortController | undefined;
  const search = useResearchViewState('us-search', '');
  const instruments = computed(() => data.value?.[props.pool] || []);
  const selected = computed(() =>
    [...(data.value?.sectors || []), ...(data.value?.styles || [])].find(
      (r) => r.symbol === route.query.symbol,
    ),
  );
  function closeDetail() {
    void router.replace({ query: { ...route.query, symbol: undefined } });
  }
  const reading = (item: UsMarketInstrument, period: UsMarketPeriod) =>
    (relativeToSpy.value ? item.excessReturns : item.periodReturns)[period];
  const rankRows = computed(() =>
    instruments.value.map((item) => {
      const value = (period: UsMarketPeriod) => {
        const result = reading(item, period);
        return result == null ? null : Number(result) / 100;
      };
      return {
        code: item.symbol,
        name: item.name,
        change: value('d1'),
        change_5d: value('d5'),
        change_20d: value('d20'),
      };
    }),
  );
  const scatterPoints = computed(() =>
    instruments.value.flatMap((item) => {
      const x = reading(item, 'd20');
      const y = reading(item, 'd1');
      if (item.status !== 'ready' || x == null || y == null) return [];
      return [{ id: item.symbol, name: item.name, x: Number(x), y: Number(y) }];
    }),
  );
  const scatterStats = computed(() => strengthScatterStats(scatterPoints.value));
  function selectSymbol(symbol: string) {
    scatter.value?.close();
    void router.replace({ query: { ...route.query, symbol } });
  }
  function sortBy(period: UsMarketPeriod) {
    descending.value = sort.value === period ? !descending.value : true;
    sort.value = period;
  }
  const sorted = computed(() =>
    instruments.value
      .filter((item) =>
        (item.name + ' ' + item.symbol).toLowerCase().includes(search.value.toLowerCase()),
      )
      .sort((a, b) => {
        const av = reading(a, sort.value);
        const bv = reading(b, sort.value);
        if (av == null) return bv == null ? 0 : 1;
        if (bv == null) return -1;
        return (Number(av) - Number(bv)) * (descending.value ? -1 : 1);
      }),
  );
  const chart = computed(() => {
    const row = selected.value;
    const spy = data.value?.benchmarks.find((item) => item.symbol === 'SPY');
    if (!row || !spy) return { dates: [], series: [] };
    const own = new Map(row.history.map((point) => [point.date, Number(point.value)]));
    const base = spy.history.find((point) => own.has(point.date));
    if (!base) return { dates: [], series: [] };
    const shared = spy.history.filter((point) => point.date >= base.date);
    const ownBase = own.get(base.date)!;
    const spyBase = Number(base.value);
    return {
      dates: shared.map((point) => point.date),
      series: [
        {
          name: row.name,
          type: 'line' as const,
          color: '#275da7',
          values: shared.map((point) =>
            own.has(point.date) ? (own.get(point.date)! / ownBase) * 100 : null,
          ),
        },
        {
          name: '标普500 ETF · SPY',
          type: 'line' as const,
          color: '#ac723c',
          values: shared.map((point) => (Number(point.value) / spyBase) * 100),
        },
      ],
    };
  });
  const quote = (value: string | null) =>
    value == null
      ? '—'
      : Number(value).toLocaleString('zh-CN', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        });
  const signed = (value: string | null, suffix: string) =>
    value == null ? '—' : `${Number(value) > 0 ? '+' : ''}${Number(value).toFixed(2)}${suffix}`;
  const tone = (value: string | null) =>
    value == null ? '' : Number(value) > 0 ? 'positive' : Number(value) < 0 ? 'negative' : '';
  const statusLabel = (item: UsMarketInstrument) =>
    item.status === 'ready' ? '已更新' : item.status === 'stale' ? '待更新' : '暂不可用';
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    loading.value = true;
    error.value = false;
    const [market, structure] = await Promise.allSettled([
      getUsMarket(request.signal),
      props.pool === 'sectors'
        ? getEquityObservatory('us', request.signal, 'structure')
        : Promise.resolve(undefined),
    ]);
    if (request.signal.aborted) return;
    if (market.status === 'fulfilled') {
      data.value = market.value;
      snapshots.set('us-market', market.value);
    } else {
      error.value = true;
    }
    if (structure.status === 'fulfilled') {
      participation.value = structure.value?.participation ?? [];
    }
    participationError.value = structure.status === 'rejected' || !participation.value.length;
    loading.value = false;
  }
  useDashboardRefresh(load);
  onBeforeUnmount(() => controller?.abort());
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .filters {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 16px;
  }

  .sector-breadth {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    padding: 6px 10px;
    border-radius: 6px;
    background: #f3f7fb;
    color: #354d68;
    font-size: 12px;
    gap: 4px 16px;
  }

  .sector-breadth small {
    margin-left: 4px;
    color: #60758f;
  }

  .filters .object-tabs {
    margin: 0;
  }

  .us-market {
    display: grid;
    gap: 12px;
    min-width: 0;
    color: #233950;
    font-variant-numeric: tabular-nums;
  }

  .object-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .refresh {
    padding: 7px 12px;
    border: 1px solid #d9e3ee;
    border-radius: 7px;
    background: #fff;
    color: inherit;
    cursor: pointer;
  }

  .refresh:disabled {
    opacity: 0.55;
    cursor: wait;
  }

  .object-tabs {
    margin-bottom: 14px;
  }

  .object-tabs button {
    min-height: 35px;
  }

  .object-table table {
    min-width: 590px;
  }

  .object-table th,
  .object-table td {
    padding: 10px;
  }

  .object-table th:first-child {
    position: sticky;
    z-index: 1;
    left: 0;
    background: #fff;
  }

  .object-table .object-button {
    padding: 0;
    color: #1d4ed8;
    font-weight: 600;
  }

  .object-table small {
    display: block;
    margin-top: 3px;
  }

  .technical-grid {
    grid-template-columns: repeat(7, minmax(0, 1fr));
    margin: 0 0 16px;
  }

  .technical-grid article {
    padding: 10px;
  }

  .technical-grid strong {
    font-size: 17px;
  }

  .positive {
    color: #b04448 !important;
  }

  .negative {
    color: #257e6b !important;
  }

  @media (max-width: 1050px) {
    .technical-grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }

  @media (max-width: 650px) {
    .technical-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  .technical-content input {
    max-width: 100%;
    margin: 6px 0;
    padding: 5px 8px;
    border: 1px solid #d9e3ee;
    border-radius: 6px;
    color: inherit;
  }

  .technical-content .object-table {
    max-height: 420px;
    overflow: auto;
  }

  .technical-content .object-table thead th {
    position: sticky;
    z-index: 2;
    top: 0;
    background: #f3f7fb;
  }

  .technical-content .object-table th:first-child {
    position: sticky;
    left: 0;
  }

  .technical-content .object-table thead th:first-child {
    z-index: 3;
  }
</style>
