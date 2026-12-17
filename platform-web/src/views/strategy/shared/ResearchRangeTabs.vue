<template>
  <div class="research-range-tabs" role="group" :aria-label="label">
    <button
      v-for="range in ranges"
      :key="range.id"
      type="button"
      :aria-pressed="modelValue === range.id"
      @click="$emit('update:modelValue', range.id)"
      >{{ range.label }}</button
    >
  </div>
</template>

<script setup lang="ts">
  import type { FundingAnalysisWindow } from '@/api/platform/strategyResearch';

  defineProps<{ modelValue: FundingAnalysisWindow; label: string }>();
  defineEmits<{ 'update:modelValue': [FundingAnalysisWindow] }>();
  const ranges: { id: FundingAnalysisWindow; label: string }[] = [
    { id: '7d', label: '近7日' },
    { id: '30d', label: '近30日' },
    { id: '90d', label: '近90日' },
    { id: '3y', label: '近3年' },
    { id: 'all', label: '全部' },
  ];
</script>

<style scoped lang="less">
  .research-range-tabs {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding: 3px;
    border-radius: 7px;
    background: var(--strategy-surface-muted, #f1f5f9);
    gap: 2px;

    button {
      padding: 5px 9px;
      border: 0;
      border-radius: 5px;
      background: transparent;
      color: var(--strategy-text-2, #526980);
      font-size: 12px;
      white-space: nowrap;

      &[aria-pressed='true'] {
        background: var(--strategy-surface, white);
        box-shadow: 0 1px 3px #c9d7e7;
        color: #21567d;
        font-weight: 700;
      }
    }
  }
</style>
