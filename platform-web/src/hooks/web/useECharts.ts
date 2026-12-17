import type { EChartsOption } from 'echarts';
import type { EChartsType } from 'echarts/core';
import type { Ref } from 'vue';
import { useTimeoutFn } from '@vben/hooks';
import { tryOnUnmounted, useDebounceFn } from '@vueuse/core';
import {
  unref,
  nextTick,
  watch,
  computed,
  shallowRef,
  onMounted,
  onActivated,
  onDeactivated,
} from 'vue';
import { useEventListener } from '@/hooks/event/useEventListener';
import { useBreakpoint } from '@/hooks/event/useBreakpoint';
import echarts from '@/utils/lib/echarts';
import { withDarkChartContrast } from '@/utils/lib/chartContrast';
import { useRootSetting } from '@/hooks/setting/useRootSetting';
import { useMenuSetting } from '@/hooks/setting/useMenuSetting';
import { motionOptions, useChartReveal } from './chartMotion';

type ChartViewState = Partial<
  Record<
    'dataZoom' | 'legend',
    Array<{
      start?: number;
      end?: number;
      startValue?: number | string;
      endValue?: number | string;
      selected?: Record<string, boolean>;
    }>
  >
>;

export function useECharts(
  elRef: Ref<HTMLDivElement>,
  theme: 'light' | 'dark' | 'default' = 'default',
  onFinished?: (chart: EChartsType) => void,
) {
  const { getDarkMode: getSysDarkMode } = useRootSetting();
  const { getCollapsed } = useMenuSetting();
  const reveal = useChartReveal(elRef, false);

  const getDarkMode = computed(() => {
    return theme === 'default' ? getSysDarkMode.value : theme;
  });
  const useDarkColors = computed(() => getSysDarkMode.value === 'dark' || theme === 'dark');
  let chartInstance: EChartsType | null = null;
  let resizeFn: Fn = resize;
  const cacheOptions = shallowRef({}) as Ref<EChartsOption>;
  let removeResizeFn: Fn = () => {};
  let active = true;
  let disposed = false;
  let pending = false;
  let clearPending = false;
  let resizeObserver: ResizeObserver | undefined;
  let viewportObserver: IntersectionObserver | undefined;
  let nearViewport = typeof IntersectionObserver === 'undefined';
  let renderedWidth = 0;
  let renderedHeight = 0;
  let previousView: ChartViewState | undefined;

  resizeFn = useDebounceFn(resize, 200);

  const getOptions = computed(() => {
    if (!useDarkColors.value) {
      return cacheOptions.value as EChartsOption;
    }
    return withDarkChartContrast({
      ...(getDarkMode.value === 'dark'
        ? {
            legend: { show: true, icon: 'rect', itemWidth: 12, itemHeight: 2, itemGap: 36 },
            backgroundColor: 'transparent',
          }
        : {}),
      ...cacheOptions.value,
    });
  });

  function initCharts(t = theme) {
    const el = unref(elRef);
    if (disposed || !active || !nearViewport || !el || !el.offsetWidth || !el.offsetHeight) {
      return;
    }

    const instance = echarts.init(el, t);
    chartInstance = instance;
    if (onFinished) instance.on('finished', () => onFinished(instance));
    renderedWidth = el.offsetWidth;
    renderedHeight = el.offsetHeight;
    const { removeEvent } = useEventListener({
      el: window,
      name: 'resize',
      listener: resizeFn,
    });
    removeResizeFn = removeEvent;
    const { widthRef, screenEnum } = useBreakpoint();
    if (unref(widthRef) <= screenEnum.MD || el.offsetHeight === 0) {
      useTimeoutFn(() => {
        resizeFn();
      }, 30);
    }
  }

  function applyPending() {
    const el = unref(elRef);
    if (disposed || !active || !nearViewport || !el?.offsetWidth || !el.offsetHeight) return;
    if (!chartInstance && pending) initCharts(getDarkMode.value as 'default');
    if (!chartInstance || !pending) return;
    reveal.cancel();
    const options = motionOptions(unref(getOptions));
    if (previousView) {
      for (const component of ['dataZoom', 'legend'] as const) {
        const saved = previousView[component];
        const current = options[component];
        if (!current || !Array.isArray(saved)) continue;
        options[component] = (Array.isArray(current) ? current : [current]).map((entry, index) => {
          const state = saved[index];
          if (!state) return entry;
          return component === 'legend'
            ? { ...entry, selected: state.selected }
            : {
                ...entry,
                start: state.start,
                end: state.end,
                startValue: state.startValue,
                endValue: state.endValue,
              };
        });
      }
      previousView = undefined;
    }
    // One atomic replacement removes obsolete series without a separate blank frame.
    chartInstance.setOption(options, { notMerge: clearPending });
    if (!options.animation) void reveal();
    pending = false;
    clearPending = false;
  }

  async function setOptions(options: EChartsOption, clear = true) {
    if (disposed) return null;
    cacheOptions.value = options;
    clearPending = clearPending || clear;
    pending = true;
    await nextTick();
    applyPending();
    return null;
  }

  function resize() {
    const el = unref(elRef);
    if (disposed || !active || !nearViewport || !el?.offsetWidth || !el.offsetHeight) return;
    applyPending();
    if (!chartInstance || (renderedWidth === el.offsetWidth && renderedHeight === el.offsetHeight))
      return;
    renderedWidth = el.offsetWidth;
    renderedHeight = el.offsetHeight;
    chartInstance.resize({ animation: { duration: 0 } });
  }

  watch([getDarkMode, useDarkColors], ([theme], [previousTheme]) => {
    if (chartInstance) {
      previousView = chartInstance.getOption() as ChartViewState | undefined;
      if (theme !== previousTheme) {
        removeResizeFn();
        chartInstance.dispose();
        chartInstance = null;
        initCharts(theme as 'default');
      }
      void setOptions(cacheOptions.value);
    }
  });

  watch(getCollapsed, (_) => {
    useTimeoutFn(() => {
      resizeFn();
    }, 300);
  });

  onMounted(() => {
    if (typeof IntersectionObserver !== 'undefined' && unref(elRef)) {
      viewportObserver = new IntersectionObserver(
        (entries) => {
          nearViewport = entries.some((entry) => entry.isIntersecting);
          if (nearViewport) resize();
        },
        { rootMargin: '300px' },
      );
      viewportObserver.observe(unref(elRef));
    }
    if (typeof ResizeObserver !== 'undefined' && unref(elRef)) {
      resizeObserver = new ResizeObserver(() => resize());
      resizeObserver.observe(unref(elRef));
    }
    resize();
  });
  onDeactivated(() => {
    active = false;
  });
  onActivated(() => {
    active = true;
    nextTick(resize);
  });

  tryOnUnmounted(() => {
    disposed = true;
    viewportObserver?.disconnect();
    resizeObserver?.disconnect();
    if (!chartInstance) return;
    removeResizeFn();
    chartInstance.dispose();
    chartInstance = null;
  });

  function getInstance(): EChartsType | null {
    if (!chartInstance) {
      initCharts(getDarkMode.value as 'default');
    }
    return chartInstance;
  }

  return {
    setOptions,
    resize,
    echarts,
    getInstance,
  };
}
