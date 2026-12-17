<template>
  <canvas v-if="home" ref="canvas" class="hero-lake" aria-hidden="true" @click="touch"></canvas>
  <template v-else>
    <canvas
      ref="canvas"
      class="entry-lake"
      role="img"
      aria-label="蓝蝶轻点水面，星光随涟漪勾出隐约的海岸"
    ></canvas>
    <button
      class="lake-touch"
      type="button"
      aria-label="轻触水面，泛起涟漪"
      @click="touch"
    ></button>
  </template>
</template>
<script setup lang="ts">
  import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
  import { mountLake } from './field';
  import { paused } from './useMotion';

  const props = defineProps<{ home?: boolean }>();
  const canvas = ref<HTMLCanvasElement>();
  let lake: ReturnType<typeof mountLake> | undefined;
  onMounted(() => {
    if (!canvas.value) return;
    lake = mountLake(canvas.value, props.home);
    lake.setPaused(paused.value);
  });
  watch(paused, (value) => lake?.setPaused(value));
  onBeforeUnmount(() => lake?.destroy());

  function touch(event: MouseEvent) {
    if (!event.detail || !canvas.value) return lake?.touch();
    const box = canvas.value.getBoundingClientRect();
    lake?.touch((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
  }
</script>
