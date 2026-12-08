<template>
  <section class="industry-workspace" :aria-label="`${marketName}行业研究`">
    <p v-if="quoteLoading" role="status">正在读取行情…</p>
    <p v-else-if="!readout.dates.length" role="status">板块收盘历史暂不可用</p>
    <template v-else>
      <StrengthRankings
        :rows="rankRows"
        :date="readout.date"
        :label="`${marketName}板块强弱排行`"
        full-ranking
        @select="selectGroup"
      />
      <ResearchScatter
        :title="`${marketName}板块 · 强弱矩阵`"
        :points="scatterPoints"
        :x-bounds="scatterStats.xBounds"
        :y-bounds="scatterStats.yBounds"
        :quadrants="scatterStats.quadrants"
        :selected="selected"
        name-label="板块"
        x-label="近20个交易日涨跌幅（%）"
        y-label="当日涨跌幅（%）"
        show-names
        avoid-label-overlap
        @select="selectGroup"
      >
        <template #default>
          {{ activeGroup.name }} · 当日（{{ readout.date }}）
          {{ signed(performance(activeGroup.values, 1), '%') }} · 近20日
          {{ signed(performance(activeGroup.values, 20), '%') }}
          <template v-if="snapshot?.status === 'stale'"> · 最近保留的收盘记录</template>
        </template>
        <template #data>
          <div
            class="industry-scroll"
            tabindex="0"
            role="region"
            :aria-label="`${marketName}板块强弱数据`"
          >
            <table>
              <thead
                ><tr>
                  <th scope="col">板块</th>
                  <th
                    v-for="period in industryPeriods"
                    :key="period"
                    scope="col"
                    :aria-sort="sortBy === period ? 'descending' : 'none'"
                  >
                    <button type="button" @click="sortBy = period"
                      >{{ periodLabel(period)
                      }}<span v-if="sortBy === period" aria-hidden="true"> ↓</span></button
                    >
                  </th>
                  <th v-if="isCrypto" scope="col">20日超额 / BTC</th>
                  <th scope="col">20日上涨 / 有效</th>
                  <th scope="col">纳入 / 样本</th>
                </tr></thead
              >
              <tbody
                ><tr
                  v-for="group in ranked"
                  :key="group.id"
                  :class="{ chosen: group.id === selected }"
                >
                  <th scope="row"
                    ><button
                      type="button"
                      :aria-pressed="group.id === selected"
                      @click="selectGroup(group.id)"
                      >{{ group.name }}</button
                    ></th
                  >
                  <td
                    v-for="period in industryPeriods"
                    :key="period"
                    :class="tone(performance(group.values, period))"
                    >{{ signed(performance(group.values, period), '%') }}</td
                  >
                  <td v-if="isCrypto" :class="tone(excess(group.values))">{{
                    signed(excess(group.values), ' pp')
                  }}</td>
                  <td>{{ group.breadth ? `${group.up} / ${group.breadth}` : '—' }}</td>
                  <td>{{ group.covered }} / {{ group.members.length }}</td>
                </tr></tbody
              >
            </table>
          </div>
        </template>
      </ResearchScatter>
    </template>

    <section class="industry-card industry-profile" :aria-label="`${marketName}分类研究`">
      <CompactSegmentTabs
        class="industry-group-tabs"
        :items="groupTabs"
        :model-value="selected"
        @update:model-value="selectGroup"
      />
      <div
        class="industry-scroll"
        tabindex="0"
        role="region"
        :aria-label="`${activeGroup.name}细分表现`"
      >
        <table>
          <thead
            ><tr>
              <th scope="col">细分主题</th>
              <th v-for="period in industryPeriods" :key="period" scope="col">{{
                periodLabel(period)
              }}</th>
              <th v-if="isCrypto" scope="col">20日超额 / BTC</th>
              <th scope="col">20日上涨 / 有效</th><th scope="col">纳入 / 样本</th>
            </tr></thead
          >
          <tbody
            ><tr
              v-for="basket in detailBaskets"
              :key="basket.id"
              :class="{ chosen: basket.id === activeBasket.id }"
            >
              <th scope="row"
                ><button
                  type="button"
                  :aria-pressed="basket.id === activeBasket.id"
                  @click="selectSegment(basket.id)"
                  >{{ basket.id === activeGroup.id ? '板块整体' : basket.name }}</button
                ></th
              >
              <td
                v-for="period in industryPeriods"
                :key="period"
                :class="tone(performance(basket.values, period))"
                >{{ signed(performance(basket.values, period), '%') }}</td
              >
              <td v-if="isCrypto" :class="tone(excess(basket.values))">{{
                signed(excess(basket.values), ' pp')
              }}</td>
              <td>{{ basket.breadth ? `${basket.up} / ${basket.breadth}` : '—' }}</td>
              <td>{{ basket.covered }} / {{ basket.members.length }}</td>
            </tr></tbody
          >
        </table>
      </div>
      <p class="industry-note"
        >{{
          isCrypto ? '代表币按主要用途分组。' : '价格使用连续期货收盘。'
        }}板块和细分按共同收盘日等权计算。</p
      >
    </section>

    <div v-if="!quoteLoading" ref="chartRow" class="industry-charts">
      <VibeTimeChart
        v-if="chartsReady"
        title="板块与成分走势"
        :y-label="readout.dates.length ? `${readout.dates[0]}＝100` : '基期＝100'"
        :dates="readout.dates"
        :series="priceSeries"
        alternate-title="查看数据"
      >
        <template #heading-controls>
          <select v-model="priceScope" aria-label="走势对照范围">
            <option value="groups">板块对照</option>
            <option value="segments">{{ activeGroup.name }} · 细分对照</option>
            <option value="members">{{ activeBasket.name }} · 成分对照</option>
          </select>
        </template>
        <template #alternate>
          <div
            class="industry-scroll chart-table"
            tabindex="0"
            role="region"
            aria-label="板块与成分走势数据"
          >
            <table
              ><thead
                ><tr
                  ><th scope="col">日期</th
                  ><th v-for="line in priceSeries" :key="line.name" scope="col">{{
                    line.name
                  }}</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="{ date, index } in priceData" :key="date">
                  <th scope="row">{{ date }}</th
                  ><td v-for="line in priceSeries" :key="line.name">{{
                    number(line.values[index])
                  }}</td>
                </tr></tbody
              >
            </table>
          </div>
        </template>
      </VibeTimeChart>

      <VibeTimeChart
        v-if="chartsReady"
        :key="evidence.frequency ?? 'daily'"
        title="资金与持仓"
        :y-label="evidence.unit"
        :dates="evidence.points.map((point) => point.date)"
        :series="evidenceLines"
        :precision="evidence.precision"
        :frequency="evidence.frequency"
        alternate-title="查看数据"
      >
        <template #heading-controls>
          <select
            v-if="options.length"
            :value="evidence.id"
            aria-label="资金与持仓指标"
            @change="metricId = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="metric in options" :key="metric.id" :value="metric.id">{{
              metric.label
            }}</option>
          </select>
          <span v-if="latestEvidence" class="industry-evidence-date">
            {{ latestEvidence.date }} · {{ number(latestEvidence.value, evidence.precision) }}
            {{ evidence.unit }}<template v-if="evidence.stale"> · 待更新</template>
          </span>
        </template>
        <template #empty>{{
          evidenceLoading
            ? '正在读取资金数据…'
            : options.length
            ? '该指标暂无有效数据'
            : '该细分暂无独立资金或持仓序列'
        }}</template>
        <template #alternate>
          <div
            class="industry-scroll chart-table"
            tabindex="0"
            role="region"
            aria-label="资金与持仓数据"
          >
            <table
              ><thead
                ><tr
                  ><th scope="col">日期</th
                  ><th scope="col">{{ evidence.label }}（{{ evidence.unit }}）</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="point in evidence.points.slice().reverse()" :key="point.date">
                  <th scope="row">{{ point.date }}</th
                  ><td>{{ number(point.value, evidence.precision) }}</td>
                </tr></tbody
              >
            </table>
          </div>
        </template>
      </VibeTimeChart>
    </div>

    <section class="industry-card" :aria-label="`${activeBasket.name}成分`">
      <header class="industry-card-head"
        ><h2>{{ activeBasket.name }} · 代表标的</h2></header
      >
      <div class="industry-scroll">
        <table
          ><thead
            ><tr>
              <th scope="col">标的</th><th scope="col">收盘</th>
              <th v-for="period in industryPeriods" :key="period" scope="col">{{
                periodLabel(period)
              }}</th>
              <th scope="col">量比</th><th scope="col">收盘日</th>
            </tr></thead
          >
          <tbody
            ><tr v-for="member in activeBasket.members" :key="member.id">
              <th scope="row"
                >{{ member.name }} <small>{{ member.code }}</small></th
              >
              <td>{{ number(member.date ? member.points.get(member.date) : null, 8) }}</td>
              <td
                v-for="period in industryPeriods"
                :key="period"
                :class="tone(performance(member.values, period))"
                >{{ signed(performance(member.values, period), '%') }}</td
              >
              <td>{{ member.activity == null ? '—' : `${number(member.activity)} 倍` }}</td>
              <td>{{ member.date ?? '—' }}</td>
            </tr></tbody
          >
        </table>
      </div>
      <p class="industry-note"
        >量比为最近收盘成交量除以前20个有效交易日的平均成交量。{{
          isCrypto ? '稳定币用于观察市场流动性。' : 'CFTC 净持仓为管理基金多头减空头合约数。'
        }}</p
      >
    </section>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, onMounted, provide, ref, shallowRef, watch } from 'vue';
  import { useIntersectionObserver } from '@vueuse/core';
  import CompactSegmentTabs from '@/views/strategy/shared/CompactSegmentTabs.vue';
  import {
    getCommodityDashboardV1,
    getCryptoDashboardV1,
    getCryptoEtfFlow,
    getMarketDetail,
    type CryptoEtfAsset,
    type CryptoEtfFlowData,
    type MacroDashboardSeries,
    type MarketDetailResponse,
  } from '@/api/hedgeResearch';
  import VibeTimeChart, { type Series } from '../aShare/components/VibeTimeChart.vue';
  import ResearchScatter from '../aShare/components/ResearchScatter.vue';
  import { strengthScatterStats } from '../aShare/components/researchFrameworkAnalysis';
  import StrengthRankings from './StrengthRankings.vue';
  import { RESEARCH_HISTORY_RANGE_KEY } from './indexValuationStats';
  import { type IndustryMarket } from './marketIndustryCatalog';
  import {
    industryPeriods,
    industryReadout,
    numeric,
    performance,
    type IndustryPeriod,
  } from './marketIndustry';

  const props = defineProps<{ market: IndustryMarket }>();
  provide(RESEARCH_HISTORY_RANGE_KEY, true);
  const isCrypto = props.market === 'crypto';
  const marketName = isCrypto ? '加密' : '商品';
  const snapshot = shallowRef<MarketDetailResponse>();
  const quoteLoading = ref(true);
  const evidenceLoading = ref(false);
  const sourceSeries = shallowRef<MacroDashboardSeries>();
  const etf = shallowRef<CryptoEtfFlowData>();
  const etfRequests = new Map<CryptoEtfAsset, Promise<{ data: CryptoEtfFlowData }>>();
  const chartRow = ref<HTMLElement>();
  const chartsReady = ref(false);
  const { stop: stopObservingCharts } = useIntersectionObserver(
    chartRow,
    ([entry]) => {
      if (!entry?.isIntersecting) return;
      chartsReady.value = true;
      stopObservingCharts();
    },
    { rootMargin: '140px 0px' },
  );
  const sortBy = ref<IndustryPeriod>(20);
  const selected = ref(isCrypto ? 'networks' : 'precious');
  const selectedSegment = ref('');
  const priceScope = ref('groups');
  const metricId = ref('');
  const colors = ['#295fcc', '#d08512', '#187992', '#8a56bc', '#d14e5c', '#148575', '#53647d'];

  type EvidenceSpec = {
    id: string;
    label: string;
    unit: string;
    group?: string;
    asset?: CryptoEtfAsset;
    divisor?: number;
    precision?: number;
    frequency?: 'weekly';
    type?: 'bar' | 'line';
  };
  function positions(slug: string, group: string, label: string): EvidenceSpec {
    return {
      id: `cftc_${slug}_managed_money_net`,
      group,
      label: `${label}管理基金净持仓`,
      unit: '手',
      precision: 0,
      frequency: 'weekly',
    };
  }
  const goldMetrics: Record<string, EvidenceSpec[]> = {
    precious: [
      {
        id: 'wgc_etf_weekly_global',
        group: 'wgcEtfWeekly',
        label: '全球黄金 ETF 周净流量',
        unit: '亿美元',
        divisor: 1e8,
        frequency: 'weekly',
        type: 'bar',
      },
      positions('gold', 'cftcGoldNet', '黄金'),
      positions('silver', 'cftcSilverNet', '白银'),
    ],
    industrial: [positions('copper', 'cftcCopperNet', '铜')],
    energy: [
      positions('wti', 'cftcWtiNet', 'WTI'),
      positions('natural_gas', 'cftcNaturalGasNet', '天然气'),
      {
        id: 'eia_us_commercial_crude_stocks',
        group: 'eiaCrudeStocks',
        label: '美国商业原油库存',
        unit: '百万桶',
        divisor: 1000,
        frequency: 'weekly',
      },
    ],
    grains: [
      positions('corn', 'cftcCornNet', '玉米'),
      positions('wheat', 'cftcWheatNet', '小麦'),
      positions('soybeans', 'cftcSoybeansNet', '大豆'),
    ],
    softs: [
      positions('coffee', 'cftcCoffeeNet', '咖啡'),
      positions('sugar', 'cftcSugarNet', '原糖'),
    ],
  };
  const cryptoLiquidity: EvidenceSpec[] = [
    {
      id: 'stablecoin_market_cap',
      group: 'stablecoins',
      label: '稳定币流通总市值',
      unit: '亿美元',
      divisor: 1e8,
    },
    {
      id: 'stablecoin_cap_1',
      group: 'stablecoinComposition',
      label: 'USDT 流通市值',
      unit: '亿美元',
      divisor: 1e8,
    },
    {
      id: 'stablecoin_cap_2',
      group: 'stablecoinComposition',
      label: 'USDC 流通市值',
      unit: '亿美元',
      divisor: 1e8,
    },
  ];
  function cryptoMetrics(asset: CryptoEtfAsset): EvidenceSpec[] {
    const name = asset.toUpperCase();
    return [
      { id: `${asset}-etf`, asset, label: `${name} 现货 ETF 日净流量`, unit: name, type: 'bar' },
      {
        id: `binance_${asset}_open_interest`,
        group: 'binanceOpenInterest',
        label: `Binance ${name} 未平仓量`,
        unit: '亿美元',
        divisor: 1e8,
      },
      {
        id: `binance_${asset}_funding`,
        group: 'binanceFunding',
        label: `Binance ${name} 资金费率`,
        unit: '%',
        precision: 4,
      },
    ];
  }
  const btcMetrics = cryptoMetrics('btc');
  const ethMetrics = cryptoMetrics('eth');
  const commoditySegmentMetrics: Record<string, string[]> = {
    gold: ['wgc_etf_weekly_global', 'cftc_gold_managed_money_net'],
    silver: ['cftc_silver_managed_money_net'],
    copper: ['cftc_copper_managed_money_net'],
    crude: ['cftc_wti_managed_money_net', 'eia_us_commercial_crude_stocks'],
    gas: ['cftc_natural_gas_managed_money_net'],
    cereals: ['cftc_corn_managed_money_net', 'cftc_wheat_managed_money_net'],
    oilseed: ['cftc_soybeans_managed_money_net'],
    beverages: ['cftc_coffee_managed_money_net'],
    sugar: ['cftc_sugar_managed_money_net'],
  };
  const options = computed(() => {
    const segment = selectedSegment.value;
    if (isCrypto) {
      const assets =
        selected.value !== 'networks' || segment === 'alternative-l1'
          ? []
          : segment === 'bitcoin'
          ? btcMetrics
          : segment === 'ethereum'
          ? ethMetrics
          : [...btcMetrics, ...ethMetrics];
      return [...assets, ...cryptoLiquidity];
    }
    const metrics = goldMetrics[selected.value];
    return segment
      ? metrics.filter((metric) => commoditySegmentMetrics[segment]?.includes(metric.id))
      : metrics;
  });
  const evidenceSpec = computed(
    () => options.value.find((option) => option.id === metricId.value) ?? options.value[0],
  );

  const readout = computed(() => industryReadout(props.market, snapshot.value?.rows ?? []));
  const activeGroup = computed(
    () => readout.value.sections.find((group) => group.id === selected.value)!,
  );
  const groupTabs = computed(() =>
    readout.value.sections.map(({ id, name }) => ({ key: id, label: name })),
  );
  const detailBaskets = computed(() => [activeGroup.value, ...activeGroup.value.segments]);
  const activeBasket = computed(
    () =>
      detailBaskets.value.find((basket) => basket.id === selectedSegment.value) ??
      activeGroup.value,
  );
  const returnRatio = (values: Array<number | null>, period: IndustryPeriod) => {
    const value = performance(values, period);
    return value === null ? null : value / 100;
  };
  const rankRows = computed(() =>
    readout.value.sections.map(({ id, name, values }) => ({
      code: id,
      name,
      change: returnRatio(values, 1),
      change_5d: returnRatio(values, 5),
      change_20d: returnRatio(values, 20),
    })),
  );
  const scatterPoints = computed(() =>
    rankRows.value.flatMap((row) =>
      row.change === null || row.change_20d === null
        ? []
        : [
            {
              id: row.code,
              name: row.name,
              x: row.change_20d * 100,
              y: row.change * 100,
            },
          ],
    ),
  );
  const scatterStats = computed(() => strengthScatterStats(scatterPoints.value));
  const ranked = computed(() =>
    [...readout.value.sections].sort(
      (a, b) =>
        (performance(b.values, sortBy.value) ?? -Infinity) -
        (performance(a.values, sortBy.value) ?? -Infinity),
    ),
  );
  const bitcoin = computed(() =>
    readout.value.sections.flatMap((group) => group.segments).find((item) => item.id === 'bitcoin'),
  );
  function excess(values: Array<number | null>) {
    const result = performance(values, 20);
    const baseline = performance(bitcoin.value?.values ?? [], 20);
    return result == null || baseline == null ? null : result - baseline;
  }
  function selectGroup(id: string) {
    selected.value = id;
    selectedSegment.value = '';
    priceScope.value = 'segments';
    metricId.value = '';
  }
  function selectSegment(id: string) {
    selectedSegment.value = id === selected.value ? '' : id;
    priceScope.value = selectedSegment.value ? 'members' : 'segments';
    metricId.value = '';
  }
  const priceSeries = computed<Series[]>(() => {
    const items =
      priceScope.value === 'members'
        ? activeBasket.value.members
            .filter((member) => member.normalized.some((value) => value != null))
            .map((member) => ({ name: member.name, values: member.normalized }))
        : (priceScope.value === 'groups' ? readout.value.sections : activeGroup.value.segments)
            .filter((group) => group.covered)
            .map((group) => ({ name: group.name, values: group.values }));
    if (bitcoin.value?.covered && !items.some((item) => item.name === '比特币')) {
      items.push({ name: 'BTC 基准', values: bitcoin.value.values });
    }
    return items.map((item, index) => ({
      ...item,
      type: 'line',
      color: colors[index % colors.length],
    }));
  });
  const priceData = computed(() =>
    readout.value.dates.map((date, index) => ({ date, index })).reverse(),
  );
  const evidence = computed(() => {
    const spec: EvidenceSpec = evidenceSpec.value ?? { id: '', label: '资金与持仓', unit: '' };
    const source = sourceSeries.value;
    const flow = etf.value;
    const observations = spec.asset
      ? (flow?.days ?? []).map((day) => ({
          date: day.date,
          value: day.totalFlow ?? day.flows.Total,
        }))
      : source?.observations ?? [];
    const points = observations
      .map(({ date, value }) => ({ date, value: numeric(value) }))
      .map(({ date, value }) => ({
        date,
        value: value == null ? null : value / (spec.divisor ?? 1),
      }));
    return {
      ...spec,
      unit: flow?.flowUnit || spec.unit,
      points,
      stale: source?.isStale || flow?.status === 'stale',
    };
  });
  const latestEvidence = computed(() =>
    evidence.value.points.filter((point) => point.value != null).at(-1),
  );
  const evidenceLines = computed<Series[]>(() => {
    const item = evidence.value;
    const values = item.points.map(({ value }) => value);
    if (item.type === 'bar')
      return [
        {
          name: '净流入',
          type: 'bar',
          color: '#d84a58',
          values: values.map((value) => (value != null && value >= 0 ? value : null)),
        },
        {
          name: '净流出',
          type: 'bar',
          color: '#058472',
          values: values.map((value) => (value != null && value < 0 ? value : null)),
        },
      ];
    return [{ name: item.label, type: 'line', color: colors[0], values, unit: item.unit }];
  });

  const periodLabel = (period: IndustryPeriod) => (period === 1 ? '日涨跌' : `${period}日涨跌`);
  const tone = (value: number | null) =>
    value == null || value === 0 ? '' : value > 0 ? 'up' : 'down';
  const signed = (value: number | null, unit: string) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${number(value)}${unit}`;
  const number = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits });

  const controller = new AbortController();
  onBeforeUnmount(() => controller.abort());
  onMounted(() => {
    void getMarketDetail(props.market, controller.signal, true)
      .then(
        (value) => {
          snapshot.value = value;
        },
        () => {
          snapshot.value = undefined;
        },
      )
      .finally(() => {
        quoteLoading.value = false;
      });
  });
  watch(
    () => (chartsReady.value ? evidenceSpec.value : undefined),
    async (spec, _, onCleanup) => {
      sourceSeries.value = undefined;
      etf.value = undefined;
      evidenceLoading.value = Boolean(spec);
      if (!spec) return;
      let current = true;
      onCleanup(() => {
        current = false;
      });
      try {
        if (spec.asset) {
          const asset = spec.asset;
          const request = etfRequests.get(asset) ?? getCryptoEtfFlow(asset);
          etfRequests.set(asset, request);
          const { data } = await request;
          if (current) etf.value = data;
        } else if (spec.group) {
          const load = isCrypto ? getCryptoDashboardV1 : getCommodityDashboardV1;
          const payload = await load([spec.group], spec.id);
          if (current)
            sourceSeries.value = payload.groups[spec.group]?.find(
              (row) => row.seriesId === spec.id,
            );
        }
      } catch {
        if (spec.asset) etfRequests.delete(spec.asset);
      } finally {
        if (current) evidenceLoading.value = false;
      }
    },
  );
</script>

<style scoped>
  .industry-workspace {
    display: grid;
    min-width: 0;
    gap: 12px;
    color: var(--strategy-text-1, #153250);
  }

  .industry-card {
    min-width: 0;
    padding: 14px 16px;
    border: 1px solid var(--strategy-border, #d7e3ef);
    border-radius: 12px;
    background: var(--strategy-card-bg, #fff);
  }

  .industry-card-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
  }

  .industry-card-head h2 {
    margin: 0;
    color: inherit;
    font-size: 15px;
    font-weight: 650;
  }

  .industry-card-head time,
  .industry-evidence-date,
  .industry-note,
  small {
    color: var(--strategy-text-3, #586f89);
    font-size: 11px;
  }

  .industry-note {
    margin: 8px 0 0;
  }

  .industry-charts {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    align-items: stretch;
    width: 100%;
    min-height: 420px;
  }

  .industry-charts > * {
    width: 100%;
    min-width: 0;
  }

  .industry-charts :deep(.vibe-chart-head) {
    align-content: flex-start;
    min-height: 55px;
  }

  .industry-profile {
    display: grid;
    gap: 10px;
  }

  .industry-group-tabs {
    justify-self: start;
    flex-wrap: wrap;
    max-width: 100%;
  }

  .industry-scroll {
    max-width: 100%;
    overflow: auto;
  }

  .industry-scroll.chart-table {
    block-size: 370px;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--strategy-border, #e4ebf3);
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    text-align: left;
  }

  thead th {
    position: sticky;
    z-index: 1;
    top: 0;
    background: var(--strategy-bg-subtle, #f1f5f9);
  }

  tbody th {
    font-weight: 500;
  }

  button {
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  tbody th button {
    min-height: 23px;
    color: var(--strategy-accent, #1656b8);
    text-align: left;
  }

  .chosen {
    background: var(--strategy-accent-soft, #ecf3ff);
  }

  select {
    max-width: 100%;
    padding: 4px 7px;
    border: 1px solid var(--strategy-border, #d7e3ef);
    border-radius: 5px;
    background: var(--strategy-card-bg, #fff);
    color: inherit;
    font-size: 12px;
  }

  .up {
    color: #b7283d;
  }

  .down {
    color: #0b7964;
  }

  @media (max-width: 1160px) {
    .industry-charts {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
