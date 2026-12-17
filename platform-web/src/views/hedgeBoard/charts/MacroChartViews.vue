<template>
  <div class="macro-chart-views-shell">
    <div class="object-tabs macro-chart-views" role="group" :aria-label="label">
      <button
        v-for="view in views"
        :key="view.groupId"
        type="button"
        :aria-pressed="view.groupId === active.groupId"
        @click="selected = view.groupId"
        >{{ view.label }}</button
      >
    </div>
    <p v-if="active.caption" class="macro-chart-caption">{{ active.caption }}</p>
    <MacroSeriesChart
      :key="active.groupId"
      :group-id="active.groupId"
      :data-domain="dataDomain"
      :unit-label="active.unitLabel"
      :load-series="active.loadSeries"
      :presentation="active.presentation"
      :initially-hidden-series-ids="active.initiallyHiddenSeriesIds"
      :right-axis-series-ids="active.rightAxisSeriesIds"
    />
  </div>
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import type { MacroDashboardSeries } from '@/api/hedgeResearch';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import MacroSeriesChart from './MacroSeriesChart';

  interface ChartView {
    groupId: string;
    label: string;
    unitLabel?: string;
    caption?: string;
    loadSeries?: () => Promise<MacroDashboardSeries[]>;
    presentation?: 'treasury-comparison' | 'distribution';
    initiallyHiddenSeriesIds?: string[];
    rightAxisSeriesIds?: string[];
  }

  const props = defineProps<{
    label: string;
    dataDomain?: 'macro' | 'commodity' | 'crypto';
    views: [ChartView, ...ChartView[]];
  }>();
  const initial = props.views[0].groupId;
  const selected = useResearchViewState(`macro-chart-views:${initial}`, initial);
  const active = computed(
    () => props.views.find(({ groupId }) => groupId === selected.value) ?? props.views[0],
  );
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .macro-chart-views {
    margin: 0 18px 10px;
  }

  .macro-chart-caption {
    margin: 0 18px 8px;
    color: #60758a;
    font-size: 12px;
  }
</style>
