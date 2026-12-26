<template>
  <div class="research-topic">
    <label v-if="snapshot?.dates?.length" class="rt-tools">
      披露日期
      <select v-model="day">
        <option value="">最近披露</option>
        <option v-for="d in snapshot.dates" :key="d" :value="d">{{ d }}</option>
      </select>
    </label>
    <div v-if="busy || error || !data" class="rt-panel rt-feedback" role="status"
      >{{ busy ? '正在读取披露数据…' : error || (day || '') + ' 暂无龙虎榜披露' }}
      <button v-if="error" class="rt-btn" @click="load">重试</button>
      <button v-else-if="available" class="rt-btn" @click="day = available"
        >查看 {{ available }}</button
      >
    </div>
    <TopicTable
      v-else
      :title="selected.label"
      :columns="selected.columns"
      :rows="data[selected.key]"
    >
      <button
        v-for="item in tables"
        :key="item.key"
        class="rt-btn"
        :aria-pressed="selected.key === item.key"
        @click="selected = item"
        >{{ item.label }} {{ data[item.key].length }}</button
      >
      <span class="rt-muted"
        >东方财富 · {{ snapshot?.date }} {{ snapshot?.stale ? ' · 更新延迟' : '' }}</span
      >
    </TopicTable>
  </div>
</template>
<script setup lang="ts">
  import { computed, ref } from 'vue';
  import { tables } from './boardTopics';
  import { useResearchTopic } from '../../composables/useResearchTopic';
  import TopicTable from '../../components/TopicTable.vue';
  import type { TopicRow } from '../../components/topicTable';

  const props = defineProps<{ refreshKey: number }>();
  const day = ref('');
  const selected = defineModel<(typeof tables)[number]>({ required: true });
  const { data, snapshot, busy, error, load } = useResearchTopic<Record<string, TopicRow[]>>(() => [
    'lhb',
    day.value || undefined,
    props.refreshKey,
  ]);
  const available = computed(() => snapshot.value?.dates?.[0]);
</script>
