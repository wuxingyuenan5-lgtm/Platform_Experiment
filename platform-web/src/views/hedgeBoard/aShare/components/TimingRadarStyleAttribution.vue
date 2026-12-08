<template>
  <section class="style-report" aria-label="风格因子与收益归因">
    <p v-if="error" role="alert">风格因子数据读取失败 <button @click="load">重试</button></p>
    <p v-else-if="loading && !data" role="status">正在读取风格因子…</p>
    <p v-else-if="!data" role="status">暂无已发布的风格因子数据</p>
    <template v-if="data">
      <header class="report-title">
        <h2>风格因子与收益归因</h2>
        <span
          >{{ data.weekStart }} 至 {{ data.asOf }} · 沪深 A 股每日回归样本
          {{ sampleRange }} 只</span
        >
      </header>

      <section class="report-section" aria-label="风格因子表现">
        <article class="report-figure">
          <h3>近一周十大类风格因子暴露相关性</h3>
          <div class="matrix-scroller" tabindex="0" role="region" aria-label="因子暴露相关矩阵">
            <table class="matrix">
              <thead>
                <tr>
                  <td></td>
                  <th
                    v-for="factor in data.factors"
                    :key="factor.id"
                    scope="col"
                    :title="factor.id"
                  >
                    {{ factor.name }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, i) in data.correlation" :key="data.factors[i].id">
                  <th scope="row">{{ data.factors[i].name }}</th>
                  <td v-for="(value, j) in row" :key="j" :style="heatCell(value)">
                    {{ value?.toFixed(3) ?? '' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </article>

        <div class="report-grid weekly-grid">
          <article class="report-figure">
            <h3>近一周十大类风格纯因子收益率</h3>
            <div class="factor-bar">
              <TimingRadarChart :option="weeklyStyle" label="近一周十大类风格纯因子收益率" />
            </div>
          </article>
          <article class="report-figure">
            <h3>近一周行业纯因子收益率</h3>
            <div
              class="industry-scroller"
              tabindex="0"
              role="region"
              aria-label="行业纯因子收益率图"
            >
              <div class="factor-bar industry-bar">
                <TimingRadarChart :option="weeklyIndustry" label="近一周行业纯因子收益率" />
              </div>
            </div>
          </article>
        </div>

        <article class="report-figure">
          <h3>过去 20 日风格因子变动走势</h3>
          <div class="trend-grid">
            <div v-for="trend in trends" :key="trend.id">
              <h4>{{ trend.label }}</h4>
              <div class="trend-chart">
                <TimingRadarChart :option="trend.option" :label="trend.label + ' 20日累计走势'" />
              </div>
            </div>
          </div>
        </article>
      </section>

      <section class="report-section" aria-labelledby="index-attribution-heading">
        <h2 id="index-attribution-heading">市场主要指数收益风格归因</h2>
        <div class="report-grid">
          <article v-for="index in indexCharts" :key="index.id" class="report-figure">
            <h3>{{ index.name }}近一周收益归因</h3>
            <div v-if="index.option" class="factor-bar">
              <TimingRadarChart :option="index.option" :label="index.name + '近一周风格贡献'" />
            </div>
            <p v-else class="empty-chart">可用成分权重不足</p>
            <p v-if="index.weightSource" class="chart-source">
              {{ index.weightSource }} · {{ index.weightDate }} · 权重覆盖
              {{ coverage(index.coverage) }}
            </p>
          </article>
        </div>
      </section>
      <p class="chart-source"
        >数据来源 {{ data.sources.join('、') }} · 财报截至 {{ data.financialPeriod }}</p
      >
      <p class="chart-source">平台估算 · 市值加权样本为基准，行业按参考图名称归组</p>
    </template>
  </section>
</template>

<script setup lang="ts">
  import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import type { EChartsOption } from 'echarts';
  import { researchRequest } from '@/api/hedgeResearch';
  import TimingRadarChart from './TimingRadarChart.vue';

  type Value = number | null;
  interface Attribution {
    asOf: string;
    weekStart: string;
    samples: [number, number];
    factors: Array<{ id: string; name: string }>;
    correlation: Value[][];
    weekly: Value[];
    industries: Array<{ name: string; value: Value }>;
    trend: { dates: string[]; values: Value[][] };
    indices: Array<{
      id: string;
      name: string;
      contribution: Value[] | null;
      weightSource: string | null;
      weightDate: string | null;
      coverage: Value;
    }>;
    financialPeriod: string;
    sources: string[];
  }
  const props = defineProps<{ refreshKey: number }>();
  const emit = defineEmits<{ ready: [] }>();
  const data = shallowRef<Attribution | null>(null);
  const loading = ref(false);
  const error = ref(false);
  let request: AbortController | undefined;
  async function load() {
    request?.abort();
    const current = new AbortController();
    request = current;
    loading.value = true;
    error.value = false;
    try {
      const result = await researchRequest<Attribution | null>({
        url: '/research/a-share/style-attribution',
        signal: current.signal,
      });
      if (!current.signal.aborted) data.value = result;
    } catch {
      if (!current.signal.aborted) error.value = true;
    } finally {
      if (request === current && !current.signal.aborted) {
        loading.value = false;
        await nextTick();
        emit('ready');
      }
    }
  }
  watch(() => props.refreshKey, load, { immediate: true });
  onBeforeUnmount(() => request?.abort());

  const sampleRange = computed(() => {
    const [min, max] = data.value?.samples ?? [0, 0];
    return min === max ? min.toLocaleString() : `${min.toLocaleString()}–${max.toLocaleString()}`;
  });
  const coverage = (value: Value) => (value === null ? '—' : `${(value * 100).toFixed(1)}%`);
  const heatCell = (value: Value) => {
    if (value === null) return {};
    const rgb = value > 0 ? '214,63,53' : '45,86,148';
    const level = Math.min(0.78, Math.abs(value));
    return { backgroundColor: `rgba(${rgb},${level})`, color: level > 0.62 ? '#fff' : '#111827' };
  };
  const base = {
    animation: false,
    textStyle: { fontFamily: 'Arial, Microsoft YaHei, sans-serif', color: '#555' },
  };

  function bars(
    names: string[],
    values: Value[],
    color = '#668fb9',
    industry = false,
  ): EChartsOption {
    const points = values.map((v) => (v === null ? null : v * 100));
    const extent = Math.max(0.5, ...points.map((v) => Math.abs(v ?? 0))) * 1.16;
    return {
      ...base,
      grid: { top: 16, bottom: industry ? 96 : 70, left: 54, right: 14 },
      tooltip: {
        trigger: 'axis',
        valueFormatter: (value) => (typeof value === 'number' ? `${value.toFixed(2)}%` : '—'),
      },
      xAxis: {
        type: 'category',
        data: names,
        axisLabel: { interval: 0, rotate: industry ? 70 : 44, fontSize: 11 },
        axisLine: { onZero: false, lineStyle: { color: '#d2d2d2' } },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        min: -extent,
        max: extent,
        splitNumber: 4,
        axisLabel: { formatter: (value: number) => `${value.toFixed(1)}%` },
        splitLine: { lineStyle: { color: '#eeeeee' } },
      },
      series: [
        {
          type: 'bar',
          data: points,
          itemStyle: { color },
          barMaxWidth: industry ? 11 : 22,
          markLine: {
            silent: true,
            symbol: 'none',
            label: { show: false },
            lineStyle: { color: '#bcbcbc', type: 'solid' },
            data: [{ yAxis: 0 }],
          },
        },
      ],
    };
  }
  const factorNames = computed(() => data.value?.factors.map((item) => item.name) ?? []);
  const weeklyStyle = computed(() => bars(factorNames.value, data.value?.weekly ?? []));
  const weeklyIndustry = computed(() =>
    bars(
      data.value?.industries.map((i) => i.name) ?? [],
      data.value?.industries.map((i) => i.value) ?? [],
      '#668fb9',
      true,
    ),
  );
  const trendOrder = [
    ['SIZE', 'size'],
    ['NLSIZE', 'nlsize'],
    ['BETA', 'beta'],
    ['MOM', 'momentum'],
    ['RESVOL', 'volatility'],
    ['LIQUIDITY', 'liquidity'],
    ['BTOP', 'value'],
    ['EARNINGS_YIELD', 'earnings_yield'],
    ['GROWTH', 'growth'],
    ['LVRG', 'leverage'],
  ];
  const trends = computed(() => {
    const model = data.value;
    if (!model) return [];
    return trendOrder.map(([id, label]) => {
      const values = model.trend.values[model.factors.findIndex((factor) => factor.id === id)];
      const option: EChartsOption = {
        ...base,
        grid: { left: 48, right: 12, top: 16, bottom: 47 },
        tooltip: { trigger: 'axis', valueFormatter: (value) => Number(value).toFixed(4) },
        xAxis: {
          type: 'category',
          data: model.trend.dates,
          boundaryGap: false,
          axisTick: { show: false },
          axisLabel: {
            interval: 4,
            rotate: 34,
            fontSize: 10,
            formatter: (day: string) => day.slice(5),
          },
          axisLine: { onZero: false, lineStyle: { color: '#d2d2d2' } },
        },
        yAxis: {
          type: 'value',
          scale: true,
          splitNumber: 4,
          axisLabel: { fontSize: 10, formatter: (value: number) => value.toFixed(3) },
          splitLine: { show: false },
        },
        series: [
          {
            type: 'line',
            data: values,
            showSymbol: false,
            lineStyle: { width: 2.5, color: (values.at(-1) ?? 1) >= 1 ? '#a62718' : '#3e8e59' },
          },
        ],
      };
      return { id, label, option };
    });
  });
  const indexColors = [
    '#6798c7',
    '#a3a3a3',
    '#cd8249',
    '#355980',
    '#4c64a8',
    '#79869d',
    '#e4b322',
    '#8b501f',
  ];
  const indexCharts = computed(() =>
    (data.value?.indices ?? []).map((item, i) => ({
      ...item,
      option: item.contribution ? bars(factorNames.value, item.contribution, indexColors[i]) : null,
    })),
  );
</script>

<style scoped>
  .style-report {
    display: grid;
    gap: 14px;
    min-width: 0;
    padding: 18px;
    border: 1px solid #e1e7ef;
    border-radius: 8px;
    background: #fff;
    color: #23334a;
  }

  .report-title {
    display: flex;
    gap: 4px 18px;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
  }

  h2,
  h3,
  h4,
  p {
    margin: 0;
  }

  h2 {
    font-size: 17px;
    font-weight: 600;
  }

  .report-title span,
  .chart-source {
    color: #626d7c;
    font-size: 12px;
  }

  .report-section {
    display: grid;
    gap: 16px;
    min-width: 0;
  }

  .report-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .report-figure {
    min-width: 0;
    border-bottom: 1px solid #a73229;
  }

  h3 {
    margin: 0 0 8px;
    padding: 4px 0 6px;
    border-bottom: 1px solid #a73229;
    color: #97271f;
    font: 17px/1.4 KaiTi, STKaiti, 'Microsoft YaHei', sans-serif;
  }

  .matrix-scroller,
  .industry-scroller {
    overflow-x: auto;
  }

  .matrix {
    width: 100%;
    min-width: 680px;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }

  .matrix td,
  .matrix th {
    padding: 5px 3px;
    border: 2px solid #fff;
    font-size: 12px;
    text-align: center;
  }

  .matrix th {
    font-weight: 500;
  }

  .weekly-grid {
    grid-template-columns: minmax(0, 0.88fr) minmax(0, 1.12fr);
  }

  .factor-bar {
    height: 260px;
  }

  .industry-bar {
    min-width: 560px;
  }

  .trend-grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
  }

  .trend-grid h4 {
    color: #454545;
    font-size: 14px;
    text-align: center;
  }

  .trend-chart {
    height: 148px;
  }

  .empty-chart {
    display: grid;
    height: 260px;
    color: #626d7c;
    place-items: center;
  }

  .report-figure .chart-source {
    margin-bottom: 6px;
  }

  @media (max-width: 1050px) {
    .trend-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }

  @media (max-width: 760px) {
    .report-grid,
    .weekly-grid {
      grid-template-columns: minmax(0, 1fr);
    }

    .trend-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .style-report {
      padding: 12px;
    }
  }

  @media (max-width: 480px) {
    .trend-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
