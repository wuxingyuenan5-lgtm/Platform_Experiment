<template>
  <CompactSegmentTabs
    class="market-segments"
    :items="items"
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
  />
  <select
    class="market-picker"
    aria-label="选择研究市场"
    :value="modelValue"
    @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
  >
    <option v-for="item in items" :key="item.key" :value="item.key">{{ item.label }}</option>
  </select>
</template>
<script setup lang="ts">
  import CompactSegmentTabs from '@/views/strategy/shared/CompactSegmentTabs.vue';

  defineProps<{ items: Array<{ key: string; label: string }>; modelValue: string }>();
  const emit = defineEmits<{ (e: 'update:modelValue', value: string): void }>();
</script>
<style scoped>
  .market-picker {
    display: none;
  }

  @media (max-width: 720px) {
    .market-segments.compact-segment-tabs {
      display: none;
    }

    .market-picker {
      display: block;
      padding: 5px 8px;
      border: 1px solid var(--strategy-border);
      border-radius: 4px;
      background: var(--strategy-surface);
      color: var(--strategy-text-1);
      font-size: 14px;
    }
  }
</style>
