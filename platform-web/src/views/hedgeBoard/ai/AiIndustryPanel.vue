<template>
  <section class="ai-board object-workspace" aria-label="美股AI产业研究">
    <nav class="object-tabs" aria-label="AI研究分区">
      <button
        v-for="item in tabs"
        :key="item.key"
        type="button"
        :aria-pressed="tab === item.key"
        @click="tab = item.key"
        >{{ item.name }}</button
      >
    </nav>
    <details
      v-if="tab === 'archive'"
      class="object-card ai-archive"
      @toggle="archiveOpen = ($event.currentTarget as HTMLDetailsElement).open"
    >
      <summary>2026-08-17 · 兴证 AI 投资专题（含模拟复现）</summary>
      <AiInvestmentReport v-if="archiveOpen" />
    </details>
    <template v-else>
      <p v-if="failed" class="object-note" role="alert"
        >AI产业数据读取失败。<button @click="load">重试</button></p
      >
      <p v-else-if="!data || data.status === 'no_data'" class="object-note" role="status">{{
        loading ? '正在读取公司财报…' : '暂无已归档财报。'
      }}</p>
      <p v-else-if="data.status === 'stale'" class="object-note" role="status"
        >本次展示上次归档的数据，各项保留原观察日期。</p
      >
      <template v-if="data && data.status !== 'no_data'">
        <template v-if="tab === 'investment'">
          <section class="object-card">
            <header class="object-heading">
              <div
                ><h2>四大云厂商投入与现金回报</h2
                ><p class="source">Microsoft、Amazon、Alphabet、Meta · 公司整体现金口径</p></div
              >
              <span v-if="latest" class="source"
                >截至 {{ latest.date }} 的单季 · 十亿美元 · SEC</span
              >
            </header>
            <div v-if="latest" class="cash-summary">
              <div
                ><small>现金资本开支</small><strong>{{ compact(latest.capex) }}</strong
                ><span>同比 {{ format(latest.capexYoy, 'percent') }}</span></div
              >
              <div
                ><small>经营现金流</small><strong>{{ compact(latest.cfo) }}</strong
                ><span>资本开支占比 {{ format(latest.capexToCfo, 'percent') }}</span></div
              >
              <div
                ><small>自由现金流</small
                ><strong :class="tone(latest.fcf)">{{ compact(latest.fcf) }}</strong
                ><span>经营现金流减现金资本开支</span></div
              >
            </div>
            <p v-else class="source">暂无四家公司起止日相同的季度。</p>
          </section>
          <div v-if="latest" class="chart-pair">
            <AiChart title="各公司现金资本开支" :rows="cloudRows" :lines="cloudLines" />
            <AiChart title="资本开支与现金回报合计" :rows="cloudRows" :lines="cashLines" />
          </div>
          <section v-if="latest" class="object-card">
            <header class="object-heading"
              ><h3>云厂商资本开支比较</h3
              ><span class="source">{{ latest.date }} · 十亿美元</span></header
            >
            <div class="object-table" tabindex="0" role="region" aria-label="四大云厂商投入比较"
              ><table>
                <thead
                  ><tr
                    ><th>公司</th><th>现金资本开支</th><th>同比</th><th>占四家合计</th></tr
                  ></thead
                >
                <tbody
                  ><tr v-for="row in cloudComparison" :key="row.symbol"
                    ><th>
                      <button v-if="row.company" @click="openCompany(row.company, 'profit')"
                        >{{ row.name }} · {{ row.symbol }}</button
                      ><span v-else>{{ row.name }}</span> </th
                    ><td>{{ compact(row.capex) }}</td
                    ><td>{{ format(row.growth, 'percent') }}</td
                    ><td>{{ format(row.share, 'percent') }}</td></tr
                  ></tbody
                >
              </table></div
            >
          </section>
          <section v-if="investmentDisclosures.length" class="object-card">
            <header class="object-heading"><h3>公司披露与指引</h3></header>
            <div class="object-table" tabindex="0" role="region" aria-label="公司投入原文"
              ><table>
                <thead
                  ><tr
                    ><th>公司</th><th>披露项目</th><th>金额（十亿美元）</th><th>财季结束</th
                    ><th>披露口径</th><th>来源</th></tr
                  ></thead
                >
                <tbody
                  ><tr v-for="d in investmentDisclosures" :key="d.ticker + d.name"
                    ><th>{{ d.ticker }}</th
                    ><td>{{ d.name }}</td>
                    <td
                      >{{ d.qualifier }}{{ compact(d.value)
                      }}<template v-if="d.upper != null"> – {{ compact(d.upper) }}</template></td
                    ><td>{{ d.date }}</td
                    ><td class="basis">{{ d.basis }}</td
                    ><td
                      ><a :href="d.sourceUrl" target="_blank" rel="noopener noreferrer"
                        >公司原文 ↗</a
                      ></td
                    ></tr
                  ></tbody
                >
              </table></div
            >
          </section>
        </template>
        <section v-else-if="tab === 'companies'" class="object-card">
          <header class="object-heading"
            ><div
              ><h2>产业链财务比较</h2
              ><p class="source"
                >SEC · 十亿美元 · {{ readyCompanies }} /
                {{ data.companies.length }} 家财报状态正常<span v-if="staleTickers.length">
                  · {{ staleTickers.join('、') }} 保留历史财报</span
                ></p
              ></div
            >
            <div class="object-controls">
              <label
                >产业环节<select v-model="sector"
                  ><option value="">全部环节</option
                  ><option v-for="s in sectors" :key="s">{{ s }}</option></select
                ></label
              >
              <label
                >公司<input v-model.trim="search" type="search" placeholder="代码或名称"
              /></label>
              <label
                >财报口径<select v-model="period"
                  ><option value="quarter">单季</option
                  ><option value="ttm">滚动四季（TTM）</option></select
                ></label
              >
            </div>
          </header>
          <div class="object-table" tabindex="0" role="region" aria-label="公司财务比较"
            ><table>
              <thead
                ><tr
                  ><th>公司 / 环节</th><th>财季结束</th>
                  <th
                    v-for="c in financialColumns"
                    :key="c.key"
                    :aria-sort="
                      sortKey === c.key ? (descending ? 'descending' : 'ascending') : undefined
                    "
                    ><button @click="sortBy(c.key)"
                      >{{ c.name }}{{ sortKey === c.key ? (descending ? ' ↓' : ' ↑') : '' }}</button
                    ></th
                  >
                </tr></thead
              >
              <tbody
                ><tr v-for="c in visibleCompanies" :key="c.ticker"
                  ><th
                    ><button @click="openCompany(c)">{{ c.ticker }} · {{ c.name }}</button
                    ><small>{{ c.sector }}</small></th
                  >
                  <td>{{ c.periodEnd || '—' }}<small v-if="c.status === 'stale'">待更新</small></td>
                  <td v-for="col in financialColumns" :key="col.key">{{
                    col.percent
                      ? format(financialValue(c, col.key), 'percent')
                      : compact(financialValue(c, col.key))
                  }}</td>
                </tr></tbody
              >
            </table></div
          >
          <p v-if="!visibleCompanies.length" class="source">没有匹配的公司。</p>
        </section>
        <template v-else-if="tab === 'demand'">
          <section v-if="arrDisclosures.length" class="object-card">
            <header class="object-heading"
              ><h2>AI 产品 ARR 披露</h2><span class="source">公司原文 · 十亿美元</span></header
            >
            <div class="disclosure-list"
              ><article v-for="d in arrDisclosures" :key="d.ticker + d.name">
                <small>{{ d.ticker }} · {{ d.date }}</small
                ><h3>{{ d.name }}</h3
                ><strong>{{ d.qualifier }}{{ compact(d.value) }}</strong> <p>{{ d.basis }}</p
                ><a :href="d.sourceUrl" target="_blank" rel="noopener noreferrer">公司原文 ↗</a>
              </article></div
            >
          </section>
          <section class="object-card">
            <header class="object-heading"
              ><div
                ><h2>经营指标与订单</h2
                ><p class="source"
                  >Stock Analysis 公司经营披露 · {{ displayedKpis.length }} 项</p
                ></div
              ><div class="object-controls">
                <label
                  >指标类型<select v-model="kind"
                    ><option value="">全部指标</option
                    ><option v-for="k in kinds" :key="k">{{ k }}</option></select
                  ></label
                >
                <label
                  >查找<input type="search" v-model.trim="kpiSearch" placeholder="公司或指标"
                /></label> </div
            ></header>
            <div class="object-table" tabindex="0" role="region" aria-label="经营指标"
              ><table>
                <thead
                  ><tr
                    ><th>公司</th><th>经营指标</th><th>报告值</th><th>观察日期</th><th>来源</th></tr
                  ></thead
                >
                <tbody
                  ><tr v-for="k in displayedKpis" :key="k.id"
                    ><th>{{ k.ticker }}</th
                    ><td class="metric-name"
                      ><button @click="kpi = k">{{ k.name }}</button></td
                    ><td>{{
                      k.unit === 'USD'
                        ? compact(k.latest.value) + ' 十亿美元'
                        : format(k.latest.value, k.unit)
                    }}</td
                    ><td>{{ k.latest.date }}</td
                    ><td
                      ><a :href="k.sourceUrl" target="_blank" rel="noopener noreferrer"
                        >披露数据 ↗</a
                      ></td
                    ></tr
                  ></tbody
                >
              </table></div
            >
            <p v-if="!displayedKpis.length" class="source">没有匹配的公开披露。</p>
          </section>
        </template>
        <template v-else-if="tab === 'credit'">
          <section class="object-card">
            <header class="object-heading"
              ><div
                ><h2>公司 CDS 成交利差</h2
                ><p class="source">约 5 年期美元高级债 · 有成交日的报告利差中位数</p></div
              ><span class="source">DTCC 公开成交 · allofthesewords 整理</span></header
            >
            <div class="chart-pair">
              <article v-for="c in data.cds" :key="c.ticker"
                ><header class="credit-heading"
                  ><strong>{{ c.ticker }} · {{ format(c.latest.value, 'bp') }}</strong
                  ><small>{{ c.latest.date }} · {{ c.latest.trades }} 笔成交</small></header
                >
                <AiChart
                  :title="c.ticker + ' 成交利差'"
                  :rows="c.history"
                  :lines="[
                    {
                      key: 'value',
                      name: c.ticker,
                      color: c.ticker === 'ORCL' ? '#a36925' : '#2864ba',
                      observedLine: true,
                    },
                  ]"
                  unit="bp"
                />
                <p class="source"
                  ><a :href="c.sourceUrl" target="_blank" rel="noopener noreferrer">成交整理 ↗</a> ·
                  <a :href="c.upstreamUrl" target="_blank" rel="noopener noreferrer">DTCC ↗</a
                  ><span v-if="c.health.status !== 'ready'"> · 来源待更新</span></p
                >
              </article> </div
            ><p v-if="!data.cds.length" class="source">暂无已报告的 CDS 成交利差。</p>
          </section>
          <section class="object-card">
            <header class="object-heading"
              ><h3>融资与偿债能力</h3><span class="source">最近财季 · 十亿美元 · SEC</span></header
            >
            <div class="object-table" tabindex="0" role="region" aria-label="融资与偿债能力"
              ><table>
                <thead
                  ><tr
                    ><th>公司</th><th>财季结束</th><th>现金及等价物</th><th>一年内到期长期债务</th
                    ><th>非流动长期债务</th><th>利息覆盖</th></tr
                  ></thead
                >
                <tbody
                  ><tr v-for="c in data.companies" :key="c.ticker"
                    ><th
                      ><button @click="openCompany(c, 'funding')"
                        >{{ c.ticker }} · {{ c.name }}</button
                      ></th
                    >
                    <td
                      >{{ c.periodEnd || '—' }}<small v-if="c.status === 'stale'">待更新</small></td
                    ><td>{{ compact(c.latest?.balance?.cash) }}</td
                    ><td>{{ compact(c.latest?.balance?.debtCurrent) }}</td
                    ><td>{{ compact(c.latest?.balance?.debtNoncurrent) }}</td
                    ><td>{{ format(c.latest?.values.interestCoverage, 'times') }}</td>
                  </tr></tbody
                >
              </table></div
            >
          </section>
        </template>
      </template>
    </template>
    <AiCompanyDetail
      v-if="detail"
      :ticker="detail.company.ticker"
      :company="detail.company"
      :initial-tab="detail.tab"
      @close="detail = null"
    />
    <Modal
      v-if="kpi"
      :open="true"
      :title="kpi.ticker + ' · ' + kpi.name"
      :footer="null"
      width="min(960px, calc(100vw - 24px))"
      @cancel="kpi = null"
    >
      <AiChart
        title="经营指标历史"
        :rows="kpiRows"
        :lines="[{ key: 'value', name: kpi.name, color: '#2864ba' }]"
        :unit="kpi.unit === 'USD' ? '十亿美元' : kpi.unit === 'percent' ? '%' : '数量'"
      />
      <p class="source"
        >{{ kpi.basis }} · {{ kpi.latest.date }} ·
        <a :href="kpi.sourceUrl" target="_blank" rel="noopener noreferrer">{{ kpi.source }} ↗</a></p
      >
    </Modal>
  </section>
