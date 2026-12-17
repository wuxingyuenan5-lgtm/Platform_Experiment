<template>
  <div class="limit-workspace">
    <section
      id="limit-emotion"
      class="overview board-panel"
      tabindex="-1"
      aria-labelledby="limit-emotion-title"
    >
      <header class="overview-head">
        <nav class="board-switch" id="limit-emotion-title" aria-label="打板分类">
          <button
            v-for="[key, label] in sections"
            :key="key"
            type="button"
            :aria-pressed="section === key"
            @click="navigate(key)"
            >{{ label }}</button
          >
        </nav>
        <div class="date-control">
          <label for="limit-date">复盘日期</label>
          <div class="date-picker">
            <button
              type="button"
              aria-label="上一交易日"
              :disabled="!olderDay || boardBusy"
              @click="changeDate(olderDay)"
              >‹</button
            >
            <select
              id="limit-date"
              :value="board?.date || ''"
              :disabled="!board?.dates.length"
              @change="changeDate(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="d in board?.dates" :key="d" :value="d">{{ d }}</option>
            </select>
            <button
              type="button"
              aria-label="下一交易日"
              :disabled="!newerDay || boardBusy"
              @click="changeDate(newerDay)"
              >›</button
            >
          </div>
        </div>
      </header>
      <div v-if="boardBusy || boardError || !board?.date" class="feedback" role="status">
        {{ boardBusy ? '正在读取复盘数据…' : boardError || '暂无已归档的复盘数据' }}
        <button v-if="boardError" type="button" @click="loadBoard">重试</button>
      </div>
      <template v-else-if="section === 'overview'">
        <div class="subnav">
          <button type="button" :aria-pressed="!compareIntraday" @click="compareIntraday = false"
            >情绪总览</button
          >
          <button type="button" :aria-pressed="compareIntraday" @click="compareIntraday = true"
            >分时对比</button
          >
          <span v-if="board.previousDate" class="compare-date">上日 {{ board.previousDate }}</span>
        </div>
        <div v-if="compareIntraday" class="intraday">
          <div class="subnav">
            <button
              v-for="(item, i) in intradayTabs"
              :key="item.name"
              :aria-pressed="i === intradayGroup"
              @click="intradayGroup = i"
              >{{ item.name }}</button
            >
          </div>
          <div class="overview-body">
            <LimitBoardMetricCurve
              v-for="key in intradayTabs[intradayGroup].keys"
              :key="key"
              :metric-key="curveKeys[key]"
              :label="metrics.find((m) => m.key === key)?.label || ''"
              :curves="board.metricCurves?.[curveKeys[key]]"
            />
          </div>
        </div>
        <div v-else class="overview-body">
          <div class="metric-grid">
            <component
              :is="curveKeys[item.key] ? 'button' : 'div'"
              v-for="item in metrics"
              :key="item.key"
              class="metric"
              :class="'metric--' + item.key"
              :title="item.hint"
              :type="curveKeys[item.key] ? 'button' : undefined"
              :aria-pressed="curveKeys[item.key] ? activeMetric === item.key : undefined"
              @click="curveKeys[item.key] && (activeMetric = item.key)"
            >
              <span class="metric-name"
                >{{ item.label }}
                <svg v-if="sparklines[item.key]" aria-hidden="true" viewBox="0 0 48 16">
                  <polyline :points="sparklines[item.key]" />
                </svg>
              </span>
              <div class="metric-today">
                <strong>{{ formatValue(item.key, board.metrics[item.key]?.current) }}</strong>
                <span
                  v-if="direction(item.key)"
                  :class="direction(item.key) > 0 ? 'rise' : 'fall'"
                  :aria-label="direction(item.key) > 0 ? '较前日上升' : '较前日下降'"
                  >{{ direction(item.key) > 0 ? '▲' : '▼' }}</span
                >
              </div>
              <small :title="board.previousDate || undefined"
                >上日 <b>{{ formatValue(item.key, board.metrics[item.key]?.previous) }}</b></small
              >
            </component>
          </div>
          <LimitBoardMetricCurve
            :metric-key="curveKeys[activeMetric]"
            :label="metrics.find((m) => m.key === activeMetric)?.label || ''"
            :curves="board.metricCurves?.[curveKeys[activeMetric]]"
          />
        </div>
      </template>
    </section>
    <div v-if="board?.date && !boardBusy && !boardError" class="board-sections">
      <LimitBoardPromotion
        v-if="section === 'ladder'"
        :items="board.groups"
        :sealed="sealed"
        @stock="activeStock = $event"
      />
      <div v-if="section === 'overview' && board.history.length" class="research-topic">
        <div class="rt-panel">
          <div class="rt-tools"
            ><strong>情绪走势</strong>
            <button
              v-for="(view, i) in trends"
              :key="view.label"
              class="rt-btn"
              :aria-pressed="trend === i"
              @click="trend = i"
              >{{ view.label }}</button
            >
            <span class="rt-muted">{{ board.history.length }} 个交易日</span>
          </div>
          <FinancingChart
            v-if="board.history.length > 1"
            :key="trend"
            :title="trends[trend].label"
            :rows="historyRows"
            :lines="trends[trend].lines"
            hide-ranges
            allow-table
            embedded
          />
          <p v-else>仅有一期观测</p>
        </div>
        <TopicTable title="每日复盘" :rows="board.history" :columns="historyColumns" no-search />
      </div>
      <BoardTopicPanel
        v-if="section === 'lhb'"
        v-model="billboardTable"
        :date="board.date"
        :dates="board.dates"
        :refresh-key="refreshKey"
        @date="changeDate"
      />
      <div
        v-if="selection && ['sectors', 'ladder'].includes(section)"
        class="selection-strip"
        role="status"
      >
        <span
          >高亮 <b>{{ selection.name }}</b> · {{ matchCount }} 只</span
        >
        <button type="button" @click="navigate('pools')">查看涨跌停池</button>
        <button type="button" @click="navigate('ladder')" v-if="section !== 'ladder'"
          >查看晋级</button
        >
        <button type="button" @click="selection = null">清除</button></div
      >
      <LimitBoardPools
        v-if="section === 'pools'"
        id="limit-pools"
        tabindex="-1"
        class="board-panel"
        :pools="board.pools"
        :date="board.date"
        :highlighted-codes="highlighted"
        :selected-sector="selection?.kind === 'stock' ? selection.name : null"
        @stock="activeStock = $event"
        @sector="selectFromStock"
      >
        <div v-if="selection" class="selection-strip" role="status">
          <span
            >高亮 <b>{{ selection.name }}</b> · {{ matchCount }} 只</span
          >
          <button type="button" aria-label="清除板块高亮" @click="selection = null">清除</button>
        </div>
      </LimitBoardPools>
      <LimitBoardLadder
        v-if="section === 'ladder'"
        id="limit-ladder"
        tabindex="-1"
        class="board-panel"
        :date="board.date"
        :previous-date="board.previousDate"
        :groups="board.groups"
        :sealed="sealed"
        :highlighted-codes="highlighted"
        @stock="activeStock = $event"
        @sector="selectFromStock"
      />
      <section
        v-if="section === 'sectors'"
        id="limit-sectors"
        class="sector-section"
        tabindex="-1"
        :aria-busy="sectorBusy"
      >
        <div v-if="sectorBusy || sectorError" class="feedback" role="status">
          {{ sectorBusy ? '正在读取板块行情…' : sectorError }}
          <button v-if="sectorError" type="button" @click="loadSectors">重试</button>
        </div>
        <LimitBoardSectorStrength
          class="board-panel"
          :date="board.date"
          :days="sectors?.days || []"
          :today="sectors?.today || null"
          :pending="sectorBusy || !!sectorError"
          :kind="kind"
          :selected="selection?.kind === kind ? selection.name : null"
          :matched-count="selection?.kind === kind ? matchCount : null"
          @select="selectFromRank"
          @kind="changeKind"
        />
      </section>
      <LimitBoardStockDetail :stock="activeStock" :date="board.date" @close="activeStock = null" />
    </div>
  </div>
