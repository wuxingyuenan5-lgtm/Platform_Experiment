import { computed, watchEffect } from 'vue';
import { useMediaQuery, useStorage } from '@vueuse/core';

export const reduced = useMediaQuery('(prefers-reduced-motion: reduce)');
export const manualPause = useStorage('vg-motion-paused', false);
export const paused = computed(() => reduced.value || manualPause.value);
watchEffect(() => {
  document.documentElement.dataset.motion = paused.value ? 'paused' : 'playing';
});
