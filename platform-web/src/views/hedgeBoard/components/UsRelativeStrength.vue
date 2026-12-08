<template>
  <section class="relative-strength object-card" aria-label="美股相对强弱">
    <p v-if="loading" role="status">正在读取相对价格…</p>
    <p v-else-if="error" class="object-note" role="alert"
      >相对价格读取失败。<button type="button" class="object-button" @click="load">重试</button></p
    >
    <p
      v-if="data?.status === 'stale' || data?.sectionStatus?.market === 'stale'"
      class="object-note"
      role="status"
      >数据状态：陈旧，沿用最近有效收盘。</p
    >
    <VibeTimeChart
      v-if="hasRatios"
      title="风格相对走势"
      alternate-title="查看数据"
      :y-label="ratioChart.dates.length ? ratioChart.dates[0] + ' = 100' : '基期 = 100'"
      :initial-window="0"
      :dates="ratioChart.dates"
      :series="ratioChart.series"
      compact-plot
    >
      <template #heading-controls="{ showAlternate }">
        <select v-if="!showAlternate" v-model.number="windowDays" aria-label="图表窗口">
          <option :value="0">近5年</option>
          <option :value="260">260个交易日</option>
          <option :value="60">60个交易日</option>
          <option :value="20">20个交易日</option>
        </select>
      </template>
      <template #empty>所选区间缺少可对照的共同收盘日。</template>
      <template #alternate>
        <div class="object-table" tabindex="0" role="region" aria-label="相对价格比值"
          ><table
            ><thead
              ><tr
                ><th>比值</th><th>最新比值</th><th>20日变化</th><th>距60日均线</th><th>日期</th></tr
              ></thead
            ><tbody>
              <tr v-for="row in ratioRows" :key="row.symbols"
                ><th
                  ><span>{{ ratioName(row.symbols) }}</span
                  ><small>{{ row.symbols }}</small></th
                ><td>{{ formatRatio(row.close) }}</td
                ><td :class="tone(row.return20)">{{ signed(row.return20) }}</td
                ><td :class="tone(row.deviation60)">{{ signed(row.deviation60) }}</td
                ><td>{{ row.date || '—' }}</td></tr
              >
            </tbody></table
          ></div
        >
      </template>
    </VibeTimeChart>
    <p v-else-if="!loading && !error" class="object-note" role="status">暂无可用的相对价格历史。</p>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, shallowRef } from 'vue';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import { getEquityObservatory, type EquityObservatory } from '@/api/equityObservatory';
  import VibeTimeChart from '../aShare/components/VibeTimeChart.vue';
  import { windowStart } from './indexValuationStats';

  const windowDays = ref(260);
  const data = shallowRef<EquityObservatory>();
  const loading = ref(false),
    error = ref(false);
  let controller: AbortController | undefined;
  const ratioRows = computed(() =>
    (data.value?.ratios || []).filter((row) =>
      ['RSP / SPY', 'IWM / SPY', 'QQQ / SPY'].includes(row.symbols || ''),
    ),
  );
  const hasRatios = computed(() => ratioRows.value.some((row) => row.date));
  const ratioChart = computed(() => {
    const rows = ratioRows.value;
    const maps = rows.map(
      (row) =>
        new Map(
          (row.history || []).flatMap((p) =>
            Number(p.value) > 0 ? [[p.date, Number(p.value)] as const] : [],
          ),
        ),
    );
    const observations = [...new Set(maps.flatMap((m) => [...m.keys()]))].sort();
    const latest = observations.at(-1);
    const days = windowDays.value
      ? observations.slice(-windowDays.value)
      : latest
      ? observations.filter((day) => day >= windowStart(5, latest))
      : [];
    const baseDay = days.find((day) => maps.length && maps.every((m) => m.has(day)));
    if (!baseDay) return { dates: [], series: [] };
    const dates = days.filter((day) => day >= baseDay);
    return {
      dates,
      series: rows.flatMap((row, index) => {
        const base = maps[index].get(baseDay);
        return base
          ? [
              {
                name: ratioName(row.symbols),
                type: 'line' as const,
                color: ['#275da7', '#008984', '#b36b32'][index],
                values: dates.map((day) => {
                  const value = maps[index].get(day);
                  return value == null ? null : (value / base) * 100;
                }),
              },
            ]
          : [];
      }),
    };
  });
  function ratioName(symbols?: string) {
    return (
      {
        'RSP / SPY': '等权 / 市值加权',
        'IWM / SPY': '小盘 / 大盘',
        'QQQ / SPY': '纳指100 / 标普500',
      }[symbols || ''] ||
      symbols ||
      '—'
    );
  }
  function formatRatio(value: unknown) {
    return value == null ? '—' : Number(value).toFixed(4);
  }
  function signed(value: unknown) {
    return value == null ? '—' : `${Number(value) > 0 ? '+' : ''}${Number(value).toFixed(2)}%`;
  }
  function tone(value: unknown) {
    return value == null
      ? ''
      : Number(value) > 0
      ? 'positive'
      : Number(value) < 0
      ? 'negative'
      : '';
  }
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    loading.value = true;
    error.value = false;
    try {
      const result = await getEquityObservatory('us', request.signal, 'structure');
      if (!request.signal.aborted) data.value = result;
    } catch {
      if (!request.signal.aborted) error.value = true;
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }
  useDashboardRefresh(load, { immediate: true });
  onBeforeUnmount(() => controller?.abort());
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .relative-strength {
    min-width: 0;
  }

  select {
    padding: 5px 8px;
    border: 1px solid #d9e3ee;
    border-radius: 6px;
    background: #fff;
    color: inherit;
  }

  .object-table {
    overflow-x: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }

  th,
  td {
    padding: 9px 10px;
    border-bottom: 1px solid #e1e8f0;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child,
  td:first-child {
    text-align: left;
  }

  th small {
    display: block;
    margin-top: 3px;
    color: #71869d;
    font-size: 11px;
    font-weight: 400;
  }

  .positive {
    color: #b2383f;
  }

  .negative {
    color: #00877c;
  }

  :deep([aria-label='风格相对走势历史范围']) {
    display: none;
  }
</style>
