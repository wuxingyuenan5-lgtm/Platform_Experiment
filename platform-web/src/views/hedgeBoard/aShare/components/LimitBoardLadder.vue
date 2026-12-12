<template>
  <section class="ladder" aria-label="涨停雁阵图">
    <header class="ladder-heading">
      <div>
        <h3>涨停雁阵图</h3>
        <p v-if="previousDate"
          >{{ previousDate }} 梯队 <span aria-hidden="true">→</span> {{ date }} 晋级</p
        >
      </div>
      <div class="switch" role="group" aria-label="雁阵图范围">
        <button type="button" :aria-pressed="!onlyUp" @click="setOnlyUp(false)">全部</button>
        <button type="button" :aria-pressed="onlyUp" @click="setOnlyUp(true)">仅涨停</button>
      </div>
    </header>
    <div class="legend" aria-label="涨跌幅限制">
      <span v-for="item in bands" :key="item.limit" :class="'band-' + item.limit"
        >{{ item.label }} {{ item.limit }}%</span
      >
    </div>
    <p v-if="!visibleGroups.length" class="empty" role="status">{{
      onlyUp && groups.length ? '该日没有封板个股' : '该日暂无梯队明细'
    }}</p>
    <article v-for="group in visibleGroups" :key="group.level" class="level">
      <div class="level-head">
        <h4>{{ group.label }}</h4>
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
          :class="['band-' + s.limitPct, { highlighted: highlightedCodes.has(s.code) }]"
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
              broken: ['failed', 'first_broken', 'broken'].includes(groupStatus(s)),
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
            :title="s.sectorTooltip || s.sector"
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
      return window.localStorage.getItem('kanpanbao_geeseonly') === '1';
    } catch {
      return false;
    }
  }
  function setOnlyUp(value: boolean) {
    onlyUp.value = value;
    try {
      window.localStorage.setItem('kanpanbao_geeseonly', value ? '1' : '0');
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
  .ladder {
    padding: 16px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
  }

  .ladder-heading,
  .level-head,
  .legend {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }

  .ladder-heading {
    justify-content: space-between;
  }

  h3,
  h4,
  p {
    margin: 0;
  }

  h3 {
    color: var(--strategy-text-1);
    font-size: 17px;
  }

  p,
  .legend,
  .level-head span {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .switch {
    display: inline-flex;
    padding: 3px;
    border-radius: 8px;
    background: var(--strategy-surface-2);
  }

  button {
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  button:focus-visible {
    outline: 2px solid var(--strategy-accent);
    outline-offset: 1px;
  }

  .switch button {
    padding: 4px 12px;
    border-radius: 5px;
    font-size: 12px;
  }

  .switch button[aria-pressed='true'] {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
    font-weight: 600;
  }

  .legend {
    margin: 12px 0 8px;
  }

  .legend span {
    padding-left: 6px;
    border-left: 3px solid var(--band);
  }

  .band-5 {
    --band: #9ba5b2;
  }

  .band-10 {
    --band: #829fca;
  }

  .band-20 {
    --band: #a38bc6;
  }

  .band-30 {
    --band: #c69f68;
  }

  .level + .level {
    margin-top: 14px;
  }

  .level-head {
    padding: 7px 10px;
    border-radius: 6px;
    background: var(--strategy-surface-2);
  }

  .level-head h4 {
    color: var(--strategy-text-1);
    font-size: 14px;
    font-weight: 650;
  }

  .level-head b {
    color: var(--strategy-accent);
    font-size: 13px;
  }

  .stock-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 258px), 1fr));
    gap: 5px 10px;
    margin-top: 6px;
  }

  .stock {
    display: flex;
    align-items: center;
    min-width: 0;
    padding: 4px 6px;
    border-left: 3px solid var(--band, var(--strategy-border));
    box-shadow: inset 0 -1px var(--strategy-border);
    font-size: 12px;
    gap: 6px;
  }

  .stock.highlighted {
    border-radius: 3px;
    outline: 1px solid var(--strategy-accent);
    background: var(--strategy-accent-soft);
  }

  .name,
  .sector {
    padding: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .name {
    color: var(--strategy-text-1);
    font-weight: 600;
  }

  .sector {
    flex: 1;
    color: var(--strategy-accent);
    text-align: left;
  }

  .name:hover,
  .sector:hover {
    text-decoration: underline;
  }

  .tag,
  small {
    padding: 1px 4px;
    border-radius: 3px;
    font-size: 10px;
    white-space: nowrap;
  }

  .tag {
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
  }

  .sealed {
    background: #fbeeed;
    color: #ac403f;
  }

  .broken {
    background: #fcf4df;
    color: #886018;
  }

  .stock strong {
    font-size: 11px;
    white-space: nowrap;
  }

  .pos {
    color: var(--strategy-up);
  }

  .neg {
    color: var(--strategy-down);
  }

  small {
    margin-left: auto;
    background: #f1edf7;
    color: #705198;
  }

  .empty {
    margin: 20px 0 6px;
  }
</style>
