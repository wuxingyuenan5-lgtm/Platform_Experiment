<template>
  <FundingResearchAnalysis basis-only :basis-symbol="symbol" />
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import FundingResearchAnalysis from '../FundingResearchAnalysis.vue';

  const props = defineProps<{ perpetualSymbol: string; spotSymbol: string }>();
  const symbol = computed(() => {
    const perpetual = props.perpetualSymbol.trim().toUpperCase();
    return perpetual === props.spotSymbol.trim().toUpperCase() ? perpetual : '';
  });
</script>
