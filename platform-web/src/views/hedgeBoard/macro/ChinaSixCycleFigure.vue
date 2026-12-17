<template>
  <ChartExpand :title="title">
    <figure class="cycle-figure" :data-figure="number">
      <figcaption>{{ title }}</figcaption>
      <p v-if="basis" class="cycle-figure__source">{{ basis }}</p>
      <section v-for="(panel, index) in panels" :key="index" class="cycle-figure__panel">
        <h4 v-if="panel.title">{{ panel.title }}</h4>
        <ol v-if="panel.type === 'flow'" class="cycle-figure__flow">
          <li v-for="[name, description] in panel.nodes" :key="name">
            <strong>{{ name }}</strong>
            <span>{{ description }}</span>
          </li>
        </ol>
        <template v-else>
          <CycleChart
            v-if="options[index]"
            :options="options[index]!"
            :label="panel.title ?? title"
          />
          <div v-if="panel.type === 'table'" class="cycle-figure__table" tabindex="0">
            <table>
              <thead
                ><tr
                  ><th v-for="label in panel.labels" :key="label" scope="col">{{ label }}</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="(row, i) in panel.rows" :key="i">
                  <th scope="row">{{ row[0] }}</th>
                  <td v-for="(value, column) in row.slice(1)" :key="column">{{
                    format(value, panel.unit)
                  }}</td>
                </tr></tbody
              >
            </table>
          </div>
          <details v-else class="cycle-figure__data" @toggle="toggleData(index, $event)">
            <summary>查看数据</summary>
            <div v-if="openTables.has(index)" class="cycle-figure__table" tabindex="0">
              <table>
                <thead
                  ><tr
                    ><th v-for="label in headings(panel)" :key="label" scope="col">{{
                      label
                    }}</th></tr
                  ></thead
                >
                <tbody
                  ><tr v-for="(row, i) in rows(panel)" :key="i">
                    <th scope="row">{{ row[0] }}</th>
                    <td v-for="(value, column) in row.slice(1)" :key="column">{{
                      format(
                        value,
                        'series' in panel && panel.series[column]?.axis === 1 ? '%' : panel.unit,
                      )
                    }}</td>
                  </tr></tbody
                >
              </table>
            </div>
          </details>
        </template>
      </section>
    </figure>
  </ChartExpand>
</template>

