<template>
  <section class="huatai-report" aria-labelledby="huatai-model-title">
    <header class="report-header">
      <h2 id="huatai-model-title">华泰金工多维模型</h2>
      <p>观察日 {{ asOf }} · 离线计算</p>
    </header>

    <section v-for="section in sections" :key="section.id" :aria-labelledby="'ht-' + section.id">
      <h3 :id="'ht-' + section.id">{{ section.title }}</h3>
      <p class="section-summary">{{ section.summary }}</p>
      <div class="figures">
        <figure
          v-for="figure in section.figures"
          :key="figure.number"
          :class="{ 'half-width': figure.half }"
        >
          <figcaption :id="captionId(figure.number)">
            图表{{ figure.number }} {{ figure.title }}
          </figcaption>
          <div v-if="figure.option" class="chart-body">
            <TimingRadarChart :option="figure.option" :label="figure.title" />
          </div>
          <div
            v-else-if="figure.table"
            class="table-scroll"
            tabindex="0"
            role="region"
            :aria-labelledby="captionId(figure.number)"
          >
            <table>
              <thead>
                <tr>
                  <th v-for="(heading, column) in figure.table.headings" :key="column" scope="col">
                    {{ heading }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(row, index) in figure.table.rows"
                  :key="index"
                  :class="{
                    'latest-row':
                      [2, 3, 8, 13, 16].includes(figure.number) &&
                      index === figure.table.rows.length - 1,
                  }"
                >
                  <th scope="row">{{ row[0] }}</th>
                  <td v-for="(cell, column) in row.slice(1)" :key="column">{{ cell }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <ol v-else-if="figure.layout === 'flow'" class="model-flow">
            <li v-for="step in steps" :key="step.title">
              <strong>{{ step.title }}</strong>
              <span>{{ step.description }}</span>
            </li>
          </ol>
          <template v-else-if="figure.layout">
            <dl class="macro-grid">
              <div v-for="index in quadrantOrder" :key="index">
                <dt>{{ quadrants[index].name }}</dt>
                <dd>
                  {{
                    (figure.layout === 'allocation'
                      ? quadrants[index].assets
                      : categories[index]
                    ).join('、')
                  }}
                </dd>
              </div>
            </dl>
            <details
              v-if="figure.layout === 'allocation' && allocation.rebalance"
              class="allocation"
            >
              <summary>最近一期组合权重 · {{ allocation.rebalance }}</summary>
              <p class="figure-note">
                宏观观测月 {{ allocation.macroPeriod }} · PMI 较基准
                {{ formatDeviation(allocation.growth) }} 个点 · CPI 同比较基准
                {{ formatDeviation(allocation.inflation) }} 个百分点
              </p>
              <table>
                <thead>
                  <tr>
                    <th scope="col">ETF</th>
                    <th scope="col">代码</th>
                    <th scope="col">目标权重</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="fund in allocation.allocations" :key="fund.code">
                    <th scope="row">{{ fund.name }}</th>
                    <td>{{ fund.code }}</td>
                    <td>{{ (fund.weight * 100).toFixed(2) }}%</td>
                  </tr>
                </tbody>
              </table>
            </details>
          </template>
          <p v-if="figure.note" class="figure-note">{{ figure.note }}</p>
        </figure>
      </div>
    </section>
    <footer class="figure-note">
      模型参考华泰研究 2026-11-29 周报。数据来自中证指数、中债国债曲线、腾讯证券及平台留存的
      申万行业、A股行情和宏观序列。
    </footer>
  </section>
</template>

<script setup lang="ts">
  import { nextTick, watch } from 'vue';
  import TimingRadarChart from './TimingRadarChart.vue';
  import { allocation, asOf, quadrants, sections } from './huataiTimingSnapshot';

  const props = defineProps<{ refreshKey: number }>();
  const emit = defineEmits<{ ready: [] }>();
  const captionId = (number: number) => 'huatai-figure-' + number;
  const quadrantOrder = [0, 2, 1, 3] as const;
  const categories = [
    ['股票', '商品'],
    ['债券', '黄金'],
    ['商品', '黄金'],
    ['债券', '股票'],
  ];
  const formatDeviation = (value: number) => (value > 0 ? '+' : '') + value.toFixed(2);
  const steps = [
    { title: '构造行业因子', description: '以价格、成交额与估值形成周频特征' },
    { title: '滚动评估', description: '在最近52周评估IC、IC胜率和NDCG@5' },
    { title: '按季更新', description: '按多目标得分选因子，确定方向与权重' },
    { title: '按周轮动', description: '行业综合得分前五等权纳入组合' },
  ];

  watch(
    () => props.refreshKey,
    async () => {
      await nextTick();
      emit('ready');
    },
    { immediate: true },
  );
</script>

<style scoped>
  .huatai-report {
    display: grid;
    gap: 28px;
    min-width: 0;
    padding: 20px 24px 26px;
    border: 1px solid #e1e7ef;
    border-radius: 8px;
    background: white;
    color: #24334a;
  }

  .report-header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 6px 18px;
  }

  h2,
  h3,
  p,
  figure {
    margin: 0;
  }

  h2 {
    font-size: 18px;
    font-weight: 650;
  }

  .report-header p {
    color: #68768a;
    font-size: 12px;
  }

  section {
    min-width: 0;
  }

  h3 {
    margin-bottom: 6px;
    color: #23619a;
    font-size: 17px;
    font-weight: 650;
  }

  .section-summary {
    margin-bottom: 17px;
    color: #53647a;
    font-size: 13px;
  }

  .figures {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 23px 18px;
  }

  figure {
    grid-column: 1 / -1;
    min-width: 0;
  }

  .half-width {
    grid-column: auto;
  }

  figcaption {
    padding-bottom: 6px;
    border-bottom: 1px solid #91a6b4;
    color: #17293c;
    font-size: 14px;
    font-weight: 650;
  }

  .chart-body {
    height: 320px;
    padding-top: 10px;
  }

  .half-width .chart-body {
    height: 258px;
  }

  .table-scroll {
    overflow-x: auto;
    border-bottom: 1px solid #b2c2cc;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    color: #273847;
    font-size: 12px;
  }

  th,
  td {
    padding: 5px 8px;
    text-align: right;
    white-space: nowrap;
  }

  thead th {
    border-bottom: 1px solid #d5e1e8;
    font-weight: 650;
  }

  tbody td {
    font-variant-numeric: tabular-nums;
  }

  table th:first-child {
    text-align: left;
  }

  tbody th {
    font-weight: 400;
  }

  tbody tr:nth-child(even) {
    background: #f6f8fb;
  }

  tbody .latest-row {
    background: #f9ecdf;
  }

  .model-flow,
  .macro-grid {
    display: grid;
    gap: 8px;
    margin: 9px 0 0;
    padding: 0;
  }

  .model-flow {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    list-style: none;
  }

  .macro-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .model-flow li,
  .macro-grid div {
    display: grid;
    align-content: start;
    gap: 4px;
    padding: 10px;
    border: 1px solid #e1e7ef;
    border-radius: 4px;
    background: #f6f9fc;
    font-size: 12px;
  }

  .macro-grid dt {
    color: #263d57;
    font-weight: 650;
  }

  .macro-grid dd {
    margin: 0;
  }

  .figure-note {
    margin-top: 6px;
    color: #68768a;
    font-size: 11px;
  }

  .allocation {
    margin-top: 9px;
  }

  .allocation summary {
    color: #23619a;
    font-size: 12px;
    cursor: pointer;
  }

  @media (max-width: 690px) {
    .huatai-report {
      padding: 15px 12px 20px;
    }

    .figures {
      grid-template-columns: minmax(0, 1fr);
    }

    .model-flow {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .chart-body {
      height: 280px;
    }
  }
</style>
