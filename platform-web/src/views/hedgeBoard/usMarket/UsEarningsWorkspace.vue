<template>
  <section class="object-workspace earnings-workspace" aria-label="标普500盈利预期">
    <header class="page-head">
      <h2>标普500盈利预期</h2>
      <div class="object-controls controls">
        <label v-if="reports.length"
          >报告日期
          <select v-model="selectedDate" aria-label="选择报告快照">
            <option v-for="r in reports" :key="r.reportDate" :value="r.reportDate">{{
              r.reportDate
            }}</option>
          </select>
        </label>
        <button @click="load" :disabled="loading">{{ loading ? '读取中…' : '刷新' }}</button>
      </div>
    </header>
    <p v-if="error" class="notice" role="alert"
      >盈利周报读取失败。<button @click="load">重试</button></p
    >
    <p v-else-if="!selected" class="notice" role="status">{{
      loading ? '正在读取盈利周报…' : '暂无已发布的盈利周报'
    }}</p>
    <p
      v-else-if="data?.status === 'stale' || data?.status === 'partial'"
      class="notice"
      role="status"
    >
      {{
        data.status === 'stale'
          ? '最新周报待更新，当前保留已归档报告。'
          : '本期报告的部分指标暂缺。'
      }}
    </p>
    <template v-if="selected">
      <section class="object-card panel earnings-brief" aria-label="本期盈利与估值要点">
        <div>
          <span>{{ humanPeriod(headlineForecast?.period) }} 盈利增速修正</span>
          <strong :class="tone(headlineForecast?.revision?.earningsGrowthChangePp)">
            {{ delta(headlineForecast?.revision?.earningsGrowthChangePp) }}
          </strong>
          <small
            >{{
              headlineForecast
                ? pct(headlineForecast.earningsGrowthPct) + ' 同比预期'
                : '暂无同口径预测'
            }}<template v-if="priorDate"> · 对比 {{ priorDate }}</template></small
          >
        </div>
        <div>
          <span>{{ humanPeriod(selected.scorecard?.period) }} 财报披露进度</span>
          <strong>{{ pct(selected.scorecard?.reportingPct) }}</strong>
          <small>{{ selected.reportDate }} · FactSet</small>
        </div>
        <div>
          <span>未来12个月市盈率</span>
          <strong>{{ multiple(selected.valuation?.forward12mPe) }}</strong>
          <small v-if="previousValuation"
            >{{ previousValuation.reportDate }}
            {{ multiple(previousValuation.valuation?.forward12mPe) }}</small
          >
          <small v-else>暂无前期同口径估值</small>
        </div>
      </section>
      <section class="object-card panel season">
        <header class="object-heading panel-head"
          ><h3>{{ humanPeriod(selected.scorecard?.period) }} 财报季</h3>
          <a
            v-if="selected.sourceUrl"
            :href="selected.sourceUrl"
            target="_blank"
            rel="noopener noreferrer"
            >FactSet Earnings Insight ↗</a
          ></header
        >
        <div class="scorecard">
          <div v-for="m in seasonMetrics" :key="m.label"
            ><span>{{ m.label }}</span
            ><strong>{{ pct(m.value) }}</strong></div
          >
        </div>
        <p class="caption"
          >超预期比例按已披露公司计算。综合同比增速合并了已披露实绩与尚未披露公司的分析师预期。</p
        >
        <div v-if="surpriseMetrics.length" class="surprise-grid">
          <div v-for="metric in surpriseMetrics" :key="metric.label" class="surprise-item">
            <span>{{ metric.label }}</span>
            <strong>{{ pct(metric.value, true) }}</strong>
            <small>5年均值 {{ pct(metric.fiveYear) }} · 10年均值 {{ pct(metric.tenYear) }}</small>
          </div>
        </div>
      </section>
      <div class="earnings-grid">
        <section class="object-card panel forecast">
          <header class="object-heading panel-head"><h3>盈利与收入增长预期</h3></header>
          <p class="subtitle"
            >同比增速 ·
            {{
              priorDate ? '修正幅度相对 ' + priorDate + ' 期报告' : '暂无更早一期的同口径观察'
            }}</p
          >
          <div
            v-if="forecast.length"
            class="table-scroll"
            role="region"
            aria-label="标普500盈利与收入预测"
            tabindex="0"
          >
            <table>
              <thead
                ><tr
                  ><th scope="col">目标期</th><th scope="col">盈利同比</th
                  ><th scope="col">较上期</th><th scope="col">收入同比</th
                  ><th scope="col">较上期</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="row in forecast" :key="row.period" :class="{ annual: row.firstYear }">
                  <th scope="row">{{ humanPeriod(row.period) }}</th>
                  <td class="reading"
                    ><span>{{ pct(row.earningsGrowthPct) }}</span
                    ><i class="bar earnings" :style="bar(row.earningsGrowthPct)"></i
                  ></td>
                  <td :class="tone(row.revision?.earningsGrowthChangePp)">{{
                    delta(row.revision?.earningsGrowthChangePp)
                  }}</td>
                  <td class="reading"
                    ><span>{{ pct(row.revenueGrowthPct) }}</span
                    ><i class="bar revenue" :style="bar(row.revenueGrowthPct)"></i
                  ></td>
                  <td :class="tone(row.revision?.revenueGrowthChangePp)">{{
                    delta(row.revision?.revenueGrowthChangePp)
                  }}</td>
                </tr></tbody
              >
            </table>
          </div>
          <p v-else class="caption">本期暂无可核实的增长预测</p>
        </section>
        <section class="object-card panel valuation">
          <header class="object-heading panel-head"><h3>预期与定价</h3></header>
          <div class="forward"
            ><span>未来12个月市盈率</span
            ><strong>{{ multiple(selected.valuation?.forward12mPe) }}</strong></div
          >
          <dl class="pe-list"
            ><div v-for="m in peMetrics" :key="m.label"
              ><dt>{{ m.label }}</dt
              ><dd>{{ multiple(m.value) }}</dd></div
            ></dl
          >
          <div v-for="rev in selected.revisions" :key="rev.period" class="eps-change">
            <span>未来12个月 EPS 预期修正</span
            ><strong :class="tone(signedRevision(rev))">{{
              pct(signedRevision(rev), true)
            }}</strong>
            <small>相对 {{ rev.baselineDate }}</small>
          </div>
        </section>
      </div>
      <UsMag7Comparison v-if="selected.mag7Comparison" :data="selected.mag7Comparison" />
      <section class="object-card panel sector-panel">
        <header class="object-heading panel-head">
          <div>
            <h3>行业盈利拆解</h3>
            <p class="subtitle"
              >{{ humanPeriod(selected.scorecard?.period) }} ·
              已披露实绩与未披露公司预期的综合同比增速</p
            >
          </div>
          <span>正文覆盖 {{ sectorInsights.length }} / 11 个行业</span>
        </header>
        <div
          v-if="sectorInsights.length"
          class="object-table table-scroll"
          role="region"
          aria-label="行业盈利拆解"
          tabindex="0"
        >
          <table>
            <thead
              ><tr
                ><th scope="col">行业</th><th scope="col">盈利同比</th><th scope="col">收入同比</th
                ><th scope="col">盈利预期差幅</th><th scope="col">收入预期差幅</th
                ><th scope="col">盈利增速修正</th><th scope="col">收入增速修正</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="row in sectorInsights" :key="row.sector">
                <th scope="row"
                  >{{ row.sectorZh || row.sector
                  }}<small class="sector-en">{{ row.sector }}</small></th
                >
                <td :class="tone(row.earningsGrowthPct)">{{ pct(row.earningsGrowthPct) }}</td>
                <td :class="tone(row.revenueGrowthPct)">{{ pct(row.revenueGrowthPct) }}</td>
                <td :class="tone(row.earningsSurprisePct)">{{
                  pct(row.earningsSurprisePct, true)
                }}</td>
                <td :class="tone(row.revenueSurprisePct)">{{
                  pct(row.revenueSurprisePct, true)
                }}</td>
                <td v-for="[current, prior] in revisionFields" :key="current">
                  {{ delta(sectorRevision(row[current], row[prior])) }}
                  <small v-if="row[prior] != null">前值 {{ pct(row[prior]) }}</small>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!sectorInsights.length" class="caption">本期正文暂无可提取的行业数值。</p>
        <p v-else class="caption"
          >预期差幅为已披露实绩高于或低于分析师预期的幅度。增速修正以原报告所列前值为基准，单位为百分点。</p
        >
      </section>
      <div class="earnings-grid guidance-grid">
        <section class="object-card panel history-panel">
          <header class="object-heading panel-head">
            <h3>同一目标期的预期变化</h3>
            <label class="object-controls"
              >目标期
              <select v-model="comparisonPeriod">
                <option v-for="period in targetPeriods" :key="period" :value="period">{{
                  humanPeriod(period)
                }}</option>
              </select>
            </label>
          </header>
          <div class="table-scroll">
            <table>
              <thead
                ><tr
                  ><th scope="col">报告日期</th><th scope="col">盈利同比</th
                  ><th scope="col">收入同比</th></tr
                ></thead
              >
              <tbody>
                <tr v-for="row in comparisonRows" :key="row.date">
                  <th scope="row">{{ row.date }}</th
                  ><td>{{ pct(row.earnings) }}</td
                  ><td>{{ pct(row.revenue) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section class="object-card panel guidance history-panel">
          <template v-if="selected.guidance?.totalCount != null">
            <header class="object-heading panel-head"
              ><h3>{{ humanPeriod(selected.guidance.period) }} 公司 EPS 指引</h3
              ><span>{{ selected.guidance.totalCount }} 家发布指引</span></header
            >
            <div class="guide-content"
              ><strong>正面 {{ selected.guidance.positiveCount ?? '—' }} 家</strong>
              <div class="guide-bar" aria-hidden="true"
                ><i :style="{ width: guidanceShare + '%' }"></i
              ></div>
              <strong>负面 {{ selected.guidance.negativeCount ?? '—' }} 家</strong></div
            >
            <p class="caption">按公司给出的 EPS 指引与发布前一日分析师预期的高低划分。</p>
          </template>
          <h3 class="history-heading">财报季进度与指引变化</h3>
          <div
            class="object-table table-scroll"
            role="region"
            aria-label="财报季进度和指引历史"
            tabindex="0"
          >
            <table>
              <thead
                ><tr
                  ><th scope="col">报告日</th><th scope="col">财报季</th><th scope="col">已披露</th
                  ><th scope="col">指引季度</th><th scope="col">正面指引</th
                  ><th scope="col">负面指引</th><th scope="col">指引总数</th></tr
                ></thead
              >
              <tbody
                ><tr v-for="report in visibleReports" :key="report.reportDate"
                  ><th scope="row">{{ report.reportDate }}</th
                  ><td>{{ humanPeriod(report.scorecard?.period) }}</td
                  ><td>{{ pct(report.scorecard?.reportingPct) }}</td
                  ><td>{{ humanPeriod(report.guidance?.period) }}</td
                  ><td class="positive">{{ count(report.guidance?.positiveCount) }}</td
                  ><td class="negative">{{ count(report.guidance?.negativeCount) }}</td
                  ><td>{{ count(report.guidance?.totalCount) }}</td></tr
                ></tbody
              >
            </table>
          </div>
        </section>
      </div>
    </template>
  </section>
</template>
<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import UsMag7Comparison from './UsMag7Comparison.vue';
  import {
    getUsEarnings,
    type UsEarningsResponse,
    type UsEarningsRevision,
  } from '@/api/usEarnings';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const data = shallowRef<UsEarningsResponse | null>(null),
    loading = ref(true),
    error = ref(false);
  const selectedDate = useResearchViewState('factset-issue', '');
  const reports = computed(() => data.value?.reports || []);
  const selected = computed(
    () => reports.value.find((r) => r.reportDate === selectedDate.value) || reports.value[0],
  );
  const revisions = computed(
    () =>
      new Map(
        (data.value?.revisions || [])
          .filter((r) => r.toReportDate === selected.value?.reportDate)
          .map((r) => [r.period, r]),
      ),
  );
  const priorDate = computed(() => [...revisions.value.values()][0]?.fromReportDate);
  const forecast = computed(() => {
    const rows = selected.value?.growth || [];
    const quarters = rows.filter((r) => r.period.startsWith('Q'));
    const years = rows.filter((r) => r.period.startsWith('CY'));
    return [...quarters, ...years].map((r) => ({
      ...r,
      firstYear: r === years[0],
      revision: revisions.value.get(r.period),
    }));
  });
  const sectorInsights = computed(() =>
    [...(selected.value?.sectorInsights || [])].sort(
      (a, b) => (b.earningsGrowthPct ?? -Infinity) - (a.earningsGrowthPct ?? -Infinity),
    ),
  );
  const visibleReports = computed(() =>
    reports.value.filter((r) => selected.value && r.reportDate <= selected.value.reportDate),
  );
  const targetPeriods = computed(() => [
    ...new Set(visibleReports.value.flatMap((r) => (r.growth || []).map((f) => f.period))),
  ]);
  const comparisonPeriod = ref('');
  watch(
    targetPeriods,
    (periods) => {
      if (!periods.includes(comparisonPeriod.value)) comparisonPeriod.value = periods[0] || '';
    },
    { immediate: true },
  );
  const headlineForecast = computed(
    () =>
      forecast.value.find((row) => row.period === selected.value?.scorecard?.period) ||
      forecast.value.find((row) => row.period.startsWith('Q')),
  );
  const previousValuation = computed(() =>
    visibleReports.value.find(
      (row) => row.reportDate !== selected.value?.reportDate && row.valuation?.forward12mPe != null,
    ),
  );
  const comparisonRows = computed(() => {
    const target = comparisonPeriod.value || targetPeriods.value[0];
    const cutoff = selected.value?.reportDate || '';
    return reports.value
      .filter((report) => report.reportDate <= cutoff)
      .map((report) => {
        const row = report.growth?.find((item) => item.period === target);
        return {
          date: report.reportDate,
          earnings: row?.earningsGrowthPct,
          revenue: row?.revenueGrowthPct,
        };
      })
      .sort((a, b) => b.date.localeCompare(a.date));
  });
  const seasonMetrics = computed(() => {
    const score = selected.value?.scorecard;
    return [
      { label: '已披露公司', value: score?.reportingPct },
      { label: 'EPS 超预期', value: score?.epsBeatPct },
      { label: '收入超预期', value: score?.revenueBeatPct },
      { label: '综合盈利同比', value: score?.blendedEarningsGrowthPct },
      { label: '综合收入同比', value: score?.blendedRevenueGrowthPct },
    ];
  });
  const surpriseMetrics = computed(() => {
    const score = selected.value?.scorecard;
    return [
      {
        label: '盈利实绩相对预期差幅',
        value: score?.earningsSurprisePct,
        fiveYear: score?.earningsSurprise5yAvgPct,
        tenYear: score?.earningsSurprise10yAvgPct,
      },
      {
        label: '收入实绩相对预期差幅',
        value: score?.revenueSurprisePct,
        fiveYear: score?.revenueSurprise5yAvgPct,
        tenYear: score?.revenueSurprise10yAvgPct,
      },
    ].filter((metric) => metric.value != null);
  });
  const peMetrics = computed(() => [
    { label: '远期市盈率 · 5年均值', value: selected.value?.valuation?.forward12mPe5yAverage },
    { label: '远期市盈率 · 10年均值', value: selected.value?.valuation?.forward12mPe10yAverage },
    { label: '过去12个月市盈率', value: selected.value?.valuation?.trailing12mPe },
  ]);
  const guidanceShare = computed(() => {
    const g = selected.value?.guidance;
    return g?.totalCount && g.positiveCount != null ? (g.positiveCount / g.totalCount) * 100 : 0;
  });
  const signedRevision = (r: UsEarningsRevision) =>
    r.changePct == null || !['increased', 'decreased'].includes(r.direction || '')
      ? null
      : r.changePct * (r.direction === 'decreased' ? -1 : 1);
  const humanPeriod = (s?: string) =>
    s?.replace(/^Q(\d)(\d{4})$/, '$2 Q$1').replace(/^CY(\d{4})$/, '$1 全年') || '';
  const pct = (n?: number | null, sign = false) =>
    n == null ? '—' : (sign && n > 0 ? '+' : '') + n + '%';
  const multiple = (n?: number | null) => (n == null ? '—' : n.toFixed(1) + '×');
  const delta = (n?: number | null) =>
    n == null ? '—' : (n > 0 ? '+' : '') + n.toFixed(1) + ' pp';
  const revisionFields = [
    ['earningsRevisionPct', 'earningsPriorPct'],
    ['revenueRevisionPct', 'revenuePriorPct'],
  ] as const;
  const sectorRevision = (current?: number | null, prior?: number | null) =>
    current == null || prior == null ? null : current - prior;
  const count = (n?: number | null) => (n == null ? '—' : n);
  const tone = (n?: number | null) => (n == null || n === 0 ? '' : n > 0 ? 'increase' : 'decrease');
  const peak = computed(() =>
    Math.max(
      1,
      ...forecast.value.flatMap((r) => [
        Math.abs(r.earningsGrowthPct || 0),
        Math.abs(r.revenueGrowthPct || 0),
      ]),
    ),
  );
  const bar = (n?: number | null) => ({
    width: n == null ? '0' : (Math.abs(n) / peak.value) * 80 + '%',
    backgroundColor: n != null && n < 0 ? '#a76653' : undefined,
  });
  let controller: AbortController | undefined;
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    loading.value = true;
    error.value = false;
    try {
      const result = await getUsEarnings(request.signal);
      if (!request.signal.aborted) {
        const followedLatest =
          !selectedDate.value || selectedDate.value === reports.value[0]?.reportDate;
        data.value = result;
        if (followedLatest || !reports.value.some((r) => r.reportDate === selectedDate.value))
          selectedDate.value = reports.value[0]?.reportDate || '';
      }
    } catch {
      if (!request.signal.aborted) error.value = true;
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }
  useDashboardRefresh(load, { intervalMs: 300_000 });
  onBeforeUnmount(() => controller?.abort());
</script>
<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped src="../aShare/components/researchSupplement.css"></style>
<style scoped>
  .earnings-workspace {
    display: grid;
    gap: 12px;
    min-width: 0;
    color: #22394f;
    font-variant-numeric: tabular-nums;
    container-type: inline-size;
  }

  h2,
  h3,
  p,
  dl,
  dt,
  dd {
    margin: 0;
  }

  h2 {
    font-size: 21px;
    font-weight: 650;
  }

  h3 {
    font-size: 16px;
    font-weight: 600;
  }

  .page-head,
  .controls,
  .controls label,
  .guide-content {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .page-head {
    padding: 4px 2px;
  }

  .panel-head a,
  .controls,
  .caption,
  .subtitle,
  .panel-head > span,
  .eps-change small {
    color: #61758b;
    font-size: 12px;
  }

  .panel-head a {
    color: #245da3;
  }

  .controls button,
  .controls select {
    padding: 5px 9px;
    border: 1px solid #d6e0ec;
    border-radius: 6px;
    background: #fff;
    color: #2c4662;
    cursor: pointer;
  }

  button:focus-visible,
  select:focus-visible,
  a:focus-visible,
  .table-scroll:focus-visible {
    outline: 2px solid #2a69bb;
    outline-offset: -2px;
  }

  .notice {
    padding: 8px 12px;
    border-left: 3px solid #ca9a54;
    background: #fffaf1;
    font-size: 12px;
  }

  .earnings-brief {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
    gap: 12px;
  }

  .earnings-brief > div {
    display: grid;
    gap: 3px;
    padding-left: 12px;
    border-left: 2px solid #d8e4f1;
  }

  .earnings-brief strong {
    font-size: 25px;
    font-weight: 650;
  }

  .earnings-brief small,
  .earnings-brief span {
    color: #5c7287;
    font-size: 12px;
  }

  .history-panel label select {
    margin-left: 8px;
  }

  .scorecard {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    margin: 14px 0 10px;
    gap: 8px;
  }

  .scorecard > div {
    padding-left: 12px;
    border-left: 2px solid #d8e4f1;
  }

  .scorecard > div:first-child {
    border-color: #517eac;
  }

  .scorecard span,
  .forward span,
  .eps-change span {
    display: block;
    color: #5c7287;
    font-size: 12px;
  }

  .scorecard strong {
    display: block;
    font-size: clamp(20px, 2.3vw, 29px);
    font-weight: 600;
    line-height: 1.35;
  }

  .surprise-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid #e0e7ef;
  }

  .surprise-item {
    display: grid;
    gap: 2px;
  }

  .surprise-item span,
  .surprise-item small {
    color: #61758b;
    font-size: 12px;
  }

  .surprise-item strong {
    color: #244d74;
    font-size: 18px;
    font-weight: 600;
  }

  .earnings-grid {
    display: grid;
    gap: 12px;
    min-width: 0;
  }

  @container (min-width: 810px) {
    .earnings-grid {
      grid-template-columns: minmax(0, 1.9fr) minmax(245px, 1fr);
    }

    .guidance-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      align-items: start;
    }
  }

  .target-history :deep(.financing-chart) {
    margin: 0;
  }

  .history-heading {
    margin: 18px 0 8px;
  }

  .history-panel .table-scroll {
    max-height: 280px;
  }

  .subtitle {
    margin: 4px 0 13px;
  }

  .table-scroll {
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: 475px;
    border-collapse: collapse;
    font-size: 13px;
  }

  th,
  td {
    padding: 10px 8px;
    border-bottom: 1px solid #e6ecf1;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    position: sticky;
    z-index: 1;
    left: 0;
    background: white;
    text-align: left;
  }

  thead th {
    background: #f3f7fb;
    color: #5c7186;
    font-size: 12px;
    font-weight: 500;
  }

  thead th:first-child {
    background: #f3f7fb;
  }

  td.reading {
    position: relative;
  }

  .reading span {
    position: relative;
    z-index: 1;
  }

  .bar {
    position: absolute;
    right: 8px;
    bottom: 4px;
    height: 3px;
    border-radius: 2px;
  }

  .bar.earnings {
    background: #5592ba;
  }

  .bar.revenue {
    background: #c4a177;
  }

  .annual th,
  .annual td {
    border-top: 2px solid #cbd8e5;
  }

  .increase {
    color: #aa424b;
  }

  .decrease {
    color: #287f70;
  }

  .positive {
    color: #aa424b;
  }

  .sector-en {
    display: block;
    color: #8798a8;
    font-size: 11px;
    font-weight: 400;
  }

  .negative {
    color: #287f70;
  }

  .forward {
    padding: 14px 0 9px;
  }

  .forward strong {
    color: #244d74;
    font-size: 30px;
    font-weight: 600;
    line-height: 1.2;
  }

  .pe-list > div {
    display: flex;
    justify-content: space-between;
    padding: 5px 0;
    font-size: 13px;
    gap: 8px;
  }

  dt {
    color: #62768b;
  }

  dd {
    font-weight: 550;
  }

  .eps-change {
    display: grid;
    grid-template-columns: 1fr auto;
    align-items: baseline;
    margin-top: 6px;
    padding-top: 10px;
    border-top: 1px solid #e0e7ef;
    gap: 3px 8px;
  }

  .eps-change small {
    grid-column: 1 / -1;
  }

  .guide-content {
    flex-wrap: nowrap;
    margin: 13px 0 8px;
    font-size: 13px;
  }

  .guide-bar {
    flex: 1;
    min-width: 50px;
    height: 7px;
    overflow: hidden;
    border-radius: 3px;
    background: #c2ae98;
  }

  .guide-bar i {
    display: block;
    height: 100%;
    background: #5c89a9;
  }

  @container (max-width: 600px) {
    .scorecard {
      grid-template-columns: repeat(3, minmax(0, 1fr));
      row-gap: 12px;
    }

    .guide-content {
      font-size: 12px;
    }

    .surprise-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
