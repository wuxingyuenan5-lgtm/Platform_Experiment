<template>
  <section class="sp-research object-workspace" aria-label="标普500长期统计">
    <header class="object-heading"
      ><div
        ><h2>{{ view === 'drivers' ? '标普500 · 回报归因' : '标普500 · 年内回撤与收益' }}</h2
        ><p>价格回报，不含现金分红再投资</p></div
      ><button @click="load">刷新</button></header
    >
    <p v-if="loading" role="status">正在读取长期统计…</p
    ><p v-if="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <p v-if="stale" class="notice">部分来源本轮更新失败，保留上次有效历史。</p>
    <div class="controls object-controls"
      ><label
        >开始年份
        <select v-model.number="start"
          ><option v-for="y in allYears" :key="y" :value="y">{{ y }}</option></select
        ></label
      ><label
        >结束年份
        <select v-model.number="end"
          ><option v-for="y in allYears" :key="y" :value="y">{{ y }}</option></select
        ></label
      ><button @click="reset">全部</button
      ><button @click="methodOpen = !methodOpen" :aria-expanded="methodOpen">计算口径</button></div
    >
    <p v-if="start > end" role="alert">开始年份应不晚于结束年份。</p>
    <template v-if="view === 'drivers' && drivers.length">
      <h3>回报归因：估值扩张与盈利驱动</h3
      ><div class="summary"
        ><article
          ><span>区间</span><b>{{ drivers[0].year }}—{{ drivers.at(-1)?.year }}</b
          ><small>{{ drivers.length }}年</small></article
        ><article v-for="c in categories" :key="c.id"
          ><span>{{ c.name }}</span
          ><b>{{ drivers.filter((r) => c.keys.includes(r.driver)).length }}</b
          ><small>年</small></article
        ></div
      >
      <ReferencePlot
        title="年度回报拆分：估值、盈利与口径差额"
        :rows="drivers"
        :lines="driverLines"
      />
      <p class="definition"
        >同口径下，价格变动＝PE变动＋EPS变动＋交互项。图中交互项均分给两项，参考输入与价格序列的差额另列，避免误当成精确两项相加。</p
      >
      <details class="long-table"
        ><summary>年度明细（{{ drivers.length }} 年）</summary
        ><div class="table-scroll"
          ><table
            ><thead
              ><tr
                ><th>年份</th><th>价格回报</th><th>PE变化</th><th>EPS变化</th><th>口径差额（pp）</th
                ><th>主导因素</th><th>年末PE</th><th>年末EPS</th></tr
              ></thead
            ><tbody
              ><tr v-for="r in [...drivers].reverse()" :key="r.year"
                ><th>{{ r.year }}</th
                ><td :class="tone(r.returnPct)">{{ fmt(r.returnPct) }}%</td
                ><td>{{ fmt(r.pePct) }}%</td><td>{{ fmt(r.epsPct) }}%</td
                ><td>{{ fmt(r.residual) }}</td
                ><td
                  ><span class="driver-tag">{{ driverName(r.driver) }}</span></td
                ><td>{{ fmt(r.endingPE) }}×</td><td>{{ fmt(r.endingEPS) }}</td></tr
              ></tbody
            ></table
          ></div
        ></details
      >
    </template>
    <template v-else-if="view === 'drawdown' && annual.length">
      <h3>年内最深跌幅 vs 全年最终收益</h3
      ><div class="summary"
        ><article
          ><span>完整年度</span><b>{{ completed.length }}</b></article
        ><article
          ><span>平均年内回撤</span
          ><b class="negative">{{ fmt(mean(completed, 'drawdown')) }}%</b></article
        ><article
          ><span>平均年度收益</span><b>{{ fmt(mean(completed, 'returnPct')) }}%</b></article
        ><article
          ><span>正收益比例</span
          ><b
            >{{ completed.filter((r) => Number(r.returnPct) > 0).length }} /
            {{ completed.length }}</b
          ></article
        ><article
          ><span>最深回撤年份</span><b>{{ deepest?.year || '—' }}</b
          ><small>{{ fmt(deepest?.drawdown) }}%</small></article
        ></div
      >
      <ReferencePlot
        title="年内最大回撤与年度价格收益"
        :rows="annual"
        :lines="[
          { key: 'returnPct', name: '年度 / YTD收益', color: '#087f80', type: 'bar', signed: true },
          { key: 'drawdown', name: '年内最大回撤', color: '#bd4a54', type: 'scatter' },
        ]"
      />
      <details class="long-table"
        ><summary>年度明细（{{ annual.length }} 年）</summary
        ><div class="table-scroll"
          ><table
            ><thead
              ><tr
                ><th>年份</th><th>年内最大回撤</th><th>年度 / YTD收益</th><th>创历史新高次数</th
                ><th>低点日期</th><th>最后收盘日期</th></tr
              ></thead
            ><tbody
              ><tr v-for="r in [...annual].reverse()" :key="r.year"
                ><th>{{ r.year }}{{ r.ongoing ? ' *' : '' }}</th
                ><td class="negative">{{ fmt(r.drawdown) }}%</td
                ><td :class="tone(r.returnPct)">{{ fmt(r.returnPct) }}%</td
                ><td>{{ r.ath ?? '—' }}</td
                ><td>{{ r.trough_date }}</td
                ><td>{{ r.year_end_date }}</td></tr
              ></tbody
            ></table
          ></div
        ></details
      ><p class="definition"
        >*为进行中年度，不参与完整年度均值与正收益比例；回撤取每日收盘相对此前高点的最深跌幅，不是年内最低价相对年初。</p
      >
    </template>
    <p v-else-if="!loading">所选区间暂无有效数据。</p>
    <article v-if="methodOpen" class="education" aria-label="标普统计方法"
      ><p v-if="view === 'drivers'"
        >PE 与 EPS 的变动交互项各分一半。月度 PE、季度滚动 EPS
        与年末价格的观察口径差异单列为残差。</p
      ><p v-else>年内回撤衡量年中从高点到低点的跌幅。年度收益比较相邻年末，进行中年度单列。</p
      ><p v-if="start < 1957">1957 年前采用标普综合指数历史序列。</p></article
    >
    <footer
      ><a v-if="sourceLink" :href="sourceLink" target="_blank" rel="noopener noreferrer"
        >当前视图数据源 ↗</a
      ><span
        >History of Market ·
        {{ sourceStatus?.status === 'ready' ? '更新于' : '保留历史，最近读取' }}
        {{ sourceStatus?.fetchedAt?.slice(0, 10) || updated }}</span
      ></footer
    >
  </section>
