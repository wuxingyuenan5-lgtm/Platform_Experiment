<template>
  <div class="us-overview" aria-label="美股市场总览">
    <p v-if="error" class="status" role="alert"
      >收盘数据读取失败。<button @click="load">重试</button></p
    >
    <p v-else-if="!market?.overview" class="status" role="status">{{
      loading ? '正在读取美股收盘数据…' : '暂无已完成的美股收盘数据'
    }}</p>
    <template v-if="market?.overview">
      <div class="as-of">
        <span
          >美国交易日 <time>{{ market.asOf }}</time> · Yahoo Finance 收盘
          <template v-if="market.status === 'stale'"> · 待更新</template>
          <template v-else-if="market.status === 'partial'"> · 部分指标缺数</template>
        </span>
        <button @click="jumpToQuotes">行情明细 ↓</button>
      </div>
      <UsOverviewHeader
        :config="config"
        :market-tabs="marketTabs"
        :market="market"
        :overview="market.overview"
        @inspect="inspect"
      />
      <UsMarketInternals :overview="market.overview" :market="market" @inspect="inspect" />
    </template>
    <section ref="quoteSection" aria-label="行情明细">
      <VisibleChart :height="260">
        <MarketTerminalPage :config="config" :market-tabs="marketTabs" view="details" />
      </VisibleChart>
    </section>
    <Modal
      v-if="selected"
      :open="true"
      :title="selected.label"
      :footer="null"
      width="min(960px, calc(100vw - 24px))"
      @cancel="selected = null"
    >
      <header class="observation">
        <strong
          >{{ format(selected.value) }} <small>{{ selected.unit }}</small></strong
        >
        <span v-if="selected.change !== null"
          >较上次 {{ Number(selected.change) > 0 ? '+' : '' }}{{ format(selected.change) }}
          {{ selected.changeUnit }}</span
        >
        <time>{{ selected.date }}</time>
        <a
          v-if="selected.sourceUrl"
          :href="selected.sourceUrl"
          target="_blank"
          rel="noopener noreferrer"
          >{{ selected.source || '数据来源' }} ↗</a
        >
        <span v-else>{{ selected.source }}</span>
        <span v-if="selected.status === 'stale'">待更新</span>
      </header>
      <nav v-if="canCompare" class="object-tabs" aria-label="走势口径">
        <button :aria-pressed="!compare" @click="compare = false">收盘价格</button>
        <button :aria-pressed="compare" @click="compare = true">与 SPY 对照</button>
      </nav>
      <VibeTimeChart
        v-if="chart.dates.length > 1"
        :key="selected.key + compare"
        :title="compare ? selected.label + ' 与 SPY' : selected.label"
        :y-label="compare ? chart.dates[0] + ' = 100' : selected.unit"
        :dates="chart.dates"
        :series="chart.series"
        :initial-window="63"
        compact-plot
      />
      <p v-else class="status">可用历史观测不足两期。</p>
    </Modal>
  </div>
</template>
<script setup lang="ts">
  import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import { useRoute } from 'vue-router';
  import { Modal } from 'ant-design-vue';
  import { getUsMarket, type UsMarketData } from '@/api/usMarket';
  import type { OverviewSeries } from '@/api/usOverview';
  import type { MarketTerminalPageConfig, TerminalMarketId } from '../nativeData/marketTerminal';
  import MarketTerminalPage from '../components/MarketTerminalPage.vue';
  import VisibleChart from '../components/VisibleChart';
  import VibeTimeChart from '../aShare/components/VibeTimeChart.vue';
  import { useResearchSnapshots } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import UsMarketInternals from './UsMarketInternals.vue';
  import UsOverviewHeader from './UsOverviewHeader.vue';

  defineProps<{
    config: MarketTerminalPageConfig;
    marketTabs: Array<{ id: TerminalMarketId; label: string; path: string }>;
  }>();
  const route = useRoute();
  const cache = useResearchSnapshots();
  const market = shallowRef<UsMarketData | null>(cache.get<UsMarketData>('us-market') || null);
  const loading = ref(!market.value);
  const error = ref(false);
  const quoteSection = ref<HTMLElement>();
  const selected = shallowRef<OverviewSeries | null>(null);
  const compare = ref(false);
  let controller: AbortController | undefined;
  const format = (v: string | null) =>
    v === null
      ? '—'
      : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2, minimumFractionDigits: 2 });
  const spy = computed(() => market.value?.benchmarks.find((s) => s.symbol === 'SPY'));
  const canCompare = computed(
    () =>
      selected.value &&
      selected.value.key !== 'SPY' &&
      (selected.value.unit === '美元' ||
        market.value?.benchmarks.some((s) => s.symbol === selected.value?.key)) &&
      Boolean(spy.value?.history.length),
  );
  function inspect(s: OverviewSeries) {
    compare.value = false;
    selected.value = s;
  }
  function jumpToQuotes() {
    quoteSection.value?.scrollIntoView({ block: 'start' });
  }
  watch(
    () => [route.query.section, !!market.value?.overview] as const,
    async ([section, ready]) => {
      if (section === 'quotes' && ready) {
        await nextTick();
        jumpToQuotes();
      }
    },
    { immediate: true, flush: 'post' },
  );
  const chart = computed(() => {
    const s = selected.value;
    const history = s?.history || [];
    const prices = new Map(history.map((p) => [p.date, Number(p.value)]));
    const base = compare.value ? spy.value?.history.find((p) => prices.has(p.date)) : null;
    const sessions = base ? (spy.value?.history || []).filter((p) => p.date >= base.date) : history;
    const initial = base ? prices.get(base.date)! : 1;
    const dates = sessions.map((p) => p.date);
    const series = [
      {
        name: s?.label || '',
        type: 'line' as const,
        color: '#245b9c',
        values: dates.map((d) =>
          prices.has(d) ? prices.get(d)! * (base ? 100 / initial : 1) : null,
        ),
      },
    ];
    if (base)
      series.push({
        name: '标普500 ETF · SPY',
        type: 'line',
        color: '#ad782e',
        values: sessions.map((p) => (Number(p.value) * 100) / Number(base.value)),
      });
    return { dates, series };
  });
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    loading.value = true;
    error.value = false;
    try {
      const result = await getUsMarket(request.signal);
      if (!request.signal.aborted) {
        market.value = result;
        cache.set('us-market', result);
      }
    } catch {
      if (!request.signal.aborted) error.value = true;
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }
  useDashboardRefresh(load, { immediate: !market.value?.overview });
  onBeforeUnmount(() => controller?.abort());
</script>
<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .us-overview {
    display: grid;
    gap: 12px;
    min-width: 0;
  }

  .as-of,
  .observation {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    color: var(--strategy-text-3, #61768e);
    font-size: 12px;
    gap: 10px;
  }

  .as-of {
    justify-content: space-between;
    padding: 0 3px;
  }

  .as-of button,
  .status button {
    border: 0;
    background: none;
    color: #245b9c;
    cursor: pointer;
  }

  .observation {
    margin: 8px 0 15px;
  }

  .observation strong {
    color: var(--strategy-text-1, #152b44);
    font-size: 22px;
  }

  .observation small {
    font-size: 12px;
  }

  .status {
    margin: 0;
    padding: 12px;
    color: #64758b;
  }
</style>