</template>
<script setup lang="ts">
  import {
    computed,
    onActivated,
    onDeactivated,
    onBeforeUnmount,
    ref,
    shallowRef,
    watch,
  } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import { sections, tables } from './boardTopics';
  import FinancingChart from './FinancingChart.vue';
  import TopicTable from '../../components/TopicTable.vue';
  import type { TopicColumn } from '../../components/topicTable';
  import BoardTopicPanel from './BoardTopicPanel.vue';
  import LimitBoardPromotion from './LimitBoardPromotion.vue';
  import '../../components/researchTopics.less';
  import { researchRequest } from '@/api/hedgeResearch';
  import LimitBoardPools from './LimitBoardPools.vue';
  import LimitBoardLadder from './LimitBoardLadder.vue';
  import LimitBoardSectorStrength from './LimitBoardSectorStrength.vue';
  import LimitBoardMetricCurve from './LimitBoardMetricCurve.vue';
  import LimitBoardStockDetail from './LimitBoardStockDetail.vue';
  import type {
    LimitBoard,
    LimitSectors,
    LimitStock,
    SectorKind,
    SectorRow,
  } from './limitBoardTypes';

  const props = defineProps<{ refreshKey: number }>();
  const emit = defineEmits<{ ready: [] }>();
  const route = useRoute(),
    router = useRouter();
  const billboardTable = shallowRef(tables[0]);
  const section = ref('overview'),
    compareIntraday = ref(false),
    trend = ref(0);
  const mapping: Record<string, string> = {
    intraday: 'overview',
    mood: 'overview',
    height: 'ladder',
    dt: 'pools',
    'zt-reasons': 'pools',
    themes: 'sectors',
    seats: 'lhb',
  };
  watch(
    () => [route.query.view, route.query.section],
    ([view, tab]) => {
      if (view !== 'limit-board') return;
      const requested = String(tab || 'overview');
      section.value =
        sections.find(([key]) => key === requested)?.[0] || mapping[requested] || 'overview';
      if (requested === 'intraday') compareIntraday.value = true;
      if (requested === 'seats') {
        billboardTable.value = tables.find((t) => t.key === 'buySeats') || tables[0];
      }
      if (section.value !== requested)
        void router.replace({
          query: {
            ...route.query,
            section: section.value === 'overview' ? undefined : section.value,
          },
        });
    },
    { immediate: true },
  );
  function navigate(key: string) {
    activeStock.value = null;
    void router.replace({
      query: { ...route.query, view: 'limit-board', section: key === 'overview' ? undefined : key },
    });
  }
  const intradayGroup = ref(0);
  const intradayTabs = [
    { name: '涨跌与封板', keys: ['upLimit', 'downLimit', 'broken', 'sealRate'] },
    { name: '连板与亏损', keys: ['consecutive', 'promotionRate', 'bigLoss', 'temperature'] },
    { name: '广度与量能', keys: ['advances', 'declines', 'turnover'] },
  ];
  const activeMetric = ref('turnover');
  const curveKeys: Record<string, string> = {
    temperature: 'temp',
    upLimit: 'zt',
    downLimit: 'dt',
    broken: 'zb',
    consecutive: 'lb',
    sealRate: 'fb',
    promotionRate: 'lj',
    bigLoss: 'dm',
    advances: 'up',
    declines: 'down',
    turnover: 'pace',
  };
  const metrics = [
    { key: 'temperature', label: '情绪温度', hint: '收盘情绪评分' },
    { key: 'upLimit', label: '涨停家数' },
    { key: 'downLimit', label: '跌停家数' },
    { key: 'broken', label: '炸板家数' },
    { key: 'consecutive', label: '连板家数' },
    { key: 'highest', label: '最高板' },
    { key: 'sealRate', label: '封板率', hint: '涨停 ÷（涨停 + 炸板）' },
    {
      key: 'promotionRate',
      label: '晋级率',
      hint: '两栏分别显示本日、上日的连板家数占上日涨停家数的比例',
    },
    { key: 'bigLoss', label: '大面家数', hint: '收盘跌幅达到或超过 9% 的股票数' },
    { key: 'advances', label: '上涨家数' },
    { key: 'declines', label: '下跌家数' },
    { key: 'turnover', label: '大盘量能', hint: '沪深北成交额' },
  ];
  const date = ref('');
  const board = shallowRef<LimitBoard | null>(null);
  const trends = [
    {
      label: '涨跌停与炸板',
      lines: [
        { key: 'up', name: '涨停', unit: '家', color: '#df4b47' },
        { key: 'down', name: '跌停', unit: '家', color: '#0e9f78' },
        { key: 'broken', name: '炸板', unit: '家', color: '#d99225' },
      ],
    },
    {
      label: '连板高度',
      lines: [
        {
          key: 'highest',
          name: '最高连板',
          unit: '板',
          color: '#2563eb',
          bar: true,
          barColor: 'series' as const,
        },
        { key: 'consecutive', name: '连板家数', unit: '家', color: '#d99225', right: true },
      ],
    },
    {
      label: '昨日涨停表现',
      lines: [
        {
          key: 'priorReturn',
          name: '昨日涨停股今日平均涨幅',
          unit: '%',
          color: '#2563eb',
          bar: true,
        },
      ],
    },
  ];
  const historyRows = computed(() =>
    (board.value?.history || []).map(({ leaders: _leaders, ...r }) => r).reverse(),
  );
  const historyColumns: TopicColumn[] = [
    ['date', '交易日'],
    ['up', '涨停'],
    ['down', '跌停'],
    ['broken', '炸板'],
    ['seal', '封板率', 'pct'],
    ['consecutive', '连板'],
    ['highest', '最高连板'],
    ['leaders', '最高板名单', 'text'],
    ['priorReturn', '昨涨停今均幅', 'signed'],
    ['valid', '有效样本'],
    ['priorCount', '昨日样本'],
  ];
  const sessionIndex = computed(() => board.value?.dates.indexOf(board.value.date || '') ?? -1);
  const olderDay = computed(() => board.value?.dates[sessionIndex.value + 1]);
  const newerDay = computed(() => board.value?.dates[sessionIndex.value - 1]);
  const sparklines = computed(() => {
    const paths: Record<string, string> = {};
    for (const [key, curve] of Object.entries(curveKeys)) {
      const points = board.value?.metricCurves?.[curve]?.today;
      if (!points || points.length < 2) continue;
      const values = points.map((point) => point.value);
      const min = Math.min(...values);
      const range = Math.max(...values) - min;
      paths[key] = values
        .map((value, i) => {
          const x = 1 + (i * 46) / (values.length - 1);
          const y = range ? 14 - ((value - min) / range) * 12 : 8;
          return x.toFixed(1) + ',' + y.toFixed(1);
        })
        .join(' ');
    }
    return paths;
  });
  const activeStock = shallowRef<LimitStock | null>(null);
  const sectors = shallowRef<LimitSectors | null>(null);
  const kind = ref<SectorKind>('industry');
  const selection = ref<{ name: string; kind: SectorKind | 'stock'; row?: SectorRow } | null>(null);
  const boardBusy = ref(true),
    sectorBusy = ref(false);
  const boardError = ref(''),
    sectorError = ref('');
  let boardRequest: AbortController | undefined, sectorRequest: AbortController | undefined;

  async function loadBoard() {
    boardRequest?.abort();
    const req = (boardRequest = new AbortController());
    boardBusy.value = true;
    boardError.value = '';
    try {
      const data = await researchRequest<LimitBoard>({
        method: 'GET',
        url: '/research/a-share/limit-board',
        params: date.value ? { date: date.value } : undefined,
        signal: req.signal,
      });
      if (!req.signal.aborted) board.value = data;
    } catch {
      if (!req.signal.aborted) boardError.value = '复盘数据读取失败';
    } finally {
      if (!req.signal.aborted) {
        boardBusy.value = false;
        emit('ready');
      }
    }
  }
  async function loadSectors() {
    sectorRequest?.abort();
    const req = (sectorRequest = new AbortController());
    sectors.value = null;
    sectorError.value = '';
    if (!board.value?.date) {
      sectorBusy.value = false;
      return;
    }
    sectorBusy.value = true;
    try {
      const data = await researchRequest<LimitSectors>({
        method: 'GET',
        url: '/research/a-share/limit-board/sectors',
        params: { date: board.value.date, kind: kind.value },
        signal: req.signal,
      });
      if (!req.signal.aborted) sectors.value = data;
    } catch {
      if (!req.signal.aborted) sectorError.value = '板块行情读取失败';
    } finally {
      if (!req.signal.aborted) sectorBusy.value = false;
    }
  }
  const visible = ref(true);
  let reload = false;
  watch(
    [date, () => props.refreshKey],
    () => {
      if (visible.value) void loadBoard();
      else reload = true;
    },
    { immediate: true },
  );
  watch([board, kind, section, visible], () => {
    if (!visible.value || section.value !== 'sectors') {
      sectorRequest?.abort();
      sectorBusy.value = false;
      return;
    }
    void loadSectors();
  });
  onDeactivated(() => {
    visible.value = false;
    reload = reload || boardBusy.value;
    boardRequest?.abort();
    sectorRequest?.abort();
    activeStock.value = null;
  });
  onActivated(() => {
    visible.value = true;
    if (reload) {
      reload = false;
      void loadBoard();
    }
  });
  onBeforeUnmount(() => {
    boardRequest?.abort();
    sectorRequest?.abort();
  });
  function changeDate(day?: string) {
    if (!day || day === board.value?.date) return;
    activeStock.value = null;
    selection.value = null;
    date.value = day;
  }
  function changeKind(next: SectorKind) {
    if (kind.value === next) return;
    if (selection.value?.kind !== 'stock') selection.value = null;
    kind.value = next;
  }
  function selectFromStock(name: string) {
    selection.value =
      selection.value?.kind === 'stock' && selection.value.name === name
        ? null
        : { name, kind: 'stock' };
  }
  function selectFromRank(name: string | null, row?: SectorRow) {
    if (name) selection.value = { name, kind: kind.value, row };
    else if (selection.value?.kind !== 'stock') selection.value = null;
  }
  const sealed = computed(() => new Set(board.value?.pools.up?.map((s) => s.code)));
  const highlighted = computed(() => {
    const result = new Set<string>(),
      chosen = selection.value,
      data = board.value;
    if (!chosen || !data) return result;
    const stocks = [
      ...(data.pools.up || []),
      ...(data.pools.broken || []),
      ...(data.pools.down || []),
      ...data.groups.flatMap((g) => g.stocks),
    ];
    if (chosen.kind === 'stock') {
      return new Set(stocks.filter((s) => s.sector === chosen.name).map((s) => s.code));
    }
    const normalize = (name: string) =>
      name
        .replace(/[（(][^）)]*[）)]/g, '')
        .replace(/板块指数|概念|板块|指数|题材|行业/g, '')
        .replace(/[\s·・—_-]/g, '');
    const key = normalize(chosen.name),
      related = new Set<string>();
    for (const stock of stocks) {
      const label = normalize(stock.sector || '');
      if (key && label === key) result.add(stock.code);
      else if (key.length > 1 && label.length > 1 && (label.includes(key) || key.includes(label)))
        related.add(stock.code);
    }
    if (result.size) return result;
    if (related.size) return related;
    const row = chosen.row;
    const codes = row?.codes?.length
      ? row.codes
      : row?.code && /^BK/i.test(row.code)
      ? sectors.value?.memberships?.[row.code]
      : [];
    const members = new Set(codes || []);
    return new Set(stocks.filter((stock) => members.has(stock.code)).map((stock) => stock.code));
  });
  const matchCount = computed(() => (selection.value ? highlighted.value.size : null));
  function direction(key: string) {
    const m = board.value?.metrics[key];
    return m?.current == null || m.previous == null ? 0 : Math.sign(m.current - m.previous);
  }
  function formatValue(key: string, v: number | null | undefined) {
    if (v == null) return '—';
    if (key === 'temperature') return Math.round(v) + '°C';
    if (key === 'turnover')
      return (v / 1e8).toLocaleString('zh-CN', { maximumFractionDigits: 0 }) + '亿';
    if (key === 'promotionRate' || key === 'sealRate') return v.toFixed(1) + '%';
    return v.toLocaleString('zh-CN') + (key === 'highest' ? '板' : '');
  }
