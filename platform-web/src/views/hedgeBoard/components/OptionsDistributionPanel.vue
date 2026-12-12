<template
  ><div class="option-distribution">
    <OptionHistoryTabs
      :model-value="monthly"
      label="期权分布数据源"
      :options="['Deribit 近期快照', 'Tardis 月初快照']"
      @update:model-value="
        day = '';
        monthly = $event;
      "
    />
    <div class="chart-legend">
      <label
        >快照
        <select v-model="day" aria-label="期权分布快照日期">
          <option value="">{{ monthly ? '最近月初' : '最近一次' }}</option>
          <option v-for="date in dates" :key="date" :value="date">{{ date }}</option>
        </select>
      </label>
    </div>
    <p v-if="error" role="status">期权分布暂不可用。</p>
    <div v-show="rows.length">
      <div class="chart-legend"
        ><label
          >到期日
          <select v-model="expiry"
            ><option value="">全部到期日</option
            ><option v-for="day in expiries" :key="day" :value="day">{{
              day.slice(0, 10)
            }}</option></select
          ></label
        ><span
          >24小时看涨成交 {{ totals.callVolume.toLocaleString() }} BTC · 看跌成交
          {{ totals.putVolume.toLocaleString() }} BTC</span
        ></div
      >
      <h5>按行权价的未平仓量</h5
      ><div
        ref="strikeEl"
        class="option-distribution-chart"
        role="img"
        aria-label="按行权价的看涨和看跌期权未平仓量"
      ></div>
      <div class="option-distribution-metrics"
        ><span
          >看涨持仓 <b>{{ totals.calls.toLocaleString() }} BTC</b></span
        ><span
          >看跌持仓 <b>{{ totals.puts.toLocaleString() }} BTC</b></span
        ><span
          >总持仓 <b>{{ (totals.calls + totals.puts).toLocaleString() }} BTC</b></span
        ><span
          >Put / Call
          <b>{{ totals.calls ? (totals.puts / totals.calls).toFixed(2) : '—' }}</b></span
        ></div
      >
      <h5>按到期日的未平仓量</h5
      ><div
        ref="expiryEl"
        class="option-distribution-chart"
        role="img"
        :aria-label="hasIndex ? '各到期日实值和虚值期权未平仓量' : '各到期日看涨和看跌期权未平仓量'"
      ></div>
      <p
        >{{ monthly ? 'Tardis · 每月 1 日 12:00 UTC 前五分钟行情' : 'Deribit' }} ·
        {{ snapshot?.asOf }} · BTC<span v-if="!day && snapshot?.status === 'stale'">
          · 待更新</span
        ></p
      >
      <p v-if="!hasIndex">该快照未归档同期指数价，按看涨／看跌展示到期持仓。</p> </div
    ><p v-if="loading">正在读取期权分布…</p>
  </div></template
