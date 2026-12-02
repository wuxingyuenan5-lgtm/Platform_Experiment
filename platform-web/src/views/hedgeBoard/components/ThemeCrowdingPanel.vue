<template>
  <section class="theme-crowding" :class="{ embedded, integrated }">
    <header v-if="!integrated" class="panel-heading">
      <div
        ><h2>主题成交与价格</h2
        ><p v-if="!showMarket"
          >代表股票成交额占全A归档成交额比例 · {{ data.date || '暂无收盘数据' }}</p
        ></div
      >
      <RouterLink
        v-if="!embedded"
        :to="{
          path: '/hedge-board/a-share',
          query: { view: 'themes', section: 'themes', theme, themeView: 'overview' },
        }"
        >返回主题画像</RouterLink
      >
    </header>
    <div class="crowding-workspace">
      <nav v-if="!embedded" class="theme-nav" aria-label="成交占比主题">
        <button
          v-for="item in data.items"
          :key="item.name"
          type="button"
          :aria-pressed="active?.name === item.name"
          @click="emit('select', item.name, '')"
        >
          <span>{{ item.name }}</span
          ><b>{{ format(item.history.at(-1)?.sharePct, '%') }}</b>
        </button>
      </nav>
      <div v-if="active && selected" class="chart-pane">
        <template v-if="showMarket">
          <template v-if="!marketLoading && !marketError && marketView.dates.length">
            <div class="basket-heading">
              <h3>{{ marketLabel }}</h3>
              <span>{{ marketView.sample }} · {{ marketView.dates.at(-1) }}</span>
            </div>
            <div class="metrics">
              <div v-for="metric in marketView.series" :key="metric.name">
                <span>{{ metric.name }}</span>
                <strong>{{
                  format(
                    metric.percent ? scalePercent(metric.values.at(-1)) : metric.values.at(-1),
                    metric.percent ? '%' : metric.unit,
                  )
                }}</strong>
              </div>
            </div>
          </template>
        </template>
        <template v-else>
          <div v-if="!integrated || selected !== active" class="basket-heading"
            ><h3 v-if="!integrated">{{ selected.name }}</h3
            ><span>{{ selected.expected }}只代表股票</span></div
          >
          <p
            v-if="route.query.themeDate && route.query.themeDate !== data.date"
            class="history-note"
            >主题强弱观测日 {{ route.query.themeDate }} · 成交观测日 {{ data.date || '暂无' }}</p
          >
          <div class="trade-summary">
            <div class="metrics">
              <div
                ><span>当日成交额占比</span><strong>{{ format(latest?.sharePct, '%') }}</strong>
                <small
                  >{{ latest?.date || '—' }} · {{ latest?.amountCount || 0 }}/{{
                    selected.expected
                  }}只</small
                ></div
              >
              <div
                ><span>成交额占比 · 5日均值</span
                ><strong>{{ format(latest?.shareMa5, '%') }}</strong>
                <small>{{
                  latest?.shareMa5 == null ? '需连续5个交易日完整成交额' : latest.date
                }}</small></div
              >
              <div
                ><span>等权价格 · 基期100</span><strong>{{ format(lastPrice?.price) }}</strong>
                <small>{{ lastPrice?.date || '暂无完整价格' }}</small></div
              >
            </div>
            <component
              :is="alwaysExpanded ? 'section' : 'details'"
              v-if="selected.concentration"
              class="method"
              :key="chartKey"
            >
              <component
                :is="alwaysExpanded ? 'h3' : 'summary'"
                :class="{ 'disclosure-title': alwaysExpanded }"
                >成交额前{{ selected.concentration.leaders.length }}只占本组
                {{ format(selected.concentration.sharePct, '%') }} ·
                {{ selected.concentration.date }}</component
              >
              <ul class="concentration-leaders">
                <li v-for="row in selected.concentration.leaders" :key="row.code">
                  <RouterLink
                    :to="{
                      path: '/hedge-board/a-share',
                      query: { view: 'stocks', stock: row.code },
                    }"
                  >
                    {{ row.name || row.code }}{{ row.name ? ' · ' + row.code : '' }} ↗</RouterLink
                  >
                  · {{ format(Number(row.amountYuan) / 1e8, '亿元') }}
                </li>
              </ul>
            </component>
            <p v-else class="history-note">组内成交集中度 —</p>
          </div>
        </template>
        <slot name="members"></slot>
        <div v-if="!integrated" class="chart-controls">
          <div class="segment-tabs" role="group" aria-label="主题内部细分">
            <button
              v-for="item in baskets"
              :key="item.name"
              type="button"
              :aria-pressed="selected.name === item.name"
              @click="emit('select', active.name, item.name === active.name ? '' : item.name)"
            >
              {{ item.name === active.name ? '主题整体' : item.name }}
            </button>
          </div>
        </div>
        <WidgetErrorBoundary
          :key="showMarket ? marketLabel : chartKey"
          widget-title="主题成交与价格走势"
        >
          <VibeTimeChart
            :title="showMarket ? marketView.title : representativeTitle"
            :y-label="showMarket ? marketView.left : '成交额 / 全A归档成交额（%）'"
            :right-label="showMarket ? marketView.right : '等权价格（基期100）'"
            :initial-window="showMarket ? 3 : 250"
            :precision="2"
            :dates="
              showMarket
                ? marketLoading || marketError
                  ? []
                  : marketView.dates
                : points.map((p) => p.date)
            "
            :series="showMarket ? marketView.series : chartSeries"
            :alternate-title="showMarket ? undefined : '细分成交占比'"
          >
            <template v-if="marketLabel" #heading-controls>
              <div class="sample-tabs" role="group" aria-label="成交样本">
                <button type="button" :aria-pressed="!showMarket" @click="showMarket = false"
                  >代表股</button
                >
                <button type="button" :aria-pressed="showMarket" @click="showMarket = true">{{
                  marketLabel
                }}</button>
              </div>
            </template>
            <template
              v-if="showMarket && (marketLoading || marketError || !marketView.dates.length)"
              #empty
            >
              <p v-if="marketLoading" class="history-note" role="status"
                >正在读取{{ marketLabel }}数据…</p
              >
              <p v-else-if="marketError" class="history-note" role="alert">
                {{ marketError }} <button type="button" @click="loadMarketHistory">重试</button>
              </p>
              <p v-else class="history-note" role="status">暂无{{ marketLabel }}数据</p>
            </template>
            <template #alternate="{ showChart }">
              <div
                class="table-scroll"
                tabindex="0"
                role="region"
                :aria-label="`${active.name}细分成交占比`"
              >
                <table
                  ><thead
                    ><tr
                      ><th scope="col">主题 / 细分</th><th scope="col">成交额占比</th
                      ><th scope="col">5日均值</th><th scope="col">成交覆盖</th
                      ><th scope="col">观测日</th></tr
                    ></thead
                  >
                  <tbody
                    ><tr
                      v-for="item in baskets"
                      :key="item.name"
                      :class="{ selected: selected.name === item.name }"
                    >
                      <th scope="row"
                        ><button
                          type="button"
                          @click="
                            showChart();
                            emit('select', active.name, item.name === active.name ? '' : item.name);
                          "
                          >{{ item.name === active.name ? '主题整体' : item.name }}</button
                        ></th
                      >
                      <td>{{ format(item.history.at(-1)?.sharePct, '%') }}</td
                      ><td>{{ format(item.history.at(-1)?.shareMa5, '%') }}</td>
                      <td>{{ item.history.at(-1)?.amountCount || 0 }}/{{ item.expected }}</td
                      ><td>{{ item.history.at(-1)?.date || '—' }}</td>
                    </tr></tbody
                  >
                </table>
              </div>
            </template>
          </VibeTimeChart>
        </WidgetErrorBoundary>
        <p
          v-if="!showMarket && !selected.history.some((p) => p.shareMa5 != null)"
          class="history-note"
          role="status"
        >
          成交额占比已有{{
            selected.history.filter((p) => p.sharePct != null).length
          }}日记录，5日均线待满5个连续交易日后显示。
        </p>
      </div>
      <template v-else>
        <p role="status">{{ segment || theme }}暂无对应成交数据</p>
        <slot name="members"></slot>
      </template>
    </div>
  </section>
