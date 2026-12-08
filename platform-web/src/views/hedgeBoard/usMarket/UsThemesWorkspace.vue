<template>
  <section class="object-workspace" aria-label="美股主题研究">
    <nav class="object-tabs" aria-label="主题研究视图">
      <button type="button" :aria-pressed="!showStyle" @click="selectView(false)">主题表现</button>
      <button type="button" :aria-pressed="showStyle" @click="selectView(true)">风格对照</button>
    </nav>
    <section v-if="showStyle" class="style-comparison" aria-label="风格对照">
      <UsRelativeStrength />
      <UsMarketWorkspace pool="styles" />
    </section>
    <template v-else>
      <p v-if="error" class="notice" role="alert">
        主题数据读取失败。<button type="button" @click="load">重试</button>
      </p>
      <p v-else-if="!themes" class="notice" role="status">
        {{ loading ? '正在读取主题收盘数据…' : '暂无主题收盘数据' }}
      </p>
      <p v-else-if="stale" class="notice" role="status">
        收盘数据待更新，保留 {{ themes.date }} 的观察。
      </p>
    </template>

    <KeepAlive>
      <EquityThemePanel
        v-if="themes && !showStyle"
        market="us"
        view="themes"
        hide-page-heading
        :hide-reference-etfs="
          !selected?.references?.some(
            (row) => row.return1 != null || row.return5 != null || row.return20 != null,
          )
        "
        :data="themes"
        :industries="[]"
        :selected-theme="selected?.name"
        :selected-segment="segment"
        @theme="open"
        @segment="changeSegment"
      />
    </KeepAlive>
  </section>
</template>

<script setup lang="ts">
  import { computed, defineAsyncComponent, onBeforeUnmount, provide, shallowRef, watch } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import { getEquityObservatory, type EquityObservatory } from '@/api/equityObservatory';
  import EquityThemePanel from '../components/EquityThemePanel.vue';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const UsRelativeStrength = defineAsyncComponent(
    () => import('../components/UsRelativeStrength.vue'),
  );
  const UsMarketWorkspace = defineAsyncComponent(() => import('./UsMarketWorkspace.vue'));
  provide('themeResearchAlwaysExpanded', true);
  const route = useRoute();
  const router = useRouter();
  const showStyle = computed(() => route.query.themePanel === 'style');
  const data = shallowRef<EquityObservatory | null>(null);
  const loading = shallowRef(true);
  const error = shallowRef(false);
  let controller: AbortController | undefined;

  const themes = computed(() => data.value?.themes);
  const stale = computed(
    () =>
      data.value?.status === 'stale' ||
      data.value?.sectionStatus?.themes === 'stale' ||
      data.value?.sectionStatus?.market === 'stale',
  );
  const selected = computed(
    () =>
      themes.value?.items.find((row) => row.name === route.query.theme) || themes.value?.items[0],
  );
  const segment = computed(() => {
    const value = route.query.segment;
    return typeof value === 'string' && selected.value?.segments.includes(value) ? value : '';
  });

  function selectView(style: boolean) {
    void router.push({
      query: {
        ...route.query,
        view: 'leadership',
        section: 'themes',
        themePanel: style ? 'style' : undefined,
      },
    });
  }

  async function open(name: string) {
    await router.replace({
      path: route.path,
      query: {
        ...route.query,
        view: 'leadership',
        section: 'themes',
        theme: name,
        segment: undefined,
      },
    });
  }

  function changeSegment(name: string) {
    void router.replace({
      path: route.path,
      query: {
        ...route.query,
        view: 'leadership',
        section: 'themes',
        theme: selected.value?.name,
        segment: name || undefined,
      },
    });
  }

  async function load() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    loading.value = true;
    error.value = false;
    try {
      const result = await getEquityObservatory('us', request.signal, 'themes');
      if (!request.signal.aborted) data.value = result;
    } catch {
      if (!request.signal.aborted) error.value = true;
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }

  watch(
    [themes, showStyle],
    ([value, style]) => {
      if (!value || style) return;
      const theme = typeof route.query.theme === 'string' ? route.query.theme : '';
      if (!value.items.some((item) => item.name === theme)) {
        void router.replace({
          path: route.path,
          query: {
            ...route.query,
            view: 'leadership',
            section: 'themes',
            theme: value.items[0]?.name,
          },
        });
      }
    },
    { immediate: true },
  );

  useDashboardRefresh(load);
  onBeforeUnmount(() => controller?.abort());
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .style-comparison {
    display: grid;
    gap: 14px;
  }

  .notice {
    margin: 0 0 10px;
    color: #60758f;
  }
</style>
