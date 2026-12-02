<template>
  <div class="gold-research gold-options">
    <p v-if="error" class="gold-warning" role="status">{{ error }}</p>
    <div v-show="data?.snapshot">
      <div class="gold-controls" aria-label="COMEX 期权筛选">
        <div class="options-buttons" role="group" aria-label="期权品种">
          <button
            v-for="item in products"
            :key="item.id"
            type="button"
            :aria-pressed="product === item.id"
            :class="{ active: product === item.id }"
            @click="product = item.id"
            >{{ item.label }}</button
          >
        </div>
        <label
          >{{ mode === 'volume' ? '结算价参照月' : '合约月' }}
          <select v-model="month" aria-label="期权合约月">
            <option v-for="value in months" :key="value" :value="value">{{ value }}</option>
          </select>
        </label>
        <button type="button" class="options-table-control" @click="table = !table">
          {{ table ? '查看图表' : '查看数据' }}
        </button>
      </div>
      <div class="gold-controls" role="group" aria-label="期权分析视图">
        <button
          v-for="item in modes"
          :key="item.id"
          type="button"
          :aria-pressed="mode === item.id"
          :class="{ active: mode === item.id }"
          @click="mode = item.id"
          >{{ item.label }}</button
        >
      </div>
      <div v-if="mode === 'volume'" class="gold-controls" role="group" aria-label="成交指标">
        <button
          v-for="item in volumeModes"
          :key="item.id"
          type="button"
          :aria-pressed="volumeMode === item.id"
          :class="{ active: volumeMode === item.id }"
          @click="volumeMode = item.id"
          >{{ item.label }}</button
        >
      </div>
      <div
        v-else-if="mode === 'pain-history'"
        class="gold-controls"
        role="group"
        aria-label="痛点历史指标"
      >
        <button
          v-for="item in painModes"
          :key="item.id"
          type="button"
          :aria-pressed="painMode === item.id"
          :class="{ active: painMode === item.id }"
          @click="painMode = item.id"
          >{{ item.label }}</button
        >
      </div>
      <label v-else-if="mode === 'pain' && previousCurves.length" class="gold-meta">
        <input v-model="showPrevious" type="checkbox" /> 对照最近公告
      </label>

      <p class="gold-meta">
        {{ data?.observationDate }} · {{ data?.snapshot?.preliminary ? '初步公告' : '正式公告' }}
        <template v-if="data?.status === 'stale'"> · 数据待更新</template>
        <template v-if="mode === 'volume'">
          · 全部合约月成交 · {{ volumeRows.length }} 个已归档交易日</template
        >
      </p>
      <dl v-if="mode === 'distribution' && structure" class="option-readings">
        <div
          ><dt>Call 持仓</dt><dd>{{ formatCount(structure.callOi) }}</dd></div
        >
        <div
          ><dt>Put 持仓</dt><dd>{{ formatCount(structure.putOi) }}</dd></div
        >
        <div
          ><dt>持仓 Put/Call</dt><dd>{{ fixed(structure.oiRatio, 3) }}</dd></div
        >
      </dl>
      <dl v-if="mode === 'pain' && contract" class="option-readings">
        <div
          ><dt>最大痛点（美元/盎司）</dt><dd>{{ contract.maxPain.join(' – ') }}</dd></div
        >
        <div
          ><dt>{{ contract.underlying || '对应期货' }} 结算</dt
          ><dd>{{ fixed(contract.settlement, 3) }}</dd></div
        >
        <div
          ><dt>Δ内在价值（百万美元）</dt
          ><dd>{{ millions(latestPain?.deltaIntrinsicValue) }}</dd></div
        >
      </dl>
      <div v-show="rows.length" class="options-body">
        <div
          v-show="!table"
          ref="chartRef"
          class="options-chart"
          role="img"
          :aria-label="viewLabel"
        ></div>
        <div v-if="table" class="gold-table">
          <table>
            <thead
              ><tr
                ><th v-for="column in columns" :key="column.key">{{ column.label }}</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="row in tableRows" :key="String(row[columns[0].key])">
                <td v-for="column in columns" :key="column.key">{{
                  renderCell(row[column.key], column.digits)
                }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-if="!rows.length" class="options-empty" role="status"
        >该合约暂无可核验的{{ viewLabel }}数据。</p
      >
      <p v-if="mode === 'volume' && !hasEma" class="gold-meta">
        连续历史达到 30 个交易日后显示 EMA30，现显示各已归档交易日的实际成交。
      </p>
      <p v-if="mode === 'distribution'" class="gold-meta">
        按合约月汇总行权价持仓。未披露的一侧留空。
      </p>
      <p v-if="mode === 'pain-history'" class="gold-meta">
        同一合约月的已归档公告。仅在同日对应期货结算齐备时显示溢折价与 Δ内在价值。
      </p>
    </div>
    <p v-if="!data?.snapshot && !error" class="options-empty" role="status">{{
      data ? '暂无通过核验的 CME 期权公告。' : '正在读取期权公告…'
    }}</p>
  </div>
</template>

<script setup lang="ts">
  import { computed, nextTick, ref, shallowRef, watch, type Ref } from 'vue';
  import type { EChartsOption, SeriesOption } from 'echarts';
  import { useECharts } from '@/hooks/web/useECharts';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import { formatCount, goldRequest } from './goldResearch';
  import { optionStructure, type OptionStrike } from './goldStructureAnalysis';

  interface Contract {
    calls: OptionStrike[];
    puts: OptionStrike[];
    product: string;
    month: string;
    maxPain: number[];
    underlying?: string;
    settlement?: number;
    curve: { price: number; intrinsicValue: number }[];
  }
  interface PainRow {
    date: string;
    low: number;
    high: number;
    settlement: number | null;
    underlying: string;
    premiumPct: number | null;
    deltaIntrinsicValue: number | null;
  }
  interface OptionsData {
    status: string;
    observationDate?: string;
    snapshot?: { preliminary: boolean; contracts: Contract[] };
    history?: ({ date: string } & Record<string, string | number | null>)[];
    contractHistory?: Record<string, PainRow[]>;
    recentCurves?: Record<string, { date: string; curve: Contract['curve'] }[]>;
  }
  type Row = Record<string, string | number | null | undefined>;
  type Mode = 'distribution' | 'volume' | 'pain' | 'pain-history';
  const products = [
    { id: 'OG', label: '黄金 OG' },
    { id: 'SO', label: '白银 SO' },
  ];
  const modes: { id: Mode; label: string }[] = [
    { id: 'distribution', label: '持仓分布' },
    { id: 'volume', label: '成交趋势' },
    { id: 'pain', label: '内在价值曲线' },
    { id: 'pain-history', label: '最大痛点历史' },
  ];
  const volumeModes = [
    { id: 'ratio', label: '成交 Put/Call' },
    { id: 'call', label: 'Call 成交量' },
    { id: 'put', label: 'Put 成交量' },
  ];
  const painModes = [
    { id: 'settlement', label: '结算与痛点' },
    { id: 'premium', label: '溢折价与 Δ内在价值' },
  ];
  const data = shallowRef<OptionsData>();
  const error = ref('');
  const product = useResearchViewState('gold-options-product', 'OG');
  const month = ref('');
  const mode = useResearchViewState<Mode>('gold-options-view', 'distribution');
  const volumeMode = ref('ratio');
  const painMode = ref('settlement');
  const showPrevious = ref(false);
  const table = ref(false);
  const contracts = computed(() =>
    (data.value?.snapshot?.contracts ?? []).filter((c) => c.product === product.value),
  );
  const months = computed(() => {
    const available = contracts.value.map((item) => item.month);
    if (mode.value !== 'pain-history') return available;
    return [
      ...new Set([
        ...available,
        ...Object.keys(data.value?.contractHistory ?? {})
          .filter((key) => key.startsWith(product.value + ':'))
          .map((key) => key.split(':')[1]),
      ]),
    ];
  });
  watch(
    months,
    (values) => {
      if (!values.includes(month.value)) month.value = values[0] ?? '';
    },
    { immediate: true },
  );
  const contract = computed(() => contracts.value.find((item) => item.month === month.value));
  const structure = computed(() =>
    optionStructure(contract.value?.calls ?? [], contract.value?.puts ?? []),
  );
  const painRows = computed(
    () => data.value?.contractHistory?.[product.value + ':' + month.value] ?? [],
  );
  const latestPain = computed(() => painRows.value.at(-1));
  const previousCurves = computed(
    () => data.value?.recentCurves?.[product.value + ':' + month.value] ?? [],
  );
  const settlementsByDate = computed(
    () => new Map(painRows.value.map((row) => [row.date, row.settlement])),
  );
  const volumeRows = computed(() =>
    (data.value?.history ?? []).map((row) => {
      const call = row[product.value + 'call'];
      const put = row[product.value + 'put'];
      const metric = volumeMode.value;
      return {
        date: row.date,
        raw:
          metric === 'ratio'
            ? typeof call === 'number' && call > 0 && typeof put === 'number'
              ? put / call
              : null
            : row[product.value + metric],
        ema: row[product.value + (metric === 'ratio' ? 'ratio' : metric + 'Ema30')],
        settlement: settlementsByDate.value.get(row.date) ?? null,
      };
    }),
  );
  const hasEma = computed(() => volumeRows.value.some((row) => row.ema != null));
  const viewLabel = computed(() => modes.find((item) => item.id === mode.value)?.label ?? '期权');
  const rows = computed<Row[]>(() => {
    if (mode.value === 'volume') return volumeRows.value;
    if (mode.value === 'pain-history')
      return painRows.value.map((row) => ({
        ...row,
        delta: row.deltaIntrinsicValue == null ? null : row.deltaIntrinsicValue / 1e6,
      }));
    if (mode.value === 'pain')
      return (
        contract.value?.curve.map((row) => ({
          price: row.price,
          intrinsic: row.intrinsicValue / 1e6,
        })) ?? []
      );
    return structure.value?.rows ?? [];
  });
  const tableRows = computed(() =>
    ['volume', 'pain-history'].includes(mode.value) ? [...rows.value].reverse() : rows.value,
  );
  const columns = computed(() => {
    if (mode.value === 'volume')
      return [
        { key: 'date', label: '日期' },
        { key: 'raw', label: volumeModes.find((x) => x.id === volumeMode.value)!.label, digits: 3 },
        { key: 'ema', label: 'EMA30', digits: 3 },
        { key: 'settlement', label: `${latestPain.value?.underlying || '对应期货'}结算` },
      ];
    if (mode.value === 'pain-history')
      return [
        { key: 'date', label: '公告日' },
        { key: 'underlying', label: '对应期货' },
        { key: 'low', label: '痛点下限' },
        { key: 'high', label: '痛点上限' },
        { key: 'settlement', label: '期货结算' },
        { key: 'premiumPct', label: '溢折价（%）', digits: 2 },
        { key: 'delta', label: 'Δ内在价值（百万美元）', digits: 2 },
      ];
    if (mode.value === 'pain')
      return [
        { key: 'price', label: '标的价格（美元/盎司）' },
        { key: 'intrinsic', label: '内在价值（百万美元）', digits: 2 },
      ];
    return [
      { key: 'strike', label: '行权价（美元/盎司）' },
      { key: 'callOi', label: 'Call 持仓' },
      { key: 'putOi', label: 'Put 持仓' },
      { key: 'callVolume', label: 'Call 成交' },
      { key: 'putVolume', label: 'Put 成交' },
    ];
  });
  const fixed = (value: number | null | undefined, digits: number) =>
    value == null ? '—' : value.toFixed(digits);
  const millions = (value: number | null | undefined) =>
    value == null ? '—' : (value / 1e6).toFixed(2);
  const renderCell = (value: Row[string], digits?: number) =>
    typeof value === 'number'
      ? value.toLocaleString('en-US', { maximumFractionDigits: digits ?? 3 })
      : value ?? '—';
  const chartRef = ref<HTMLDivElement | null>(null);
  const chart = useECharts(chartRef as Ref<HTMLDivElement>, 'light');

  function options(): EChartsOption {
    const current = mode.value;
    const snapshot = contract.value;
    const series: SeriesOption[] = [];
    let axis = '手';
    let otherAxis = '';
    let x: EChartsOption['xAxis'] = {
      type: 'category',
      axisLabel: { hideOverlap: true },
      data: rows.value.map((row) => String(row.strike ?? row.date)),
    };
    if (current === 'distribution') {
      series.push(
        {
          type: 'bar',
          name: 'Call',
          data: rows.value.map((row) => (Number.isFinite(row.callOi) ? Number(row.callOi) : null)),
        },
        {
          type: 'bar',
          name: 'Put',
          data: rows.value.map((row) => (Number.isFinite(row.putOi) ? Number(row.putOi) : null)),
        },
      );
    } else if (current === 'volume') {
      axis = volumeMode.value === 'ratio' ? '比值' : '手';
      series.push({ type: 'scatter', name: '日度', data: volumeRows.value.map((row) => row.raw) });
      if (hasEma.value)
        series.push({
          type: 'line',
          name: 'EMA30',
          data: volumeRows.value.map((row) => row.ema),
          connectNulls: false,
        });
      if (volumeRows.value.some((row) => row.settlement !== null)) {
        otherAxis = '美元/盎司';
        series.push({
          type: 'scatter',
          name: latestPain.value?.underlying || '期货结算',
          yAxisIndex: 1,
          data: volumeRows.value.map((row) => row.settlement),
        });
      }
    } else if (current === 'pain') {
      axis = '百万美元';
      x = { type: 'value', scale: true, name: '美元/盎司' };
      const levels = snapshot
        ? [...new Set([Math.min(...snapshot.maxPain), Math.max(...snapshot.maxPain)])]
        : [];
      series.push({
        type: 'line',
        name: '总内在价值',
        showSymbol: false,
        data: rows.value.map((row) => [row.price, row.intrinsic]),
        markLine: {
          symbol: 'none',
          label: { show: false },
          data: [
            ...levels.map((xAxis) => ({ name: '最大痛点', xAxis })),
            ...(snapshot?.settlement == null
              ? []
              : [
                  {
                    name: '同日期货结算',
                    xAxis: snapshot.settlement,
                    lineStyle: { color: '#cf596a' },
                  },
                ]),
          ],
        },
      });
      if (showPrevious.value) {
        for (const previous of previousCurves.value) {
          series.push({
            type: 'line',
            name: previous.date,
            showSymbol: false,
            lineStyle: { type: 'dotted' },
            data: previous.curve.map((row) => [row.price, row.intrinsicValue / 1e6]),
          });
        }
      }
    } else if (painMode.value === 'premium') {
      axis = '溢折价 · %';
      otherAxis = '百万美元';
      series.push(
        {
          type: 'bar',
          name: '结算相对痛点溢折价',
          data: painRows.value.map((row) => row.premiumPct),
        },
        {
          type: 'scatter',
          name: 'Δ内在价值',
          yAxisIndex: 1,
          data: rows.value.map((row) => row.delta as number | null),
        },
      );
    } else {
      axis = '美元/盎司';
      otherAxis = '百万美元';
      series.push({
        type: 'scatter',
        name: '最大痛点',
        data: painRows.value.map((row) => row.low),
      });
      if (painRows.value.some((row) => row.high !== row.low)) {
        series.push({
          type: 'scatter',
          name: '痛点上限',
          data: painRows.value.map((row) => row.high),
        });
      }
      series.push({
        type: 'scatter',
        name: '期货结算',
        data: painRows.value.map((row) => row.settlement),
      });
    }
    return {
      animation: false,
      color: ['#168b77', '#cf596a', '#285ac7', '#a2711d'],
      legend: { top: 0 },
      grid: { left: 34, right: 26, top: 55, bottom: 66, containLabel: true },
      tooltip: {
        trigger: 'axis',
        confine: true,
        valueFormatter: (value) =>
          typeof value === 'number' ? renderCell(value) : String(value ?? '—'),
      },
      xAxis: x,
      yAxis: otherAxis
        ? [
            { type: 'value', scale: true, name: axis },
            { type: 'value', scale: current === 'volume', name: otherAxis },
          ]
        : { type: 'value', name: axis, scale: current !== 'distribution' },
      dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 8 }],
      series,
    };
  }

  watch(
    [rows, table, chartRef, painMode, showPrevious, previousCurves],
    async () => {
      await nextTick();
      if (!table.value && rows.value.length) {
        chart.setOptions(options(), true);
        chart.getInstance()?.resize();
      }
    },
    { flush: 'post' },
  );
  useDashboardRefresh(async () => {
    try {
      data.value = await goldRequest<OptionsData>('gold-options');
      error.value = '';
    } catch {
      error.value = data.value?.snapshot
        ? '暂时无法刷新，继续显示上次有效公告。'
        : '暂时无法读取 CME 公告。';
    }
  });
</script>

<style scoped src="./goldResearch.css"></style>
<style scoped>
  .gold-options .gold-controls {
    gap: 6px;
    margin-bottom: 8px;
  }

  .gold-options .gold-controls button {
    padding: 4px 9px;
    font-size: 12px;
  }

  .options-buttons {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .options-table-control {
    margin-inline-start: auto;
  }

  .option-readings {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    margin: 6px 0 10px;
    padding: 8px 10px;
    border-radius: 8px;
    background: var(--strategy-accent-soft, #edf4ff);
    font-size: 12px;
    gap: 8px 20px;
  }

  .option-readings dd {
    margin: 2px 0 0;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  .options-body {
    min-width: 0;
  }

  .gold-table {
    max-height: 420px;
    overflow: auto;
  }

  .gold-table thead {
    position: sticky;
    top: 0;
    background: var(--strategy-surface, #fff);
  }

  .gold-table th,
  .gold-table td {
    padding: 6px 9px;
  }

  .options-chart {
    width: 100%;
    height: 405px;
  }

  .options-empty {
    display: grid;
    min-height: 120px;
    color: #627488;
    place-items: center;
  }
</style>