</template>
<script setup lang="ts">
  import { inject, computed, ref, shallowRef, watch, onBeforeUnmount } from 'vue';
  import { useRoute } from 'vue-router';
  import type { ThemeCrowding, EquityValue } from '@/api/equityObservatory';
  import { getAShareDashboard, type AShareDashboardResponse } from '@/api/hedgeResearch';
  import VibeTimeChart, { type Series } from '../aShare/components/VibeTimeChart.vue';
  import WidgetErrorBoundary from './WidgetErrorBoundary';

  const emit = defineEmits<{ select: [name: string, segment: string] }>();
  const alwaysExpanded = inject('themeResearchAlwaysExpanded', false);
  const props = defineProps<{
    data: ThemeCrowding;
    theme: string;
    segment: string;
    embedded?: boolean;
    integrated?: boolean;
    refreshKey?: number;
  }>();
  const route = useRoute();
  const active = computed(() => props.data.items.find((t) => t.name === props.theme));
  const baskets = computed(() => (active.value ? [active.value, ...active.value.segments] : []));
  const selected = computed(() =>
    props.segment ? baskets.value.find((t) => t.name === props.segment) : active.value,
  );
  const representativeTitle = computed(() =>
    props.integrated && selected.value === active.value
      ? '成交额占比与价格'
      : `${selected.value?.name || props.theme} · 成交额占比与价格`,
  );
  const latest = computed(() => selected.value?.history.at(-1));
  const lastPrice = computed(() =>
    [...(selected.value?.history || [])].reverse().find((p) => p.price != null),
  );
  const numeric = (v: EquityValue | undefined) =>
    v == null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v);
  const format = (v: EquityValue | undefined, suffix = '') =>
    numeric(v) == null ? '—' : `${numeric(v)!.toFixed(2)}${suffix}`;
  const marketLabel = computed(() => {
    if (!props.integrated || !selected.value) return '';
    if (props.theme === 'AI／数字科技' && selected.value === active.value) return '科技四行业';
    if (props.theme === '医药' && props.segment === '创新药') return '创新药板块';
    return '';
  });
  const showMarket = ref(false);
  const marketLoading = ref(false);
  const marketError = ref('');
  const dashboard = shallowRef<AShareDashboardResponse>();
  let marketRequest: AbortController | undefined;
  let loadedRefreshKey: number | undefined;
  async function loadMarketHistory() {
    marketRequest?.abort();
    const current = (marketRequest = new AbortController());
    const refreshKey = props.refreshKey;
    marketLoading.value = true;
    marketError.value = '';
    try {
      const result = await getAShareDashboard(current.signal);
      if (!current.signal.aborted) {
        dashboard.value = result;
        loadedRefreshKey = refreshKey;
      }
    } catch {
      if (!current.signal.aborted) marketError.value = '板块成交数据读取失败。';
    } finally {
      if (!current.signal.aborted) marketLoading.value = false;
    }
  }
  watch(marketLabel, () => (showMarket.value = false));
  watch([showMarket, () => props.refreshKey], ([shown, refreshKey]) => {
    if (shown && (!dashboard.value || loadedRefreshKey !== refreshKey)) void loadMarketHistory();
  });
  onBeforeUnmount(() => marketRequest?.abort());
  const scalePercent = (value: EquityValue | undefined) => {
    const n = numeric(value);
    return n == null ? null : n * 100;
  };
  const marketView = computed(() => {
    const data = dashboard.value?.crowding?.data;
    if (marketLabel.value === '科技四行业') {
      const rows = data?.history || [];
      const series: Series[] = [
        {
          name: '四行业合计成交额',
          type: 'bar',
          color: '#4f81bd',
          unit: '亿元',
          values: rows.map((row) => row.combined?.amount100m),
        },
        {
          name: '四行业成交额占全A',
          type: 'line',
          axis: 'right',
          color: '#f59e0b',
          percent: true,
          values: rows.map((row) => row.combined?.amountShareOfA),
        },
      ];
      return {
        title: '科技四行业 · 成交额与成交额占比',
        sample: '通信设备、计算机设备、元件、半导体',
        left: '成交额（亿元）',
        right: '成交额占全A（%）',
        dates: rows.map((row) => row.date),
        series,
      };
    }
    const rows = data?.innovationHistory || [];
    const series: Series[] = [
      {
        name: '创新药成交额占全A',
        type: 'area',
        color: '#2563eb',
        percent: true,
        values: rows.map((row) => row.amountShareOfA),
      },
      {
        name: '创新药换手率',
        type: 'line',
        axis: 'right',
        color: '#f97316',
        percent: true,
        values: rows.map((row) => (row.turnoverPct == null ? null : row.turnoverPct / 100)),
      },
      {
        name: '创新药板块价格',
        type: 'line',
        axis: 'hidden-price',
        color: '#111827',
        unit: '点',
        values: rows.map((row) => row.price),
      },
    ];
    return {
      title: '创新药板块 · 成交额占比与换手率',
      sample: '东方财富创新药 BK1106',
      left: '成交额占全A（%）',
      right: '换手率（%）',
      dates: rows.map((row) => row.date),
      series,
    };
  });
  const points = computed(() => selected.value?.history || []);
  const chartKey = computed(() => `${active.value?.name}:${selected.value?.name}`);
  const chartSeries = computed(() => [
    {
      name: '当日成交额占比',
      type: 'line' as const,
      color: '#a7b6c8',
      unit: '%',
      values: points.value.map((p) => numeric(p.sharePct)),
    },
    {
      name: '成交额占比 · 5日均值',
      type: 'line' as const,
      color: '#3269ad',
      unit: '%',
      lineWidth: 2.5,
      values: points.value.map((p) => numeric(p.shareMa5)),
    },
    {
      name: '等权价格',
      type: 'line' as const,
      axis: 'right' as const,
      color: '#15191f',
      values: points.value.map((p) => numeric(p.price)),
    },
  ]);
