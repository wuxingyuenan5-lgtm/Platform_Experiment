<script setup lang="ts">
  import { computed, ref, watch, type Ref } from 'vue';
  import type { EChartsOption } from 'echarts';
  import { useECharts } from '@/hooks/web/useECharts';
  import type { CentralBankGoldMonthly } from '@/api/hedgeResearch';

  const props = defineProps<{
    months: CentralBankGoldMonthly['months'];
    wgcValues: Record<string, number>;
    referenceMonth: string;
    selectedMonth: string;
  }>();
  const emit = defineEmits<{ (event: 'select', month: string): void }>();
  const host = ref<HTMLDivElement>();
  const chart = useECharts(host as Ref<HTMLDivElement>);
  const visible = computed(() => {
    const i = props.months.findIndex((row) => row.month === props.selectedMonth);
    const end =
      i < 0 || i >= props.months.length - 24
        ? props.months.length
        : Math.min(props.months.length, Math.max(24, i + 13));
    return props.months.slice(Math.max(0, end - 24), end);
  });
  const options = computed<EChartsOption>(() => ({
    animation: false,
    color: ['#b68a40', '#286988', '#717985'],
    grid: { top: 55, left: 8, right: 8, bottom: 10, containLabel: true },
    legend: { top: 3, type: 'scroll', itemWidth: 12, itemHeight: 7, textStyle: { fontSize: 10 } },
    tooltip: { trigger: 'axis', confine: true },
    xAxis: {
      type: 'category',
      data: visible.value.map((row) => row.month),
      axisLabel: { hideOverlap: true },
    },
    yAxis: [
      { type: 'value', name: '吨', splitNumber: 4, splitLine: { lineStyle: { color: '#e3e7ea' } } },
      { type: 'value', name: '报告国数', min: 0, splitNumber: 4, splitLine: { show: false } },
    ],
    series: [
      {
        name: '已报告黄金储备净变化',
        type: 'bar',
        barMaxWidth: 20,
        data: visible.value.map((row) => ({
          value: row.netTonnes == null ? '-' : Number(row.netTonnes),
          itemStyle: {
            opacity: row.month > props.referenceMonth ? 0.4 : 1,
            borderWidth: row.month === props.selectedMonth ? 2 : 0,
            borderColor: '#765515',
          },
        })),
      },
      {
        name: 'WGC 报告净购金',
        type: 'line',
        symbolSize: 6,
        connectNulls: false,
        data: visible.value.map((row) => props.wgcValues[row.month] ?? '-'),
      },
      {
        name: '报告国数',
        type: 'line',
        yAxisIndex: 1,
        showSymbol: false,
        lineStyle: { width: 1.5, type: 'dashed' },
        data: visible.value.map((row) => row.reporters),
      },
    ],
  }));
  watch(
    options,
    (value) => {
      void chart.setOptions(value);
    },
    { immediate: true },
  );
  function selectMonth(event: MouseEvent) {
    const instance = chart.getInstance();
    if (!instance || !host.value) return;
    const bounds = host.value.getBoundingClientRect();
    const point = [event.clientX - bounds.left, event.clientY - bounds.top];
    if (!instance.containPixel({ gridIndex: 0 }, point)) return;
    const position = instance.convertFromPixel({ xAxisIndex: 0 }, point[0]) as unknown as number;
    const month = visible.value[Math.round(position)]?.month;
    if (month) emit('select', month);
  }
</script>
<template>
  <div
    ref="host"
    class="monthly-chart"
    role="img"
    aria-label="月度储备净变化、WGC 报告净购金与报告国数"
    @click="selectMonth"
  ></div>
</template>
<style scoped>
  .monthly-chart {
    width: 100%;
    height: 245px;
    margin-top: 6px;
  }
</style>