<script setup lang="ts">
  import { computed, reactive } from 'vue';
  import type { EChartsOption, SeriesOption } from 'echarts';
  import { HeatmapChart } from 'echarts/charts';
  import echarts from '@/utils/lib/echarts';
  import ChartExpand from '../components/ChartExpand.vue';
  import CycleChart from '../components/CycleChart.vue';
  import { sixCycleStages, type CyclePanel } from './chinaSixCycle';

  echarts.use([HeatmapChart]);
  const props = defineProps<{
    title: string;
    panels: CyclePanel[];
    number?: number;
    basis?: string;
  }>();
  const openTables = reactive(new Set<number>());
  function toggleData(index: number, event: Event) {
    const details = event.currentTarget as HTMLDetailsElement;
    if (details.open) openTables.add(index);
    else openTables.delete(index);
  }
  const colors = ['#315e91', '#ad751c', '#167c72', '#9d5486', '#747f9f', '#b45444'];
  const stageNames = sixCycleStages.map(({ name }) => name);
  const format = (value: string | number | null, unit = '') =>
    typeof value === 'number'
      ? Number(value.toFixed(3)) + (unit === '%' ? unit : '')
      : value ?? '—';
  function headings(panel: CyclePanel) {
    if ('series' in panel) return ['区间', ...panel.series.map((line) => line.name)];
    return 'rows' in panel ? ['项目', ...panel.labels] : [];
  }
  function rows(panel: CyclePanel) {
    if ('series' in panel)
      return panel.labels.map((label, i) => [
        label,
        ...panel.series.map((line) => line.values[i] ?? null),
      ]);
    return 'rows' in panel ? panel.rows : [];
  }
  const options = computed(() => props.panels.map(makeOption));

  function makeOption(panel: CyclePanel): EChartsOption | null {
    if (panel.type === 'flow' || panel.type === 'table') return null;
    const basic: EChartsOption = { animation: false, color: colors };
    if (panel.type === 'pie' || panel.type === 'clock') {
      const clock = panel.type === 'clock';
      const series: SeriesOption[] =
        'series' in panel
          ? [
              {
                type: 'pie',
                radius: ['35%', '67%'],
                data: panel.labels.map((name, i) => ({
                  name,
                  value: panel.series[0].values[i] ?? 0,
                })),
                label: { formatter: '{b}  {c}%' },
              },
            ]
          : [0, 1, 2, 3].map((layer) => ({
              type: 'pie',
              radius: [`${17 + 17 * layer}%`, `${33 + 17 * layer}%`],
              name: layer ? String(panel.rows[layer - 1][0]) : '阶段',
              startAngle: 90,
              data: panel.labels.map((name, i) => ({
                value: 1,
                name: layer ? String(panel.rows[layer - 1][i + 1]) : name,
                itemStyle: { color: colors[i], opacity: 0.92 - 0.13 * layer },
              })),
              label: { show: layer === 0, position: 'inside', color: 'white', fontSize: 9 },
              itemStyle: { borderColor: '#fff', borderWidth: 1 },
            }));
      return {
        ...basic,
        series,
        tooltip: { trigger: 'item', confine: true, formatter: clock ? '{a}<br/>{b}' : '{b}  {c}%' },
      };
    }
    if (panel.type === 'heat') {
      const numbers = panel.rows.flatMap((row, y) =>
        row.slice(1).flatMap((value, x) => (typeof value === 'number' ? [[x, y, value]] : [])),
      );
      const extent = Math.max(...numbers.map((v) => Math.abs(v[2])), 1);
      return {
        ...basic,
        grid: { top: 24, bottom: 55, left: 116, right: 12 },
        tooltip: {
          trigger: 'item',
          confine: true,
          valueFormatter: (value) => {
            const reading = Array.isArray(value) ? value[2] : value;
            return format(typeof reading === 'number' ? reading : null, panel.unit);
          },
        },
        xAxis: { type: 'category', data: panel.labels, axisLabel: { rotate: 28, fontSize: 10 } },
        yAxis: {
          type: 'category',
          data: panel.rows.map((row) => String(row[0])),
          inverse: true,
          axisLabel: { width: 112, overflow: 'truncate', fontSize: 10 },
        },
        dataZoom:
          panel.rows.length > 15
            ? [{ type: 'inside', yAxisIndex: 0, zoomOnMouseWheel: 'ctrl' }]
            : [],
        visualMap: {
          min: -extent,
          max: extent,
          show: false,
          inRange: { color: ['#4577a9', '#f7f8fa', '#d97763'] },
        },
        series: [
          {
            type: 'heatmap',
            data: numbers,
            label: {
              show: true,
              fontSize: 9,
              formatter: ({ value }) => format((value as number[])[2], panel.unit),
            },
          },
        ],
      };
    }
    if (!('series' in panel)) return null;

    const { labels, series, type, unit } = panel;
    const zoom = labels.length > 18;
    const dateAxis = /^\d{4}-\d{2}/.test(labels[0] ?? '');
    const rightAxis = series.some((line) => line.axis === 1);
    const phase = type === 'phase';
    const component = series.map<SeriesOption>((line) =>
      phase
        ? { type: 'line', name: line.name, data: line.values, step: 'end', showSymbol: false }
        : type === 'line'
        ? {
            type: 'line',
            name: line.name,
            data: line.values,
            showSymbol: false,
            yAxisIndex: line.axis ?? 0,
            lineStyle: { width: 1.8 },
            tooltip: {
              valueFormatter: (value) =>
                format(typeof value === 'number' ? value : null, line.axis === 1 ? '%' : unit),
            },
          }
        : {
            type: 'bar',
            name: line.name,
            data: line.values,
            stack: type === 'stack' ? 'allocation' : undefined,
            barMaxWidth: 42,
          },
    );
    return {
      ...basic,
      grid: { top: 49, bottom: zoom ? 72 : 57, left: phase ? 68 : 54, right: rightAxis ? 54 : 18 },
      legend: { type: 'scroll', top: 5, left: 6, right: 6, textStyle: { fontSize: 10 } },
      tooltip: {
        trigger: 'axis',
        confine: true,
        valueFormatter: (value) =>
          phase && typeof value === 'number'
            ? stageNames[value - 1] ?? '—'
            : format(typeof value === 'number' ? value : null, unit),
      },
      xAxis: {
        type: 'category',
        data: labels,
        boundaryGap: type !== 'line',
        axisLabel: { hideOverlap: true, rotate: dateAxis ? 0 : 25, fontSize: 10 },
      },
      yAxis: phase
        ? {
            type: 'value',
            min: 1,
            max: 6,
            interval: 1,
            axisLabel: { formatter: (value: number) => stageNames[value - 1] ?? '' },
          }
        : [
            { type: 'value', name: unit, scale: type === 'line', nameTextStyle: { fontSize: 10 } },
            ...(rightAxis
              ? [{ type: 'value' as const, name: '%', scale: true, splitLine: { show: false } }]
              : []),
          ],
      dataZoom: zoom
        ? [
            { type: 'inside', zoomOnMouseWheel: 'ctrl', moveOnMouseWheel: false },
            { type: 'slider', height: 18, bottom: 10, showDetail: false },
          ]
        : [],
      series: component,
    };
  }
</script>

<style scoped>
  .cycle-figure {
    min-width: 0;
    margin: 0;
    padding: 13px;
    border: 1px solid var(--strategy-border, #dbe4ee);
    border-radius: 10px;
    background: var(--strategy-surface, #fff);
  }

  figcaption {
    min-height: 32px;
    padding-right: 46px;
    font-size: 14px;
    font-weight: 600;
  }

  h4,
  p {
    margin: 0;
  }

  .cycle-figure__source,
  .cycle-figure__data {
    color: var(--strategy-text-2, #526277);
    font-size: 12px;
  }

  .cycle-figure__panel + .cycle-figure__panel {
    margin-top: 12px;
  }

  .cycle-figure__panel h4 {
    margin: 8px 0 0;
  }

  .cycle-figure__data summary {
    cursor: pointer;
  }

  .cycle-figure__table {
    max-height: 340px;
    margin-top: 8px;
    overflow: auto;
  }

  table {
    min-width: 100%;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 6px 9px;
    border-bottom: 1px solid var(--strategy-border, #dbe4ee);
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    text-align: left;
  }

  thead th {
    position: sticky;
    top: 0;
    background: var(--strategy-surface, white);
  }

  .cycle-figure__flow {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 8px;
    margin: 8px 0 0;
    padding: 0;
    list-style: none;
  }

  .cycle-figure__flow li {
    display: grid;
    gap: 4px;
    padding: 10px;
    border: 1px solid var(--strategy-border, #dbe4ee);
    border-radius: 6px;
  }

  .cycle-figure__flow span {
    color: var(--strategy-text-2, #526277);
  }

  @media (max-width: 600px) {
    .cycle-figure {
      padding: 8px;
    }
  }
</style>