</template>

<script setup lang="ts">
  import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
  import { Modal } from 'ant-design-vue';
  import { researchRequest } from '@/api/hedgeResearch';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import AiChart, { type AiLine } from './AiChart.vue';
  import {
    compact,
    format,
    numeric,
    type AiDashboard,
    type Company,
    type OperatingKpi,
  } from './model';

  const AiInvestmentReport = defineAsyncComponent(() => import('./AiInvestmentReport.vue'));
  const AiCompanyDetail = defineAsyncComponent(() => import('./AiCompanyDetail.vue'));
  const tabs = [
    { key: 'investment', name: '资本投入与回报' },
    { key: 'companies', name: '产业链公司' },
    { key: 'demand', name: '需求与订单' },
    { key: 'credit', name: '信用与融资' },
    { key: 'archive', name: '历史资料' },
  ] as const;
  const archiveOpen = ref(false);
  const tab = useResearchViewState<(typeof tabs)[number]['key']>('ai-section', 'investment');
  const data = shallowRef<AiDashboard>();
  const failed = ref(false),
    loading = ref(false);
  let controller: AbortController | undefined;
  async function load() {
    if (tab.value === 'archive' || loading.value) return;
    const request = new AbortController();
    controller = request;
    loading.value = true;
    failed.value = false;
    try {
      const result = await researchRequest<AiDashboard>({
        url: '/research/equity/ai',
        method: 'GET',
        signal: request.signal,
      });
      if (!request.signal.aborted) data.value = result;
    } catch {
      if (!request.signal.aborted) failed.value = true;
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }
  useDashboardRefresh(load, { intervalMs: 300_000 });
  watch(tab, () => {
    if (!data.value && !loading.value) void load();
  });
  onBeforeUnmount(() => controller?.abort());
  const detail = shallowRef<{ company: Company; tab: 'financials' | 'profit' | 'funding' } | null>(
    null,
  );
  function openCompany(
    company: Company,
    initialTab: 'financials' | 'profit' | 'funding' = 'financials',
  ) {
    detail.value = { company, tab: initialTab };
  }

  const cloudLines: AiLine[] = [
    { key: 'MSFT', name: 'Microsoft', color: '#2864ba' },
    { key: 'AMZN', name: 'Amazon', color: '#ad7629' },
    { key: 'GOOGL', name: 'Alphabet', color: '#078773' },
    { key: 'META', name: 'Meta', color: '#8865b8' },
  ];
  const cashLines: AiLine[] = [
    { key: 'capex', name: '现金资本开支', color: '#527fbe', bar: true },
    { key: 'cfo', name: '经营现金流', color: '#078773' },
    { key: 'fcf', name: '自由现金流', color: '#563d8d' },
  ];
  const latest = computed(() => data.value?.capexHistory.at(-1));
  const cloudRows = computed(() =>
    (data.value?.capexHistory || []).map((row) => {
      const point: { date: string; [metric: string]: string | number | null } = { date: row.date };
      for (const { key } of [...cloudLines, ...cashLines]) {
        const amount = numeric(row[key]);
        point[key] = amount == null ? null : amount / 1e9;
      }
      return point;
    }),
  );
  const cloudComparison = computed(() => {
    const last = latest.value;
    if (!last) return [];
    const prevDate = String(Number(last.date.slice(0, 4)) - 1) + last.date.slice(4);
    const previous = data.value?.capexHistory.find((row) => row.date === prevDate);
    const total = numeric(last.capex);
    return cloudLines
      .map(({ key, name }) => {
        const capex = numeric(last[key]),
          prior = numeric(previous?.[key]);
        return {
          symbol: key,
          name,
          company: data.value?.companies.find((c) => c.ticker === key),
          capex,
          growth: capex != null && prior != null && prior > 0 ? (capex / prior - 1) * 100 : null,
          share: capex != null && total != null && total > 0 ? (capex / total) * 100 : null,
        };
      })
      .sort((a, b) => (b.capex ?? -Infinity) - (a.capex ?? -Infinity));
  });
  const disclosures = computed(() =>
    (data.value?.companies ?? []).flatMap((c) =>
      (c.disclosures ?? []).map((d) => ({ ...d, ticker: c.ticker })),
    ),
  );
  const arrDisclosures = computed(() => disclosures.value.filter((d) => d.kind === 'ARR'));
  const investmentDisclosures = computed(() => disclosures.value.filter((d) => d.kind !== 'ARR'));
  const readyCompanies = computed(
    () => data.value?.companies.filter((c) => c.latest && c.status === 'ready').length ?? 0,
  );
  const staleTickers = computed(() =>
    (data.value?.companies ?? []).filter((c) => c.status === 'stale').map((c) => c.ticker),
  );
  const sectors = computed(() => [...new Set(data.value?.companies.map((c) => c.sector))]);
  const sector = useResearchViewState('ai-company-sector', ''),
    search = useResearchViewState('ai-company-search', '');
  const period = useResearchViewState<'quarter' | 'ttm'>('ai-company-period', 'quarter');
  const columns = [
    { key: 'revenue', name: '收入', percent: false },
    { key: 'revenueYoy', name: '收入同比', percent: true },
    { key: 'capex', name: '资本开支', percent: false },
    { key: 'capexRevenue', name: '资本开支 / 收入', percent: true },
    { key: 'cfo', name: '经营现金流', percent: false },
    { key: 'fcf', name: '自由现金流', percent: false },
    { key: 'operatingMargin', name: '经营利润率', percent: true },
    { key: 'sbcRevenue', name: '股份薪酬 / 收入', percent: true },
  ];
  const financialColumns = computed(() =>
    columns.filter((c) => period.value === 'quarter' || c.key !== 'revenueYoy'),
  );
  const sortKey = ref('revenue'),
    descending = ref(true);
  watch(period, () => {
    if (period.value === 'ttm' && sortKey.value === 'revenueYoy') sortBy('revenue');
  });
  function sortBy(key: string) {
    descending.value = sortKey.value === key ? !descending.value : true;
    sortKey.value = key;
  }
  function financialValue(c: Company, key: string) {
    if (key === 'revenueYoy') return numeric(c.latest?.yoy?.revenue);
    return numeric((period.value === 'ttm' ? c.latest?.ttm : c.latest)?.values[key]);
  }
  const visibleCompanies = computed(() =>
    (data.value?.companies || [])
      .filter(
        (c) =>
          (!sector.value || c.sector === sector.value) &&
          (c.name + ' ' + c.ticker).toLowerCase().includes(search.value.toLowerCase()),
      )
      .sort((a, b) => {
        const x = financialValue(a, sortKey.value),
          y = financialValue(b, sortKey.value);
        if (x == null) return y == null ? 0 : 1;
        if (y == null) return -1;
        return descending.value ? y - x : x - y;
      }),
  );
  const tone = (v: unknown) =>
    (numeric(v) ?? 0) < 0 ? 'negative' : (numeric(v) ?? 0) > 0 ? 'positive' : '';
  type Kpi = OperatingKpi & { ticker: string; id: string };
  const kpi = shallowRef<Kpi | null>(null),
    kind = useResearchViewState('ai-demand-kind', ''),
    kpiSearch = useResearchViewState('ai-demand-search', '');
  const allKpis = computed<Kpi[]>(() =>
    (data.value?.companies ?? []).flatMap((c) =>
      (c.operatingKpis ?? []).map((k) => ({ ...k, ticker: c.ticker, id: c.ticker + ':' + k.name })),
    ),
  );
  const kinds = computed(() => [...new Set(allKpis.value.map((k) => k.kind))].sort());
  const displayedKpis = computed(() =>
    allKpis.value.filter(
      (k) =>
        (!kind.value || kind.value === k.kind) &&
        (k.ticker + ' ' + k.name).toLowerCase().includes(kpiSearch.value.toLowerCase()),
    ),
  );
  const kpiRows = computed(() =>
    (kpi.value?.history ?? []).map((p) => {
      const amount = numeric(p.value);
      return {
        date: p.date,
        value: amount == null ? null : kpi.value?.unit === 'USD' ? amount / 1e9 : amount,
      };
    }),
  );
</script>
<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .ai-board > .object-card,
  .ai-board > .chart-pair {
    margin-bottom: 14px;
  }

  .ai-archive > summary {
    cursor: pointer;
  }

  .source,
  .credit-heading small,
  .disclosure-list small {
    margin: 4px 0 0;
    color: #64788e;
    font-size: 12px;
  }

  .source a,
  .ai-board a {
    color: #245ca6;
  }

  .cash-summary,
  .chart-pair,
  .disclosure-list {
    display: grid;
    gap: 14px;
  }

  .cash-summary {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    padding-top: 15px;
    border-top: 1px solid #e4ebf3;
  }

  .cash-summary > div {
    padding-left: 14px;
    border-left: 2px solid #dbe6f4;
  }

  .cash-summary strong,
  .disclosure-list strong {
    display: block;
    color: #173352;
    font-size: 24px;
    font-variant-numeric: tabular-nums;
  }

  .cash-summary small,
  .cash-summary span {
    color: #5b7189;
    font-size: 12px;
  }

  .cash-summary strong {
    margin: 3px 0;
  }

  .chart-pair,
  .disclosure-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .credit-heading {
    display: flex;
    gap: 6px 12px;
    flex-wrap: wrap;
    align-items: center;
    margin: 0 0 8px;
  }

  .credit-heading small {
    margin: 0;
  }

  .disclosure-list article {
    padding-left: 14px;
    border-left: 2px solid #dbe6f4;
  }

  .disclosure-list h3 {
    margin: 5px 0;
    font-size: 15px;
  }

  .disclosure-list p {
    margin: 4px 0;
    color: #5b7189;
    font-size: 12px;
  }

  .ai-board .metric-name,
  .ai-board .basis {
    min-width: 140px;
    text-align: left;
    white-space: normal;
  }

  .ai-board .metric-name button {
    text-align: left;
  }

  @media (max-width: 900px) {
    .chart-pair {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (max-width: 600px) {
    .cash-summary {
      gap: 10px;
    }

    .cash-summary > div {
      padding-left: 6px;
    }

    .cash-summary strong {
      font-size: 18px;
    }

    .disclosure-list {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
