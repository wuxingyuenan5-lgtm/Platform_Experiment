<template>
  <nav ref="nav" class="research-sidebar" :aria-label="`${label}专题`">
    <button
      type="button"
      class="sidebar-toggle"
      :aria-expanded="!collapsed"
      @click="emit('toggle')"
      >{{ collapsed ? '展开' : `${label} ‹` }}</button
    >
    <select class="view-picker" aria-label="选择研究视图" :value="active" @change="selectView">
      <option v-for="item in items" :value="item.key" :key="item.key"
        >{{ item.label }}{{ item.pending ? ' · 待开发' : '' }}</option
      >
    </select>
    <RouterLink
      v-for="item in items"
      :key="item.key"
      :to="destination(item)"
      :class="{ active: active === item.key }"
      :title="item.pending ? item.label + ' · 待开发' : item.label"
      :aria-label="item.label"
      :aria-description="item.pending ? '待开发' : undefined"
      :aria-current="active === item.key ? 'page' : undefined"
    >
      <span>
        {{ collapsed ? item.short || item.label.slice(0, 2) : item.label }}
        <small v-if="item.pending && !collapsed" class="pending">待开发</small>
      </span>
      <span aria-hidden="true">›</span>
    </RouterLink>
  </nav>
</template>
<script setup lang="ts">
  import { ref, watch } from 'vue';
  import { useRoute, useRouter, RouterLink } from 'vue-router';
  import { useResizeObserver } from '@vueuse/core';

  const props = withDefaults(
    defineProps<{
      items: Array<{
        key: string;
        label: string;
        short?: string;
        path?: string;
        pending?: boolean;
      }>;
      active: string;
      collapsed: boolean;
      label?: string;
    }>(),
    { label: 'A股研究' },
  );
  const emit = defineEmits<{ toggle: [] }>();
  const route = useRoute();
  const router = useRouter();
  function destination(item: (typeof props.items)[number]) {
    if (item.path) return item.path;
    const query = { ...route.query, view: item.key };
    if (props.active !== item.key) {
      const remove = ['section', 'subsection', 'screen'];
      if (route.path === '/hedge-board/a-share')
        remove.push('theme', 'themeIndustry', 'segment', 'themeDate', 'boardDate', 'stock');
      for (const key of remove) delete (query as Record<string, unknown>)[key];
    }
    return { path: route.path, query };
  }
  function selectView(event: Event) {
    const key = (event.target as HTMLSelectElement).value;
    const entry = props.items.find((item) => item.key === key);
    if (entry) void router.push(destination(entry));
  }
  const nav = ref<HTMLElement>();
  function revealActive() {
    const bar = nav.value;
    if (!bar || bar.scrollWidth <= bar.clientWidth) return;
    const active = bar.querySelector('[aria-current="page"]')?.getBoundingClientRect();
    if (!active) return;
    const bounds = bar.getBoundingClientRect();
    if (active.left < bounds.left || active.right > bounds.right) {
      bar.scrollLeft += active.left - bounds.left - (bar.clientWidth - active.width) / 2;
    }
  }
  useResizeObserver(nav, revealActive);
  watch(() => props.active, revealActive, { flush: 'post' });
</script>
<style scoped>
  .research-sidebar {
    display: grid;
    position: sticky;
    top: 76px;
    align-self: start;
    padding: 12px 8px;
    border: 1px solid #e1e7ef;
    border-radius: 12px;
    background: white;
    gap: 5px;
    font-family: var(
      --strategy-font-sans,
      'Aptos',
      'PingFang SC',
      'Hiragino Sans GB',
      'Microsoft YaHei UI',
      'Segoe UI',
      sans-serif
    );
    font-weight: 400;
    line-height: 1.5;
  }

  .sidebar-toggle {
    padding: 8px 12px 12px;
    border: 0;
    background: transparent;
    color: #8793a4;
    font-family: inherit;
    font-size: 11px;
    font-weight: 400;
    letter-spacing: 1px;
    line-height: inherit;
    text-align: left;
    cursor: pointer;
  }

  a {
    display: flex;
    justify-content: space-between;
    padding: 11px 12px;
    border-radius: 7px;
    color: #526277;
    font-size: 13px;
    white-space: normal;
    overflow-wrap: anywhere;
  }

  .pending {
    display: block;
    color: #65758a;
    font-size: 10px;
    font-weight: 400;
  }

  a:hover {
    background: #f5f7fb;
    color: #1d4ed8;
  }

  a.active {
    background: #eaf1ff;
    color: #245dc7;
    font-weight: 600;
  }

  a:focus-visible {
    outline: 2px solid #245dc7;
    outline-offset: 2px;
  }

  @media (max-width: 900px) {
    .research-sidebar {
      display: flex;
      position: static;
      padding: 6px;
      overflow-x: auto;
    }

    .sidebar-toggle {
      display: none;
      border: 0;
      background: transparent;
      text-align: left;
      cursor: pointer;
    }

    a {
      flex: 0 0 auto;
      padding: 6px 10px;
      gap: 10px;
      white-space: nowrap;
      overflow-wrap: normal;
    }

    a > span:last-child {
      display: none;
    }
  }

  .view-picker {
    display: none;
  }

  @media (max-width: 720px) {
    .research-sidebar a,
    .research-sidebar .sidebar-toggle {
      display: none;
    }

    .research-sidebar .view-picker {
      display: block;
      width: 100%;
      padding: 5px 8px;
      border: 1px solid var(--strategy-border);
      border-radius: 4px;
      background: var(--strategy-surface);
      color: var(--strategy-text-1);
    }
  }
</style>
