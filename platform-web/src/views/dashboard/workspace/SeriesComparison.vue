<template
  ><div
    ><p v-if="loading" role="status">正在读取数据…</p
    ><p v-if="error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p
    ><FinancingChart
      embedded
      independent-dates
      v-if="card.display !== 'table' && hasValues"
      :title="card.title"
      :rows="rows"
      :lines="lines"
    /><div v-else-if="card.display === 'table' && rows.length" ref="table" class="series-table"
      ><table
        ><thead
          ><tr
            ><th>日期</th
            ><th v-for="line in lines" :key="line.key">{{ line.name }}（{{ line.unit }}）</th></tr
          ></thead
        ><tbody
          ><tr v-for="row in tableRows" :key="row.date"
            ><td>{{ row.date }}</td
            ><td v-for="line in lines" :key="line.key">{{
              formatCell(row[line.key as 'a' | 'b'])
            }}</td></tr
          ></tbody
        ></table
      ></div
    ><p v-else-if="!loading && !error">所选范围暂无有效数据</p
    ><nav v-if="card.display === 'table' && rows.length" class="pagination" aria-label="数据表分页"
      ><button type="button" :disabled="tablePage === 0" @click="tablePage--">上一页</button
      ><span>{{ tablePage + 1 }} / {{ Math.ceil(rows.length / 100) }} 页 · {{ rows.length }}条</span
      ><button type="button" :disabled="(tablePage + 1) * 100 >= rows.length" @click="tablePage++"
        >下一页</button
      ></nav
    >
    <footer>
      <span v-for="item in details" :key="item.id">{{ item.text }}</span>
      <template v-for="source in chartSources" :key="source.key">
        <a v-if="source.url" :href="source.url" target="_blank" rel="noopener noreferrer"
          >来源：{{ source.name }} ↗</a
        >
        <span v-else>来源：{{ source.name }}</span>
      </template>
    </footer></div
  ></template
