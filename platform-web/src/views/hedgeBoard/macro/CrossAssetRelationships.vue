<template>
  <section class="relationships" aria-label="跨资产轮动">
    <header class="relationship-header">
      <h2>跨资产相关性与领先滞后</h2>
      <div class="relationship-controls">
        <label
          >样本范围
          <select v-model.number="sampleSize">
            <option :value="63">近 63 个交易日</option>
            <option :value="252">近 252 个交易日</option>
            <option :value="756">近 756 个交易日</option>
            <option :value="0">全部</option>
          </select>
        </label>
        <label
          >滚动窗口
          <select v-model.number="rollingSize">
            <option :value="20">20 个交易日</option>
            <option :value="60">60 个交易日</option>
          </select>
        </label>
      </div>
    </header>
    <template v-if="data">
      <p v-if="!coverage" role="status">共同有效样本不足</p>
      <p v-else class="relationship-coverage">
        {{ coverage.start }} 至 {{ coverage.end }} · {{ coverage.n }} 个共同有效收益区间
      </p>
      <div class="pair-list" aria-label="区间相关系数">
        <div v-for="item in summaries" :key="item.pair.id">
          <span class="pair-dot" :style="{ background: item.pair.color }"></span>
          <span>{{ pairLabel(item.pair) }}</span>
          <strong>{{ format(item.value) }}</strong>
        </div>
      </div>
      <div v-if="coverage" class="relationship-charts">
        <article class="relationship-card">
          <ChartExpand title="滚动相关性">
            <h3>滚动相关性</h3>
            <CycleChart :options="rollingOptions" label="三组资产的滚动相关性" />
          </ChartExpand>
        </article>
        <details
          class="relationship-card"
          @toggle="lagOpen = ($event.currentTarget as HTMLDetailsElement).open"
        >
          <summary>领先滞后</summary>
          <template v-if="lagOpen">
            <label
              >资产对
              <select v-model="selectedPair">
                <option v-for="pair in relationshipPairs" :key="pair.id" :value="pair.id">{{
                  pairLabel(pair)
                }}</option>
              </select>
            </label>
            <ChartExpand title="领先滞后">
              <CycleChart :options="lagOptions" :label="pairLabel(activePair) + '领先滞后'" />
              <details>
                <summary>查看数据</summary>
                <div class="lag-data" tabindex="0" role="region" aria-label="领先滞后数据表">
                  <table>
                    <thead
                      ><tr><th>偏移（交易日）</th><th>相关系数</th><th>有效样本</th></tr></thead
                    >
                    <tbody
                      ><tr v-for="item in lags" :key="item.lag">
                        <td>{{ signedLag(item.lag) }}</td
                        ><td>{{ format(item.value) }}</td
                        ><td>{{ item.n }}</td>
                      </tr></tbody
                    >
                  </table>
                </div>
              </details>
            </ChartExpand>
          </template>
        </details>
      </div>
      <p class="relationship-note">
        按 SPY 交易日对齐。GLD、SPY 取美元收盘价，BTC/USDT 取平台归档的币安现货 UTC 日收盘价。
        收益按原报价计算，收盘时点有差异。 正偏移表示左侧标的在前，负偏移表示右侧标的在前。样本不足
        30 个的区间相关系数留空，滚动相关性要求完整窗口。 领先滞后是样本内相关关系。
      </p>
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';
  import type { EChartsOption } from 'echarts';
  import type { CycleInputs } from '@/api/researchCycles';
  import ChartExpand from '../components/ChartExpand.vue';
  import CycleChart from '../components/CycleChart.vue';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import {
    alignCrossAssetReturns,
    relationshipAssets,
    relationshipPairs,
    rollingRelationship,
    shiftedCorrelation,
    type RelationshipPair,
  } from '../charts/crossAssetRelationships';

  const props = defineProps<{ data: CycleInputs }>();
  const lagOpen = ref(false);
  const sampleSize = useResearchViewState('relationship-sample', 252);
  const rollingSize = useResearchViewState('relationship-rolling', 60);
  const selectedPair = useResearchViewState<RelationshipPair['id']>(
    'relationship-pair',
    'gold-spy',
  );
  const activePair = computed(
    () => relationshipPairs.find(({ id }) => id === selectedPair.value) ?? relationshipPairs[0],
  );
  const pairLabel = ({ first, second }: RelationshipPair) =>
    `${relationshipAssets[first].label} / ${relationshipAssets[second].label}`;
  const format = (value: number | null) => (value == null ? '—' : value.toFixed(2));
  const signedLag = (lag: number) => (lag > 0 ? `+${lag}` : String(lag));
  const latestCommonRows = computed(() => {
    const input = relationshipAssets.map(({ id }) => props.data.assets[id]?.observations ?? []);
    const aligned = alignCrossAssetReturns(input);
    const first = aligned.findIndex(({ values }) => values !== null);
    const last = aligned.findLastIndex(({ values }) => values !== null);
    return first < 0 ? [] : aligned.slice(first, last + 1);
  });
  const sample = computed(() =>
    sampleSize.value ? latestCommonRows.value.slice(-sampleSize.value) : latestCommonRows.value,
  );
  const coverage = computed(() => {
    const valid = sample.value.filter(({ values }) => values !== null);
    return valid.length ? { start: valid[0].date, end: valid.at(-1)?.date, n: valid.length } : null;
  });
  const summaries = computed(() =>
    relationshipPairs.map((pair) => ({ pair, ...shiftedCorrelation(sample.value, pair) })),
  );
  const lags = computed(() =>
    Array.from({ length: 21 }, (_, index) => {
      const lag = index - 10;
      return { lag, ...shiftedCorrelation(sample.value, activePair.value, lag) };
    }),
  );
  const axis = { type: 'value', min: -1, max: 1, splitNumber: 4 } as const;
  const chartBase = { animation: false, grid: { top: 36, bottom: 62, left: 44, right: 24 } };
  const rollingOptions = computed<EChartsOption>(() => {
    const source = latestCommonRows.value;
    const count = sample.value.length;
    return {
      ...chartBase,
      legend: { top: 2, type: 'scroll' },
      tooltip: {
        trigger: 'axis',
        confine: true,
        valueFormatter: (value) => (typeof value === 'number' ? format(value) : '—'),
      },
      xAxis: {
        type: 'category',
        data: sample.value.map(({ date }) => date),
        axisLabel: { hideOverlap: true },
      },
      yAxis: axis,
      dataZoom: [{ type: 'slider', bottom: 10, height: 20 }],
      series: relationshipPairs.map((pair) => ({
        type: 'line',
        name: pairLabel(pair),
        data: rollingRelationship(
          source.slice(-count - rollingSize.value + 1),
          pair,
          rollingSize.value,
        )
          .slice(-count)
          .map(({ value }) => value),
        showSymbol: false,
        connectNulls: false,
        itemStyle: { color: pair.color },
      })),
    };
  });
  const lagOptions = computed<EChartsOption>(() => ({
    ...chartBase,
    grid: { ...chartBase.grid, top: 24, bottom: 48 },
    tooltip: {
      trigger: 'axis',
      confine: true,
      formatter: (items) => {
        const first = Array.isArray(items) ? items[0] : items;
        const item = lags.value[first?.dataIndex];
        return item
          ? `偏移 ${signedLag(item.lag)} · 相关系数 ${format(item.value)} · 样本 ${item.n}`
          : '';
      },
    },
    xAxis: {
      type: 'category',
      data: lags.value.map(({ lag }) => signedLag(lag)),
      axisLabel: { hideOverlap: true },
      axisLine: { onZero: false },
    },
    yAxis: axis,
    series: [
      {
        type: 'bar',
        barMaxWidth: 24,
        data: lags.value.map(({ lag, value }) => ({
          value,
          itemStyle: { color: lag === 0 ? '#263c58' : lag < 0 ? '#0e8977' : '#3166df' },
        })),
      },
    ],
  }));
