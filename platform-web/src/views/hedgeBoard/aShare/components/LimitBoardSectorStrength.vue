<template>
  <section class="sector-strength" aria-labelledby="sector-strength-title">
    <header class="sector-strength__header">
      <div class="panel-heading">
        <h2 id="sector-strength-title">板块强度</h2>
        <p class="sector-strength__subline"
          >{{ date }} · 东方财富 · {{ kindLabel }}
          <span v-if="activeView === 'daily' && today"> · 全市场 {{ today.count }} 个板块</span>
          <span
            v-else-if="activeView === 'matrix' && orderedDays.length && orderedDays.length < 10"
          >
            · 已归档 {{ orderedDays.length }} 个交易日</span
          >
          <span v-if="activeView === 'matrix' && latestDate && latestDate !== date">
            · 轮动截至 {{ latestDate }}</span
          ></p
        >
      </div>
      <div v-if="selected" class="sector-strength__selection" role="status">
        <span
          >{{ selected }} ·
          {{ matchedCount ? '关联 ' + matchedCount + ' 只' : '暂无匹配记录' }}</span
        >
        <button type="button" aria-label="清除板块选择" @click="emit('select', null)">清除</button>
      </div>
      <div class="segmented-control board-switch" role="group" aria-label="板块强度视图">
        <button
          v-for="view in views"
          :key="view.key"
          type="button"
          :class="{ 'is-active': activeView === view.key }"
          :aria-pressed="activeView === view.key"
          @click="activeView = view.key"
          >{{ view.label }}</button
        >
      </div>
    </header>
    <div class="sector-toolbar">
      <div class="sector-tabs" role="tablist" aria-label="板块分类">
        <button
          v-for="item in kinds"
          :key="item.key"
          type="button"
          role="tab"
          :aria-selected="kind === item.key"
          :class="{ 'is-active': kind === item.key }"
          @click="emit('kind', item.key)"
          >{{ item.label }}</button
        >
      </div>
      <div v-if="activeView === 'matrix'" class="sector-strength__controls">
        <div class="board-switch" role="group" aria-label="榜单范围">
          <button
            v-for="direction in directions"
            :key="direction.key"
            type="button"
            :class="{ 'is-active': matrixDirection === direction.key }"
            :aria-pressed="matrixDirection === direction.key"
            @click="setMatrixDirection(direction.key)"
            >{{ direction.label }}</button
          >
        </div>
        <div v-if="orderedDays.length > 1" class="board-switch" role="group" aria-label="日期方向">
          <button
            v-for="direction in dateDirections"
            :key="direction.key"
            type="button"
            :class="{ 'is-active': dateOrder === direction.key }"
            :aria-pressed="dateOrder === direction.key"
            @click="setDateOrder(direction.key)"
            >{{ direction.label }}</button
          >
        </div>
      </div>
    </div>
    <div
      v-if="!pending && activeView === 'matrix' && orderedDays.length > 1"
      class="repeat-strip"
      aria-label="反复上榜统计"
    >
      <article v-for="summary in summaries" :key="summary.key" class="repeat-group">
        <div class="repeat-group__meta">
          <strong>{{ summary.label }}</strong>
          <span
            >板块 {{ summary.boardCount }} · 反复上榜 {{ summary.repeatCount }} · 最高频
            {{ summary.maxCount }}天<span v-if="summary.topNames.length"
              >（{{ summary.topNames.join('、') }}）</span
            >
            · 最长连 {{ summary.maxStreak }}天 · {{ summary.mood }}</span
          >
        </div>
        <div class="repeat-tags">
          <button
            v-for="tag in summary.tags"
            :key="tag.name"
            type="button"
            :class="{ 'is-selected': selected === tag.name }"
            :title="`${tag.name} · 区间上榜 ${tag.count} 天 · 最长连 ${tag.streak} 天 · 最好第 ${
              tag.best ?? '—'
            } 名`"
            @click="toggleSelection(tag.name, selectionRow(tag.row))"
          >
            {{ tag.name }}
            <small
              >{{ tag.count }}日<span v-if="tag.streak >= 2"> 连{{ tag.streak }}</span></small
            >
          </button>
          <span v-if="!summary.tags.length" class="repeat-tags__empty">暂无反复上榜</span>
        </div>
      </article>
    </div>

    <div v-if="!pending && activeView === 'matrix'" class="matrix-wrap">
      <div v-if="orderedDays.length" class="matrix-stack">
        <div
          v-for="board in visibleBoards"
          :key="board.key"
          class="matrix-board"
          :class="'side-' + board.key"
        >
          <div class="matrix-board__heading"
            ><h3>{{ board.label }}</h3
            ><small>{{ board.hint }}</small></div
          >
          <div class="matrix-scroll" tabindex="0" :aria-label="board.label + '轮动'">
            <table class="matrix-table">
              <thead
                ><tr
                  ><th class="matrix-table__rank">排名</th
                  ><th
                    v-for="day in displayedDays"
                    :key="day.date"
                    :title="day.date"
                    :class="{ 'latest-session': day.date === latestDate }"
                    >{{ shortDate(day.date) }}</th
                  ></tr
                ></thead
              >
              <tbody>
                <tr v-for="row in board.rows" :key="`${board.key}-${row.rank}`">
                  <th class="matrix-table__rank" scope="row">{{ row.rank }}</th>
                  <td v-for="cell in row.cells" :key="`${board.key}-${row.rank}-${cell.date}`">
                    <button
                      v-if="cell.row"
                      type="button"
                      class="heat-cell"
                      :title="
                        cellTooltip(
                          cell.row,
                          cell.date,
                          board.key,
                          row.rank,
                          cell.count,
                          cell.streak,
                        )
                      "
                      :class="{
                        'is-selected': selected === cell.row.name,
                        'is-repeat': cell.count >= 2,
                        'is-streak': cell.streak >= 3,
                      }"
                      :style="heatStyle(board.key, row.rank)"
                      :aria-label="`${cell.row.name} ${cell.date} ${formatPct(cell.row.pct)}`"
                      @click="toggleSelection(cell.row.name, selectionRow(cell.row))"
                    >
                      <strong>{{ cell.row.name }}</strong
                      ><span :class="tone(cell.row.pct)">{{ formatPct(cell.row.pct, 1) }}</span
                      ><small v-if="cell.count >= 2">{{ cell.count }}</small>
                    </button>
                    <span v-else class="heat-cell heat-cell--empty">—</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <p v-else class="empty-state">暂无近十日板块强度数据</p>
    </div>

    <div
      v-else-if="!pending && today && (today.top.length || today.bottom.length)"
      class="daily-layout"
    >
      <article
        v-for="board in boards"
        :key="board.key"
        class="daily-board"
        :class="'side-' + board.key"
      >
        <div class="daily-board__heading">
          <div>
            <h3>{{ board.label }}</h3>
            <small>{{ board.hint }}</small>
          </div>
        </div>
        <div class="daily-table-wrap">
          <table class="daily-table">
            <thead
              ><tr
                ><th>排名</th><th class="is-left">板块</th><th>涨跌幅</th
                ><th class="is-left">领涨股</th><th>涨 / 总</th><th>涨停</th></tr
              ></thead
            >
            <tbody>
              <tr
                v-for="(row, index) in board.rows"
                :key="`${board.key}-${row.code || row.name}`"
                :class="{ 'is-selected': selected === row.name }"
                tabindex="0"
                @click="toggleSelection(row.name, row)"
                @keydown.enter.prevent="toggleSelection(row.name, row)"
                @keydown.space.prevent="toggleSelection(row.name, row)"
              >
                <td>{{ index + 1 }}</td>
                <td class="is-left"
                  ><button
                    type="button"
                    class="sector-link"
                    :title="row.name"
                    :class="{ 'is-selected': selected === row.name }"
                    @click.stop="toggleSelection(row.name, row)"
                    >{{ row.name }}</button
                  ><small v-if="board.key === 'up' && (row.hot ?? 0) > 1"
                    >近5日 {{ row.hot }} 次</small
                  ></td
                >
                <td :class="tone(row.pct)">{{ formatPct(row.pct) }}</td>
                <td class="is-left"
                  ><strong>{{ row.leader || '—' }}</strong
                  ><small v-if="row.leaderPct != null" :class="tone(row.leaderPct)">{{
                    formatPct(row.leaderPct)
                  }}</small></td
                >
                <td
                  >{{ formatCount(row.upCount)
                  }}<template v-if="row.total != null">
                    / {{ formatCount(row.total) }}</template
                  ></td
                >
                <td>{{ formatCount(row.limitUp) }}</td>
              </tr>
              <tr v-if="!board.rows.length"><td colspan="6" class="empty-cell">暂无数据</td></tr>
            </tbody>
          </table>
        </div>
      </article>
    </div>
    <p v-else-if="!pending && activeView === 'daily'" class="empty-state"
      >当日暂无{{ kindLabel }}榜单</p
    >
  </section>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';
  import type { SectorDay, SectorKind, SectorRow, SectorToday } from './limitBoardTypes';

  const props = defineProps<{
    days: SectorDay[];
    today: SectorToday | null;
    pending: boolean;
    date: string;
    selected: string | null;
    kind: SectorKind;
    matchedCount?: number | null;
  }>();
  const emit = defineEmits<{
    select: [sector: string | null, row?: SectorRow];
    kind: [kind: SectorKind];
  }>();
  type ViewKey = 'matrix' | 'daily';
  type DirectionKey = 'both' | 'up' | 'down';
  type DateOrder = 'latest-left' | 'latest-right';
  const activeView = ref<ViewKey>('matrix');
  const matrixDirection = ref<DirectionKey>('both');
  const directionKey = 'a-share-limit-board-matrix-direction';
  function initialDateOrder(): DateOrder {
    try {
      return localStorage.getItem(directionKey) === 'latest-right' ? 'latest-right' : 'latest-left';
    } catch {
      return 'latest-left';
    }
  }
  const dateOrder = ref<DateOrder>(initialDateOrder());
  const views: { key: ViewKey; label: string }[] = [
    { key: 'matrix', label: '10日轮动' },
    { key: 'daily', label: '当日榜单' },
  ];
  const directions: { key: DirectionKey; label: string }[] = [
    { key: 'both', label: '双榜' },
    { key: 'up', label: '仅涨幅' },
    { key: 'down', label: '仅跌幅' },
  ];
  const dateDirections: { key: DateOrder; label: string }[] = [
    { key: 'latest-left', label: '最新在左' },
    { key: 'latest-right', label: '最新在右' },
  ];
  const kinds: { key: SectorKind; label: string }[] = [
    { key: 'industry', label: '行业板块' },
    { key: 'concept', label: '概念题材' },
    { key: 'region', label: '地区板块' },
  ];
  const kindLabel = computed(() => kinds.find((item) => item.key === props.kind)?.label || '板块');
  const orderedDays = computed(() =>
    [...props.days].sort((a, b) => (a.date < b.date ? 1 : -1)).slice(0, 10),
  );
  const latestDate = computed(() => orderedDays.value[0]?.date || '');
  const daily = computed<SectorToday | null>(() => props.today || null);
  const displayedDays = computed(() =>
    dateOrder.value === 'latest-left' ? orderedDays.value : [...orderedDays.value].reverse(),
  );
  const matrixBoards = computed(() => ({ up: buildMatrix('up'), down: buildMatrix('down') }));
  const visibleBoards = computed(() => {
    const all = [matrixBoards.value.up, matrixBoards.value.down];
    return matrixDirection.value === 'up'
      ? all.slice(0, 1)
      : matrixDirection.value === 'down'
      ? all.slice(1)
      : all;
  });
  const summaries = computed(() => [
    matrixDirection.value === 'down'
      ? matrixBoards.value.down.summary
      : matrixBoards.value.up.summary,
  ]);
  const boards = computed(() => {
    const up = daily.value?.top || [];
    const down = daily.value?.bottom || [];
    return [
      { key: 'up', label: '涨幅榜', hint: '板块指数涨幅前十', rows: up, count: daily.value?.count },
      {
        key: 'down',
        label: '跌幅榜',
        hint: '按小跌幅 → 大跌幅',
        rows: down,
        count: daily.value?.count,
      },
    ];
  });

  function buildMatrix(direction: 'up' | 'down') {
    const byName = new Map<
      string,
      { row: SectorRow; dates: Set<string>; best: number; codes?: string[] }
    >();
    // The source uses chronological insertion order to break otherwise identical ties.
    for (const day of props.days) {
      const side = direction === 'up' ? day.top : [...day.bottom].reverse();
      side.forEach((row, index) => {
        const rank = row.rank ?? index + 1;
        let entry = byName.get(row.name);
        if (!entry) {
          entry = { row, dates: new Set(), best: rank };
          byName.set(row.name, entry);
        }
        entry.row = row;
        entry.dates.add(day.date);
        entry.best = Math.min(entry.best, rank);
        if (!entry.codes && row.codes?.length) entry.codes = row.codes;
      });
    }
    const stats = Array.from(byName, ([name, item]) => ({
      name,
      row: item.row,
      count: item.dates.size,
      streak: longestStreak(item.dates),
      best: item.best,
    }));
    const byStockSector = new Map(stats.map((s) => [s.name, s]));
    const rows = Array.from({ length: 10 }, (_, index) => ({
      rank: index + 1,
      cells: displayedDays.value.map((day) => {
        const row = sourceRows(day, direction)[index];
        const stat = row && byStockSector.get(row.name);
        return { date: day.date, row, count: stat?.count ?? 0, streak: stat?.streak ?? 0 };
      }),
    }));
    const repeated = stats
      .filter((item) => item.count >= 2)
      .sort((a, b) => b.count - a.count || b.streak - a.streak || a.best - b.best);
    const maxCount = Math.max(0, ...stats.map((item) => item.count));
    const maxStreak = Math.max(0, ...stats.map((item) => item.streak));
    return {
      key: direction,
      label: direction === 'up' ? '涨幅榜' : '跌幅榜',
      hint: direction === 'up' ? '由强到弱' : '由小跌幅到大跌幅',
      rows,
      byName,
      summary: {
        key: direction,
        label: direction === 'up' ? '涨幅榜 · 反复上榜' : '跌幅榜 · 反复上榜',
        boardCount: stats.length,
        repeatCount: repeated.length,
        maxCount,
        topNames: stats
          .filter((s) => s.count === maxCount)
          .slice(0, 3)
          .map((s) => s.name),
        maxStreak,
        mood: maxStreak >= 3 ? '主线持续' : maxStreak === 2 ? '略有延续' : '快速轮动',
        tags: repeated.slice(0, 8),
      },
    };
  }

  function numeric(value: number | string | null | undefined) {
    if (value == null || value === '') return null;
    const result = Number(value);
    return Number.isFinite(result) ? result : null;
  }
  function sourceRows(day: SectorDay, direction: 'up' | 'down') {
    return direction === 'up' ? day.top : day.bottom;
  }
  function formatPct(value: number | string | null | undefined, decimals = 2) {
    const result = numeric(value);
    return result == null ? '—' : `${result > 0 ? '+' : ''}${result.toFixed(decimals)}%`;
  }
  function formatCount(value: number | string | null | undefined) {
    const result = numeric(value);
    return result == null ? '—' : Math.round(result).toLocaleString('zh-CN');
  }
  function shortDate(value: string) {
    return (
      value.slice(5) +
      ' ' +
      new Intl.DateTimeFormat('zh-CN', { weekday: 'short', timeZone: 'Asia/Shanghai' }).format(
        new Date(value),
      )
    );
  }
  function tone(value: number | string | null | undefined) {
    const result = numeric(value);
    return result == null ? '' : result >= 0 ? 'is-up' : 'is-down';
  }
  function heatStyle(direction: 'up' | 'down', rank: number) {
    const strength = direction === 'up' ? 11 - rank : rank;
    return { '--heat': 2 + strength * 1.45 + '%' };
  }
  function longestStreak(cells: Set<string>) {
    let best = 0;
    let current = 0;
    for (const day of orderedDays.value) {
      if (cells.has(day.date)) current += 1;
      else current = 0;
      best = Math.max(best, current);
    }
    return best;
  }
  function selectionRow(row: SectorRow) {
    if (row.codes?.length) return row;
    const side = matrixDirection.value === 'down' ? 'down' : 'up';
    const codes = matrixBoards.value[side].byName.get(row.name)?.codes;
    return codes?.length ? { ...row, codes } : row;
  }
  function cellTooltip(
    row: SectorRow,
    day: string,
    side: 'up' | 'down',
    rank: number,
    count: number,
    streak: number,
  ) {
    return [
      row.name,
      day,
      side === 'up' ? `涨幅第 ${rank} 名` : `跌幅序第 ${rank} 位`,
      formatPct(row.pct),
      row.leader && `领涨 ${row.leader}`,
      `区间上榜 ${count} 天 / 最长连 ${streak} 天`,
    ]
      .filter(Boolean)
      .join(' · ');
  }
  function setMatrixDirection(next: DirectionKey) {
    if (matrixDirection.value === next) return;
    matrixDirection.value = next;
    emit('select', null);
  }
  function setDateOrder(next: DateOrder) {
    dateOrder.value = next;
    try {
      localStorage.setItem(directionKey, next);
    } catch {
      // Storage is optional in embedded/private browser contexts.
    }
  }
  function toggleSelection(name: string, row?: SectorRow) {
    emit('select', props.selected === name ? null : name, row);
  }
</script>

<style scoped>
  .sector-strength__header,
  .sector-toolbar,
  .sector-strength__selection,
  .repeat-group__meta,
  .sector-strength__controls,
  .sector-tabs,
  .repeat-tags,
  .daily-board__heading > div,
  .matrix-board__heading {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .sector-strength__header,
  .sector-toolbar,
  .sector-strength__selection {
    flex-wrap: wrap;
    justify-content: space-between;
  }

  .sector-strength__subline,
  h3 {
    margin: 0;
  }

  button {
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .sector-strength__selection {
    margin-left: auto;
    padding: 7px 12px;
    border-radius: 6px;
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
    font-size: 13px;
    font-weight: 600;
  }

  .sector-strength__selection button {
    font-size: 12px;
    font-weight: 500;
  }

  .sector-toolbar {
    margin: 10px 0 14px;
    border-bottom: 1px solid var(--board-line);
  }

  .sector-strength__controls {
    padding-bottom: 6px;
  }

  .sector-tabs {
    align-self: stretch;
    gap: 20px;
  }

  .sector-tabs button {
    position: relative;
    padding: 10px 2px;
    color: var(--strategy-text-2);
    font-size: 14px;
    white-space: nowrap;
  }

  .sector-tabs button:hover,
  .sector-tabs button.is-active {
    color: var(--strategy-accent);
  }

  .sector-tabs button.is-active {
    box-shadow: inset 0 -2px var(--strategy-accent);
    font-weight: 600;
  }

  .repeat-strip {
    margin-bottom: 16px;
  }

  .repeat-group__meta {
    flex-wrap: wrap;
    gap: 4px 16px;
    margin-bottom: 8px;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .repeat-group__meta strong {
    color: var(--strategy-text-1);
    font-size: 13px;
  }

  .repeat-tags {
    padding-bottom: 2px;
    overflow-x: auto;
    gap: 6px;
    scrollbar-width: thin;
  }

  .repeat-tags button {
    flex: 0 0 auto;
    padding: 5px 9px;
    border-radius: 6px;
    background: var(--strategy-surface-2);
    font-size: 12px;
    font-weight: 600;
    line-height: 18px;
  }

  .repeat-tags button.is-selected,
  .repeat-tags button:hover {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .repeat-tags small,
  .repeat-tags__empty {
    margin-left: 4px;
    color: var(--strategy-text-3);
    font-size: 12px;
    font-weight: 400;
  }

  .repeat-tags small span {
    margin-left: 3px;
    color: #98601a;
    font-weight: 600;
  }

  .side-up {
    --side: var(--strategy-up);
  }

  .side-down {
    --side: var(--strategy-down);
  }

  .matrix-stack,
  .daily-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 18px;
  }

  .matrix-board__heading,
  .daily-board__heading {
    margin-bottom: 8px;
  }

  h3 {
    display: flex;
    align-items: center;
    gap: 7px;
    color: var(--strategy-text-1);
    font-size: 15px;
    font-weight: 650;
  }

  h3::before {
    content: '';
    width: 3px;
    height: 14px;
    border-radius: 2px;
    background: var(--side);
  }

  .matrix-board__heading small,
  .daily-board__heading small {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .matrix-scroll,
  .daily-table-wrap {
    overflow-x: auto;
    scrollbar-width: thin;
  }

  table {
    width: 100%;
    border-spacing: 0;
    border-collapse: separate;
    font-size: 13px;
    text-align: center;
    white-space: nowrap;
  }

  thead th {
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
    font-weight: 500;
    text-align: center;
  }

  .matrix-table {
    min-width: 1070px;
    table-layout: fixed;
    border-spacing: 3px;
  }

  .matrix-table th {
    padding-block: 5px;
    border-radius: 5px;
  }

  .matrix-table td {
    padding: 0;
  }

  .matrix-table__rank {
    position: sticky;
    z-index: 1;
    left: 0;
    width: 34px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
    font-weight: 500;
  }

  .matrix-table th.latest-session {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
    font-weight: 650;
  }

  .heat-cell {
    display: grid;
    grid-template-columns: 1fr auto;
    align-items: center;
    width: 100%;
    min-width: 0;
    height: 45px;
    padding: 4px 8px;
    border-radius: 5px;
    background: color-mix(in srgb, var(--side) var(--heat), var(--strategy-surface));
    color: var(--strategy-text-1);
    line-height: 1.35;
    text-align: left;
  }

  .heat-cell strong {
    grid-column: 1 / -1;
    min-width: 0;
    overflow: hidden;
    font-size: 13px;
    font-weight: 600;
    text-overflow: ellipsis;
  }

  .heat-cell span {
    font-size: 12px;
  }

  .heat-cell small {
    min-width: 16px;
    padding: 0 3px;
    border-radius: 4px;
    background: rgb(255 255 255 / 78%);
    color: var(--strategy-text-2);
    font-size: 11px;
    font-weight: 600;
    line-height: 15px;
    text-align: center;
  }

  .heat-cell.is-streak small {
    background: #fbe4b4;
    color: #7d500f;
  }

  .heat-cell.is-repeat {
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--side) 19%, transparent);
  }

  .heat-cell.is-streak {
    box-shadow: inset 0 0 0 1px #d7a356;
  }

  .heat-cell:hover,
  .heat-cell.is-selected {
    box-shadow: inset 0 0 0 1.5px var(--strategy-accent);
  }

  .heat-cell.is-selected {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .heat-cell--empty {
    display: grid;
    place-items: center;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-4);
  }

  .daily-layout {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .daily-table-wrap {
    border: 1px solid var(--board-line);
    border-radius: 9px;
  }

  .daily-table td,
  .daily-table th {
    padding: 7px;
    border-bottom: 1px solid var(--board-line);
  }

  .daily-table tbody tr:last-child td {
    border: 0;
  }

  .daily-table td:first-child {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .daily-table tr:nth-child(-n + 3) td:first-child {
    color: var(--side);
    font-weight: 650;
  }

  .daily-table tbody tr {
    cursor: pointer;
  }

  .daily-table tbody tr:hover {
    background: var(--strategy-surface-2);
  }

  .daily-table tbody tr.is-selected {
    background: var(--strategy-accent-soft);
  }

  .sector-link,
  .daily-table strong {
    color: var(--strategy-text-1);
    font-weight: 600;
  }

  .sector-link:hover,
  .sector-link.is-selected {
    color: var(--strategy-accent);
  }

  .daily-table small {
    display: block;
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .is-left {
    text-align: left;
  }

  .is-up,
  .daily-table .is-up {
    color: var(--strategy-up);
    font-weight: 600;
  }

  .is-down,
  .daily-table .is-down {
    color: var(--strategy-down);
    font-weight: 600;
  }

  .empty-state,
  .empty-cell {
    padding: 24px;
    color: var(--strategy-text-3);
    text-align: center;
  }

  @container board (max-width: 1020px) {
    .daily-layout {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @container board (max-width: 720px) {
    .sector-strength__selection {
      order: 1;
      width: 100%;
    }

    .sector-toolbar {
      border-bottom: 0;
    }

    .sector-tabs {
      justify-content: space-between;
      width: 100%;
      border-bottom: 1px solid var(--board-line);
      gap: 4px;
    }

    .sector-tabs button {
      font-size: 13px;
    }

    .sector-strength__controls {
      flex-wrap: wrap;
      padding-bottom: 0;
      gap: 6px;
    }

    .sector-strength__subline {
      flex-basis: 100%;
      font-size: 11px;
    }

    .sector-strength__subline span {
      white-space: nowrap;
    }

    .sector-strength__header .panel-heading {
      flex: 1;
      min-width: 125px;
    }

    .daily-table tr > :nth-child(2) {
      position: sticky;
      left: 0;
      max-width: 125px;
      background: var(--strategy-surface);
    }

    .daily-table .sector-link {
      max-width: 110px;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .daily-table th:nth-child(2) {
      background: var(--strategy-surface-2);
    }

    .daily-table .is-selected td:nth-child(2) {
      background: var(--strategy-accent-soft);
    }
  }
</style>
