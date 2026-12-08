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
    <p v-if="error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
    <p v-if="!data && !error" role="status">正在读取跨资产价格…</p>
    <template v-if="data">
      <p v-if="!coverage" role="status">共同有效样本不足</p>
      <p v-else class="relationship-coverage">
        {{ coverage.start }} 至 {{ coverage.end }} · {{ coverage.n }} 个共同有效收益区间
      </p>
      <div class="pair-list" role="group" aria-label="领先滞后资产对">
        <button
          v-for="item in summaries"
          :key="item.pair.id"
          type="button"
          :aria-pressed="selectedPair === item.pair.id"
          @click="selectedPair = item.pair.id"
        >
          <span class="pair-dot" :style="{ background: item.pair.color }"></span>
          <span>{{ pairLabel(item.pair) }}</span>
          <strong>{{ format(item.value) }}</strong>
        </button>
      </div>
      <div v-if="coverage" class="relationship-charts">
        <article class="relationship-card">
          <ChartExpand title="滚动相关性">
            <h3>滚动相关性</h3>
            <CycleChart :options="rollingOptions" label="三组资产的滚动相关性" />
          </ChartExpand>
        </article>
        <article class="relationship-card">
          <ChartExpand title="领先滞后">
            <h3
              >领先滞后 <small>{{ pairLabel(activePair) }}</small></h3
            >
            <CycleChart :options="lagOptions" :label="pairLabel(activePair) + '领先滞后'" />
            <details>
              <summary>查看数据</summary>
              <div class="lag-data" tabindex="0" role="region" aria-label="领先滞后数据表">
                <table>
                  <thead
                    ><tr><th>偏移（交易日）</th><th>相关系数</th><th>有效样本</th></tr></thead
                  >
                  <tbody>
                    <tr v-for="item in lags" :key="item.lag">
                      <td>{{ signedLag(item.lag) }}</td
                      ><td>{{ format(item.value) }}</td
                      ><td>{{ item.n }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </details>
          </ChartExpand>
        </article>
      </div>
      <p class="relationship-note">
        美元价格收益，按 SPY 的交易日期对齐。GLD 和 SPY 使用收盘价，BTC
        使用跨交易所美元日均价，观测时点有差异。
        正偏移表示左侧标的在前，负偏移表示右侧标的在前。样本不足 30
        个的区间相关系数留空，滚动相关性要求完整窗口。 领先滞后是样本内相关关系。
      </p>
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, shallowRef, ref } from 'vue';
  import type { EChartsOption } from 'echarts';
  import { readCycleInputs, type CycleInputs } from '@/api/researchCycles';
  import ChartExpand from '../components/ChartExpand.vue';
  import CycleChart from '../components/CycleChart.vue';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import {
    alignCrossAssetReturns,
    relationshipAssets,
    relationshipPairs,
    rollingRelationship,
    shiftedCorrelation,
    type RelationshipPair,
  } from '../charts/crossAssetRelationships';

  const data = shallowRef<CycleInputs>();
  const error = ref('');
  let controller: AbortController | undefined;
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    try {
      const result = await readCycleInputs(request.signal);
      if (!request.signal.aborted) {
        data.value = result;
        error.value = '';
      }
    } catch {
      if (!request.signal.aborted) error.value = '价格数据读取失败';
    }
  }
  useDashboardRefresh(load, { intervalMs: 300_000 });
  onBeforeUnmount(() => controller?.abort());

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
    const input = relationshipAssets.map(({ id }) => data.value?.assets[id]?.observations ?? []);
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

  h3 small {
    margin-left: 6px;
    color: var(--strategy-text-3);
    font-weight: 400;
  }

  label {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
  }

  select,
  button {
    padding: 5px 8px;
    border: 1px solid var(--strategy-border);
    border-radius: 6px;
    background: var(--strategy-surface);
  }

  button:focus-visible,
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

  .pair-list button {
    display: grid;
    grid-template-columns: 8px 1fr auto;
    align-items: center;
    gap: 8px;
    padding: 10px;
    text-align: left;
  }

  .pair-list button[aria-pressed='true'] {
    border-color: #86a9ff;
    background: #eef4ff;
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
    grid-template-columns: repeat(2, minmax(0, 1fr));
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

  @media (max-width: 980px) {
    .relationship-charts {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 560px) {
    .pair-list {
      grid-template-columns: 1fr;
    }
  }
</style>