</template>
<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { useReferenceBoard } from '../composables/useReferenceBoard';
  import ReferencePlot, { type ReferenceLine } from './ReferencePlot.vue';

  const props = defineProps<{ section: 'drivers' | 'drawdowns' }>();
  const { data, error, loading, load } = useReferenceBoard('stocks');
  const view = computed(() => (props.section === 'drivers' ? 'drivers' : 'drawdown'));
  const start = ref(1928),
    end = ref(new Date().getFullYear()),
    methodOpen = ref(false);
  const allYears = computed(() => {
    const list =
      view.value === 'drivers' ? data.value?.driverRows : data.value?.sp_drawdowns?.annual;
    return (list || []).map((r: any) => r.year).sort((a: number, b: number) => a - b);
  });
  function reset() {
    start.value = allYears.value[0] || 1928;
    end.value = allYears.value.at(-1) || new Date().getFullYear();
  }
  watch([view, () => allYears.value[0], () => allYears.value.at(-1)], reset, { immediate: true });
  const included = (r: any) => r.year >= start.value && r.year <= end.value;
  const drivers = computed(() => data.value?.driverRows?.filter(included) || []);
  const annual = computed(() =>
    (data.value?.sp_drawdowns?.annual || []).filter(included).map((r: any) => ({
      ...r,
      date: r.year + '-12-31',
      drawdown: r.dd == null ? null : Number(r.dd) * 100,
      returnPct: r.tr == null ? null : Number(r.tr) * 100,
    })),
  );
  const completed = computed(() => annual.value.filter((r: any) => !r.ongoing));
  const deepest = computed(
    () =>
      [...annual.value]
        .filter((r) => r.drawdown != null)
        .sort((a, b) => Number(a.drawdown) - Number(b.drawdown))[0],
  );
  const stale = computed(() => sourceStatus.value && sourceStatus.value.status !== 'ready');
  const categories = [
    { id: 'pe', name: '估值驱动', keys: ['pe'] },
    { id: 'eps', name: 'EPS驱动', keys: ['eps'] },
    { id: 'both', name: '双轮驱动', keys: ['both'] },
    { id: 'opposite', name: '对抗', keys: ['opposite_pe', 'opposite_eps'] },
  ];
  const driverName = (id: string) =>
    ({
      pe: '估值驱动',
      eps: 'EPS驱动',
      both: '双轮驱动',
      opposite_pe: '对抗 · 估值主导',
      opposite_eps: '对抗 · EPS主导',
    }[id] || id);
  const driverLines: ReferenceLine[] = [
    {
      key: 'peContribution',
      name: '估值贡献（含半数交互项）',
      color: '#243e60',
      type: 'bar',
      stack: 'return',
    },
    {
      key: 'epsContribution',
      name: 'EPS贡献（含半数交互项）',
      color: '#008984',
      type: 'bar',
      stack: 'return',
    },
    { key: 'residual', name: '口径差额', color: '#b3bbc5', type: 'bar', stack: 'return' },
    { key: 'returnPct', name: '实际价格回报', color: '#171717' },
  ];
  const fmt = (v: any, n = 1) =>
    v == null || !Number.isFinite(Number(v))
      ? '—'
      : Number(v).toLocaleString('zh-CN', { minimumFractionDigits: n, maximumFractionDigits: n });
  const tone = (v: any) =>
    v == null ? '' : Number(v) > 0 ? 'positive' : Number(v) < 0 ? 'negative' : '';
  const mean = (rows: any[], key: string) => {
    const vs = rows.filter((r) => r[key] != null);
    return vs.length ? vs.reduce((s, r) => s + Number(r[key]), 0) / vs.length : null;
  };
  const sourceKey = computed(() => (view.value === 'drivers' ? 'sp_drivers' : 'sp_drawdowns'));
  const sourceStatus = computed(() =>
    data.value?.sources?.find((source: any) => source.id === sourceKey.value),
  );
  const updated = computed(
    () =>
      data.value?.[sourceKey.value]?.updated ||
      data.value?.sp_drawdowns?.annual?.at(-1)?.year_end_date ||
      '—',
  );
  const sourceLink = computed(
    () => sourceStatus.value?.sourceUrl || data.value?.[sourceKey.value]?._canonical,
  );
