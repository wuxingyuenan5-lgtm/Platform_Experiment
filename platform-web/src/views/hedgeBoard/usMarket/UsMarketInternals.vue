<template>
  <section class="object-workspace us-internals" aria-label="美股市场内部结构">
    <section class="object-card object-summary-card">
      <header class="object-heading"
        ><h3>观察池涨跌结构</h3
        ><span class="object-source"
          >{{ market.asOf }} · {{ breadth.valid }} / {{ breadth.expected }} 只股票</span
        ></header
      >
      <div class="breadth-strip">
        <div
          ><span>上涨家数</span
          ><strong class="positive">{{ breadth.valid ? breadth.advancing : '—' }}</strong></div
        >
        <div
          ><span>下跌家数</span
          ><strong class="negative">{{ breadth.valid ? breadth.declining : '—' }}</strong></div
        >
        <div
          ><span>平盘家数</span><strong>{{ breadth.valid ? breadth.unchanged : '—' }}</strong></div
        >
        <div
          ><span>净上涨家数</span
          ><strong :class="tone(netBreadth)">{{
            breadth.valid ? signed(netBreadth) : '—'
          }}</strong></div
        >
        <div
          ><span>市场宽度</span
          ><strong :class="tone(latestBreadth)">{{ pct(latestBreadth) }}</strong></div
        >
        <div
          ><span>252日新高 / 新低</span
          ><strong>{{ annual?.valid ? annual.highs + ' / ' + annual.lows : '—' }}</strong></div
        >
      </div>
    </section>
    <VibeTimeChart
      title="观察池市场宽度与均线参与率"
      alternate-title="均线参与与区间新高低"
      y-label="百分比"
      compact-plot
      :initial-window="63"
      :dates="historyDates"
      :series="historySeries"
    >
      <template #alternate>
        <div class="object-table"
          ><table
            ><thead
              ><tr><th>窗口</th><th>站上均线</th><th>新高</th><th>新低</th><th>有效</th></tr></thead
            >
            <tbody
              ><tr v-for="p in breadth.participation" :key="p.period"
                ><th>{{ p.period }}日</th><td>{{ pct(p.abovePct) }}</td
                ><td>{{ p.valid ? p.highs : '—' }}</td
                ><td>{{ p.valid ? p.lows : '—' }}</td
                ><td>{{ p.valid }} / {{ breadth.expected }}</td></tr
              ></tbody
            ></table
          ></div
        >
        <p class="object-source"
          >新高低按窗口内收盘价统计，含持平极值。仅纳入该窗口历史完整的股票。</p
        >
      </template>
    </VibeTimeChart>
    <section class="object-card leadership-card">
      <header class="object-heading"
        ><h3>观察池个股排行</h3
        ><div class="object-tabs rank-tabs" aria-label="个股排行口径"
          ><button
            v-for="tab in leaderTabs"
            :key="tab.key"
            class="object-button"
            :aria-pressed="leaderTab === tab.key"
            @click="leaderTab = tab.key"
            >{{ tab.label }}</button
          ></div
        ></header
      >
      <div class="object-table"
        ><table
          ><thead
            ><tr
              ><th>股票</th><th>当日</th><th v-if="leaderTab !== 'active'">5日</th
              ><th v-if="leaderTab !== 'active'">20日</th
              ><th v-if="leaderTab === 'active'">成交量（万股）</th
              ><th v-if="leaderTab === 'active'">量比</th></tr
            ></thead
          ><tbody
            ><tr v-for="row in leaderRows" :key="row.symbol"
              ><th
                ><button class="symbol" @click="$emit('inspect', row)">{{ row.symbol }}</button
                ><small :title="row.label">{{ row.label }}</small></th
              ><td :class="tone(row.change)">{{ pct(row.change) }}</td
              ><td v-if="leaderTab !== 'active'" :class="tone(row.return5)">{{
                pct(row.return5)
              }}</td
              ><td v-if="leaderTab !== 'active'" :class="tone(row.return20)">{{
                pct(row.return20)
              }}</td
              ><td v-if="leaderTab === 'active'">{{
                row.volume === null
                  ? '—'
                  : (Number(row.volume) / 10000).toLocaleString('zh-CN', {
                      maximumFractionDigits: 1,
                    })
              }}</td
              ><td v-if="leaderTab === 'active'">{{ multiple(row.volumeMultiple) }}</td></tr
            ></tbody
          ></table
        ></div
      >
      <p v-if="!leaderRows.length" class="object-source">当前口径暂无符合条件的股票。</p>
      <p class="object-source"
        >{{
          leaderTab === 'active'
            ? '量比为当日成交量 / 此前20个交易日均量。有效 ' +
              overview.stocks.volumeCoverage +
              ' / ' +
              breadth.expected +
              ' 只。'
            : '按当日收盘涨跌幅排序。'
        }}
        · Yahoo Finance</p
      >
    </section>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';
  import type { OverviewSeries, UsOverview } from '@/api/usOverview';
  import type { UsMarketData } from '@/api/usMarket';
  import VibeTimeChart from '../aShare/components/VibeTimeChart.vue';

  const props = defineProps<{ overview: UsOverview; market: UsMarketData }>();
  defineEmits<{ (event: 'inspect', series: OverviewSeries): void }>();
  const leaderTab = ref<'gainers' | 'decliners' | 'active'>('gainers');
  const leaderTabs = [
    { key: 'gainers', label: '领涨' },
    { key: 'decliners', label: '领跌' },
    { key: 'active', label: '相对放量' },
  ] as const;
  const breadth = computed(() => props.overview.breadth);
  const annual = computed(() => breadth.value.participation.find((p) => p.period === 252));
  const latestBreadth = computed(() => props.overview.breadthHistory.at(-1)?.netPct ?? null);
  const historyDates = computed(() => props.overview.breadthHistory.map((point) => point.date));
  const historySeries = computed(() => [
    {
      name: '市场宽度',
      values: props.overview.breadthHistory.map((point) => numberValue(point.netPct)),
      type: 'line' as const,
      color: '#4d82b4',
      unit: '%',
    },
    {
      name: '站上20日均线',
      values: props.overview.breadthHistory.map((point) => numberValue(point.above20Pct)),
      type: 'line' as const,
      color: '#aec6da',
      unit: '%',
    },
  ]);
  const netBreadth = computed(() => breadth.value.advancing - breadth.value.declining);
  const leaderRows = computed(() => props.overview.stocks?.[leaderTab.value] || []);
  const numberValue = (value: string | number | null | undefined) =>
    value == null || !Number.isFinite(Number(value)) ? null : Number(value);
  const signed = (value: number) => (value > 0 ? '+' : '') + value;
  const pct = (value: string | number | null | undefined) =>
    numberValue(value) === null ? '—' : Number(value).toFixed(1) + '%';
  const multiple = (value: string | null | undefined) =>
    numberValue(value) === null ? '—' : Number(value).toFixed(2) + ' 倍';
  const tone = (value: string | number | null | undefined) => {
    const n = numberValue(value);
    return n === null || n === 0 ? '' : n > 0 ? 'positive' : 'negative';
  };
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .us-internals {
    display: grid;
    gap: 12px;
    min-width: 0;
  }

  .object-summary-card,
  .leadership-card {
    min-width: 0;
  }

  .breadth-strip {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    font-variant-numeric: tabular-nums;
  }

  .breadth-strip div {
    padding: 3px 12px;
    border-left: 1px solid #dce4ed;
  }

  .breadth-strip span {
    display: block;
    color: #60758f;
    font-size: 12px;
  }

  .breadth-strip strong {
    font-size: 21px;
  }

  .object-heading {
    margin-bottom: 8px;
  }

  .object-heading h3 {
    font-size: 16px;
  }

  .rank-tabs {
    margin: 0;
    padding: 2px;
    border: 0;
  }

  .rank-tabs button {
    min-height: 28px;
    padding: 3px 7px;
  }

  .leadership-card td,
  .leadership-card th {
    padding: 6px 7px;
  }

  .leadership-card th small {
    max-width: 150px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .object-table {
    scrollbar-width: thin;
  }

  .leadership-card .object-table {
    max-height: 400px;
    overflow: auto;
  }

  @media (max-width: 800px) {
    .breadth-strip {
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 11px 0;
    }
  }

  @media (max-width: 450px) {
    .breadth-strip div {
      padding: 2px 6px;
    }

    .breadth-strip strong {
      font-size: 18px;
    }
  }

  @media (min-width: 851px) {
    .us-internals {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .object-summary-card {
      grid-column: 1 / -1;
    }
  }

  .symbol {
    padding: 0;
    border: 0;
    background: transparent;
    color: #1d4ed8;
    font: inherit;
    cursor: pointer;
  }

  .positive {
    color: #cc504a !important;
  }

  .negative {
    color: #13866b !important;
  }

  @media (max-width: 600px) {
    .object-summary {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .leadership-card table {
      min-width: 560px;
    }

    .object-heading {
      align-items: flex-start;
    }
  }
</style>
