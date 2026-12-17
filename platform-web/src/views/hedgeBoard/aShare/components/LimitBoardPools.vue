<template>
  <section class="limit-pools" aria-label="涨跌停股票池">
    <header class="pool-header">
      <div class="panel-heading">
        <h3>涨跌停股票池</h3>
        <span class="as-of">{{ date || '暂无日期' }}</span>
        <button
          v-if="chipSector"
          class="sector-chip active"
          type="button"
          :aria-label="'清除' + chipSector + '筛选'"
          @click="chipSector = ''"
          >{{ chipSector }} · {{ activeRows === null ? '—' : rows.length }} 只 ×</button
        >
      </div>
      <slot></slot>
      <nav class="pool-tabs board-switch" aria-label="股票池">
        <button
          v-for="pool in poolOptions"
          :key="pool.key"
          type="button"
          :aria-pressed="activePool === pool.key"
          @click="selectPool(pool.key)"
        >
          {{ pool.label }} <span>{{ poolCount(pool.key) }}</span>
        </button>
      </nav>
    </header>

    <div
      v-if="activePool === 'up' && sectors.length"
      class="sector-bar"
      role="group"
      aria-label="所属板块筛选"
    >
      <span class="filter-caption">板块</span>
      <button
        type="button"
        class="sector-chip"
        :class="{ active: chipSector === '' }"
        :aria-pressed="chipSector === ''"
        @click="toggleSector('')"
        >全部</button
      >
      <button
        v-for="sector in sectors"
        :key="sector"
        type="button"
        class="sector-chip"
        :class="{ active: chipSector === sector }"
        :aria-pressed="chipSector === sector"
        @click="toggleSector(sector)"
        >{{ sector }} <span class="sector-count">{{ sectorCounts[sector] }}</span></button
      >
    </div>

    <div v-if="rows.length" class="table-scroll" tabindex="0" aria-label="打板股票数据表">
      <table>
        <thead>
          <tr>
            <th
              v-for="column in columns"
              :key="column.key"
              scope="col"
              :class="{ numeric: column.numeric }"
              :aria-sort="
                sortKey === column.key
                  ? sortDirection === 'desc'
                    ? 'descending'
                    : 'ascending'
                  : 'none'
              "
            >
              <button type="button" class="sort-button" @click="sortBy(column.key)">
                {{ column.label }}
                <i class="sort-mark" aria-hidden="true"></i>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in visibleRows"
            :key="row.code"
            :class="{
              'is-highlighted': props.highlightedCodes?.has(row.code),
              'is-sector-match': Boolean(selectedSector && row.sector === selectedSector),
            }"
          >
            <td
              v-for="column in columns"
              :key="column.key"
              :class="[column.numeric ? 'numeric' : '', toneClass(row, column.key)]"
            >
              <template v-if="column.key === 'name'">
                <button type="button" class="stock-link" @click="emit('stock', row)"
                  ><strong>{{ row.name }}</strong
                  ><small>{{ row.code }}</small></button
                >
              </template>
              <template v-else-if="column.key === 'sector' && row.sector"
                ><button
                  type="button"
                  class="sector-link"
                  :title="row.sectorTooltip || row.sector"
                  :class="{ 'is-sector-highlighted': selectedSector === row.sector }"
                  @click="emit('sector', row.sector)"
                  >{{ row.sector }}</button
                ></template
              >
              <span
                v-else-if="column.key === 'sectorTooltip'"
                class="reason"
                :title="row.sectorTooltip || undefined"
                >{{ row.sectorTooltip?.split('涨停原因：')[1]?.split('\n')[0] || '—' }}</span
              >
              <span v-else-if="column.key === 'streak' && (row.streak ?? 0) > 1" class="streak">
                {{ display(row, column.key) }}
              </span>
              <template v-else>{{ display(row, column.key) }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <nav v-if="isMobile && pageCount > 1" class="pagination" aria-label="个股列表分页">
      <button type="button" :disabled="currentPage === 1" @click="currentPage--">上一页</button>
      <span aria-live="polite">第 {{ currentPage }} / {{ pageCount }} 页</span>
      <button type="button" :disabled="currentPage === pageCount" @click="currentPage++"
        >下一页</button
      >
    </nav>
    <p v-else-if="activeRows === null" class="empty" role="status">当前股票池暂不可用</p>
    <p v-else-if="!rows.length" class="empty" role="status">{{
      chipSector ? `“${chipSector}”暂无记录` : '当前日期暂无记录'
    }}</p>
  </section>
</template>

<script setup lang="ts">
  import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
  import type { LimitStock } from './limitBoardTypes';

  const props = defineProps<{
    pools: { up: LimitStock[] | null; broken: LimitStock[] | null; down: LimitStock[] | null };
    date: string;
    highlightedCodes?: ReadonlySet<string>;
    selectedSector?: string | null;
  }>();
  const emit = defineEmits<{ stock: [stock: LimitStock]; sector: [sector: string] }>();

  type PoolKey = 'up' | 'broken' | 'down';
  type Column = { key: keyof LimitStock | 'name'; label: string; numeric?: boolean };
  const poolOptions: { key: PoolKey; label: string }[] = [
    { key: 'up', label: '涨停股' },
    { key: 'broken', label: '炸板股' },
    { key: 'down', label: '跌停股' },
  ];
  const activePool = ref<PoolKey>('up');
  const chipSector = ref('');
  const sortKey = ref<keyof LimitStock | 'name' | null>(null);
  const sortDirection = ref<'asc' | 'desc'>('desc');
  const currentPage = ref(1);
  const isMobile = ref(false);
  const stocksPerPage = 10;
  let mediaQuery: MediaQueryList | null = null;
  let updateMobile: (() => void) | null = null;

  const activeRows = computed(() => props.pools[activePool.value]);
  const selectedSector = computed(() => props.selectedSector ?? '');
  const rows = computed(() =>
    (activeRows.value || []).filter((row) => !chipSector.value || row.sector === chipSector.value),
  );
  const sectors = computed(() =>
    [
      ...new Set(
        (activeRows.value || [])
          .map((row) => row.sector)
          .filter((sector): sector is string => Boolean(sector)),
      ),
    ].sort((a, b) => sectorCounts.value[b] - sectorCounts.value[a] || a.localeCompare(b, 'zh-CN')),
  );
  const sectorCounts = computed<Record<string, number>>(() =>
    (activeRows.value || []).reduce<Record<string, number>>((counts, row) => {
      if (row.sector) counts[row.sector] = (counts[row.sector] || 0) + 1;
      return counts;
    }, {}),
  );
  const columns = computed<Column[]>(() => {
    const identity: Column[] = [
      { key: 'name', label: '名称 / 代码' },
      { key: 'sector', label: '板块' },
    ];
    if (activePool.value === 'up')
      return [
        identity[0],
        { key: 'streak', label: '板数', numeric: true },
        { key: 'boards', label: '几天几板', numeric: true },
        { key: 'firstTime', label: '首封时间' },
        { key: 'lastTime', label: '终封时间' },
        { key: 'sealAmount', label: '封单额', numeric: true },
        { key: 'sealRatio', label: '封成比', numeric: true },
        { key: 'breakCount', label: '炸板', numeric: true },
        { key: 'amount', label: '成交额', numeric: true },
        { key: 'floatCap', label: '流通市值', numeric: true },
        { key: 'turnover', label: '换手', numeric: true },
        identity[1],
        { key: 'sectorTooltip', label: '涨停原因' },
      ];
    if (activePool.value === 'broken')
      return [
        identity[0],
        { key: 'pct', label: '涨幅', numeric: true },
        { key: 'firstTime', label: '封板时间' },
        { key: 'lastTime', label: '炸板时间' },
        { key: 'breakCount', label: '炸板次数', numeric: true },
        { key: 'amount', label: '成交额', numeric: true },
        { key: 'floatCap', label: '流通市值', numeric: true },
        { key: 'turnover', label: '换手', numeric: true },
        identity[1],
      ];
    return [
      identity[0],
      { key: 'pct', label: '跌幅', numeric: true },
      { key: 'lastTime', label: '跌停时间' },
      { key: 'sealAmount', label: '封单额', numeric: true },
      { key: 'sealRatio', label: '封成比', numeric: true },
      { key: 'amount', label: '成交额', numeric: true },
      { key: 'floatCap', label: '流通市值', numeric: true },
      { key: 'turnover', label: '换手', numeric: true },
      identity[1],
    ];
  });
  const sortedRows = computed(() => {
    const key = sortKey.value;
    if (!key) return rows.value;
    return rows.value.slice().sort((a, b) => {
      const left = sortValue(a, key);
      const right = sortValue(b, key);
      if (left == null) {
        if (right == null)
          return (
            (a.firstTime || '99:99:99').localeCompare(b.firstTime || '99:99:99') ||
            a.code.localeCompare(b.code)
          );
        return 1;
      }
      if (right == null) return -1;
      const result =
        typeof left === 'number' && typeof right === 'number'
          ? left - right
          : String(left).localeCompare(String(right), 'zh-CN');
      if (result) return result * (sortDirection.value === 'desc' ? -1 : 1);
      return 0;
    });
  });
  const pageCount = computed(() => Math.max(1, Math.ceil(sortedRows.value.length / stocksPerPage)));
  const activePage = computed(() => Math.min(currentPage.value, pageCount.value));
  const visibleRows = computed(() => {
    if (!isMobile.value) return sortedRows.value;
    const start = (activePage.value - 1) * stocksPerPage;
    return sortedRows.value.slice(start, start + stocksPerPage);
  });

  function poolCount(key: PoolKey) {
    return props.pools[key]?.length ?? '—';
  }
  function selectPool(key: PoolKey) {
    activePool.value = key;
    sortKey.value = null;
  }
  function toggleSector(sector: string) {
    chipSector.value = chipSector.value === sector ? '' : sector;
  }
  function sortBy(key: keyof LimitStock | 'name') {
    if (sortKey.value === key)
      sortDirection.value = sortDirection.value === 'desc' ? 'asc' : 'desc';
    else {
      sortKey.value = key;
      sortDirection.value = ['name', 'sector', 'firstTime', 'lastTime'].includes(key)
        ? 'asc'
        : 'desc';
    }
  }
  function sortValue(row: LimitStock, key: keyof LimitStock | 'name') {
    if (key === 'name') return row.name;
    if (activePool.value === 'up' && key === 'lastTime' && !row.breakCount) return row.firstTime;
    return row[key as keyof LimitStock];
  }
  function display(row: LimitStock, key: string) {
    const value = row[key as keyof LimitStock];
    if (activePool.value === 'up' && key === 'lastTime' && !row.breakCount)
      return row.firstTime || '—';
    if (value == null || value === '') return '—';
    if (activePool.value === 'broken' && key === 'firstTime') return String(value).slice(0, 5);
    if (['pct', 'limitPct', 'sealRatio', 'turnover'].includes(key))
      return `${Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}%`;
    if (['sealAmount', 'amount', 'floatCap'].includes(key)) return formatAmount(Number(value));
    if (key === 'boards') return row.days == null ? '—' : `${row.days}天${value}板`;
    if (key === 'streak') return value === 1 ? '首板' : `${value}连板`;
    return String(value);
  }
  function formatAmount(value: number) {
    if (!Number.isFinite(value)) return '—';
    if (value === 0) return '0';
    if (Math.abs(value) >= 1e8)
      return `${(value / 1e8).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}亿`;
    if (Math.abs(value) >= 1e4)
      return `${(value / 1e4).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}万`;
    return `${value.toLocaleString('zh-CN', { maximumFractionDigits: 0 })}元`;
  }
  function toneClass(row: LimitStock, key: string) {
    if (!['pct', 'limitPct'].includes(key) || row[key as keyof LimitStock] == null) return '';
    return Number(row[key as keyof LimitStock]) >= 0 ? 'up-tone' : 'down-tone';
  }
  watch(
    () => props.date,
    () => {
      chipSector.value = '';
      sortKey.value = null;
      currentPage.value = 1;
    },
  );
  watch([activePool, chipSector, sortKey, sortDirection], () => {
    currentPage.value = 1;
  });
  watch(pageCount, (count) => {
    currentPage.value = Math.min(currentPage.value, count);
  });
  onMounted(() => {
    mediaQuery = window.matchMedia('(max-width: 720px)');
    updateMobile = () => {
      isMobile.value = mediaQuery?.matches ?? false;
      currentPage.value = 1;
    };
    updateMobile();
    mediaQuery.addEventListener?.('change', updateMobile);
  });
  onBeforeUnmount(() => {
    if (mediaQuery && updateMobile) mediaQuery.removeEventListener?.('change', updateMobile);
  });
</script>

<style scoped>
  .pool-header,
  .sector-bar,
  .pagination {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .pool-header {
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
  }

  button {
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .pool-tabs span {
    margin-left: 4px;
    font-weight: 600;
  }

  .pool-tabs button[aria-pressed='true'] span {
    color: var(--strategy-accent);
  }

  .sector-bar {
    margin: 0 0 14px;
  }

  .filter-caption {
    margin-right: 5px;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .sector-chip,
  .pagination button {
    padding: 4px 9px;
    border-radius: 6px;
    background: var(--strategy-surface-2);
    font-size: 12px;
    line-height: 18px;
    white-space: nowrap;
  }

  .sector-count {
    margin-left: 3px;
    color: var(--strategy-text-3);
  }

  .sector-chip:hover,
  .pagination button:enabled:hover {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .sector-chip.active {
    background: var(--strategy-accent);
    color: white;
  }

  .active .sector-count {
    color: inherit;
  }

  .table-scroll {
    max-height: min(60vh, 610px);
    overflow: auto;
    border: 1px solid var(--board-line);
    border-radius: 9px;
    scrollbar-width: thin;
    scrollbar-color: var(--strategy-border) transparent;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    font-size: 13px;
  }

  th,
  td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--board-line);
    text-align: left;
    white-space: nowrap;
  }

  th {
    position: sticky;
    z-index: 2;
    top: 0;
    padding-block: 9px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
    font-weight: 500;
  }

  th:first-child,
  td:first-child {
    position: sticky;
    left: 0;
    padding-left: 14px;
    box-shadow: 1px 0 var(--board-line);
  }

  th:first-child {
    z-index: 3;
  }

  td:first-child {
    z-index: 1;
    background: var(--strategy-surface);
  }

  tbody tr:last-child td {
    border-bottom: 0;
  }

  tbody tr:hover td {
    background: var(--strategy-surface-2);
  }

  .numeric {
    text-align: right;
  }

  .sort-button,
  .stock-link {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .sort-mark {
    display: grid;
    gap: 2px;
  }

  .sort-mark::before,
  .sort-mark::after {
    content: '';
    width: 0;
    height: 0;
    color: #b3c0d0;
    border-inline: 3px solid transparent;
  }

  .sort-mark::before {
    border-bottom: 4px solid currentcolor;
  }

  .sort-mark::after {
    border-top: 4px solid currentcolor;
  }

  th[aria-sort='ascending'] .sort-mark::before,
  th[aria-sort='descending'] .sort-mark::after,
  th:not([aria-sort='none']),
  .sort-button:hover,
  .stock-link:hover strong,
  .sector-link {
    color: var(--strategy-accent);
  }

  .stock-link {
    align-items: baseline;
    gap: 8px;
  }

  .stock-link strong {
    color: var(--strategy-text-1);
    font-size: 13px;
    font-weight: 600;
  }

  .stock-link small {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .sector-link:hover {
    text-decoration: underline;
  }

  .streak {
    display: inline-block;
    padding: 1px 6px;
    border-radius: 4px;
    background: color-mix(in srgb, var(--strategy-up) 8%, transparent);
    color: var(--strategy-up);
    font-size: 12px;
    font-weight: 600;
  }

  tbody tr.is-highlighted td {
    background: var(--strategy-accent-soft);
  }

  .is-highlighted td:first-child,
  .is-sector-match td:first-child {
    box-shadow: inset 3px 0 var(--strategy-accent), 1px 0 var(--board-line);
  }

  .up-tone {
    color: var(--strategy-up);
  }

  .down-tone {
    color: var(--strategy-down);
  }

  .empty {
    margin: 0;
    padding: 26px 12px 10px;
    color: var(--strategy-text-3);
    font-size: 12px;
    text-align: center;
  }

  .pagination {
    justify-content: center;
    gap: 10px;
    margin-top: 10px;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .pagination button:disabled {
    opacity: 0.5;
    cursor: default;
  }

  @container board (max-width: 1250px) {
    th,
    td {
      padding-inline: 8px;
    }

    .stock-link {
      display: grid;
      gap: 0;
      text-align: left;
    }

    .stock-link small {
      font-size: 11px;
    }
  }

  @container board (max-width: 720px) {
    .sector-bar {
      display: grid;
      grid-auto-columns: max-content;
      grid-auto-flow: column;
      grid-template-rows: repeat(2, auto);
      padding-bottom: 4px;
      overflow-x: auto;
      scrollbar-width: thin;
    }

    .filter-caption {
      display: none;
    }

    .pool-tabs {
      width: 100%;
    }

    .pool-tabs button {
      flex: 1;
    }

    .table-scroll {
      max-height: none;
    }

    th:first-child,
    td:first-child {
      padding-left: 9px;
    }
  }

  .reason {
    display: block;
    max-width: 240px;
    overflow: hidden;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