</script>
<style scoped>
  .limit-workspace,
  .board-sections {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    gap: 14px;
  }

  .limit-workspace {
    --board-line: color-mix(in srgb, var(--strategy-border) 66%, var(--strategy-surface));
    --board-pad: 18px;

    container: board / inline-size;
    font-variant-numeric: tabular-nums;
  }

  .board-panel,
  .sector-section {
    min-width: 0;
    scroll-margin-top: 72px;
  }

  .board-panel {
    padding: var(--board-pad);
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
    box-shadow: var(--strategy-shadow-soft);
    color: var(--strategy-text-2);
  }

  .limit-workspace :deep(.panel-heading) {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 14px;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .limit-workspace :deep(.panel-heading > :is(h2, h3)) {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 17px;
    font-weight: 650;
    line-height: 1.5;
  }

  .limit-workspace :deep(.board-switch) {
    display: inline-flex;
    align-items: stretch;
    padding: 3px;
    gap: 2px;
    border-radius: 9px;
    background: var(--strategy-surface-2);
  }

  .limit-workspace :deep(.board-switch button) {
    padding: 5px 12px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--strategy-text-2);
    font: inherit;
    font-size: 13px;
    line-height: 20px;
    white-space: nowrap;
    cursor: pointer;
  }

  .limit-workspace :deep(.board-switch button:hover) {
    color: var(--strategy-accent);
  }

  .limit-workspace :deep(.board-switch button[aria-pressed='true']) {
    background: var(--strategy-surface);
    box-shadow: 0 1px 4px rgb(22 58 111 / 12%), 0 0 0 1px var(--board-line);
    color: var(--strategy-accent);
    font-weight: 600;
  }

  .limit-workspace :deep(:is(button, select, [tabindex]):focus-visible) {
    outline: 2px solid var(--strategy-accent);
    outline-offset: -2px;
  }

  .overview-head,
  .date-control,
  .date-picker,
  .selection-strip,
  .feedback {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .subnav {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding-top: 12px;
    border-top: 1px solid var(--board-line);
    gap: 4px 8px;
  }

  .subnav button {
    padding: 6px 11px;
    border: 0;
    border-radius: var(--strategy-radius-control);
    background: none;
    color: var(--strategy-text-2);
    font-size: 13px;
    cursor: pointer;
  }

  .subnav button:is(:hover, [aria-pressed='true']) {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
    font-weight: 600;
  }

  .subnav .compare-date {
    margin-left: auto;
  }

  .subnav + .overview-body {
    margin-top: 14px;
  }

  .intraday .subnav {
    margin: 8px 0 16px;
  }

  .intraday :deep(.metric-curve) {
    min-height: 300px;
  }

  .overview-head .board-switch {
    flex-wrap: wrap;
  }

  .overview-head:only-child {
    margin-bottom: 0;
  }

  .overview-head {
    flex-wrap: wrap;
    justify-content: space-between;
    margin-bottom: 14px;
  }

  .date-control,
  .feedback {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .date-picker {
    gap: 0;
    overflow: hidden;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-control);
    color: var(--strategy-text-1);
  }

  .date-picker button,
  .date-picker select {
    height: 30px;
    padding: 0 8px;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }

  .date-picker select {
    border-inline: 1px solid var(--board-line);
  }

  .date-picker button {
    width: 32px;
    font-size: 21px;
    line-height: 1;
  }

  .date-picker button:disabled {
    opacity: 0.5;
    color: var(--strategy-text-4);
    cursor: default;
  }

  .date-picker button:enabled:hover {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .overview-body {
    display: grid;
    grid-template-columns: minmax(0, 1.14fr) minmax(0, 1fr);
    align-items: stretch;
    gap: 22px;
  }

  .metric-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    overflow: hidden;
    border: 1px solid var(--board-line);
    border-radius: 10px;
    background: var(--board-line);
    gap: 1px;
  }

  .metric {
    display: grid;
    align-content: center;
    gap: 2px;
    min-width: 0;
    padding: 10px 14px;
    border: 0;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font: inherit;
    text-align: left;
  }

  button.metric {
    transition: background-color 140ms ease;
    cursor: pointer;
  }

  button.metric:hover {
    background: var(--strategy-surface-2);
  }

  button.metric[aria-pressed='true'] {
    background: var(--strategy-accent-soft);
    box-shadow: inset 0 -3px var(--strategy-accent);
    color: var(--strategy-accent);
  }

  .metric-name,
  .metric-today,
  .metric small {
    display: flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
  }

  .metric-name {
    justify-content: space-between;
    color: var(--strategy-text-2);
    font-size: 13px;
  }

  .metric-name svg {
    width: min(38%, 50px);
    height: 16px;
    stroke-width: 1.45;
    stroke-linecap: round;
    stroke: #87a4c9;
    fill: none;
    stroke-linejoin: round;
  }

  .metric[aria-pressed='true'] .metric-name,
  .metric[aria-pressed='true'] strong {
    color: var(--strategy-accent);
  }

  .metric[aria-pressed='true'] svg,
  .metric:hover svg {
    stroke: var(--strategy-accent);
  }

  .metric-today strong {
    color: inherit;
    font-size: clamp(21px, 1.9cqi, 27px);
    font-weight: 650;
    letter-spacing: -0.02em;
    line-height: 1.25;
  }

  .metric--upLimit,
  .metric--advances,
  .rise {
    color: var(--strategy-up);
  }

  .metric--downLimit,
  .metric--declines,
  .fall {
    color: var(--strategy-down);
  }

  .metric-today span {
    font-size: 9px;
  }

  .metric small {
    color: var(--strategy-text-3);
    font-size: 12px;
    line-height: 1.45;
  }

  .metric small b {
    font-weight: 500;
  }

  .feedback {
    padding: 12px 0;
  }

  .selection-strip {
    justify-content: space-between;
    margin-left: auto;
    padding: 5px 10px;
    border-radius: var(--strategy-radius-control);
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
    font-size: 13px;
  }

  .selection-strip button,
  .feedback button {
    padding: 2px 6px;
    border: 0;
    background: transparent;
    color: var(--strategy-accent);
    cursor: pointer;
  }

  @container board (max-width: 1160px) {
    .metric {
      padding: 9px 11px;
    }

    .metric-name svg {
      width: 34px;
    }
  }

  @container board (max-width: 980px) {
    .overview-body {
      grid-template-columns: minmax(0, 1fr);
      gap: 16px;
    }

    .metric-grid {
      grid-template-columns: repeat(6, minmax(0, 1fr));
    }

    .metric-name svg {
      width: min(36%, 48px);
    }
  }

  @container board (max-width: 775px) {
    .selection-strip {
      order: 1;
      width: 100%;
    }

    .metric-grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }

    .board-panel {
      --board-pad: 14px;
    }
  }

  @container board (max-width: 540px) {
    .board-panel {
      --board-pad: 12px;
    }

    .compare-date,
    .date-control label,
    .metric-name svg {
      display: none;
    }

    .metric-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .metric {
      padding: 7px 8px;
    }

    .metric-today {
      gap: 3px;
    }

    .metric-today strong {
      font-size: clamp(16px, 5.4cqi, 21px);
    }

    .metric--turnover strong {
      font-size: clamp(15px, 4.8cqi, 20px);
    }

    .metric small {
      gap: 4px;
      font-size: 11px;
    }

    .limit-workspace :deep(.board-switch button) {
      padding-inline: 9px;
      font-size: 12px;
    }
  }

  @container board (max-width: 314px) {
    .metric-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
