<template>
  <Modal visible :width="860" :footer="null" title="指标详情" @cancel="emit('close')">
    <div class="explorer-tools">
      <Select
        v-if="choices.length"
        v-model:value="primary"
        :options="choices"
        aria-label="主指标"
        @change="secondary = undefined"
      />
      <strong v-else>{{ title }}</strong>
      <Select
        v-model:value="secondary"
        allow-clear
        show-search
        option-filter-prop="label"
        :loading="loading"
        :options="comparisons"
        placeholder="添加对比指标"
        aria-label="添加对比指标"
        :disabled="!primary"
        @focus="loadOptions()"
      />
      <Select
        v-if="secondary"
        v-model:value="transform"
        aria-label="对比方式"
        :options="transforms"
      />
      <Button
        v-if="canSave"
        type="primary"
        :disabled="!primary || saved"
        :loading="saving"
        @click="favorite"
        >{{ saved ? '已在首页' : '收藏到首页' }}</Button
      >
    </div>
    <Alert v-if="error" type="warning" :message="error" show-icon />
    <p v-if="!primary && loading" role="status">正在读取指标目录…</p>
    <SeriesComparison v-if="primary" :card="card" />
  </Modal>
</template>
<script setup lang="ts">
  import { computed, onMounted, ref, shallowRef, watch } from 'vue';
  import { Alert, Button, Modal, Select } from 'ant-design-vue';
  import { hasPermission } from '@/access/userAccess';
  import { useUserStore } from '@/store/modules/user';
  import {
    loadSeriesCatalog,
    loadWorkspace,
    saveWorkspace,
    type WorkspaceCard,
    type SeriesInfo,
  } from '@/api/workspace';
  import SeriesComparison from './SeriesComparison.vue';
  import { seriesGroup } from './seriesQuality';

  const props = defineProps<{
    chartId?: string;
    title?: string;
    domain?: string;
    keys?: string[];
  }>();
  const emit = defineEmits<{ (e: 'close'): void }>();
  const user = useUserStore();
  const canSave = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'profile.update_self'),
  );
  const primary = ref(props.chartId || ''),
    secondary = ref<string>();
  const catalog = shallowRef<SeriesInfo[]>([]);
  const localSeries = shallowRef<SeriesInfo[]>([]);
  const loading = ref(false),
    saving = ref(false),
    saved = ref(false),
    error = ref('');
  const transform = ref<WorkspaceCard['transform']>('level');
  const transforms = [
    { value: 'level', label: '原值' },
    { value: 'index', label: '基期 100' },
    { value: 'return', label: '环比变化' },
  ];
  const option = (s: SeriesInfo) => ({
    value: s.id,
    label: seriesGroup(s.group) + ' · ' + s.name + (s.unit ? ' (' + s.unit + ')' : ''),
  });
  const choices = computed(() =>
    (props.keys || []).flatMap((key) => {
      const s = localSeries.value.find((item) => item.seriesId === key);
      return s ? [option(s)] : [];
    }),
  );
  const comparisons = computed(() =>
    catalog.value.filter((s) => s.id !== primary.value).map(option),
  );
  const card = computed<WorkspaceCard>(() => ({
    id: 'preview',
    type: 'chart',
    width: 1,
    path: '',
    start: null,
    end: null,
    display: 'chart',
    title: [
      localSeries.value.find((s) => s.id === primary.value)?.name || props.title,
      catalog.value.find((s) => s.id === secondary.value)?.name,
    ]
      .filter(Boolean)
      .join(' / ')
      .slice(0, 100),
    seriesA: primary.value,
    seriesB: secondary.value || '',
    transform: secondary.value ? transform.value : 'level',
  }));
  watch(card, () => {
    saved.value = false;
  });
  async function loadOptions(domain?: string) {
    if (loading.value || catalog.value.length) return;
    loading.value = true;
    error.value = '';
    try {
      const byKey = new Map<string, SeriesInfo>();
      for (const s of await loadSeriesCatalog(domain)) {
        const key = s.seriesId ? s.group + '/' + s.seriesId : s.id;
        if (byKey.get(key)?.id !== primary.value) byKey.set(key, s);
      }
      if (domain) localSeries.value = Array.from(byKey.values());
      else catalog.value = Array.from(byKey.values());
      if (!primary.value) primary.value = choices.value[0]?.value || '';
      if (!primary.value) error.value = '该图表暂无可收藏的共享指标。';
    } catch {
      error.value = '指标目录读取失败，请重新打开。';
    } finally {
      loading.value = false;
    }
  }
  async function favorite() {
    if (!primary.value || saving.value) return;
    saving.value = true;
    error.value = '';
    const target = { ...card.value, id: crypto.randomUUID() };
    try {
      const { items, rowVersion } = await loadWorkspace<WorkspaceCard>('cards');
      if (
        !items.some(
          (c) =>
            c.type === 'chart' &&
            c.display !== 'table' &&
            c.seriesA === target.seriesA &&
            c.seriesB === target.seriesB &&
            c.transform === target.transform &&
            !c.start &&
            !c.end,
        )
      ) {
        if (items.length >= 24) {
          error.value = '首页已满，请先移除一张卡片。';
          return;
        }
        await saveWorkspace('cards', [...items, target], rowVersion);
        window.dispatchEvent(new Event('workspace-favorite'));
      }
      saved.value =
        target.seriesA === card.value.seriesA &&
        target.seriesB === card.value.seriesB &&
        target.transform === card.value.transform;
    } catch {
      error.value = '收藏未保存，请检查首页布局是否已变更后重试。';
    } finally {
      saving.value = false;
    }
  }
  onMounted(() => {
    if (!props.chartId) void loadOptions(props.domain);
  });
</script>
<style scoped>
  .explorer-tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-bottom: 18px;
  }

  .explorer-tools :deep(.ant-select),
  .explorer-tools strong {
    flex: 1;
    min-width: 155px;
  }
</style>
