<template>
  <section class="leader-grid" :aria-label="label">
    <section v-for="group in groups" :key="group.field" class="leader-panel">
      <header>
        <h3>{{ group.label }}</h3>
        <time v-if="date && group.field === 'change'" :datetime="date">{{ date }} 收盘</time>
      </header>
      <div class="leader-columns" :class="{ single: group.single }">
        <div v-for="side in group.single ? sides.slice(0, 1) : sides" :key="side.key">
          <h4 v-if="!group.single">{{ side.label }}</h4>
          <div
            :class="{ 'leader-list--scrollable': fullRanking }"
            :role="fullRanking ? 'region' : undefined"
            :tabindex="fullRanking ? 0 : undefined"
            :aria-label="fullRanking ? group.label + ' · ' + side.label : undefined"
          >
            <button
              v-for="(row, index) in group[side.key]"
              :key="row.code"
              class="leader-row"
              type="button"
              @click="emit('select', row.code)"
            >
              <span v-if="fullRanking" class="leader-rank">{{
                side.key === 'up' ? index + 1 : group.up.length - index
              }}</span>
              <span class="leader-name" :title="fullRanking ? row.name : undefined">{{
                row.name
              }}</span
              ><small v-if="row.industry && !fullRanking">{{ row.industry }}</small>
              <b :class="{ up: (row[group.field] ?? 0) > 0, down: (row[group.field] ?? 0) < 0 }">{{
                formatPct(row[group.field])
              }}</b>
            </button>
            <div v-if="!group[side.key].length" class="empty">暂无有效数据</div>
          </div>
        </div>
      </div>
    </section>
  </section>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import { strengthRanking, type StrengthPeriod, type ThemeStrengthRow } from './themeStrength';

  type RankingRow = Pick<ThemeStrengthRow, 'code' | 'name' | StrengthPeriod> & {
    industry?: string;
  };
  const props = withDefaults(
    defineProps<{
      rows: RankingRow[];
      label: string;
      date?: string | null;
      fullRanking?: boolean;
      unit?: '%' | 'pp';
    }>(),
    { unit: '%' },
  );
  const emit = defineEmits<{ select: [code: string] }>();
  const sides = [
    { key: 'up', label: '最强' },
    { key: 'down', label: '最弱' },
  ] as const;
  const periods = [
    { field: 'change', label: '今日强弱排行' },
    { field: 'change_5d', label: '5日强弱排行' },
    { field: 'change_20d', label: '20日强弱排行' },
  ] as const;
  const groups = computed(() =>
    periods.map((period) => {
      const size = props.rows.filter((row) => row[period.field] !== null).length;
      const single = size <= 10;
      return {
        ...period,
        single,
        ...strengthRanking(props.rows, period.field, single || props.fullRanking ? size : 5),
      };
    }),
  );
  const formatPct = (value: number | null) =>
    value === null
      ? '—'
      : `${value > 0 ? '+' : ''}${(value * 100).toFixed(2)}${props.unit === 'pp' ? ' pp' : '%'}`;
</script>
<style scoped>
  .leader-columns {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    margin-top: 10px;
  }

  .leader-columns.single {
    grid-template-columns: minmax(0, 1fr);
  }

  .leader-columns h4 {
    margin: 0 0 5px;
    color: var(--strategy-text-3, #60758f);
    font-size: 11px;
  }

  .leader-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 3px 6px;
    width: 100%;
    padding: 5px 0;
    border: 0;
    border-bottom: 1px solid var(--strategy-border, #d9e3ee);
    background: transparent;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .leader-row span {
    color: var(--strategy-text-1, #10233d);
    font-size: 12px;
    overflow-wrap: anywhere;
  }

  .leader-row small {
    grid-column: 1;
    color: var(--strategy-text-4, #7b8da4);
    font-size: 10px;
  }

  .leader-row b {
    grid-column: 2;
    grid-row: 1 / span 2;
    align-self: center;
    font-size: 12px;
  }

  .leader-list--scrollable {
    --leader-row-height: 32px;

    max-block-size: calc(5 * var(--leader-row-height));
    overflow-y: auto;
    overscroll-behavior-y: contain;
    scrollbar-gutter: stable;
  }

  .leader-list--scrollable .leader-row {
    box-sizing: border-box;
    grid-template-columns: 2ch minmax(0, 1fr) auto;
    align-items: center;
    block-size: var(--leader-row-height);
    padding-inline: 3px 6px;
    font-variant-numeric: tabular-nums;
  }

  .leader-list--scrollable .leader-rank {
    color: var(--strategy-text-3, #60758f);
    text-align: right;
  }

  .leader-list--scrollable .leader-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .leader-list--scrollable .leader-row b {
    grid-column: 3;
    grid-row: 1;
  }

  .leader-list--scrollable:focus-visible {
    outline: 2px solid var(--strategy-accent, #1d4ed8);
    outline-offset: 2px;
  }

  .leader-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }

  .leader-panel {
    min-width: 0;
    padding: 14px;
    border: 1px solid var(--strategy-border, #d9e3ee);
    border-radius: 10px;
    background: var(--strategy-surface-2, #f7f9fc);
  }

  .leader-panel:first-child {
    grid-column: 1 / -1;
  }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px 14px;
  }

  h3 {
    margin: 0;
    color: var(--strategy-text-1, #10233d);
    font-size: 15px;
  }

  header time {
    color: var(--strategy-text-3, #60758f);
    font-size: 12px;
  }

  .leader-row:focus-visible {
    outline: 2px solid var(--strategy-accent, #1d4ed8);
    outline-offset: 3px;
  }

  .up {
    color: var(--strategy-up, #df4b47);
  }

  .down {
    color: var(--strategy-down, #0e9f78);
  }

  .empty {
    padding: 26px;
    color: var(--strategy-text-3, #60758f);
    text-align: center;
  }

  @media (max-width: 1100px) {
    .leader-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
