<template>
  <div class="vibe-trend-charts">
    <MarketStructureChart :rows="rows" />
    <VibeTimeChart
      v-if="showBreadth"
      title="市场宽度"
      y-label="（上涨－下跌）/（上涨＋下跌）× 100%"
      :dates="dates"
      :series="breadthSeries"
    />
  </div>
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import MarketStructureChart from './MarketStructureChart.vue';
  import VibeTimeChart, { type Series } from './VibeTimeChart.vue';

  interface HistoryRow {
    date: string;
    advance?: number | null;
    decline?: number | null;
    limit_up?: number | null;
    limit_down?: number | null;
    market_breadth?: number | null;
    csi300Close?: number | string | null;
  }
  const props = defineProps<{
    showBreadth?: boolean;
    rows: HistoryRow[];
  }>();
  const dates = computed(() => props.rows.map((row) => row.date));
  const breadthSeries = computed<Series[]>(() => [
    {
      name: '市场宽度',
      values: props.rows.map((row) => row.market_breadth),
      type: 'line',
      color: '#123d68',
      percent: true,
      domain: [-1, 1],
      ticks: [1, 0.5, 0, -0.5, -1],
    },
  ]);
</script>

<style scoped>
  .vibe-trend-charts {
    display: grid;
    gap: 14px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
  }

  .vibe-trend-charts > :first-child,
  .vibe-trend-charts > :only-child {
    grid-column: 1 / -1;
  }

  @container ashare-overview (max-width: 1000px) {
    .vibe-trend-charts {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
