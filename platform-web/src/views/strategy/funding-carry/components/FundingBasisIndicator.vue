<template>
  <details ref="menu" class="basis-indicator">
    <summary>
      指标<span v-if="modelValue.enabled">
        · 布林带 {{ modelValue.period }}, {{ modelValue.multiplier }}</span
      >
    </summary>
    <form aria-label="资费基差指标" @submit.prevent="apply">
      <label class="basis-indicator-toggle">
        <input v-model="draft.enabled" type="checkbox" /> 布林带
      </label>
      <div class="basis-indicator-params">
        <label
          >周期<input
            v-model.number="draft.period"
            type="number"
            min="2"
            max="300"
            step="1"
            required
        /></label>
        <label
          >标准差倍数<input
            v-model.number="draft.multiplier"
            type="number"
            min="0.1"
            max="10"
            step="0.1"
            required
        /></label>
      </div>
      <button type="submit" class="history-data-toggle">应用</button>
    </form>
  </details>
</template>

<script setup lang="ts">
  import { ref } from 'vue';

  type Indicator = { enabled: boolean; period: number; multiplier: number };
  const props = defineProps<{ modelValue: Indicator }>();
  const emit = defineEmits<{ 'update:modelValue': [Indicator] }>();
  const menu = ref<HTMLDetailsElement>();
  const draft = ref({ ...props.modelValue });

  function apply() {
    emit('update:modelValue', { ...draft.value });
    if (menu.value) menu.value.open = false;
  }
</script>
