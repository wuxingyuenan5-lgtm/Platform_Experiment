<template>
  <section class="object-workspace" aria-label="美股结构与风险">
    <nav class="object-tabs" aria-label="结构与风险视图">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        :aria-pressed="view === tab.id"
        @click="view = tab.id"
      >
        {{ tab.label }}
      </button>
    </nav>

    <HistoryRiskPanel v-if="view === 'risk'" />
    <MarketSeasonalityPanel v-else market="us" />
  </section>
</template>

<script setup lang="ts">
  import HistoryRiskPanel from '../components/HistoryRiskPanel.vue';
  import MarketSeasonalityPanel from '../components/MarketSeasonalityPanel.vue';
  import { useResearchViewState } from '../composables/researchWorkspace';

  type ViewId = 'risk' | 'seasonality';
  const view = useResearchViewState<ViewId>('us-structure-view', 'risk');
  const tabs = [
    { id: 'risk' as const, label: '回撤与波动' },
    { id: 'seasonality' as const, label: '指数季节性' },
  ];
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .object-workspace {
    display: grid;
    gap: 12px;
  }
</style>
