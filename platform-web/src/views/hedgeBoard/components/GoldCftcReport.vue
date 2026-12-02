<template>
  <GoldPositioningPanel />
  <details class="commodity-cftc-reference" @toggle="onToggle">
    <summary>其他商品持仓对照</summary>
    <CftcPositioningPanel v-if="expanded" />
  </details>
</template>

<script setup lang="ts">
  import { ref } from 'vue';
  import CftcPositioningPanel from './CftcPositioningPanel.vue';
  import GoldPositioningPanel from './GoldPositioningPanel.vue';

  const expanded = ref(false);
  function onToggle(event: Event) {
    expanded.value = (event.currentTarget as HTMLDetailsElement).open;
  }
</script>

<style scoped>
  .commodity-cftc-reference {
    margin: 0 18px 16px;
    border: 1px solid var(--strategy-border, #dbe4ea);
    border-radius: 8px;
  }

  summary {
    padding: 9px 12px;
    cursor: pointer;
  }
</style>
