<template>
  <div class="board-workspace" :class="{ 'is-collapsed': collapsed }">
    <ResearchSidebar
      :items="pages"
      :active="sidebarActive ?? active"
      :label="label"
      :collapsed="collapsed"
      @toggle="collapsed = !collapsed"
    />
    <main
      ref="viewport"
      class="board-workspace__viewport"
      tabindex="0"
      :aria-label="currentTitle"
      @scroll.passive="saveScroll"
      @wheel.passive="restoring = false"
      @touchstart.passive="restoring = false"
      @keydown="restoring = false"
    >
      <div
        ref="content"
        class="board-workspace__content"
        :key="`${account}:${contentKey ?? active}`"
        ><slot></slot
      ></div>
    </main>
  </div>
</template>
<script setup lang="ts">
  import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
  import { useUserStore } from '@/store/modules/user';
  import ResearchSidebar from './ResearchSidebar.vue';
  import { useRoute } from 'vue-router';
  import { provideResearchWorkspace, researchSession } from '../composables/researchWorkspace';

  const props = defineProps<{
    pages: Array<{ key: string; label: string; short?: string; path?: string; pending?: boolean }>;
    active: string;
    sidebarActive?: string;
    label: string;
    contentKey?: string;
  }>();
  const currentTitle = computed(
    () =>
      props.pages.find((p) => p.key === (props.sidebarActive ?? props.active))?.label ||
      props.label,
  );
  const collapsed = ref(false);
  const viewport = ref<HTMLElement>();
  const content = ref<HTMLElement>();
  const user = useUserStore();
  const route = useRoute();
  const account = computed(() => String(user.getUserInfo.userId || 'anonymous'));
  const identity = computed(() => user.getAuthentication?.session.sessionId);
  const { positions, lastPage } = researchSession(identity.value);
  const pageKey = () => route.path + ':' + props.active;
  const workspace = provideResearchWorkspace(pageKey);
  watch(
    [() => route.fullPath, currentTitle, identity],
    () => {
      researchSession(identity.value);
      if (!identity.value || !route.path.startsWith('/hedge-board/')) return;
      const query: Record<string, string> = {};
      for (const key of ['view', 'section', 'subsection', 'boardDate', 'screen']) {
        const value = route.query[key];
        if (typeof value === 'string' && value) query[key] = value;
      }
      lastPage.value = { title: currentTitle.value, path: route.path, query };
    },
    { immediate: true },
  );
  let restoring = true;
  let observer: ResizeObserver | undefined;
  let frame = 0;
  let observation = 0;
  function saveScroll() {
    if (!restoring && viewport.value) positions.set(pageKey(), viewport.value.scrollTop);
  }
  function restore() {
    if (!restoring || !viewport.value) return;
    const target = positions.get(pageKey()) || 0;
    viewport.value.scrollTop = target;
    // Async panels and lazy charts can increase height after the first render.
    if (Math.abs(viewport.value.scrollTop - target) < 2) restoring = false;
  }
  async function observeContent() {
    const current = ++observation;
    observer?.disconnect();
    await nextTick();
    if (current !== observation || !content.value) return;
    observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(restore);
    });
    observer.observe(content.value);
    restore();
  }
  function restoreScroll(page: string) {
    if (page === props.active && restoring) void observeContent();
  }
  defineExpose({
    restoreScroll,
    clearSnapshots: () => workspace.snapshots.clear(),
  });
  watch(
    pageKey,
    () => {
      restoring = true;
      if (viewport.value) viewport.value.scrollTop = 0;
      void observeContent();
    },
    { flush: 'sync' },
  );
  watch([account, identity], () => {
    workspace.states.clear();
    workspace.snapshots.clear();
    positions.clear();
    restoring = true;
    void observeContent();
  });
  const bounds = new ResizeObserver(measureViewport);
  function measureViewport() {
    const node = viewport.value;
    if (!node || !node.isConnected || !node.clientWidth) return;
    const top = node.getBoundingClientRect().top;
    node.style.height = Math.max(260, window.innerHeight - Math.max(0, top) - 16) + 'px';
  }
  onMounted(() => {
    void observeContent();
    measureViewport();
    const parent = viewport.value?.parentElement?.parentElement;
    if (parent) bounds.observe(parent);
    window.addEventListener('resize', measureViewport);
  });
  onBeforeUnmount(() => {
    bounds.disconnect();
    window.removeEventListener('resize', measureViewport);
    observation++;
    observer?.disconnect();
    cancelAnimationFrame(frame);
  });
</script>
<style scoped>
  :global(#app:has(.board-workspace)) {
    min-width: 0;
  }

  .board-workspace {
    display: grid;
    grid-template-columns: 150px minmax(0, 1fr);
    gap: var(--strategy-space-3);
    min-width: 0;
  }

  .board-workspace.is-collapsed {
    grid-template-columns: 76px minmax(0, 1fr);
  }

  .board-workspace__viewport {
    min-width: 0;
    min-height: 260px;
    overflow: auto;
    scrollbar-gutter: stable;
  }

  .board-workspace__content {
    min-width: 0;
    padding: 0 4px 24px;
  }

  .board-workspace__content > :deep(:first-child) {
    margin-top: 0;
  }

  @media (max-width: 900px) {
    .board-workspace,
    .board-workspace.is-collapsed {
      grid-template-columns: minmax(0, 1fr);
      gap: 10px;
    }
  }
</style>
