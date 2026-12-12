<script setup lang="ts">
  defineProps<{ modelValue: boolean; options: [string, string]; label: string }>();
  const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>();
</script>

<template>
  <div class="option-history-tabs" role="group" :aria-label="label">
    <button type="button" :aria-pressed="!modelValue" @click="emit('update:modelValue', false)">{{
      options[0]
    }}</button>
    <button type="button" :aria-pressed="modelValue" @click="emit('update:modelValue', true)">{{
      options[1]
    }}</button>
  </div>
</template>

<style scoped>
  .option-history-tabs {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin: 8px 0;
  }

  button {
    padding: 5px 8px;
    border: 1px solid #dbe4ea;
    border-radius: 7px;
    background: #fff;
    color: #475569;
    font-size: 12px;
    cursor: pointer;
  }

  button[aria-pressed='true'] {
    border-color: #bdd4ff;
    background: #edf4ff;
    color: #165dff;
  }
</style>
