<template>
  <Modal
    :open="true"
    :title="`${ticker} · ${current.name || '公司财务明细'}`"
    :footer="null"
    width="min(1180px, calc(100vw - 24px))"
    centered
    @cancel="close"
  >
    <div class="detail-head">
      <span>{{ current.sector || '美股 AI 产业链' }}</span>
      <span>最新财季 {{ current.periodEnd || '—' }}</span>
      <span :class="current.status === 'ready' ? 'ready' : 'warning'">
        {{ current.status === 'ready' ? 'SEC 财报' : 'SEC 财报 · 历史或来源待更新' }}
      </span>
      <a
        v-if="current.filingsUrl"
        :href="current.filingsUrl"
        target="_blank"
        rel="noopener noreferrer"
        >SEC 公司申报 ↗</a
      >
    </div>
    <div class="detail-tabs" role="tablist" aria-label="公司研究分区">
      <button
        v-for="item in tabs"
        :key="item.key"
        type="button"
        role="tab"
        :aria-selected="tab === item.key"
        :class="{ active: tab === item.key }"
        @click="tab = item.key"
      >
        {{ item.name }}
      </button>
    </div>
    <p v-if="loading" class="state">正在读取 {{ ticker }} 的季度与财年历史…</p>
    <p v-if="error" class="error" role="alert"
      >{{ error }} <button type="button" @click="load">重试</button></p
    >
    <template v-if="!loading && !error">
      <section v-if="tab === 'financials'" class="stack">
        <div class="period-switch" role="group" aria-label="财务历史口径">
          <button
            type="button"
            :class="{ active: period === 'quarters' }"
            @click="period = 'quarters'"
            >季度历史</button
          >
          <button type="button" :class="{ active: period === 'annual' }" @click="period = 'annual'"
            >财年合计</button
          >
        </div>
        <article class="panel table-scroll">
          <p class="definition">金额单位为十亿美元，期间按公司财年。</p>
          <table>
            <thead
              ><tr
                ><th>真实期间</th
                ><th v-for="key in financialKeys" :key="key">{{ label[key] || key }}</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="row in historyRows" :key="row.start + row.end">
                <th>{{ row.start }}<br />{{ row.end }}</th>
                <td v-for="key in financialKeys" :key="key">{{ display(row.values[key], key) }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="!historyRows.length" class="muted">暂无有效历史</p>
        </article>
        <article class="panel">
          <h3>关键财务值 · 第二来源复核</h3>
          <div class="table-scroll">
            <table>
              <thead
                ><tr
                  ><th>项目</th><th>共同财年期末</th><th>SEC 原值</th><th>第二来源</th><th>差异</th
                  ><th>结果</th></tr
                ></thead
              >
              <tbody>
                <tr v-for="item in current.crossChecks || []" :key="item.metric">
                  <th>{{ label[item.metric] || item.metric }}</th
                  ><td>{{ item.date }}</td
                  ><td>{{ compact(item.primary) }}</td
                  ><td>{{ compact(item.secondary) }}</td
                  ><td>{{ display(item.differencePct, 'percent') }}</td>
                  <td
                    ><a
                      :href="item.sourceUrl"
                      target="_blank"
                      rel="noopener noreferrer"
                      :class="item.status === 'consistent' ? 'ready' : 'warning'"
                      >{{ item.status === 'consistent' ? '一致' : '存在差异' }} ↗</a
                    ></td
                  >
                </tr>
              </tbody>
            </table>
          </div>
        </article>
        <article v-if="current.latest?.provenance" class="panel">
          <details>
            <summary>展开最新财季 SEC 指标来源</summary>
            <div class="table-scroll">
              <table>
                <thead
                  ><tr
                    ><th>指标</th><th>SEC 标签</th><th>申报日期</th><th>季度推导</th
                    ><th>申报编号</th></tr
                  ></thead
                >
                <tbody>
                  <tr v-for="(item, key) in current.latest.provenance" :key="key">
                    <th>{{ label[key] || key }}</th
                    ><td>{{ item.tag }}</td
                    ><td>{{ item.filed }}</td
                    ><td>{{ item.basis === 'reported' ? '直接报告' : '相邻累计差分' }}</td
                    ><td>{{ item.accn }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </article>
      </section>
      <section v-else-if="tab === 'profit'" class="stack">
        <div class="mini-stats">
          <article
            ><small>经营利润率 · {{ metricPeriod }}</small
            ><strong>{{ format(metricValues.operatingMargin, 'percent') }}</strong></article
          >
          <article
            ><small>自由现金流率 · {{ metricPeriod }}</small
            ><strong>{{ format(metricValues.fcfMargin, 'percent') }}</strong></article
          >
          <article
            ><small>Capex / CFO · {{ metricPeriod }}</small
            ><strong>{{ format(metricValues.capexCfo, 'percent') }}</strong></article
          >
          <article
            ><small>股份薪酬 / 收入 · {{ metricPeriod }}</small
            ><strong>{{ format(metricValues.sbcRevenue, 'percent') }}</strong></article
          >
        </div>
        <div class="chart-grid">
          <AiChart title="利润率与现金回报" :rows="companyRows" :lines="marginLines" unit="%" />
          <AiChart title="利润与经营现金流" :rows="companyRows" :lines="cashLines" />
          <AiChart title="研发、股份薪酬与折旧" :rows="companyRows" :lines="expenseLines" />
        </div>
      </section>
      <section v-else class="stack">
        <div class="chart-grid">
          <AiChart title="现金与已披露长期债务" :rows="balanceRows" :lines="debtLines" />
          <AiChart
            title="利息覆盖与 Capex 现金压力"
            :rows="companyRows"
            :lines="fundingLines"
            unit="倍"
          />
        </div>
        <article class="panel balance-grid">
          <article v-for="key in balanceKeys" :key="key"
            ><small>{{ label[key] || key }}</small
            ><strong>{{ compact(current.latest?.balance?.[key]) }}</strong
            ><span>十亿美元 · {{ current.periodEnd || '—' }}</span></article
          >
        </article>
      </section>
    </template>
  </Modal>
</template>

<script setup lang="ts">
  import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
  import { Modal } from 'ant-design-vue';
  import { researchRequest } from '@/api/hedgeResearch';
  import AiChart, { type AiLine } from './AiChart.vue';
  import { compact, format, label, numeric, type AccountingRow, type Company } from './model';

  const props = withDefaults(
    defineProps<{
      ticker: string;
      company: Company;
      initialTab?: 'financials' | 'profit' | 'funding';
    }>(),
    { initialTab: 'financials' },
  );
  const emit = defineEmits<{ close: [] }>();
  const tabs = [
    { key: 'financials', name: '财务明细' },
    { key: 'profit', name: '盈利与现金回报' },
    { key: 'funding', name: '资产负债与融资' },
  ] as const;
  const tab = ref<(typeof tabs)[number]['key']>(props.initialTab),
    period = ref<'quarters' | 'annual'>('quarters');
  const detail = ref<Company | null>(null),
    loading = ref(false),
    error = ref('');
  let sequence = 0;
  let controller: AbortController | undefined;
  const close = () => {
    controller?.abort();
    emit('close');
  };
  const current = computed(() =>
    detail.value?.ticker === props.ticker ? detail.value : props.company,
  );
  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    const token = ++sequence;
    loading.value = true;
    error.value = '';
    try {
      const result = await researchRequest<Company>({
        url: '/research/equity/ai/' + props.ticker,
        method: 'GET',
        signal: request.signal,
      });
      if (token === sequence) detail.value = result;
    } catch (e) {
      if (token === sequence && !request.signal.aborted)
        error.value = e instanceof Error ? e.message : '公司历史读取失败';
    } finally {
      if (token === sequence) loading.value = false;
    }
  }
  onMounted(load);
  onUnmounted(() => controller?.abort());
  watch(
    () => props.ticker,
    () => {
      detail.value = null;
      load();
    },
  );
  watch(
    () => props.initialTab,
    (value) => {
      if (value) tab.value = value;
    },
  );
  const financialKeys = [
    'revenue',
    'grossMargin',
    'operatingIncome',
    'operatingMargin',
    'cfo',
    'capex',
    'fcf',
  ];
  const balanceKeys = [
    'cash',
    'shortInvestments',
    'debtCurrent',
    'debtNoncurrent',
    'leaseLiability',
    'rpo',
    'receivables',
    'inventory',
  ];
  const historyRows = computed(() =>
    [...((current.value?.[period.value] || []) as AccountingRow[])].reverse(),
  );
  const quarterRows = computed(() => [...(current.value?.quarters || [])]);
  const metricValues = computed(() => current.value?.latest?.values || {});
  const metricPeriod = computed(() => current.value?.periodEnd || '最新财季');
  const display = (value: unknown, key?: string) =>
    key === 'percent' ||
    (key &&
    [
      'grossMargin',
      'operatingMargin',
      'fcfMargin',
      'sbcRevenue',
      'capexCfo',
      'capexRevenue',
      'differencePct',
    ].includes(key)
      ? format(value, 'percent')
      : compact(value));
  const rowValue = (row: AccountingRow, key: string) =>
    numeric(row.values[key]) == null
      ? null
      : key === 'interestCoverage'
      ? Number(row.values[key])
      : Number(row.values[key]) / 1e9;
  const companyRows = computed(() =>
    quarterRows.value.map((row) => ({
      date: row.end,
      ...Object.fromEntries(
        Object.keys(row.values).map((key) => [
          key,
          [
            'grossMargin',
            'operatingMargin',
            'fcfMargin',
            'sbcRevenue',
            'capexCfo',
            'capexRevenue',
          ].includes(key)
            ? numeric(row.values[key])
            : rowValue(row, key),
        ]),
      ),
    })),
  );
  const balanceRows = computed(() =>
    quarterRows.value.map((row) => ({
      date: row.end,
      ...Object.fromEntries(
        Object.entries(row.balance || {}).map(([key, value]) => [
          key,
          numeric(value) == null ? null : Number(value) / 1e9,
        ]),
      ),
    })),
  );
  const marginLines: AiLine[] = [
    { key: 'grossMargin', name: '毛利率', color: '#2563eb' },
    { key: 'operatingMargin', name: '经营利润率', color: '#059669' },
    { key: 'fcfMargin', name: '自由现金流率', color: '#172b3a' },
  ];
  const cashLines: AiLine[] = [
    { key: 'netIncome', name: '净利润', color: '#2563eb' },
    { key: 'cfo', name: '经营现金流', color: '#059669' },
    { key: 'fcf', name: '自由现金流', color: '#172b3a' },
  ];
  const expenseLines: AiLine[] = [
    { key: 'rd', name: '研发费用', color: '#2563eb' },
    { key: 'sbc', name: '股份薪酬', color: '#8b5cf6' },
    { key: 'da', name: '折旧摊销', color: '#d97706' },
  ];
  const debtLines: AiLine[] = [
    { key: 'cash', name: '现金及现金等价物', color: '#059669' },
    { key: 'debtCurrent', name: '一年内到期长期债务', color: '#f59e0b' },
    { key: 'debtNoncurrent', name: '非流动长期债务', color: '#2563eb' },
    { key: 'leaseLiability', name: '融资租赁负债', color: '#8b5cf6' },
  ];
  const fundingLines: AiLine[] = [
    { key: 'interestCoverage', name: '经营利润 / 利息费用', color: '#2563eb' },
    { key: 'capexCfo', name: 'Capex / CFO', color: '#dc2626', right: true, unit: '%' },
  ];
</script>

<style scoped>
  .detail-head,
  .detail-tabs,
  .period-switch {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .detail-head {
    margin-bottom: 14px;
    color: #71849a;
    font-size: 12px;
  }

  .detail-head a,
  .ready {
    color: #059669;
  }

  .warning {
    color: #c46b20;
  }

  .detail-tabs {
    margin-bottom: 16px;
    border-bottom: 1px solid #e2eaf2;
  }

  button {
    padding: 6px 10px;
    border: 1px solid #d9e4ed;
    border-radius: 6px;
    background: #fff;
    color: #15364d;
    font: inherit;
    cursor: pointer;
  }

  button.active {
    border-color: #bbd0ff;
    background: #edf3ff;
    color: #2563eb;
  }

  .stack {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }

  .panel {
    min-width: 0;
    padding: 16px;
    border: 1px solid #dce6ef;
    border-radius: 10px;
    background: #fff;
  }

  .table-scroll {
    overflow: auto;
  }

  .panel.table-scroll {
    max-height: min(48vh, 480px);
  }

  .panel.table-scroll thead th {
    position: sticky;
    top: 0;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    white-space: nowrap;
  }

  th,
  td {
    padding: 9px 10px;
    border-bottom: 1px solid #eaf0f5;
    text-align: right;
  }

  th:first-child,
  td:first-child {
    text-align: left;
  }

  th {
    background: #f5f8fc;
    color: #526e89;
    font-weight: 500;
  }

  .chart-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  .chart-grid > :last-child:nth-child(odd) {
    grid-column: 1 / -1;
  }

  .mini-stats,
  .balance-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .mini-stats article,
  .balance-grid article {
    padding: 13px;
    border: 1px solid #e1e9f1;
    border-radius: 8px;
    background: #f6f9fd;
  }

  small,
  .muted,
  .definition,
  .state {
    color: #71849a;
    font-size: 12px;
  }

  small {
    display: block;
    margin-bottom: 5px;
  }

  strong {
    font-size: 20px;
  }

  .balance-grid span {
    display: block;
    margin-top: 5px;
    color: #71849a;
    font-size: 11px;
  }

  .definition {
    line-height: 1.7;
  }

  .error {
    padding: 12px;
    border-radius: 8px;
    background: #fff1f1;
    color: #bf3e3e;
  }

  @media (max-width: 800px) {
    .chart-grid {
      grid-template-columns: minmax(0, 1fr);
    }

    .mini-stats,
    .balance-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
