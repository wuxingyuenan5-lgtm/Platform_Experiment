<template>
  <nav class="radar-tabs" aria-label="择时雷达子页">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.label"
      :to="toSection(tab.section)"
      :aria-current="currentSection === tab.section ? 'page' : undefined"
    >
      {{ tab.label }}
    </RouterLink>
  </nav>
  <TimingRadarStyleAttribution
    v-if="currentSection === 'style-attribution'"
    :refresh-key="refreshKey"
    @ready="emit('ready')"
  />
  <TimingRadarHuatai
    v-else-if="currentSection === 'huatai-model'"
    :refresh-key="refreshKey"
    @ready="emit('ready')"
  />
  <TimingRadarPanel v-else :refresh-key="refreshKey" @ready="emit('ready')" />
</template>

<script setup lang="ts">
  import { computed, defineAsyncComponent } from 'vue';
  import { RouterLink, useRoute } from 'vue-router';

  defineProps<{ refreshKey: number }>();
  const emit = defineEmits<{ ready: [] }>();
  const route = useRoute();
  const tabs = [
    { label: '择时评分' },
    { label: '风格因子与收益归因', section: 'style-attribution' },
    { label: '华泰金工多维模型', section: 'huatai-model' },
  ];
  const currentSection = computed(
    () => tabs.find((tab) => tab.section === route.query.section)?.section,
  );
  const TimingRadarPanel = defineAsyncComponent(() => import('./TimingRadarPanel.vue'));
  const TimingRadarStyleAttribution = defineAsyncComponent(
    () => import('./TimingRadarStyleAttribution.vue'),
  );
  const TimingRadarHuatai = defineAsyncComponent(() => import('./TimingRadarHuatai.vue'));

  function toSection(section?: string) {
    return { path: route.path, query: { ...route.query, section } };
  }
</script>

<style scoped>
  .radar-tabs {
    display: flex;
    flex-wrap: wrap;
    margin-bottom: 14px;
    border-bottom: 1px solid #e0e8f1;
    gap: 4px;
  }

  .radar-tabs a {
    padding: 8px 14px;
    border-bottom: 2px solid transparent;
    color: #526277;
    font-size: 13px;
  }

  .radar-tabs a[aria-current='page'] {
    border-bottom-color: #245dc7;
    color: #245dc7;
    font-weight: 600;
  }
</style>
