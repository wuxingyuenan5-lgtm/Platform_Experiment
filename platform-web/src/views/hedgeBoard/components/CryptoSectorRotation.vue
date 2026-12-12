<template>
  <section class="crypto-rotation" aria-labelledby="crypto-rotation-title">
    <header>
      <h2 id="crypto-rotation-title">板块轮动</h2>
      <span v-if="loading" role="status">正在读取行情…</span>
      <span v-else-if="!cutoffDate" role="status">板块收盘历史暂不可用</span>
      <span v-else>{{ cutoffDate }}<template v-if="stale"> · 最近保留的数据</template></span>
    </header>
    <div class="table-scroll" tabindex="0" role="region" aria-label="加密板块收益">
      <table>
        <thead>
          <tr>
            <th scope="col">板块</th>
            <th
              v-for="(label, column) in columns"
              :key="label"
              scope="col"
              :aria-sort="column === sortColumn ? (ascending ? 'ascending' : 'descending') : 'none'"
            >
              <button type="button" @click="sortBy(column)">
                {{ label }}
                <span v-if="column === sortColumn" aria-hidden="true">{{
                  ascending ? '↑' : '↓'
                }}</span>
              </button>
            </th>
            <th scope="col" title="最新一个自然日计入等权收益的成分数">有效成分</th>
          </tr>
        </thead>
        <tbody>
          <tr class="benchmark-row">
            <th scope="row">BTC 基准</th>
            <td v-for="(value, i) in rotation.benchmark" :key="i" :data-tone="tone(value)">
              {{ formatReturn(value) }}
            </td>
            <td>—</td>
            <td>—</td>
          </tr>
          <tr
            v-for="group in sortedGroups"
            :key="group.name"
            :class="{ selected: selected === group.name }"
          >
            <th scope="row">
              <button
                type="button"
                class="sector-button"
                :aria-expanded="selected === group.name"
                :aria-controls="selected === group.name ? 'crypto-rotation-detail' : undefined"
                @click="selected = selected === group.name ? null : group.name"
              >
                {{ group.name }}
                <span aria-hidden="true">{{ selected === group.name ? '▾' : '▸' }}</span>
              </button>
            </th>
            <td v-for="(value, i) in group.returns" :key="i" :data-tone="tone(value)">
              {{ formatReturn(value) }}
            </td>
            <td :data-tone="tone(group.excess)">{{ formatReturn(group.excess, ' pp') }}</td>
            <td>{{ group.covered }} / {{ group.members.length }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <section
      v-if="activeGroup"
      id="crypto-rotation-detail"
      :key="activeGroup.name"
      class="rotation-detail"
    >
      <h3>{{ activeGroup.name }} · 成分</h3>
      <div
        class="table-scroll"
        tabindex="0"
        role="region"
        :aria-label="`${activeGroup.name}成分收益`"
      >
        <table>
          <thead>
            <tr>
              <th scope="col">代币</th>
              <th scope="col">标签</th>
              <th v-for="period in rotationPeriods" :key="period" scope="col">{{ period }}日</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="member in activeGroup.members" :key="member.symbol">
              <th scope="row">{{ member.symbol }}</th>
              <td>{{ member.tag }}</td>
              <td v-for="(value, i) in member.returns" :key="i" :data-tone="tone(value)">
                {{ formatReturn(value) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <VibeTimeChart
        :title="`${activeGroup.name} · 等权走势`"
        :y-label="chart.dates.length ? `${chart.dates[0]}＝100` : '基期＝100'"
        :dates="chart.dates"
        :series="chart.series"
      />
    </section>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue';
  import { getMarketDetail, type MarketDetailResponse } from '@/api/hedgeResearch';
  import VibeTimeChart, { type Series } from '../aShare/components/VibeTimeChart.vue';
  import { cryptoSectorRotation, rotationPeriods } from './cryptoSectorRotation';

  const columns = ['1日涨跌', '7日涨跌', '30日涨跌', '30日超额 / BTC'];
  const snapshot = shallowRef<MarketDetailResponse>();
  const loading = ref(true);
  const sortColumn = ref(1);
  const ascending = ref(false);
  const selected = ref<string | null>(null);
  const rotation = computed(() => cryptoSectorRotation(snapshot.value?.rows ?? []));
  const dayLabel = (time: number) => new Date(time).toISOString().slice(0, 10);
  const cutoffDate = computed(() => {
    const cutoff = rotation.value.cutoff;
    return cutoff == null ? null : dayLabel(cutoff);
  });
  const stale = computed(() => snapshot.value?.status === 'stale');
  const sortedGroups = computed(() => {
    const column = sortColumn.value;
    const value = (group: (typeof rotation.value.groups)[number]) =>
      column < rotationPeriods.length ? group.returns[column] : group.excess;
    return [...rotation.value.groups].sort((a, b) => {
      const left = value(a);
      const right = value(b);
      if (left == null) return right == null ? 0 : 1;
      if (right == null) return -1;
      return ascending.value ? left - right : right - left;
    });
  });
  const activeGroup = computed(() =>
    rotation.value.groups.find(({ name }) => name === selected.value),
  );
  const chart = computed(() => {
    const group = activeGroup.value;
    if (!group?.dates.length) return { dates: [], series: [] };
    const btc = rotation.value.btc;
    const firstShared = group.dates.findIndex((day) => btc.has(day));
    const start = Math.max(0, firstShared);
    const days = group.dates.slice(start);
    const base = group.index[start];
    const series: Series[] = [
      {
        name: group.name,
        values: group.index.slice(start).map((value) => (value / base) * 100),
        type: 'line',
        color: '#295fcc',
      },
    ];
    const btcBase = btc.get(days[0]);
    if (btcBase != null) {
      series.push({
        name: 'BTC 基准',
        values: days.map((day) => {
          const close = btc.get(day);
          return close == null ? null : (close / btcBase) * 100;
        }),
        type: 'line',
        color: '#d08512',
      });
    }
    return { dates: days.map(dayLabel), series };
  });

  function sortBy(column: number) {
    ascending.value = column === sortColumn.value && !ascending.value;
    sortColumn.value = column;
  }

  function formatReturn(value: number | null, unit = '%') {
    if (value == null) return '—';
    const rounded = Math.round(value * 10000) / 100;
    return `${rounded > 0 ? '+' : ''}${rounded.toFixed(2)}${unit}`;
  }

  function tone(value: number | null) {
    if (value == null || Math.abs(value) < 0.00005) return undefined;
    if (value > 0) return value >= 0.05 ? 'up-strong' : 'up';
    return value <= -0.05 ? 'down-strong' : 'down';
  }

  const controller = new AbortController();
  onBeforeUnmount(() => controller.abort());
  onMounted(async () => {
    try {
      snapshot.value = await getMarketDetail('crypto', controller.signal, true);
    } catch {
      snapshot.value = undefined;
    } finally {
      loading.value = false;
    }
  });
</script>

<style scoped>
  .crypto-rotation {
    padding: 16px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
  }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 4px 12px;
    margin-bottom: 10px;
  }

  h2,
  h3 {
    margin: 0;
    color: inherit;
    font-size: 15px;
    font-weight: 650;
  }

  header span {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .table-scroll {
    max-width: 100%;
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: 490px;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  th,
  td {
    padding: 7px 9px;
    border-bottom: 1px solid var(--strategy-border);
    text-align: right;
  }

  th:first-child {
    text-align: left;
  }

  th {
    font-weight: 600;
  }

  th button {
    padding: 2px 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  th button:hover,
  .selected .sector-button {
    color: var(--strategy-accent);
  }

  .benchmark-row,
  .selected {
    background: var(--strategy-surface-2);
  }

  td[data-tone^='up'] {
    background: rgb(216 74 88 / 9%);
    color: var(--strategy-up, #b83245);
  }

  td[data-tone^='down'] {
    background: rgb(5 132 114 / 9%);
    color: var(--strategy-down, #087060);
  }

  td[data-tone='up-strong'] {
    background: rgb(216 74 88 / 20%);
  }

  td[data-tone='down-strong'] {
    background: rgb(5 132 114 / 20%);
  }

  .rotation-detail {
    display: grid;
    gap: 12px;
    margin-top: 18px;
  }
</style>
