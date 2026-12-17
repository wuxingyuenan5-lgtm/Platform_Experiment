<template>
  <div
    v-if="rateAxis"
    class="spread-rate-axis"
    role="group"
    :aria-label="`${name}，按${referenceLabel}换算`"
    :style="{ left: `${rateAxis.x}px`, top: `${rateAxis.y}px`, height: `${rateAxis.height}px` }"
  >
    <span class="spread-rate-title" :title="`左轴数值 ÷ ${referenceLabel} × 100%`"
      >{{ name }} (%)</span
    >
    <span
      v-for="tick in rateAxis.ticks"
      :key="tick.top"
      class="spread-rate-tick"
      :style="{ top: `${tick.top}px` }"
      >{{ tick.label }}</span
    >
  </div>
</template>

<script setup lang="ts">
  import type { EChartsType } from 'echarts/core';
  import { shallowRef } from 'vue';

  defineProps<{ name: string; referenceLabel: string }>();
  const rateTickFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 5 });
  const rateAxis = shallowRef<{
    x: number;
    y: number;
    height: number;
    ticks: { top: number; label: string }[];
  }>();

  function sync(chart: EChartsType, gridIndex: number, yAxisIndex: number, reference?: number) {
    if (!reference || !Number.isFinite(reference) || reference <= 0) {
      rateAxis.value = undefined;
      return;
    }
    // Read the rendered grid and ticks, including scale changes from ECharts gestures.
    const model = (
      chart as unknown as {
        getModel():
          | {
              getComponent(
                type: 'grid',
                index: number,
              ):
                | {
                    coordinateSystem?: {
                      getRect(): { x: number; y: number; width: number; height: number };
                    };
                  }
                | undefined;
              getComponent(
                type: 'yAxis',
                index: number,
              ):
                | {
                    axis?: {
                      getTicksCoords(): { coord: number; tickValue: number }[];
                      toGlobalCoord(coord: number): number;
                    };
                  }
                | undefined;
            }
          | undefined;
      }
    ).getModel();
    const rect = model?.getComponent('grid', gridIndex)?.coordinateSystem?.getRect();
    const axis = model?.getComponent('yAxis', yAxisIndex)?.axis;
    if (!rect || !axis) return;
    rateAxis.value = {
      x: rect.x + rect.width,
      y: rect.y,
      height: rect.height,
      ticks: axis
        .getTicksCoords()
        .slice(1, -1)
        .map(({ coord, tickValue }) => ({
          top: axis.toGlobalCoord(coord) - rect.y,
          label: rateTickFormat.format((tickValue / reference) * 100),
        })),
    };
  }

  defineExpose({ sync });
</script>

<style scoped>
  .spread-rate-axis {
    position: absolute;
    width: 0;
    border-left: 1px solid #dbe3ec;
    color: var(--strategy-text-2, #5b7088);
    font-size: 11px;
    pointer-events: none;
  }

  .spread-rate-title {
    position: absolute;
    top: -20px;
    transform: translateX(-50%);
    white-space: nowrap;
    pointer-events: auto;
  }

  .spread-rate-tick {
    position: absolute;
    left: 7px;
    transform: translateY(-50%);
    white-space: nowrap;
  }
</style>
