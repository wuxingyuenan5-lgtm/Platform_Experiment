<template>
  <div class="tidal-margin" aria-hidden="true">
    <svg viewBox="0 0 1440 360" preserveAspectRatio="none">
      <defs>
        <marker
          id="lake-end"
          viewBox="-10 -10 20 20"
          refX="0"
          refY="0"
          markerUnits="userSpaceOnUse"
          markerWidth="20"
          markerHeight="20"
        >
          <circle class="pin-aura" r="8" fill="var(--current)" opacity=".16" />
          <circle r="3" fill="var(--current)" stroke="var(--paper)" stroke-width="1.4" />
        </marker>
      </defs>
      <g><path v-for="path in paths" :key="path" :d="path" /></g>
    </svg>
  </div>
</template>
<script setup lang="ts">
  const paths = Array.from({ length: 29 }, (_, i) => {
    const k = i / 28;
    return `M-100 ${110 + 160 * k} C190 ${60 - 180 * k} 310 ${350 + 105 * k} 580 ${
      218 - 96 * k
    } S1050 ${40 + 315 * k} 1530 ${135 - 136 * k}`;
  });
</script>
