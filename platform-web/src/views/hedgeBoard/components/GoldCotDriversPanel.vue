<template>
  <div class="gold-research">
    <p v-if="error" class="gold-warning">{{ error }}</p>
    <div v-show="history.length">
      <div class="gold-controls">
        <button
          type="button"
          :aria-pressed="view === 'history'"
          :class="{ active: view === 'history' }"
          @click="view = 'history'"
          >持仓占比与金价</button
        >
        <button
          type="button"
          :aria-pressed="view === 'changes'"
          :class="{ active: view === 'changes' }"
          @click="view = 'changes'"
          >持仓区间变动</button
        >
        <template v-if="view === 'history'">
          <button
            v-for="range in ranges"
            :key="range.weeks"
            type="button"
            :aria-pressed="historyWeeks === range.weeks"
            :class="{ active: historyWeeks === range.weeks }"
            @click="historyWeeks = range.weeks"
            >{{ range.label }}</button
          >
          <label><input v-model="showReference" type="checkbox" /> 近156期分位参考</label>
        </template>
        <template v-else>
          <button
            v-for="weeks in [1, 4, 13, 52]"
            :key="weeks"
            type="button"
            :aria-pressed="periodWeeks === weeks"
            :class="{ active: periodWeeks === weeks }"
            @click="choosePeriod(weeks)"
            >近{{ weeks }}周</button
          >
          <label
            >开始
            <select v-model="start" @change="periodWeeks = 0"
              ><option
                v-for="r in history"
                :key="r.date"
                :value="r.date"
                :disabled="r.date >= end"
                >{{ r.date }}</option
              ></select
            ></label
          >
          <label
            >结束
            <select v-model="end" @change="periodWeeks = 0"
              ><option
                v-for="r in history"
                :key="r.date"
                :value="r.date"
                :disabled="r.date <= start"
                >{{ r.date }}</option
              ></select
            ></label
          >
        </template>
        <button type="button" @click="table = !table">{{ table ? '查看图表' : '查看数据' }}</button>
      </div>
      <p class="gold-meta"
        >CFTC · COMEX 黄金期货 · 报告日 {{ history.at(-1)?.date
        }}{{ data?.status === 'stale' ? ' · 数据待更新' : '' }}</p
      >
      <dl v-if="view === 'changes'" class="cot-summary">
        <div
          ><dt>{{ start }} · 金价</dt><dd>{{ formatCount(startPrice) }}</dd></div
        >
        <div
          ><dt>{{ end }} · 金价</dt><dd>{{ formatCount(endPrice) }}</dd></div
        >
        <div
          ><dt>同期金价变化</dt
          ><dd>{{ priceChange == null ? '—' : `${priceChange.toFixed(2)}%` }}</dd></div
        >
      </dl>
      <div
        v-show="!table"
        ref="chartRef"
        :class="['cot-chart', { 'cot-chart--history': view === 'history' }]"
        role="img"
        aria-label="黄金持仓分析，可悬停查看明细并拖动时间轴缩放"
      ></div>
      <div v-if="table" class="gold-table"
        ><table>
          <template v-if="view === 'changes'"
            ><thead
              ><tr><th>分类</th><th>多头变动 · 手</th><th>空头变动 · 手</th></tr></thead
            ><tbody
              ><tr v-for="r in changes" :key="r.label"
                ><td>{{ r.label }}</td
                ><td>{{ formatCount(r.long) }}</td
                ><td>{{ formatCount(r.short) }}</td></tr
              ></tbody
            ></template
          >
          <template v-else
            ><thead
              ><tr
                ><th>报告日</th><th>总未平仓量</th><th>管理基金多头（含套利）/ OI</th
                ><th>管理基金空头（含套利）/ OI</th><th>金价（美元/盎司）</th></tr
              ></thead
            ><tbody
              ><tr v-for="r in [...selected].reverse()" :key="r.date"
                ><td>{{ r.date }}</td
                ><td>{{ formatCount(r.openInterest) }}</td
                ><td>{{ share(r, 'long') }}</td
                ><td>{{ share(r, 'short') }}</td
                ><td>{{ formatCount(priceOn(r.date)) }}</td></tr
              ></tbody
            ></template
          >
        </table></div
      >
      <p class="gold-meta"
        >持仓占比分别将套利计入多空两边。金价取 CFTC
        报告日的黄金现货日收盘，单位美元/盎司。分位参考为所选末日前 156 期的 P10 与 P90。</p
      >
      <p class="gold-meta"
        >黄金现货：{{ price?.source || '暂无行情' }} · {{ price?.observations[0]?.date || '—' }} 至
        {{ price?.observationDate || '—' }}{{ price?.isStale ? ' · 行情待更新' : '' }}</p
      >
    </div>
    <p v-if="!history.length && !error" role="status">{{
      data ? '暂无黄金持仓数据。' : '正在读取黄金持仓…'
    }}</p>
  </div>
