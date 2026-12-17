<template>
  <div :class="landing ? 'mast-tools' : 'lake-tools'">
    <button
      v-if="!reduced"
      type="button"
      :class="landing ? 'motion-toggle' : 'toggle-motion'"
      :title="motionTitle"
      :aria-label="motionTitle"
      :aria-pressed="paused"
      @click="manualPause = !manualPause"
    >
      <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true">
        <path :d="paused ? 'm8 5 11 7-11 7z' : 'M9 5v14m6-14v14'" />
      </svg>
    </button>
    <div :class="landing ? 'theme-switch' : 'theme-toggle'" role="group" aria-label="配色模式">
      <button
        v-for="mode in modes"
        :key="mode"
        class="toggle-color"
        type="button"
        :data-scheme="mode"
        :aria-pressed="getDarkMode === mode"
        :aria-label="modeTitle(mode)"
        :title="modeTitle(mode)"
        @click="selectTheme(mode)"
      >
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path
            v-if="mode === ThemeEnum.DARK"
            d="M20.2 14.2a8.7 8.7 0 0 1-10.1-10.5A8.6 8.6 0 1 0 20.2 14.2Z"
          />
          <g v-else>
            <circle cx="12" cy="12" r="3.8" />
            <path
              d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"
            />
          </g>
        </svg>
      </button>
    </div>
  </div>
</template>
<script setup lang="ts">
  import { computed } from 'vue';
  import { ThemeEnum } from '@/enums/appEnum';
  import { useRootSetting } from '@/hooks/setting/useRootSetting';
  import { updateDarkTheme } from '@/logics/theme/dark';
  import { updateHeaderBgColor, updateSidebarBgColor } from '@/logics/theme/updateBackground';
  import { reduced, manualPause, paused } from './useMotion';

  const props = defineProps<{ landing?: boolean }>();
  const { getDarkMode, setDarkMode } = useRootSetting();
  const motionTitle = computed(() => (paused.value ? '继续动效' : '暂停动效'));
  const modes = computed(() =>
    [ThemeEnum.LIGHT, ThemeEnum.DARK].filter((mode) => props.landing || mode !== getDarkMode.value),
  );
  function modeTitle(mode: ThemeEnum) {
    return (props.landing ? '' : '切换') + (mode === ThemeEnum.DARK ? '深色模式' : '浅色模式');
  }
  function selectTheme(mode: ThemeEnum) {
    if (mode === getDarkMode.value) return;
    setDarkMode(mode);
    updateDarkTheme(mode);
    updateHeaderBgColor();
    updateSidebarBgColor();
  }
</script>