</script>
<style scoped>
  .sp-research {
    min-width: 0;
    margin-top: 0;
    padding: 20px;
    border: 1px solid #dce5ef;
    border-radius: 14px;
    background: #fff;
    color: #17324d;
  }

  header,
  nav,
  .controls,
  footer {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }

  header {
    justify-content: space-between;
  }

  h2 {
    margin: 0;
    font-size: 20px;
  }

  h3 {
    font-size: 18px;
  }

  p {
    color: #71869c;
    font-size: 12px;
    line-height: 1.8;
  }

  nav,
  .controls {
    margin: 18px 0;
  }

  button,
  select {
    padding: 6px 11px;
    border: 1px solid #dce5ef;
    border-radius: 6px;
    background: #fff;
    color: #37658c;
    cursor: pointer;
  }

  button[aria-pressed='true'] {
    border-color: #a9c4ed;
    background: #eaf2ff;
  }

  .controls {
    font-size: 12px;
  }

  .summary {
    display: flex;
    flex-wrap: wrap;
    margin: 18px 0;
    padding: 16px 0;
    border-top: 1px solid #dce5ef;
    border-bottom: 1px solid #dce5ef;
  }

  .summary article {
    flex: 1;
    min-width: 130px;
    padding: 0 14px;
    border-right: 1px solid #e2e9f0;
  }

  .summary span,
  .summary small {
    display: block;
    color: #70839a;
    font-size: 12px;
  }

  .summary b {
    display: block;
    margin: 7px 0;
    font-size: 23px;
  }

  .table-scroll {
    max-height: 600px;
    margin-top: 20px;
    overflow: auto;
  }

  .long-table {
    margin-top: 20px;
    border: 1px solid #dce5ef;
    border-radius: 9px;
    background: #fff;
  }

  .long-table summary {
    padding: 12px 14px;
    color: #526880;
    font-size: 12px;
    cursor: pointer;
  }

  .long-table .table-scroll {
    margin: 0;
    border: 0;
    border-top: 1px solid #dce5ef;
    border-radius: 0;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    white-space: nowrap;
  }

  th,
  td {
    padding: 10px 12px;
    border-bottom: 1px solid #e1e8f0;
    text-align: right;
  }

  th:first-child,
  td:first-child {
    text-align: left;
  }

  thead {
    position: sticky;
    z-index: 1;
    top: 0;
    background: #f6f9fc;
  }

  .driver-tag {
    padding: 3px 6px;
    border: 1px solid #b9ccdc;
    border-radius: 3px;
  }

  .positive {
    color: #008577;
  }

  .negative {
    color: #bc424c;
  }

  .education {
    margin: 20px 0;
    padding: 18px;
    border: 1px solid #e0e8f1;
    border-radius: 10px;
    background: #f7fafd;
  }

  .education p {
    color: #426079;
  }

  .notice {
    color: #a87811;
  }

  footer {
    margin-top: 20px;
    color: #7b8b9d;
    font-size: 11px;
  }

  a {
    color: #3876a4;
  }
</style>
<style scoped src="../aShare/components/objectResearch.css"></style>