</script>
<style scoped>
  .embedded .crowding-workspace {
    grid-template-columns: minmax(0, 1fr);
  }

  .theme-crowding {
    min-width: 0;
    padding: 22px;
    border: 1px solid #dce4ed;
    border-radius: 14px;
    background: #fff;
    color: #25374d;
  }

  h2,
  h3,
  p {
    margin: 0;
  }

  h2 {
    font-size: 21px;
    font-weight: 600;
  }

  .panel-heading,
  .basket-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .panel-heading {
    margin-bottom: 22px;
  }

  .panel-heading p,
  .catalog-label,
  .basket-heading span {
    color: #728096;
    font-size: 12px;
  }

  .panel-heading p {
    margin-top: 7px;
  }

  .catalog-label {
    padding: 5px 9px;
    border-radius: 5px;
    background: #f1f5fa;
  }

  .crowding-workspace {
    display: grid;
    grid-template-columns: 220px minmax(0, 1fr);
    gap: 22px;
    align-items: start;
  }

  .theme-nav {
    overflow: hidden;
    border: 1px solid #e0e7ef;
    border-radius: 9px;
  }

  button {
    border: 1px solid #dce4ed;
    border-radius: 6px;
    background: #fff;
    color: inherit;
    font: inherit;
    font-size: 12px;
    cursor: pointer;
  }

  button:focus-visible,
  .table-scroll:focus-visible,
  summary:focus-visible {
    outline: 2px solid #3269ad;
    outline-offset: 2px;
  }

  button:hover {
    background: #f4f8fd;
  }

  .theme-nav button {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    padding: 14px 12px;
    border: 0;
    border-bottom: 1px solid #edf1f6;
    border-radius: 0;
    text-align: left;
    gap: 8px;
  }

  .theme-nav b {
    color: #627b99;
    font-size: 11px;
    font-weight: 500;
    white-space: nowrap;
  }

  button[aria-pressed='true'] {
    background: #edf4ff;
    color: #255baf;
  }

  .theme-nav button[aria-pressed='true'] {
    box-shadow: inset 3px 0 #3269ad;
  }

  .chart-pane {
    min-width: 0;
  }

  .segment-tabs {
    display: flex;
    flex-wrap: wrap;
    margin-bottom: 12px;
    gap: 6px;
  }

  .sample-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  .sample-tabs button {
    padding: 4px 8px;
  }

  .segment-tabs button {
    padding: 6px 10px;
  }

  .basket-heading {
    align-items: baseline;
    justify-content: flex-start;
    gap: 4px 10px;
  }

  .basket-heading h3 {
    font-size: 19px;
  }

  .metrics {
    display: flex;
    flex-wrap: wrap;
    margin: 10px 0;
    gap: 8px 24px;
  }

  .metrics > div {
    padding-left: 10px;
    border-left: 2px solid #e8eef6;
  }

  .metrics span,
  .metrics small {
    display: block;
    color: #728096;
    font-size: 11px;
  }

  .metrics strong {
    display: block;
    margin: 2px 0;
    font-size: 21px;
    font-weight: 550;
    font-variant-numeric: tabular-nums;
  }

  .history-note {
    margin: 10px 0 16px;
    color: #8a6934;
    font-size: 12px;
  }

  .table-scroll {
    max-height: 100%;
    overflow: auto;
    border: 1px solid #e1e8f0;
    border-radius: 8px;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 11px 12px;
    border-bottom: 1px solid #edf1f6;
    text-align: right;
    white-space: nowrap;
  }

  th:first-child {
    text-align: left;
  }

  thead th {
    position: sticky;
    z-index: 1;
    top: 0;
    background: #f5f8fc;
    color: #657890;
    font-size: 11px;
    font-weight: 500;
  }

  tbody button {
    padding: 0;
    border: 0;
    background: transparent;
  }

  tr.selected {
    background: #f0f6ff;
  }

  .method {
    margin-top: 8px;
    color: #7a899d;
    font-size: 11px;
    line-height: 1.8;
  }

  .method summary {
    cursor: pointer;
  }

  .concentration-leaders {
    display: flex;
    flex-wrap: wrap;
    gap: 2px 16px;
    margin: 4px 0 0;
    padding: 0;
    list-style: none;
  }

  .theme-crowding.integrated {
    container-type: inline-size;
    margin-top: 14px;
    padding: 0;
    border: 0;
    border-radius: 0;
  }

  .chart-controls {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 16px;
    align-items: flex-start;
    padding-top: 10px;
    border-top: 1px solid #e7edf4;
  }

  .integrated .trade-summary {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 10px 16px;
    margin: 10px 0 14px;
  }

  .integrated .trade-summary .metrics {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px 8px;
    margin: 0;
  }

  .integrated .trade-summary .metrics > div {
    display: block;
    min-width: 0;
  }

  .integrated .trade-summary .method {
    min-width: 0;
    margin: 0;
    padding: 7px 10px;
    border-radius: 6px;
    background: #f5f8fc;
  }

  .integrated .trade-summary .disclosure-title {
    font-size: 12px;
  }

  .integrated .concentration-leaders {
    gap: 2px 10px;
  }

  @container (min-width: 660px) {
    .integrated .trade-summary {
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      align-items: start;
    }
  }

  @media (max-width: 1100px) {
    .crowding-workspace {
      grid-template-columns: 185px minmax(0, 1fr);
      gap: 14px;
    }

    .theme-crowding {
      padding: 16px;
    }

    .theme-nav button {
      padding: 12px 10px;
      font-size: 11px;
    }
  }

  @media (max-width: 760px) {
    .crowding-workspace {
      grid-template-columns: minmax(0, 1fr);
    }

    .theme-nav {
      display: flex;
      overflow: auto;
    }

    .theme-nav button {
      flex: 0 0 175px;
      border-right: 1px solid #edf1f6;
    }

    .metrics {
      display: grid;
      gap: 6px;
    }

    .metrics > div {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 2px 10px;
    }

    .metrics strong {
      margin: 0;
      font-size: 21px;
    }

    .metrics small {
      width: 100%;
    }
  }

  .disclosure-title {
    margin: 0;
    color: #354d68;
    font-size: 14px;
    font-weight: 600;
  }
</style>
