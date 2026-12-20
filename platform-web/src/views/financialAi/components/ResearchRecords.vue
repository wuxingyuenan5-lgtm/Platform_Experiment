<template>
  <div class="records">
    <details ref="panel">
      <summary>本机研究记录 · {{ records.length }} <small>仅此浏览器 · 最近 20 份</small></summary>
      <p v-if="!records.length">保存后的底稿可在这里查看和复核。</p>
      <details v-for="record in records" :key="record.savedAt" class="record">
        <summary
          >{{ record.title }}
          <small
            >{{ formatTime(record.savedAt) }} · {{ record.reviewed ? '已复核' : '草稿' }}</small
          ></summary
        >
        <section>
          <button type="button" @click="review(record)">{{
            record.reviewed ? '改回草稿' : '标记已复核'
          }}</button>
          <p v-if="record.question">研究问题 · {{ record.question }}</p>
          <pre>{{ record.text }}</pre>
          <p v-if="record.sources">{{ record.sources }}</p>
        </section>
      </details>
    </details>
    <span role="status">{{ feedback }}</span>
  </div>
</template>
<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { useUserStore } from '@/store/modules/user';

  type Draft = { title: string; text: string; date?: string; question?: string; sources?: string };
  type Note = Draft & { reviewed: boolean; savedAt: string };
  const props = defineProps<{ kind: 'daily' | 'stock' | 'news' }>();
  const account = useUserStore();
  const storageKey = computed(() => {
    const id = account.getAuthentication?.user.userId;
    return id == null ? '' : `vg-research:${id}:${props.kind}`;
  });
  const records = ref<Note[]>([]);
  const panel = ref<HTMLDetailsElement>();
  const feedback = ref('');
  const formatTime = (value: string) =>
    new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false });
  function read(): Note[] {
    if (!storageKey.value) return [];
    const value = JSON.parse(localStorage.getItem(storageKey.value) || '[]');
    if (
      !Array.isArray(value) ||
      value.some((item) => typeof item?.text !== 'string' || typeof item.savedAt !== 'string')
    )
      throw new Error();
    return value;
  }
  watch(
    storageKey,
    () => {
      records.value = [];
      feedback.value = '';
      if (panel.value) panel.value.open = false;
      try {
        records.value = read();
      } catch {
        feedback.value = '无法读取浏览器记录，请检查本地存储。';
      }
    },
    { immediate: true },
  );
  function change(update: (items: Note[]) => Note[], message: string) {
    if (!storageKey.value) {
      feedback.value = '请登录后保存。';
      return;
    }
    try {
      const next = update(read());
      localStorage.setItem(storageKey.value, JSON.stringify(next));
      records.value = next;
      feedback.value = message;
    } catch {
      feedback.value = '未保存，请检查浏览器存储权限与可用空间。';
    }
  }
  function save(draft: Draft) {
    if (!draft.text.trim()) return;
    change((items) => {
      if (
        items.some(
          (item) =>
            item.title === draft.title &&
            item.text === draft.text &&
            item.question === draft.question,
        )
      )
        return items;
      return [{ ...draft, reviewed: false, savedAt: new Date().toISOString() }, ...items].slice(
        0,
        20,
      );
    }, '已保存到本机');
  }
  function review(note: Note) {
    change(
      (items) =>
        items.map((item) =>
          item.savedAt === note.savedAt ? { ...item, reviewed: !note.reviewed } : item,
        ),
      '复核状态已更新',
    );
  }
  function previous(date: string) {
    return records.value
      .filter((item) => item.reviewed && item.date && item.date < date)
      .sort((a, b) => (b.date || '').localeCompare(a.date || ''))[0];
  }
  defineExpose({ save, previous });
</script>
<style scoped>
  .records {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    min-width: 0;
    color: var(--body);
    font-size: 13px;
    gap: 8px;
  }

  details {
    flex: 1;
    min-width: 0;
  }

  .record {
    padding: 10px 0;
    border-bottom: 1px solid var(--edge);
  }

  summary {
    color: var(--current);
    font-weight: 600;
    cursor: pointer;
    overflow-wrap: anywhere;
  }

  small {
    display: inline-block;
    margin-left: 6px;
    color: var(--dim);
    font-size: 12px;
    font-weight: 400;
  }

  section {
    margin-top: 10px;
    padding: 14px;
    border: 1px solid var(--edge);
    border-radius: 8px;
    background: var(--paper);
  }

  button {
    padding: 5px 10px;
    border: 1px solid var(--hair);
    border-radius: 6px;
    background: var(--surface);
    color: var(--current);
    cursor: pointer;
  }

  pre,
  p {
    margin: 8px 0 0;
    font: inherit;
    line-height: 1.75;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }

  span {
    color: var(--current);
  }

  @media print {
    .records {
      display: none;
    }
  }
</style>
