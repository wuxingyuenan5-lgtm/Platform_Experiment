<template>
  <MacroSeriesChart
    :key="mode"
    :group-id="mode === 'srf' ? 'nyfedRepo' : 'discountWindow'"
    :initially-hidden-series-ids="mode === 'srf' ? hiddenRepo : hiddenDiscount"
  >
    <template #controls>
      <div class="repo-views" role="group" aria-label="美元流动性工具">
        <button type="button" :aria-pressed="mode === 'srf'" @click="mode = 'srf'">
          SRF 常备回购使用量
        </button>
        <button type="button" :aria-pressed="mode === 'discount'" @click="mode = 'discount'">
          贴现窗口贷款余额
        </button>
      </div>
    </template>
  </MacroSeriesChart>
</template>

<script setup lang="ts">
  import MacroSeriesChart from '../charts/MacroSeriesChart';
  import { useResearchViewState } from '../composables/researchWorkspace';

  const mode = useResearchViewState<'srf' | 'discount'>('standing-repo:view', 'srf');
  const hiddenRepo = ['nyfed_repo_total'];
  const hiddenDiscount = [
    'discount_primary_credit',
    'discount_secondary_credit',
    'discount_seasonal_credit',
  ];
</script>

<style scoped>
  .repo-views {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  button {
    padding: 4px 10px;
    border: 1px solid #d6e2ef;
    border-radius: 6px;
    background: #fff;
    font-size: 12px;
    cursor: pointer;
  }

  button[aria-pressed='true'] {
    background: #edf4ff;
    color: #165dff;
  }
</style>
