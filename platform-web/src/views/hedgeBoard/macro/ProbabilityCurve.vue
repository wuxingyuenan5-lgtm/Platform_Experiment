<template>
  <div class="probability-curve">
    <svg
      viewBox="0 0 220 72"
      preserveAspectRatio="none"
      :role="chart.count > 1 ? 'slider' : 'img'"
      :aria-label="label + ' · 事件概率历史曲线'"
      :aria-valuemin="chart.count > 1 ? 1 : undefined"
      :aria-valuemax="chart.count > 1 ? chart.count : undefined"
      :aria-valuenow="chart.count > 1 ? (index ?? chart.count - 1) + 1 : undefined"
      :aria-valuetext="chart.count > 1 ? readout : undefined"
      :tabindex="chart.count > 1 ? 0 : undefined"
      @focus="index ??= chart.count - 1"
      @blur="index = null"
      @keydown="step"
      @pointermove="inspect"
      @pointerdown="inspect"
      @pointerleave="index = null"
    >
      <line v-for="y in [18, 36, 54]" :key="y" x1="0" :y1="y" x2="220" :y2="y" />
      <polyline v-if="chart.count > 1" data-chart-kind="line" :points="chart.points" />
      <line v-if="index !== null" class="guide" :x1="point.x" :x2="point.x" y1="0" y2="72" />
      <circle v-if="chart.single || index !== null" :cx="point.x" :cy="point.y" r="2.5" />
    </svg>
    <span v-if="index !== null" :class="{ bottom: point.y < 36 }">{{ readout }}</span>
  </div>
</template>

<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { formatTime, type probabilityHistory } from './probabilityHistory';

  const props = defineProps<{ chart: ReturnType<typeof probabilityHistory>; label: string }>();
  const index = ref<number | null>(null);
  watch(
    () => props.chart,
    () => {
      index.value = null;
    },
  );
  const point = computed(() => props.chart.coordinates[index.value ?? props.chart.count - 1]);
  const readout = computed(
    () => `${formatTime(point.value.time)} · ${point.value.value.toFixed(2)}%`,
  );
  function inspect(event: PointerEvent) {
    const rect = (event.currentTarget as SVGSVGElement).getBoundingClientRect();
    if (rect.width) index.value = props.chart.nearest((event.clientX - rect.left) / rect.width);
  }
  function step(event: KeyboardEvent) {
    const end = props.chart.count - 1;
    const current = index.value ?? end;
    switch (event.key) {
      case 'ArrowLeft':
      case 'ArrowDown':
        index.value = Math.max(current - 1, 0);
        break;
      case 'ArrowRight':
      case 'ArrowUp':
        index.value = Math.min(current + 1, end);
        break;
      case 'Home':
        index.value = 0;
        break;
      case 'End':
        index.value = end;
        break;
      case 'Escape':
        index.value = null;
        break;
      default:
        return;
    }
    event.preventDefault();
  }
</script>

<style scoped>
  .probability-curve {
    position: relative;
    margin: 8px 0;
  }

  svg {
    display: block;
    width: 100%;
    height: 72px;
    overflow: visible;
    cursor: crosshair;
    touch-action: pan-y;
  }

  line {
    stroke: var(--strategy-border);
  }

  .guide {
    stroke-dasharray: 3 3;
    stroke: var(--strategy-text-3);
  }

  polyline {
    stroke-width: 2;
    stroke: var(--strategy-accent-strong);
    fill: none;
    vector-effect: non-scaling-stroke;
  }

  circle {
    fill: var(--strategy-accent-strong);
  }

  span {
    position: absolute;
    top: 0;
    left: 50%;
    padding: 2px 6px;
    transform: translateX(-50%);
    border: 1px solid var(--strategy-border);
    border-radius: 4px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font-size: 12px;
    white-space: nowrap;
    pointer-events: none;
  }

  .bottom {
    top: auto;
    bottom: 0;
  }
</style>
