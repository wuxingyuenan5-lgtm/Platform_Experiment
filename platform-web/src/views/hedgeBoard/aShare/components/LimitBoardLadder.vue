<template>
  <section class="ladder" aria-label="涨停雁阵图">
    <header class="ladder-heading">
      <div class="panel-heading">
        <h3>涨停雁阵图</h3>
        <p v-if="previousDate"
          >{{ previousDate }} 梯队 <span aria-hidden="true">→</span> {{ date }} 晋级</p
        >
      </div>
      <div class="legend" aria-label="上市板块">
        <span v-for="item in bands" :key="item.limit" :class="'band-' + item.limit">{{
          item.label
        }}</span>
      </div>
      <div class="switch board-switch" role="group" aria-label="雁阵图范围">
        <button type="button" :aria-pressed="!onlyUp" @click="setOnlyUp(false)">全部</button>
        <button type="button" :aria-pressed="onlyUp" @click="setOnlyUp(true)">仅涨停</button>
      </div>
    </header>
    <p v-if="!visibleGroups.length" class="empty" role="status">{{
      onlyUp && groups.length ? '该日没有封板个股' : '该日暂无梯队明细'
    }}</p>
    <article v-for="group in visibleGroups" :key="group.level" class="level">
      <div class="level-head">
        <h4>{{ group.label }}</h4>
        <span v-if="group.rate != null" class="level-meter" aria-hidden="true">
          <i :style="{ width: group.rate + '%' }"></i>
        </span>
        <b>{{ group.rate == null ? '—' : group.rate.toFixed(0) + '%' }}</b>
        <span
          >{{ group.level === 0 ? '封板' : '晋级' }} {{ group.promoted ?? '—' }} /
          {{ group.total ?? '—' }} 只</span
        >
        <span v-if="!onlyUp && group.total != null && group.total !== group.stocks.length"
          >组内 {{ group.stocks.length }} 只</span
        >
      </div>
      <div class="stock-grid">
        <div
          v-for="s in group.stocks"
          :key="s.code"
          class="stock"
          :class="['band-' + boardClass(s.code), { highlighted: highlightedCodes.has(s.code) }]"
        >
          <button
            class="name"
            type="button"
            :title="s.name + ' ' + s.code"
            @click="emit('stock', s)"
            >{{ s.name }}</button
          >
          <span
            class="tag"
            :class="{
              sealed: groupStatus(s) === 'promoted',
              broken: ['first_broken', 'broken'].includes(groupStatus(s)),
              'limit-down': groupStatus(s) === 'limit_down',
            }"
            >{{ statusLabel(s) }}</span
          >
          <strong :class="{ pos: (s.pct ?? 0) > 0, neg: (s.pct ?? 0) < 0 }">{{
            percent(s.pct)
          }}</strong>
          <button
            v-if="s.sector"
            type="button"
            class="sector"
            :title="s.sector"
            @click="emit('sector', s.sector)"
            >{{ s.sector }}</button
          >
          <small v-if="s.days != null && s.boards != null && s.days > s.boards && s.boards > 1"
            >{{ s.days }}天{{ s.boards }}板</small
          >
        </div>
      </div>
    </article>
  </section>
</template>
<script setup lang="ts">
  import { computed, ref } from 'vue';
  import type { LimitGroup, LimitStock } from './limitBoardTypes';

  const props = defineProps<{
    date: string;
    previousDate: string | null;
    groups: LimitGroup[];
    sealed: ReadonlySet<string>;
    highlightedCodes: ReadonlySet<string>;
  }>();
  const emit = defineEmits<{ stock: [stock: LimitStock]; sector: [name: string] }>();
  const onlyUp = ref(loadOnlyUp());
  function boardClass(code: string) {
    if (/^(4|8|92)/.test(code)) return 30;
    return /^(30|68)/.test(code) ? 20 : 10;
  }
  const bands = [
    { limit: 10, label: '主板' },
    { limit: 20, label: '创业／科创' },
    { limit: 30, label: '北交' },
  ];
  const groupStatusOrder: Record<string, number> = {
    promoted: 0,
    broken: 1,
    first_broken: 1,
    failed: 2,
    limit_down: 3,
  };
  const visibleGroups = computed(() =>
    props.groups
      .map((g) => ({
        ...g,
        stocks: g.stocks
          .filter(
            (s) =>
              !onlyUp.value ||
              groupStatus(s) === 'promoted' ||
              (s.groupStatus == null && props.sealed.has(s.code)),
          )
          .slice()
          .sort((a, b) => {
            const status =
              (groupStatusOrder[groupStatus(a)] ?? 9) - (groupStatusOrder[groupStatus(b)] ?? 9);
            return (
              status ||
              (a.firstTime || '99:99:99').localeCompare(b.firstTime || '99:99:99') ||
              a.code.localeCompare(b.code)
            );
          }),
      }))
      .filter((g) => g.stocks.length),
  );
  function percent(value: number | null) {
    return value == null ? '—' : (value > 0 ? '+' : '') + value.toFixed(2) + '%';
  }
  function loadOnlyUp() {
    try {
      return window.localStorage.getItem('limitBoard.onlyUp') === '1';
    } catch {
      return false;
    }
  }
  function setOnlyUp(value: boolean) {
    onlyUp.value = value;
    try {
      window.localStorage.setItem('limitBoard.onlyUp', value ? '1' : '0');
    } catch {
      // Private browsing may deny local storage; the current selection still works.
    }
  }
  function groupStatus(stock: LimitStock) {
    return stock.groupStatus || (props.sealed.has(stock.code) ? 'promoted' : 'broken');
  }
  function statusLabel(stock: LimitStock) {
    const status = groupStatus(stock);
    return (
      stock.status ||
      (
        {
          promoted: '封板',
          failed: '断板',
          first_broken: '首板炸板',
          broken: '炸板',
          limit_down: '跌停',
        } as Record<string, string>
      )[status] ||
      '—'
    );
  }
