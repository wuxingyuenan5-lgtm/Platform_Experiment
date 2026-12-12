<template>
  <div class="limit-workspace">
    <section class="overview" aria-labelledby="limit-emotion-title">
      <header class="overview-head">
        <h2 id="limit-emotion-title">短线情绪</h2>
        <label
          >复盘日期
          <select :value="board?.date || ''" :disabled="!board?.dates.length" @change="changeDate">
            <option v-for="d in board?.dates" :key="d" :value="d">{{ d }}</option>
          </select>
        </label>
      </header>
      <div v-if="boardBusy || boardError || !board?.date" class="feedback" role="status">
        {{ boardBusy ? '正在读取复盘数据…' : boardError || '暂无已归档的复盘数据' }}
        <button v-if="boardError" type="button" @click="loadBoard">重试</button>
      </div>
      <div v-if="board?.date && !boardBusy && !boardError" class="metric-grid">
        <component
          :is="curveKeys[item.key] ? 'button' : 'div'"
          v-for="item in metrics"
          :key="item.key"
          class="metric"
          :title="item.hint"
          :type="curveKeys[item.key] ? 'button' : undefined"
          :aria-pressed="curveKeys[item.key] ? activeMetric === item.key : undefined"
          @click="curveKeys[item.key] && (activeMetric = item.key)"
        >
          <span class="metric-name">{{ item.label }}</span>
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
            >上一交易日 <b>{{ formatValue(item.key, board.metrics[item.key]?.previous) }}</b></small
          >
        </component>
      </div>
      <LimitBoardMetricCurve
        v-if="board?.date && !boardBusy && !boardError"
        :metric-key="curveKeys[activeMetric]"
        :label="metrics.find((m) => m.key === activeMetric)?.label || ''"
        :curves="board.metricCurves?.[curveKeys[activeMetric]]"
      />
    </section>
    <div v-if="board?.date" v-show="!boardBusy && !boardError" class="board-sections">
      <div v-if="selection" class="selection-strip">
        <span
          >高亮 <b>{{ selection.name }}</b
          ><template v-if="matchCount != null"> · {{ matchCount }} 只</template></span
        >
        <button type="button" aria-label="清除板块高亮" @click="selection = null">清除</button>
      </div>
      <LimitBoardPools
        :pools="board.pools"
        :date="board.date"
        :highlighted-codes="highlighted"
        :selected-sector="selection?.kind === 'stock' ? selection.name : null"
        @stock="activeStock = $event"
        @sector="selectFromStock"
      />
      <LimitBoardLadder
        :date="board.date"
        :previous-date="board.previousDate"
        :groups="board.groups"
        :sealed="sealed"
        :highlighted-codes="highlighted"
        @stock="activeStock = $event"
        @sector="selectFromStock"
      />
      <section class="sector-section" :aria-busy="sectorBusy">
        <div v-if="sectorBusy || sectorError" class="feedback" role="status">
          {{ sectorBusy ? '正在读取板块行情…' : sectorError }}
          <button v-if="sectorError" type="button" @click="loadSectors">重试</button>
        </div>
        <LimitBoardSectorStrength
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
  import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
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
    { key: 'sealRate', label: '封板率', hint: '涨停 ÷（涨停 + 炸板）' },
    {
      key: 'promotionRate',
      label: '晋级率',
      hint: '两栏分别显示本日、上日的连板家数占上日涨停家数的比例',
    },
    { key: 'bigLoss', label: '大面家数', hint: '收盘跌幅达到或超过 9% 的股票数' },
    { key: 'highest', label: '最高板' },
    { key: 'advances', label: '上涨家数' },
    { key: 'declines', label: '下跌家数' },
    { key: 'turnover', label: '大盘量能', hint: '沪深北成交额' },
  ];
  const date = ref('');
  const board = shallowRef<LimitBoard | null>(null);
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
  watch([date, () => props.refreshKey], loadBoard, { immediate: true });
  watch([board, kind], loadSectors);
  onBeforeUnmount(() => {
    boardRequest?.abort();
    sectorRequest?.abort();
  });
  function changeDate(event: Event) {
    activeStock.value = null;
    selection.value = null;
    date.value = (event.target as HTMLSelectElement).value;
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
    min-width: 0;
    gap: 16px;
  }

  .overview {
    min-width: 0;
    padding: 16px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
  }

  .overview-head,
  .overview-head label,
  .selection-strip,
  .feedback {
    display: flex;
    align-items: center;
    gap: 9px;
  }

  .overview-head {
    flex-wrap: wrap;
    justify-content: space-between;
    margin-bottom: 14px;
  }

  .overview-head h2 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 17px;
  }

  .overview-head label,
  .feedback {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  select {
    padding: 4px 8px;
    border: 1px solid var(--strategy-border);
    border-radius: 6px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
  }

  .metric-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 10px;
  }

  .metric {
    min-width: 0;
    padding: 10px 12px;
    border-radius: 8px;
    background: var(--strategy-surface-2);
  }

  .metric-name {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .metric-today {
    display: flex;
    gap: 6px;
    align-items: baseline;
    margin: 3px 0;
  }

  button.metric {
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  button.metric[aria-pressed='true'],
  button.metric:focus-visible {
    outline: 2px solid var(--strategy-accent);
    outline-offset: -2px;
  }

  .metric-today strong {
    color: var(--strategy-text-1);
    font-size: clamp(18px, 1.7vw, 26px);
    letter-spacing: -0.025em;
    line-height: 1.4;
  }

  .metric-today span {
    font-size: 9px;
  }

  .rise {
    color: var(--strategy-up);
  }

  .fall {
    color: var(--strategy-down);
  }

  .metric small {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    color: var(--strategy-text-3);
    font-size: 11px;
    gap: 0 5px;
  }

  .metric small b {
    color: var(--strategy-text-2);
    font-weight: 500;
  }

  .feedback {
    padding: 12px 0;
  }

  .selection-strip {
    padding: 7px 12px;
    border-radius: 6px;
    background: var(--strategy-accent-soft);
    font-size: 12px;
  }

  .selection-strip button,
  .feedback button {
    padding: 2px 6px;
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: var(--strategy-accent);
    cursor: pointer;
  }

  .sector-section {
    min-width: 0;
  }

  @media (max-width: 1050px) {
    .metric-grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }

  @media (max-width: 720px) {
    .metric-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 6px;
    }

    .metric {
      padding: 8px;
    }
  }

  @media (max-width: 420px) {
    .metric-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
