<template>
  <MarketTerminalPage
    view="summary"
    :config="summaryConfig"
    :market-tabs="marketTabs"
    @select-instrument="openInstrument"
  >
    <template #summary-info>
      <button
        v-for="s in overview.indicators"
        :key="s.key"
        type="button"
        class="meta-action market-terminal__info-card"
        :disabled="!s.history.length"
        @click="emit('inspect', s)"
      >
        <span>{{ s.label }}</span>
        <strong>{{ display(s.value, s.unit) }}</strong>
        <small v-if="s.change !== null"
          >{{ change(s.change, s.changeUnit) }} · {{ s.date?.slice(5) }}</small
        >
        <small v-else>{{ s.date || '暂无观测' }}</small>
        <small v-if="s.status === 'stale' || s.status === 'partial'">{{
          s.status === 'stale' ? '待更新' : '部分缺数'
        }}</small>
      </button>
    </template>
  </MarketTerminalPage>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import type { UsMarketData } from '@/api/usMarket';
  import type { OverviewSeries, UsOverview } from '@/api/usOverview';
  import type {
    MarketTerminalPageConfig,
    TerminalMarketId,
    OverviewCard,
  } from '../nativeData/marketTerminal';
  import MarketTerminalPage from '../components/MarketTerminalPage.vue';

  const props = defineProps<{
    market: UsMarketData;
    overview: UsOverview;
    config: MarketTerminalPageConfig;
    marketTabs: Array<{ id: TerminalMarketId; label: string; path: string }>;
  }>();
  const emit = defineEmits<{ inspect: [series: OverviewSeries] }>();
  const instruments = computed(
    () => new Map([...props.market.benchmarks, ...props.market.styles].map((r) => [r.symbol, r])),
  );
  const display = (v: string | null, unit: string) =>
    v == null
      ? '—'
      : Number(v).toLocaleString('zh-CN', {
          minimumFractionDigits: unit === '比值' ? 4 : 2,
          maximumFractionDigits: unit === '比值' ? 4 : 2,
        }) + (unit === '比值' ? '' : unit);
  const change = (v: string | null, unit: string) =>
    v == null ? '—' : (Number(v) > 0 ? '+' : '') + display(v, unit);
  const summaryConfig = computed<MarketTerminalPageConfig>(() => {
    const cards: OverviewCard[] = [];
    for (const symbol of ['SPY', '^NDX', '^DJI', 'IWM', 'MDY', 'RSP']) {
      const row = instruments.value.get(symbol);
      if (!row) continue;
      const daily = row.periodReturns.d1;
      cards.push({
        id: symbol,
        label: row.name,
        symbol,
        price:
          display(row.close, row.unit) +
          (row.status === 'ready' ? '' : ' · ' + (row.observationDate || '暂无收盘')),
        change: change(daily, '%'),
        tone:
          daily == null || Number(daily) === 0
            ? 'neutral'
            : Number(daily) > 0
            ? 'positive'
            : 'negative',
        spark: row.history.slice(-30).map((p) => Number(p.value)),
      });
    }
    return {
      ...props.config,
      overviewCards: cards,
      overviewChip: '近30个交易日',
      breadthCards: [],
      volatilityCards: [],
      detailGroups: [],
      rotationHeatmap: [],
    };
  });
  function openInstrument(symbol: string) {
    const r = instruments.value.get(symbol);
    if (r)
      emit('inspect', {
        key: r.symbol,
        label: r.name,
        unit: r.unit,
        date: r.observationDate,
        source: r.source,
        sourceUrl: r.sourceUrl,
        status: r.status,
        value: r.close,
        change: r.periodReturns.d1,
        changeUnit: '%',
        history: r.history,
      });
  }
</script>
