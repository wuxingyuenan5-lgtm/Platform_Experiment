<template>
  <FinancingChart
    :key="source"
    title="美股仓位"
    :rows="rows"
    :lines="lines"
    :alternate="alternate"
    :primary-label="isResolve ? '净敞口' : '净持仓'"
    :initial-range="1095"
    allow-table
  >
    <template #toolbar>
      <div class="position-options" role="group" aria-label="仓位来源">
        <button
          v-for="item in sources"
          :key="item.key"
          type="button"
          :aria-pressed="source === item.key"
          :class="{ active: source === item.key }"
          @click="source = item.key"
          >{{ item.label }}</button
        >
      </div>
    </template>
    <template #summary>
      <div class="position-summary">
        <span v-if="loading">正在读取持仓…</span>
        <span v-else-if="error">数据读取失败 <button @click="load">重试</button></span>
        <template v-if="latest">
          <span
            >{{ isResolve ? '净敞口' : '净持仓' }}
            <strong>{{ format(latest.net) }}{{ isResolve ? '%' : ' 手' }}</strong></span
          >
          <span
            >较上期
            <strong>{{ format(latest.change, true) }} {{ isResolve ? 'pp' : '手' }}</strong></span
          >
          <span
            >{{ isResolve ? '1年分位' : '5年分位' }}
            <strong>{{
              latest.percentile == null ? '—' : latest.percentile.toFixed(1) + '%'
            }}</strong></span
          >
          <span
            >{{ latest.date }} ·
            {{ data?.status === 'ready' ? (isResolve ? '日度' : '周度报告') : '数据待更新' }}</span
          >
        </template>
        <span>{{
          isResolve ? 'ReSolve 趋势跟踪策略 · ES + NQ 名义净敞口' : 'E-mini 标普500期货 · CFTC TFF'
        }}</span>
        <a v-if="data?.sourceUrl" :href="data.sourceUrl" target="_blank" rel="noopener noreferrer"
          >来源 ↗</a
        >
      </div>
    </template>
  </FinancingChart>
</template>

<script setup lang="ts">
  import { computed, ref, shallowRef } from 'vue';
  import { researchRequest } from '@/api/hedgeResearch';
  import type { IndexValuationChart } from '@/api/equityObservatory';
  import FinancingChart, { type FinanceLine } from '../aShare/components/FinancingChart.vue';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  interface Position {
    date: string;
    net: number;
    change: number | null;
    percentile: number | null;
  }
  interface PositionData {
    status: string;
    sourceUrl: string | null;
    rows: Position[];
  }
  type Source = 'resolve' | 'cftc';
  const sources: Array<{ key: Source; label: string }> = [
    { key: 'resolve', label: 'ReSolve 趋势跟踪' },
    { key: 'cftc', label: 'CFTC 杠杆基金' },
  ];
  const props = defineProps<{ charts: IndexValuationChart[] }>();
  const source = ref<Source>('resolve');
  const isResolve = computed(() => source.value === 'resolve');
  const datasets = shallowRef<Partial<Record<Source, PositionData>>>({});
  const errors = shallowRef<Partial<Record<Source, boolean>>>({});
  const data = computed(() => datasets.value[source.value]);
  const error = computed(() => errors.value[source.value]);
  const loading = ref(true);
  async function load() {
    await Promise.all(
      sources.map(async ({ key }) => {
        try {
          const result = await researchRequest<PositionData>({
            method: 'GET',
            url: '/research/us-leveraged-positioning',
            params: { source: key },
          });
          datasets.value = { ...datasets.value, [key]: result };
          errors.value = { ...errors.value, [key]: false };
        } catch {
          errors.value = { ...errors.value, [key]: true };
        }
      }),
    );
    loading.value = false;
  }
  useDashboardRefresh(load, { intervalMs: 300_000 });
  const latest = computed(() => data.value?.rows.at(-1));
  const rows = computed(() => {
    const prices = new Map(
      props.charts
        .find((chart) => chart.id === 'sp500')
        ?.prices.map((point) => [point.date, point.value]) ?? [],
    );
    return (data.value?.rows ?? []).map((row) => ({ ...row, spx: prices.get(row.date) ?? null }));
  });
  const price: FinanceLine = {
    key: 'spx',
    name: '标普500指数',
    color: '#171c26',
    unit: '点',
    right: true,
  };
  const lines = computed<FinanceLine[]>(() => [
    {
      key: 'net',
      name: isResolve.value ? '美股名义净敞口' : '杠杆基金净持仓',
      color: '#165dff',
      unit: isResolve.value ? '%' : '手',
    },
    {
      key: 'change',
      name: '较上期变化',
      color: '#d18b1f',
      unit: isResolve.value ? 'pp' : '手',
      bar: true,
      defaultSelected: false,
    },
    price,
  ]);
  const alternate = computed(() => ({
    label: '历史分位',
    rows: rows.value,
    lines: [
      {
        key: 'percentile',
        name: isResolve.value ? '净敞口1年分位' : '净持仓5年分位',
        color: '#165dff',
        unit: '%',
      },
      price,
    ],
  }));
  function format(value: number | null, signed = false) {
    return value == null
      ? '—'
      : (signed && value > 0 ? '+' : '') +
          value.toLocaleString('zh-CN', { maximumFractionDigits: isResolve.value ? 2 : 0 });
  }
</script>

<style scoped>
  .position-options {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .position-options button {
    padding: 4px 10px;
    border: 1px solid var(--strategy-border, #d7e3ee);
    border-radius: 6px;
    background: var(--strategy-surface, #fff);
    color: inherit;
    font: inherit;
    font-size: 12px;
    cursor: pointer;
  }

  .position-options button.active {
    background: #edf3ff;
    color: #2563eb;
  }

  .position-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 20px;
    font-size: 12px;
  }

  .position-summary strong {
    margin-left: 4px;
    font-size: 14px;
  }
</style>
