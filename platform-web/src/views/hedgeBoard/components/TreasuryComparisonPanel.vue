<template>
  <MacroChartViews
    label="美债图表视图"
    :views="[
      {
        groupId: 'treasuryComparison',
        label: '收益率与期限利差',
        loadSeries: loadComparison,
        presentation: 'treasury-comparison',
        initiallyHiddenSeriesIds: TREASURY_HIDDEN_SERIES,
      },
      { groupId: 'realYield', label: '美国10年实际利率', unitLabel: '%' },
    ]"
  />
</template>

<script setup lang="ts">
  import { getMacroDashboardV1 } from '@/api/hedgeResearch';
  import MacroChartViews from '../charts/MacroChartViews.vue';
  import {
    TREASURY_HIDDEN_SERIES,
    treasuryComparisonSeries,
  } from '../charts/treasuryComparisonSeries';

  async function loadComparison() {
    const { groups } = await getMacroDashboardV1(['treasuryComparison', 'treasuryTermSpreads']);
    return treasuryComparisonSeries([
      ...(groups.treasuryComparison ?? []),
      ...(groups.treasuryTermSpreads ?? []),
    ]);
  }
</script>
