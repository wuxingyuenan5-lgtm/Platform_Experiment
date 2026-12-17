<template>
  <section class="funding-card">
    <header class="card-bar">
      <div
        ><h3>统计分析</h3><span>{{ symbol }} / USDT · {{ windowLabel }}</span></div
      >
    </header>
    <div class="funding-history-grid">
      <section class="funding-stat-panel">
        <h4>资费统计分析</h4>
        <template v-if="funding">
          <dl class="funding-metrics">
            <div v-for="item in funding.metrics" :key="item.label">
              <dt>{{ item.label }}</dt
              ><dd>{{ item.value }}</dd>
            </div>
          </dl>
          <div class="funding-sign-bar" role="img" :aria-label="funding.signLabel">
            <span class="positive" :style="{ flexGrow: funding.positive }"></span>
            <span class="zero" :style="{ flexGrow: funding.zero }"></span>
            <span class="negative" :style="{ flexGrow: funding.negative }"></span>
          </div>
          <p class="chart-unit">{{ funding.signLabel }}</p>
        </template>
        <p v-else class="funding-empty">{{
          settlementLoading
            ? '读取中…'
            : settlementUnavailable
            ? '资费统计暂不可用。'
            : '所选范围暂无结算记录。'
        }}</p>
      </section>
      <section class="funding-stat-panel">
        <h4>基差统计分析</h4>
        <template v-if="basisStats">
          <dl class="funding-metrics">
            <div v-for="item in basisStats.metrics" :key="item.label">
              <dt>{{ item.label }}</dt
              ><dd>{{ item.value }}</dd>
            </div>
          </dl>
          <table class="funding-data-table basis-quantiles" aria-label="资费基差分位数（USDT）">
            <thead
              ><tr
                ><th v-for="item in basisStats.quantiles" :key="item.level" scope="col">{{
                  item.level
                }}</th></tr
              ></thead
            >
            <tbody
              ><tr
                ><td v-for="item in basisStats.quantiles" :key="item.level">{{
                  item.value
                }}</td></tr
              ></tbody
            >
          </table>
          <p class="chart-unit">{{ basisStats.count }} 个同一时点的现货和永续收盘样本 · USDT</p>
        </template>
        <p v-else class="funding-empty">{{
          basisLoading
            ? '读取中…'
            : basisUnavailable
            ? '基差统计暂不可用。'
            : '所选范围暂无可配对的收盘样本。'
        }}</p>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
  import { computed } from 'vue';

  const props = defineProps<{
    symbol: string;
    windowLabel: string;
    settlements: [number, string][];
    basis: [number, number][];
    settlementLoading: boolean;
    basisLoading: boolean;
    settlementUnavailable: boolean;
    basisUnavailable: boolean;
  }>();
  const countFormat = new Intl.NumberFormat('zh-CN');
  const basisFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6 });
  const rateFormat = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 6 });
  const shareFormat = new Intl.NumberFormat('zh-CN', {
    style: 'percent',
    maximumFractionDigits: 1,
  });

  function quantile(sorted: number[], fraction: number) {
    const index = (sorted.length - 1) * fraction;
    const left = Math.floor(index);
    return sorted[left] + (sorted[Math.ceil(index)] - sorted[left]) * (index - left);
  }

  const funding = computed(() => {
    const rates = props.settlements.map(([, rate]) => Number(rate)).filter(Number.isFinite);
    if (!rates.length) return null;
    const ordered = rates.slice().sort((a, b) => a - b);
    const total = rates.reduce((sum, rate) => sum + rate, 0);
    const positive = rates.filter((rate) => rate > 0).length;
    const negative = rates.filter((rate) => rate < 0).length;
    const zero = rates.length - positive - negative;
    const sign = Math.sign(rates[rates.length - 1]);
    let streak = 1;
    while (streak < rates.length && Math.sign(rates[rates.length - 1 - streak]) === sign) streak++;
    return {
      positive,
      zero,
      negative,
      signLabel: `正资费 ${positive} 期 · 零资费 ${zero} 期 · 负资费 ${negative} 期`,
      metrics: [
        { label: '累计已结算', value: rateFormat.format(total) },
        { label: '每期均值', value: rateFormat.format(total / rates.length) },
        { label: '每期中位数', value: rateFormat.format(quantile(ordered, 0.5)) },
        { label: '正资费占比', value: shareFormat.format(positive / rates.length) },
        { label: '单期最低', value: rateFormat.format(ordered[0]) },
        { label: '单期最高', value: rateFormat.format(ordered[ordered.length - 1]) },
        { label: '结算次数', value: countFormat.format(rates.length) },
        {
          label: '末段同方向',
          value: `${streak} 期${sign > 0 ? '正' : sign < 0 ? '负' : '零'}资费`,
        },
      ],
    };
  });

  const basisStats = computed(() => {
    const values = props.basis.map(([, value]) => value);
    if (!values.length) return null;
    const last = values[values.length - 1];
    const sorted = values.slice().sort((a, b) => a - b);
    const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
    const stdev = Math.sqrt(
      values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / values.length,
    );
    const belowLast = values.filter((value) => value < last).length;
    const ties = values.filter((value) => value === last).length;
    return {
      count: countFormat.format(values.length),
      metrics: [
        { label: '最近收盘基差', value: basisFormat.format(last) },
        { label: '最近值分位', value: shareFormat.format((belowLast + ties / 2) / values.length) },
        { label: '均值', value: basisFormat.format(mean) },
        { label: '标准差', value: basisFormat.format(stdev) },
        { label: '最小值', value: basisFormat.format(sorted[0]) },
        { label: '最大值', value: basisFormat.format(sorted[sorted.length - 1]) },
        {
          label: '正基差占比',
          value: shareFormat.format(values.filter((value) => value > 0).length / values.length),
        },
        { label: '区间净变动', value: basisFormat.format(last - values[0]) },
      ],
      quantiles: [10, 25, 50, 75, 90].map((level) => ({
        level: `P${level}`,
        value: basisFormat.format(quantile(sorted, level / 100)),
      })),
    };
  });
</script>
