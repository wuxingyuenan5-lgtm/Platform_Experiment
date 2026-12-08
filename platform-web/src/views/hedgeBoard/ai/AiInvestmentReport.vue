<template>
  <section class="investment-report" aria-label="兴证AI投资专题">
    <header class="report-head">
      <div>
        <h2>策略研究笔记 · AI投资篇</h2>
        <p class="subtitle">兴证策略张启尧团队 · {{ reportSource.published }} · 22 个研究主题</p>
      </div>
      <div class="source-strip" aria-label="图表来源">
        <span>报告快照 {{ snapshots }} 张</span>
        <span class="demo-key">模拟图表 {{ charts.length - snapshots }} 张</span>
      </div>
    </header>
    <nav class="object-tabs report-nav" aria-label="研报专题分类">
      <button
        v-for="g in reportGroups"
        :key="g.key"
        :aria-pressed="group === g.key"
        :class="{ active: group === g.key }"
        @click="group = g.key"
        >{{ g.name }}</button
      ></nav
    >
    <div class="report-tools"
      ><label
        >查找主题 / 指标
        <input v-model="search" type="search" placeholder="Capex、GPU、估值…" /></label
      ><label
        >数据范围
        <select v-model="status"
          ><option value="all">全部图表</option
          ><option value="snapshot">仅报告快照</option
          ><option value="demo">仅Demo</option></select
        ></label
      ><span>{{ visible.length }} 个主题</span
      ><button
        v-if="search || status !== 'all'"
        @click="
          search = '';
          status = 'all';
        "
        >清除筛选</button
      ></div
    >
    <p v-if="!visible.length" class="empty">当前分类没有匹配内容。可切换分类或清除筛选。</p>
    <article v-for="topic in visible" :key="topic.id" class="topic" :data-topic="topic.id">
      <header class="topic-head"
        ><span class="topic-index">{{ String(topic.id).padStart(2, '0') }}</span
        ><div
          ><h3>{{ topic.title }}</h3
          ><p>{{ topic.question }}</p></div
        ><small>PDF p.{{ topic.page }}</small></header
      >
      <div v-if="topic.map" class="chain-map"
        ><section v-for="layer in topic.map" :key="layer.name"
          ><h4>{{ layer.name }}</h4
          ><div
            ><span v-for="item in layer.items" :key="item">{{ item }}</span></div
          ></section
        ><p>来源：报告第{{ topic.page }}页 · 分类转录</p></div
      >
      <div class="chart-grid"
        ><VisibleChart v-for="chart in topic.charts" :key="chart.id" :height="530"
          ><Safe :widget-title="chart.title"><AiReportChart :chart="chart" /></Safe></VisibleChart
      ></div>
      <div v-if="topic.id === 6" class="drawdown-panel">
        <div class="drawdown-summary"
          ><p v-for="cycle in ['科网', 'AI']" :key="cycle"
            ><strong>{{ cycle }}周期</strong><span>{{ drawdownSummary(cycle).count }} 段样本</span
            ><span>平均回撤 {{ drawdownSummary(cycle).depth }}%</span
            ><span>平均 {{ drawdownSummary(cycle).days }} 天</span></p
          ></div
        >
        <details
          ><summary>查看报告回撤明细（21段）</summary
          ><div class="table-wrap"
            ><table
              ><thead
                ><tr
                  ><th>周期</th><th>开始</th><th>结束</th><th>回撤</th><th>持续天数</th></tr
                ></thead
              ><tbody
                ><tr v-for="r in drawdowns" :key="r[1]"
                  ><td>{{ r[0] }}</td
                  ><td>{{ r[1] }}</td
                  ><td>{{ r[2] }}</td
                  ><td>{{ r[3] }}%</td><td>{{ r[4] }}</td></tr
                ></tbody
              ></table
            ></div
          ></details
        >
      </div>
    </article>
    <footer class="report-foot">
      <details>
        <summary>来源与覆盖</summary>
        <p
          >{{
            reportSource.title
          }}。报告快照取自原图标签和表格，各图保留观察日期与页码。其余曲线与散点为模拟样本。</p
        >
        <p
          >产业图谱按原报告转录，第 2 题仅列可辨认单元。第 5 题的行业排名和第 20
          题的行业覆盖均为精选样本。</p
        >
      </details>
    </footer>
  </section>
</template>
<script setup lang="ts">
  import { computed, ref } from 'vue';
  import VisibleChart from '../components/VisibleChart';
  import Safe from '../components/WidgetErrorBoundary';
  import AiReportChart from './AiReportChart.vue';
  import {
    reportSource,
    reportGroups,
    reportTopics,
    drawdowns,
    drawdownSummary,
  } from './investmentReport';

  const group = ref('capex'),
    search = ref(''),
    status = ref('all');
  const charts = reportTopics.flatMap((t) => t.charts);
  const snapshots = charts.filter((c) => c.status === 'snapshot').length;
  const visible = computed(() =>
    reportTopics
      .filter((t) => t.group === group.value)
      .map((t) => ({
        ...t,
        charts: t.charts.filter((c) => status.value === 'all' || c.status === status.value),
      }))
      .filter(
        (t) =>
          (status.value === 'all' || t.charts.length > 0) &&
          [t.title, t.question, ...t.charts.map((c) => c.title)]
            .join(' ')
            .toLowerCase()
            .includes(search.value.trim().toLowerCase()),
      ),
  );
