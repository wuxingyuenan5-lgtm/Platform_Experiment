<template>
  <PageWrapper title="对冲基金看板 / 工具库">
    <div class="tool-library">
      <section class="strategy-top-toolbar">
        <CompactSegmentTabs
          :items="boardTabs"
          model-value="tradingTools"
          @update:model-value="selectBoard"
        />
      </section>

      <section class="library-content" aria-label="工具库">
        <nav class="library-categories" aria-label="工具分类">
          <RouterLink
            v-for="item in categories"
            :key="item.key"
            :to="{ query: { ...route.query, category: item.key } }"
            :aria-current="category === item.key ? 'page' : undefined"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
        <ToolGroupSection v-for="group in groups" :key="group.id" :group="group" />
        <p v-if="!groups.length" role="status">该分类暂无工具。</p>
      </section>
    </div>
  </PageWrapper>
</template>

<script setup lang="ts">
  import { computed } from 'vue';
  import { RouterLink, useRoute, useRouter } from 'vue-router';
  import { PageWrapper } from '@/components/Page';
  import CompactSegmentTabs from '@/views/strategy/shared/CompactSegmentTabs.vue';
  import { hedgeBoardNav } from '../composables/useHedgeBoardPage';
  import ToolGroupSection from './components/ToolGroupSection.vue';
  import { tradingToolCategoryMap } from './data/marketTools';

  const router = useRouter();
  const route = useRoute();
  const categories = [
    { key: 'macro', label: '宏观' },
    { key: 'equity', label: '股市' },
    { key: 'crypto', label: '加密' },
    { key: 'metal', label: '金属' },
    { key: 'quant', label: '量化' },
    { key: 'general', label: '综合' },
  ] as const;
  const category = computed(
    () => categories.find((item) => item.key === route.query.category)?.key ?? 'macro',
  );
  const groups = computed(() => tradingToolCategoryMap[category.value].groups);
  const boardTabs = hedgeBoardNav.map(({ id, label }) => ({ key: id, label }));

  function selectBoard(key: string) {
    const destination = hedgeBoardNav.find((item) => item.id === key);
    if (destination) void router.push(destination.path);
  }
</script>

<style scoped>
  .tool-library {
    display: grid;
    gap: 16px;
    min-width: 0;
  }

  .strategy-top-toolbar,
  .library-content {
    min-width: 0;
    padding: 16px;
    border: 1px solid var(--strategy-border, #e1e7ef);
    border-radius: 12px;
    background: var(--strategy-surface, #fff);
  }

  .strategy-top-toolbar {
    padding: 10px 12px;
  }

  .library-content {
    display: grid;
    gap: 16px;
  }

  .library-categories {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .library-categories a {
    padding: 6px 12px;
    border: 1px solid var(--strategy-border, #dbe4ea);
    border-radius: 7px;
    color: var(--strategy-text-2, #20364b);
    font-size: 13px;
    text-decoration: none;
  }

  .library-categories a[aria-current='page'] {
    border-color: var(--strategy-accent-ring, #b8ceff);
    background: var(--strategy-accent-soft, #edf4ff);
    color: var(--strategy-accent-strong, #165dff);
  }

  .library-categories a:focus-visible {
    outline: 2px solid var(--strategy-accent, #165dff);
    outline-offset: 2px;
  }
</style>
