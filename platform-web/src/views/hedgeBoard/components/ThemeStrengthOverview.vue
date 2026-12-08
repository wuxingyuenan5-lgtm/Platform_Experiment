<template>
  <div class="theme-strength">
    <StrengthRankings
      :rows="rows"
      label="主题强弱排行"
      :date="date"
      :full-ranking="true"
      @select="select"
    />
    <ResearchScatter
      title="主题 · 强弱矩阵"
      :points="scatterPoints"
      :x-bounds="scatterStats.xBounds"
      :y-bounds="scatterStats.yBounds"
      :quadrants="scatterStats.quadrants"
      :selected="selectedTheme"
      x-label="近20个交易日涨跌幅（%）"
      y-label="当日涨跌幅（%）"
      name-label="主题"
      show-names
      avoid-label-overlap
      @select="select"
    >
      <template v-if="selectedPoint" #default>
        {{ selectedPoint.name }} · 当日<template v-if="date">（{{ date }}）</template>
        {{ formatPct(selectedPoint.y / 100) }} · 近20个交易日
        {{ formatPct(selectedPoint.x / 100) }}
      </template>
    </ResearchScatter>
  </div>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import type { EquityTheme } from '@/api/equityObservatory';
  import ResearchScatter from '../aShare/components/ResearchScatter.vue';
  import { strengthScatterStats } from '../aShare/components/researchFrameworkAnalysis';
  import StrengthRankings from './StrengthRankings.vue';
  import { themeStrengthRows } from './themeStrength';

  const props = defineProps<{
    market: 'cn' | 'us';
    date?: string;
    themes: EquityTheme[];
    selectedTheme?: string;
  }>();
  const emit = defineEmits<{ (event: 'select', name: string): void }>();
  const select = (name: string) => emit('select', name);
  const rows = computed(() => themeStrengthRows(props.themes));
  const scatterPoints = computed(() =>
    rows.value.flatMap((row) =>
      row.change_20d == null || row.change == null
        ? []
        : [{ id: row.code, name: row.name, x: row.change_20d * 100, y: row.change * 100 }],
    ),
  );
  const scatterStats = computed(() => strengthScatterStats(scatterPoints.value));
  const selectedPoint = computed(() =>
    scatterPoints.value.find((point) => point.id === props.selectedTheme),
  );
  const formatPct = (n: number | null) =>
    n === null ? '—' : `${n > 0 ? '+' : ''}${(n * 100).toFixed(2)}%`;
</script>
<style scoped lang="less">
  .theme-strength {
    --strategy-bg: #fbfcfe;
    --strategy-surface: #fff;
    --strategy-surface-2: #f7f9fc;
    --strategy-border: #d9e3ee;
    --strategy-text-1: #10233d;
    --strategy-text-2: #354d68;
    --strategy-text-3: #60758f;
    --strategy-text-4: #7b8da4;
    --strategy-accent: #1d4ed8;
    --strategy-accent-soft: #eaf2ff;
    --strategy-accent-strong: #1d4ed8;
    --strategy-accent-ring: rgb(29 78 216 / 16%);
    --strategy-up: #df4b47;
    --strategy-down: #0e9f78;
    --strategy-radius-card: 14px;
    --strategy-radius-control: 8px;
    --strategy-tab-height: 36px;
    --strategy-font-base: 13px;
    --strategy-shadow: 0 12px 28px rgb(26 54 93 / 6%);

    display: grid;
    gap: 14px;
    margin-bottom: 24px;
  }

  .sub-panel {
    min-width: 0;
    padding: 14px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface-2);
  }

  .sub-panel h3 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 15px;
  }

  .sub-panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }

  .sub-panel-head select {
    height: 28px;
    border: 1px solid var(--strategy-border);
    border-radius: 6px;
    background: var(--strategy-surface);
    color: var(--strategy-text-2);
  }

  .rank-list {
    display: grid;
    gap: 6px;
  }

  .rank-row {
    display: grid;
    grid-template-columns: 120px 1fr 64px;
    align-items: center;
    gap: 8px;
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .rank-row i {
    height: 7px;
    overflow: hidden;
    border-radius: 99px;
    background: var(--strategy-border);
  }

  .rank-row i b {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: var(--strategy-accent);
  }

  .rank-row strong {
    text-align: right;
  }

  .empty {
    padding: 26px;
    color: var(--strategy-text-3);
    text-align: center;
  }

  button,
  select {
    font: inherit;
  }

  button:focus-visible,
  select:focus-visible {
    outline: 2px solid var(--strategy-accent);
    outline-offset: 3px;
  }

  @media (max-width: 600px) {
    .sub-panel-head {
      flex-wrap: wrap;
      gap: 8px;
    }
  }
</style>