</template>
<script setup lang="ts">
  import { computed, ref, shallowRef, watch, nextTick, type Ref } from 'vue';
  import { useECharts } from '@/hooks/web/useECharts';
  import { getCommodityDashboardV1, type MacroDashboardSeries } from '@/api/hedgeResearch';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { goldRequest, formatCount, type GoldPositions, type PositionRow } from './goldResearch';
  import {
    cotChanges,
    cotChangeOptions,
    cotHistoryOptions,
    managedShare,
  } from '../charts/goldCotOptions';

  const data = shallowRef<GoldPositions>();
  const price = shallowRef<MacroDashboardSeries>();
  const error = ref('');
  const view = useResearchViewState<'history' | 'changes'>('gold-cot-view', 'history');
  const start = useResearchViewState('gold-cot-start', '');
  const end = useResearchViewState('gold-cot-end', '');
  const historyWeeks = useResearchViewState('gold-cot-history-weeks', 156);
  const periodWeeks = useResearchViewState('gold-cot-period-weeks', 4);
  const showReference = ref(false);
  const ranges = [
    { weeks: 52, label: '1年' },
    { weeks: 156, label: '3年' },
    { weeks: 260, label: '5年' },
    { weeks: 0, label: '全部' },
  ];
  const table = ref(false);
  const history = computed(() => data.value?.scopes?.futures?.history || []);
  const latest = computed(() => history.value.at(-1)?.date || '');
  function rangeStart(day: string, weeks: number) {
    if (!day || !weeks) return history.value[0]?.date || '';
    const cutoff = new Date(Date.parse(day) - weeks * 7 * 86400000).toISOString().slice(0, 10);
    return (
      history.value.findLast((row) => row.date <= cutoff)?.date || history.value[0]?.date || ''
    );
  }
  const activeStart = computed(() =>
    view.value === 'history' ? rangeStart(latest.value, historyWeeks.value) : start.value,
  );
  const activeEnd = computed(() => (view.value === 'history' ? latest.value : end.value));
  const selected = computed(() =>
    history.value.filter((r) => r.date >= activeStart.value && r.date <= activeEnd.value),
  );
  const changes = computed(() =>
    selected.value.length >= 2 ? cotChanges(selected.value[0], selected.value.at(-1)!) : [],
  );
  const share = (r: PositionRow, key: 'long' | 'short') => {
    const value = managedShare(r, key);
    return value === null ? '—' : `${value.toFixed(2)}%`;
  };
  const pricesByDay = computed(
    () =>
      new Map(
        (price.value?.observations ?? []).map((row) => [
          row.date,
          row.value == null ? null : Number(row.value),
        ]),
      ),
  );
  const priceOn = (day: string) => pricesByDay.value.get(day) ?? null;
  const startPrice = computed(() => priceOn(start.value));
  const endPrice = computed(() => priceOn(end.value));
  const priceChange = computed(() =>
    startPrice.value && endPrice.value !== null
      ? 100 * (endPrice.value / startPrice.value - 1)
      : null,
  );
  function choosePeriod(weeks: number) {
    periodWeeks.value = weeks;
    end.value = latest.value;
    start.value = rangeStart(end.value, weeks);
  }
  const chartRef = ref<HTMLDivElement | null>(null);
  const chart = useECharts(chartRef as Ref<HTMLDivElement>, 'light');
  watch([selected, price, view, table, showReference, chartRef], async () => {
    await nextTick();
    if (selected.value.length < 2 || table.value) return;
    chart.setOptions(
      view.value === 'changes'
        ? cotChangeOptions(selected.value[0], selected.value.at(-1)!)
        : cotHistoryOptions(
            history.value,
            price.value?.observations || [],
            activeStart.value,
            activeEnd.value,
            showReference.value,
          ),
      true,
    );
    chart.getInstance()?.resize();
  });
  useDashboardRefresh(async () => {
    const results = await Promise.allSettled([
      goldRequest<GoldPositions>('gold-positioning'),
      getCommodityDashboardV1(['goldDrivers']),
    ]);
    if (results[0].status === 'fulfilled') {
      data.value = results[0].value;
      if (
        periodWeeks.value ||
        !history.value.some((r) => r.date === end.value) ||
        !history.value.some((r) => r.date === start.value)
      )
        choosePeriod(periodWeeks.value || 4);
    }
    if (results[1].status === 'fulfilled')
      price.value = results[1].value.groups.goldDrivers?.find(
        (s) => s.seriesId === 'xauusd_daily_close',
      );
    error.value = results.some((r) => r.status === 'rejected')
      ? '部分数据暂不可用，已保留上次有效数据。'
      : '';
  });
</script>
<style scoped src="./goldResearch.css"></style>
<style scoped>
  .cot-chart {
    width: 100%;
    height: 420px;
  }

  .cot-chart--history {
    height: 560px;
  }

  .cot-summary {
    display: flex;
    flex-wrap: wrap;
    margin: 8px 0 12px;
    padding: 8px 12px;
    border-radius: 8px;
    background: var(--strategy-accent-soft, #edf4ff);
    font-size: 12px;
    gap: 12px 28px;
  }

  .cot-summary dd {
    margin: 2px 0 0;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
</style>
