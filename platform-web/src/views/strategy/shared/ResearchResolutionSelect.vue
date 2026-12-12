<template>
  <label class="research-resolution">
    <span>级别</span>
    <select :aria-label="label" :value="modelValue" @change="change">
      <option value="5m">5min</option>
      <option value="15m">15min</option>
      <option value="1h">1h</option>
      <option value="4h">4h</option>
      <option v-if="includeEightHours" value="8h">8h</option>
      <option value="1d">1D</option>
    </select>
  </label>
</template>

<script setup lang="ts" generic="Resolution extends FundingResearchResolution">
  import type { FundingResearchResolution } from '@/api/platform/strategyResearch';

  defineProps<{ modelValue: Resolution; label: string; includeEightHours?: boolean }>();
  const emit = defineEmits<{ 'update:modelValue': [Resolution] }>();
  function change(event: Event) {
    emit('update:modelValue', (event.target as HTMLSelectElement).value as Resolution);
  }
</script>

<style scoped lang="less">
  .research-resolution {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    white-space: nowrap;
  }

  select {
    min-height: 31px;
    padding: 4px 8px;
    border: 1px solid var(--strategy-border, #d8e3f0);
    border-radius: 7px;
    background: var(--strategy-surface, #fff);
    color: inherit;
  }
</style>
