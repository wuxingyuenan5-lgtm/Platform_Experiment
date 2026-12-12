<template>
  <section class="limit-pools" aria-label="涨跌停股票池">
    <header class="pool-header">
      <div>
        <h3>涨跌停股票池</h3>
        <p class="as-of"
          >{{ date || '暂无日期' }} · {{ activeLabel }}
          {{ activeRows === null ? '—' : rows.length }} 只</p
        >
        <button
          v-if="chipSector"
          class="sector-chip active"
          type="button"
          :aria-label="'清除' + chipSector + '筛选'"
          @click="chipSector = ''"
          >{{ chipSector }} ×</button
        >
      </div>
      <nav class="pool-tabs" aria-label="股票池">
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
            >
              <button type="button" class="sort-button" @click="sortBy(column.key)">
                {{ column.label }}
                <span v-if="sortKey === column.key" aria-hidden="true">{{
                  sortDirection === 'desc' ? '↓' : '↑'
                }}</span>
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
    <p v-else class="empty" role="status">{{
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
  const activeLabel = computed(
    () => poolOptions.find((pool) => pool.key === activePool.value)!.label,
  );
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
  .limit-pools {
    min-width: 0;
    padding: 18px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card, 14px);
    background: var(--strategy-surface);
    color: var(--strategy-text-2);
  }

  .pool-header,
  .pool-tabs,
  .sector-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .pool-header {
    justify-content: space-between;
    gap: 16px;
  }

  h3 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 15px;
    font-weight: 600;
  }

  .as-of {
    margin: 5px 0 0;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  button {
    min-height: 30px;
    padding: 5px 10px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-control, 8px);
    background: var(--strategy-surface);
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  button:focus-visible,
  .table-scroll:focus-visible {
    outline: 2px solid var(--strategy-accent);
    outline-offset: 2px;
  }

  .pool-tabs button[aria-pressed='true'],
  .sector-chip.active {
    border-color: var(--strategy-accent-strong, var(--strategy-accent));
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent-strong, var(--strategy-accent));
  }

  .pool-tabs span {
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .sector-count {
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .sector-bar {
    margin: 14px 0 10px;
  }

  .filter-caption {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .sector-chip {
    min-height: 26px;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 12px;
  }

  .table-scroll {
    max-height: 620px;
    overflow: auto;
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
  }

  table {
    width: 100%;
    min-width: 1040px;
    border-spacing: 0;
    border-collapse: separate;
    font-size: 12px;
  }

  th,
  td {
    padding: 9px 11px;
    border-bottom: 1px solid var(--strategy-border);
    text-align: left;
    white-space: nowrap;
  }

  th {
    position: sticky;
    z-index: 1;
    top: 0;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-weight: 500;
  }

  tbody tr:last-child td {
    border-bottom: 0;
  }

  tbody tr:hover td {
    background: var(--strategy-surface-2);
  }

  .numeric {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }

  .sort-button {
    min-height: 0;
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font-size: inherit;
  }

  .stock-link,
  .sector-link {
    min-height: 0;
    padding: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
    color: inherit;
    text-align: left;
  }

  .stock-link:hover strong,
  .sector-link:hover {
    color: var(--strategy-accent-strong, var(--strategy-accent));
  }

  .is-highlighted td {
    background: color-mix(in srgb, var(--strategy-accent-soft) 62%, transparent);
  }

  .is-sector-match td {
    box-shadow: inset 2px 0 0 var(--strategy-accent);
  }

  td strong {
    display: block;
    color: var(--strategy-text-1);
    font-weight: 600;
  }

  td small {
    display: block;
    margin-top: 2px;
    color: var(--strategy-text-4);
    font-size: 11px;
  }

  .up-tone {
    color: var(--strategy-up, #ef4444);
  }

  .down-tone {
    color: var(--strategy-down, #10b981);
  }

  .empty {
    margin: 0;
    padding: 26px 12px 10px;
    color: var(--strategy-text-3);
    font-size: 12px;
    text-align: center;
  }

  .pagination {
    display: flex;
    align-items: center;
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

  @media (max-width: 640px) {
    .limit-pools {
      padding: 12px;
    }

    .pool-header {
      align-items: flex-start;
    }
  }
</style>