>
<script setup lang="ts">
  import { computed, ref, watch, type Ref } from 'vue';
  import { useECharts } from '@/hooks/web/useECharts';
  import { useCryptoOptionSnapshots } from '../composables/useCryptoOptionSnapshots';
  import OptionHistoryTabs from './OptionHistoryTabs.vue';

  const monthly = ref(false);
  const { day, dates, snapshot, loading, error } = useCryptoOptionSnapshots(
    ref<'distribution'>('distribution'),
    monthly,
  );
  const rows = computed(() => snapshot.value?.rows ?? []);
  const hasIndex = computed(() => rows.value.some((row) => row.underlyingPrice != null));
  const expiry = ref('');
  const strikeEl = ref<HTMLDivElement | null>(null),
    expiryEl = ref<HTMLDivElement | null>(null);
  const strikeChart = useECharts(strikeEl as Ref<HTMLDivElement>, 'light'),
    expiryChart = useECharts(expiryEl as Ref<HTMLDivElement>, 'light');
  const expiries = computed(() => [...new Set(rows.value.map((r) => r.expiry))].sort());
  watch(expiries, (values) => {
    if (!values.includes(expiry.value)) expiry.value = '';
  });
  const selected = computed(() =>
    rows.value.filter((r) => !expiry.value || r.expiry === expiry.value),
  );
  const totals = computed(() =>
    selected.value.reduce(
      (a, r) => {
        a[r.side === 'C' ? 'calls' : 'puts'] += r.openInterest;
        a[r.side === 'C' ? 'callVolume' : 'putVolume'] += r.volume;
        return a;
      },
      { calls: 0, puts: 0, callVolume: 0, putVolume: 0 },
    ),
  );
  function options(
    labels: string[],
    series: Array<{ name: string; data: Array<number | null>; color: string; stack?: string }>,
  ) {
    return {
      animation: false,
      tooltip: {
        trigger: 'axis',
        confine: true,
        valueFormatter: (value: number) =>
          Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 2 }),
      },
      legend: { data: series.map((s) => s.name), top: 0 },
      grid: { left: 15, right: 15, top: 42, bottom: 72, containLabel: true },
      xAxis: { type: 'category', data: labels, axisLabel: { rotate: 35, hideOverlap: true } },
      yAxis: { type: 'value', name: 'BTC' },
      dataZoom: [
        { type: 'inside', filterMode: 'filter' },
        { type: 'slider', filterMode: 'filter', height: 20, bottom: 8 },
      ],
      series: series.map((s) => ({ ...s, type: 'bar', itemStyle: { color: s.color } })),
    };
  }
  watch(
    [selected, strikeEl, expiryEl],
    () => {
      const strikes = [...new Set(selected.value.map((r) => r.strike))].sort((a, b) => a - b);
      const sum = (list: typeof rows.value) => list.reduce((v, r) => v + r.openInterest, 0);
      strikeChart.setOptions(
        options(
          strikes.map(String),
          ['C', 'P'].map((side, i) => ({
            name: i ? '看跌' : '看涨',
            color: i ? '#e2c82b' : '#4d84ff',
            data: strikes.map((strike) =>
              sum(selected.value.filter((r) => r.strike === strike && r.side === side)),
            ),
          })),
        ) as any,
      );
      const dates = [...new Set(selected.value.map((r) => r.expiry))].sort();
      const groups = hasIndex.value
        ? ([
            ['C', true, '实值看涨', '#79a3ff'],
            ['C', false, '虚值看涨', '#2456d4'],
            ['P', true, '实值看跌', '#ead24a'],
            ['P', false, '虚值看跌', '#a28c00'],
          ] as const)
        : ([
            ['C', null, '看涨', '#4d84ff'],
            ['P', null, '看跌', '#a28c00'],
          ] as const);
      expiryChart.setOptions(
        options(
          dates.map((d) => d.slice(0, 10)),
          groups.map(([side, itm, name, color]) => ({
            name,
            color,
            stack: side,
            data: dates.map((day) => {
              const list = selected.value.filter((r) => r.expiry === day && r.side === side);
              if (itm === null) return sum(list);
              if (list.some((r) => r.underlyingPrice == null)) return null;
              return sum(
                list.filter(
                  (r) =>
                    (side === 'C'
                      ? r.strike < Number(r.underlyingPrice)
                      : r.strike > Number(r.underlyingPrice)) === itm,
                ),
              );
            }),
          })),
        ) as any,
      );
    },
    { flush: 'post' },
  );
</script>
<style scoped>
  .option-distribution-chart {
    width: 100%;
    height: 250px;
    margin-bottom: 12px;
  }

  .option-distribution-metrics {
    display: flex;
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    flex-wrap: wrap;
    margin: 0 0 12px;
    padding: 12px;
    border-radius: 8px;
    background: var(--strategy-surface-muted, #f5f8fc);
    gap: 12px;
  }

  .option-distribution-metrics b {
    display: block;
  }

  .option-distribution {
    padding: 0 16px 12px;
  }

  h5 {
    margin: 8px 0 6px;
  }

  @media (max-width: 600px) {
    .option-distribution-metrics {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  p {
    color: #64748b;
    font-size: 12px;
  }
</style>