</script>

<style scoped>
  .relationships {
    display: grid;
    gap: 12px;
    min-width: 0;
    color: var(--strategy-text-1);
  }

  .relationship-header,
  .relationship-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .relationship-header {
    justify-content: space-between;
  }

  h2 {
    margin: 0;
    font-size: 17px;
  }

  h3 {
    margin: 0;
    font-size: 14px;
  }

  label {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
  }

  select {
    padding: 5px 8px;
    border: 1px solid var(--strategy-border);
    border-radius: 6px;
    background: var(--strategy-surface);
  }

  select:focus-visible {
    outline: 2px solid #3166df;
    outline-offset: 2px;
  }

  .relationship-coverage,
  .relationship-note {
    margin: 0;
    color: var(--strategy-text-3);
    font-size: 12px;
    line-height: 1.6;
  }

  .pair-list,
  .relationship-charts {
    display: grid;
    gap: 12px;
  }

  .pair-list {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .pair-list > div {
    display: grid;
    grid-template-columns: 8px 1fr auto;
    align-items: center;
    padding: 10px;
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
    background: var(--strategy-surface);
    text-align: left;
    gap: 8px;
  }

  .pair-list strong,
  td {
    font-variant-numeric: tabular-nums;
  }

  .pair-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
  }

  .relationship-charts {
    grid-template-columns: minmax(0, 1fr);
  }

  .relationship-card {
    min-width: 0;
    padding: 12px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);
  }

  .relationship-card :deep(.cycle-plot) {
    height: 320px;
  }

  .relationship-card :deep([aria-modal='true'] .cycle-plot) {
    height: min(70vh, 660px);
  }

  details {
    font-size: 12px;
  }

  summary {
    cursor: pointer;
  }

  .lag-data {
    max-height: 215px;
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    text-align: right;
  }

  th,
  td {
    padding: 5px 8px;
    border-bottom: 1px solid var(--strategy-border);
  }

  @media (max-width: 560px) {
    .pair-list {
      grid-template-columns: 1fr;
    }
  }
</style>