</script>
<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .investment-report {
    min-width: 0;
    color: #294359;
    font-family: inherit;
  }

  .report-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    margin: 12px 0;
    gap: 8px 16px;
  }

  .report-head h2 {
    margin: 0;
    color: #183553;
    font-size: 17px;
  }

  .subtitle,
  .source-strip {
    margin: 4px 0 0;
    color: #61758b;
    font-size: 12px;
  }

  .source-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 14px;
  }

  .demo-key {
    color: #805a29;
  }

  .report-tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    margin: 16px 0 25px;
    color: #718398;
    font-size: 12px;
    gap: 12px;
  }

  .report-tools label {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .report-tools input,
  .report-tools select {
    max-width: 100%;
    padding: 6px 9px;
    border: 1px solid #dce4eb;
    border-radius: 5px;
    background: #fff;
    color: #36516a;
  }

  .report-tools button {
    border: 0;
    background: transparent;
    color: #9c3541;
    cursor: pointer;
  }

  .topic {
    margin: 28px 0 36px;
  }

  .topic-head {
    display: flex;
    align-items: flex-start;
    gap: 14px;
    margin-bottom: 16px;
  }

  .topic-index {
    min-width: 30px;
    padding-top: 6px;
    border-top: 2px solid #b33d49;
    color: #ad4e59;
    font-size: 19px;
    font-variant-numeric: tabular-nums;
  }

  .topic-head h3 {
    margin: 0 0 6px;
    color: #263e54;
    font-size: 18px;
  }

  .topic-head p {
    margin: 0;
    color: #738497;
    font-size: 12px;
    line-height: 1.7;
  }

  .topic-head > small {
    flex-shrink: 0;
    margin-left: auto;
    color: #8595a5;
    font-size: 10px;
  }

  .chart-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .chart-grid > :only-child {
    grid-column: 1/-1;
  }

  .chain-map {
    overflow: hidden;
    border: 1px solid #dce5ed;
    border-radius: 10px;
  }

  .chain-map section {
    display: grid;
    grid-template-columns: 180px 1fr;
    border-bottom: 1px solid #e6ecf1;
  }

  .chain-map h4 {
    display: flex;
    align-items: center;
    margin: 0;
    padding: 18px;
    background: #eef3f7;
    font-size: 13px;
  }

  .chain-map section > div {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding: 15px;
    background: white;
  }

  .chain-map span {
    padding: 6px 10px;
    border: 1px solid #f0e3e5;
    border-radius: 4px;
    background: #f8f1f2;
    color: #86505a;
    font-size: 12px;
  }

  .chain-map > p {
    margin: 12px 16px;
    color: #778a9e;
    font-size: 11px;
  }

  .drawdown-panel {
    margin-top: 14px;
    padding: 14px;
    border: 1px solid #dce5ed;
    border-radius: 8px;
    font-size: 12px;
  }

  .drawdown-summary {
    display: flex;
    flex-wrap: wrap;
    gap: 12px 30px;
  }

  .drawdown-summary p {
    display: flex;
    gap: 15px;
    flex-wrap: wrap;
    margin: 0 0 10px;
  }

  .drawdown-summary span {
    color: #6f8293;
  }

  .table-wrap {
    max-height: 360px;
    margin-top: 10px;
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 8px;
    border-bottom: 1px solid #edf0f4;
    text-align: left;
    white-space: nowrap;
  }

  th {
    position: sticky;
    top: 0;
    background: #f3f6f8;
  }

  summary {
    width: fit-content;
    cursor: pointer;
  }

  .report-foot {
    padding: 20px 0;
    border-top: 1px solid #dce5ed;
    color: #7c8c9b;
    font-size: 11px;
    line-height: 1.9;
  }

  .report-foot strong {
    color: #566e82;
    font-weight: 500;
  }

  .report-foot p {
    margin: 7px 0;
  }

  .empty {
    padding: 40px 10px;
    color: #718398;
    text-align: center;
  }

  button:focus-visible,
  input:focus-visible,
  select:focus-visible,
  summary:focus-visible {
    outline: 2px solid #39799e;
    outline-offset: 3px;
  }

  @media (max-width: 1000px) {
    .chart-grid {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 600px) {
    .topic-head h3 {
      font-size: 16px;
    }

    .chain-map section {
      grid-template-columns: 1fr;
    }

    .chain-map h4 {
      padding: 12px;
    }

    .report-tools label {
      flex-wrap: wrap;
    }

    .report-tools input {
      width: 180px;
    }
  }
</style>
