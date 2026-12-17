<template>
  <div class="rt-table">
    <div class="rt-tools">
      <strong>{{ title }}</strong
      ><span class="rt-muted">{{ sorted.length }} 条</span>
      <slot></slot>
      <input
        v-if="!noSearch"
        v-model.trim="query"
        type="search"
        :aria-label="'搜索' + title"
        placeholder="名称、代码或关键词"
      />
    </div>
    <div class="rt-scroll">
      <table :aria-label="title">
        <thead
          ><tr
            ><th
              v-for="[key, label] in columns"
              :key="key"
              :aria-sort="sortKey === key ? (desc ? 'descending' : 'ascending') : 'none'"
            >
              <button type="button" @click="order(key)"
                >{{ label }} <span>{{ sortKey === key ? (desc ? '↓' : '↑') : '↕' }}</span></button
              >
            </th></tr
          ></thead
        >
        <tbody
          ><tr v-for="(row, i) in sorted.slice(0, limit)" :key="i">
            <td
              v-for="([key, , fmt], j) in columns"
              :key="key"
              :class="{
                wide: fmt === 'text' || fmt === 'link',
                pos: fmt === 'signed' && Number(row[key]) > 0,
                neg: fmt === 'signed' && Number(row[key]) < 0,
              }"
            >
              <a
                v-if="fmt === 'link' && safeUrl(row.url)"
                :href="String(row.url)"
                target="_blank"
                rel="noopener noreferrer"
                >{{ display(row[key]) }}</a
              >
              <template v-else>{{ display(row[key], fmt) }}</template>
              <small v-if="j === 0 && key === 'name' && row.code">{{ row.code }}</small>
            </td>
          </tr></tbody
        >
      </table>
    </div>
    <p v-if="!sorted.length" class="rt-feedback">{{
      query ? '未找到匹配记录' : empty || '本期暂无记录'
    }}</p>
    <button v-if="limit < sorted.length" class="rt-btn" @click="limit += 60"
      >再显示 {{ Math.min(sorted.length - limit, 60) }} 条</button
    >
  </div>
</template>
<script setup lang="ts">
  import './researchTopics.less';
  import { computed, ref, watch } from 'vue';
  import { display, type TopicColumn, type TopicRow } from './topicTable';

  const props = defineProps<{
    title: string;
    rows: TopicRow[];
    columns: TopicColumn[];
    noSearch?: boolean;
    empty?: string;
  }>();
  const query = ref(''),
    sortKey = ref(''),
    desc = ref(true),
    limit = ref(60);
  function safeUrl(url: unknown) {
    return typeof url === 'string' && /^https:\/\//i.test(url);
  }
  function order(key: string) {
    if (sortKey.value === key && !desc.value) sortKey.value = '';
    else {
      desc.value = sortKey.value !== key || !desc.value;
      sortKey.value = key;
    }
  }
  watch([query, sortKey, () => props.rows], () => (limit.value = 60));
  watch(
    () => props.title,
    () => {
      query.value = '';
      sortKey.value = '';
    },
  );
  const sorted = computed(() => {
    const kw = query.value.toLowerCase(),
      k = sortKey.value;
    const result = props.rows.filter(
      (row) =>
        !kw ||
        [row.code, ...props.columns.map(([field]) => row[field])].some(
          (v) => v != null && String(v).toLowerCase().includes(kw),
        ),
    );
    if (!k) return result;
    return result.sort((a, b) => {
      const x = a[k],
        y = b[k];
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      return (
        (desc.value ? -1 : 1) *
        (typeof x === 'number' && typeof y === 'number'
          ? x - y
          : String(x).localeCompare(String(y), 'zh-CN', { numeric: true }))
      );
    });
  });
</script>
