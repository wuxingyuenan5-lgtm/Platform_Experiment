<template>
  <button
    type="button"
    class="spread-axis-gesture"
    aria-label="价差纵轴，上下拖动或滚轮缩放，双击或 Home 重置"
    title="上下拖动或滚轮缩放 · 双击重置"
    @wheel.prevent="wheel"
    @pointerdown="startDrag"
    @pointermove="drag"
    @pointerup="endDrag"
    @pointercancel="endDrag"
    @lostpointercapture="endDrag"
    @dblclick="axis.setRange()"
    @keydown="key"
  ></button>
</template>

<script setup lang="ts">
  import type { useSpreadAxisRange } from './spreadAxisZoom';

  const props = defineProps<{ axis: ReturnType<typeof useSpreadAxisRange> }>();
  let dragging: { id: number; y: number; height: number; bounds: [number, number] } | undefined;

  function measure(event: Event) {
    const handle = event.currentTarget as HTMLButtonElement;
    const area = handle.getBoundingClientRect();
    const chartTop = handle.parentElement!.getBoundingClientRect().top;
    return {
      handle,
      area,
      bounds: props.axis.visibleRange(area.top - chartTop, area.bottom - chartTop),
    };
  }

  function zoom(event: Event, factor: number, cursorY?: number) {
    const { area, bounds } = measure(event);
    if (!bounds || !area.height) return;
    const anchor = cursorY === undefined ? 0.5 : (area.bottom - cursorY) / area.height;
    props.axis.zoom(bounds, factor, anchor);
  }

  function wheel(event: WheelEvent) {
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 120 : 1);
    zoom(event, Math.exp(Math.max(-0.3, Math.min(0.3, delta * 0.002))), event.clientY);
  }

  function startDrag(event: PointerEvent) {
    if (event.button !== 0) return;
    const { handle, area, bounds } = measure(event);
    if (!bounds || !area.height) return;
    dragging = { id: event.pointerId, y: event.clientY, height: area.height, bounds };
    handle.setPointerCapture(event.pointerId);
  }

  function drag(event: PointerEvent) {
    if (!dragging || event.pointerId !== dragging.id) return;
    const distance = (event.clientY - dragging.y) / dragging.height;
    props.axis.zoom(dragging.bounds, Math.exp(distance * 2.5));
  }

  function endDrag(event: PointerEvent) {
    if (event.pointerId === dragging?.id) dragging = undefined;
  }

  function key(event: KeyboardEvent) {
    switch (event.key) {
      case '+':
      case '=':
      case 'ArrowUp':
        zoom(event, 0.8);
        break;
      case '-':
      case 'ArrowDown':
        zoom(event, 1.25);
        break;
      case 'Home':
        props.axis.setRange();
        break;
      default:
        return;
    }
    event.preventDefault();
  }
</script>

<style scoped>
  .spread-axis-gesture {
    position: absolute;
    z-index: 1;
    top: var(--spread-axis-top);
    right: 0;
    bottom: var(--spread-axis-bottom);
    width: 62px;
    border: none;
    border-radius: 3px;
    background: transparent;
    cursor: ns-resize;
    touch-action: none;
  }

  .spread-axis-gesture:hover,
  .spread-axis-gesture:focus-visible {
    background: rgb(68 106 150 / 8%);
  }
</style>