>
<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import { groupChartSources } from '@/utils/chartSources';
  import { seriesChoices, seriesFrequency, seriesGaps } from './seriesQuality';
  import { loadChartSeries, type SeriesData, type WorkspaceCard } from '@/api/workspace';
  import FinancingChart from '@/views/hedgeBoard/aShare/components/FinancingChart.vue';

  const props = defineProps<{ card: WorkspaceCard }>();
  const sources = shallowRef<SeriesData[]>([]),
    loading = ref(false),
    error = ref('');
  const chartSources = computed(() => groupChartSources(sources.value));
  const choices = computed(() => seriesChoices(sources.value));
  const details = computed(() =>
    sources.value.map((s) => ({
      id: s.id,
      text: [
        choices.value.get(s.id)?.title,
        seriesFrequency(s),
        '最新观测 ' + (s.asOf || '—'),
        seriesGaps(s),
        s.isStale ? '来源标记为陈旧' : '',
      ]
        .filter(Boolean)
        .join(' · '),
    })),
  );
  // Retain only this card's currently selected series, including in-flight requests.
  const requests = new Map<string, { controller: AbortController; result: Promise<SeriesData> }>();
  let generation = 0;
  function discardExcept(ids: string[]) {
    for (const [id, request] of requests) {
      if (!ids.includes(id)) {
        request.controller.abort();
        requests.delete(id);
      }
    }
  }
  function loadSource(id: string) {
    const existing = requests.get(id);
    if (existing) return existing.result;
    const controller = new AbortController();
    const result = loadChartSeries(id, controller.signal).catch((e) => {
      if (!controller.signal.aborted) requests.delete(id);
      throw e;
    });
    requests.set(id, { controller, result });
    return result;
  }
  async function load() {
    const active = ++generation;
    const ids = [...new Set([props.card.seriesA, props.card.seriesB].filter(Boolean))];
    discardExcept(ids);
    loading.value = true;
    error.value = '';
    sources.value = [];
    try {
      const result = await Promise.all(ids.map(loadSource));
      if (active === generation) sources.value = result;
    } catch {
      if (active === generation) error.value = '指标数据读取失败';
    } finally {
      if (active === generation) loading.value = false;
    }
  }
  watch([() => props.card.seriesA, () => props.card.seriesB], load, { immediate: true });
  onBeforeUnmount(() => {
    generation++;
    discardExcept([]);
  });
  const standard = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6 });
  const small = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 6 });
  const formatCell = (v?: number | null) =>
    v == null ? '—' : Math.abs(v) < 0.000001 ? small.format(v) : standard.format(v);
  const numeric = (v: string | number | null) =>
    v == null || (typeof v === 'string' && !v.trim()) || !Number.isFinite(Number(v))
      ? null
      : Number(v);
  const histories = computed(() =>
    sources.value.map((s) => {
      const gaps = new Set(s.coverage?.missingDates);
      const points = [...s.observations, ...Array.from(gaps, (date) => ({ date, value: null }))];
      return { gaps, points: points.sort((a, b) => a.date.localeCompare(b.date)) };
    }),
  );
  const rows = computed(() => {
    const { start, end, transform, display } = props.card;
    const map = new Map<string, { date: string; a?: number | null; b?: number | null }>();
    histories.value.forEach(({ gaps, points }, i) => {
      let base: number | null = null,
        previous: number | null = null;
      for (const p of points) {
        if ((start && p.date < start) || (end && p.date > end)) continue;
        let value = numeric(p.value);
        if (base == null && value != null && value !== 0) base = value;
        const original = value;
        if (transform === 'index')
          value = base == null || value == null ? null : (value / base) * 100;
        else if (transform === 'return')
          value =
            previous == null || previous === 0 || value == null
              ? null
              : (value / previous - 1) * 100;
        previous = original;
        // A confirmed gap breaks the line/return chain, but is not a table observation.
        if (display === 'table' && gaps.has(p.date)) continue;
        const row = map.get(p.date) || { date: p.date };
        row[i === 0 ? 'a' : 'b'] = value;
        map.set(p.date, row);
      }
    });
    return [...map.values()].sort((a, b) => a.date.localeCompare(b.date));
  });
  const hasValues = computed(() => rows.value.some((row) => row.a != null || row.b != null));
  const table = ref<HTMLElement>();
  const tablePage = ref(0);
  const tableRows = computed(() => {
    if (props.card.display !== 'table') return [];
    const end = rows.value.length - tablePage.value * 100;
    return rows.value.slice(Math.max(0, end - 100), end).reverse();
  });
  watch([sources, () => props.card.start, () => props.card.end, () => props.card.transform], () => {
    tablePage.value = 0;
  });
  watch(tablePage, () => {
    if (table.value) table.value.scrollTop = 0;
  });
  const lines = computed(() =>
    sources.value.map((s, i) => ({
      key: i === 0 ? 'a' : 'b',
      name: choices.value.get(s.id)?.title || s.name,
      color: i === 0 ? '#2864ec' : '#171717',
      unit:
        props.card.transform === 'index'
          ? '基期=100'
          : props.card.transform === 'return'
          ? '%'
          : s.unit,
      right: props.card.transform === 'level' && i === 1,
    })),
  );</script
><style scoped>
  .pagination {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    margin: 10px 0;
    font-size: 12px;
  }

  .series-table {
    max-height: 420px;
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }

  th,
  td {
    padding: 9px 12px;
    border-bottom: 1px solid var(--edge, #e4ebf3);
    text-align: right;
  }

  th:first-child,
  td:first-child {
    text-align: left;
    white-space: nowrap;
  }

  td {
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  th {
    overflow-wrap: anywhere;
  }

  @media (max-width: 540px) {
    th,
    td {
      padding: 9px 6px;
    }

    :global(.home-dashboard .series-table th:last-child),
    :global(.home-dashboard .series-table td:last-child) {
      padding-right: 18px;
    }
  }

  thead {
    position: sticky;
    top: 0;
    background: var(--paper, #f4f8fc);
  }

  footer {
    display: grid;
    padding: 8px;
    color: #708397;
    font-size: 11px;
    gap: 5px;
  }

  a {
    color: var(--current, #2864ec);
  }
</style>