</script>
<style scoped>
  .ladder-heading,
  .level-head,
  .legend {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
  }

  .ladder-heading {
    justify-content: space-between;
    margin-bottom: 14px;
  }

  .legend {
    margin-left: auto;
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .legend span {
    padding-left: 6px;
    border-left: 3px solid var(--band);
  }

  .band-5 {
    --band: #9ba5b2;
  }

  .band-10 {
    --band: #89a8d3;
  }

  .band-20 {
    --band: #a487cc;
  }

  .band-30 {
    --band: #d5a45c;
  }

  h4,
  p {
    margin: 0;
  }

  .level + .level {
    margin-top: 16px;
  }

  .level-head {
    gap: 10px;
    margin-bottom: 7px;
    padding: 6px 10px;
    border-radius: 6px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .level-head h4 {
    min-width: 42px;
    color: var(--strategy-text-1);
    font-size: 14px;
    font-weight: 650;
  }

  .level-head b {
    color: var(--strategy-accent);
    font-size: 13px;
  }

  .level-meter {
    width: 76px;
    height: 5px;
    overflow: hidden;
    border-radius: 4px;
    background: var(--strategy-border);
  }

  .level-meter i {
    display: block;
    max-width: 100%;
    height: 100%;
    border-radius: inherit;
    background: var(--strategy-accent);
  }

  .stock-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 290px), 1fr));
    gap: 5px 12px;
  }

  .stock {
    display: grid;
    grid-template-columns: 4.7em auto 4.3em minmax(0, 1fr) auto;
    align-items: center;
    min-width: 0;
    min-height: 33px;
    padding: 4px 7px;
    border-left: 3px solid var(--band, var(--strategy-border));
    border-radius: 4px;
    background: color-mix(in srgb, var(--band) 6%, var(--strategy-surface));
    font-size: 13px;
    gap: 5px;
  }

  .stock:hover {
    background: var(--strategy-surface-2);
  }

  .stock.highlighted {
    outline: 1px solid var(--strategy-accent);
    background: var(--strategy-accent-soft);
  }

  .name,
  .sector {
    min-width: 0;
    padding: 0;
    overflow: hidden;
    border: 0;
    background: transparent;
    font: inherit;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;
    cursor: pointer;
  }

  .name {
    color: var(--strategy-text-1);
    font-weight: 600;
  }

  .sector {
    color: var(--strategy-accent);
    font-size: 12px;
  }

  .name:hover,
  .sector:hover {
    text-decoration: underline;
  }

  .tag,
  small {
    padding: 1px 4px;
    border-radius: 4px;
    font-size: 11px;
    white-space: nowrap;
  }

  .tag {
    min-width: 37px;
    background: var(--board-line);
    color: var(--strategy-text-3);
    text-align: center;
  }

  .sealed {
    background: #fcecea;
    color: #ab413b;
  }

  .broken {
    background: #fff2d6;
    color: #895c0d;
  }

  .limit-down {
    background: #dcf5eb;
    color: #117357;
  }

  .stock strong {
    padding-right: 3px;
    font-size: 12px;
    font-weight: 600;
    text-align: right;
    white-space: nowrap;
  }

  .pos {
    color: var(--strategy-up);
  }

  .neg {
    color: var(--strategy-down);
  }

  small {
    background: #f1edf7;
    color: #705198;
  }

  .empty {
    margin: 20px 0 6px;
    color: var(--strategy-text-3);
    font-size: 13px;
  }

  @container board (max-width: 840px) {
    .legend {
      order: 1;
      width: 100%;
    }
  }

  @container board (max-width: 530px) {
    .ladder-heading {
      gap: 8px;
    }

    .panel-heading {
      flex: 1;
    }

    .panel-heading p {
      flex-basis: 100%;
      font-size: 11px;
    }

    .level-meter {
      width: 52px;
    }

    .stock {
      font-size: 12px;
      gap: 4px;
    }
  }
</style>
