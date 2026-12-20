<template>
  <section ref="panel" class="event-calendar">
    <header
      ><div><h2>事件日历</h2></div
      ><button v-if="canSave" :disabled="loading || saving || !!draft || !loaded" @click="edit()"
        >添加事件</button
      ></header
    >
    <p v-if="error" role="alert"
      >{{ error }} <button :disabled="loading || saving" @click="load">重新载入</button></p
    >
    <p v-if="notice" role="status">{{ notice }}</p>
    <form v-if="draft" @submit.prevent="commit">
      <label>事件<input v-model.trim="draft.title" required maxlength="160" /></label>
      <label>日期<input v-model="draft.date" type="date" required /></label>
      <label
        >时间精度<select v-model="draft.precision"
          ><option value="day">确定日期</option
          ><option value="around">前后</option
          ><option value="month">月份</option></select
        ></label
      >
      <label
        >来源链接<input
          v-model.trim="draft.sourceUrl"
          type="url"
          pattern="https?://.+"
          maxlength="1000"
          placeholder="https://"
      /></label>
      <label class="wide"
        >观察与判定条件<textarea
          v-model.trim="draft.criterion"
          rows="3"
          maxlength="1800"
        ></textarea>
      </label>
      <label
        >状态<select v-model="draft.status"
          ><option value="watching">关注中</option
          ><option value="confirmed">已验证</option
          ><option value="cancelled">已取消</option></select
        ></label
      >
      <label class="wide"
        >实际结果<textarea v-model.trim="draft.outcome" rows="2" maxlength="1800"></textarea>
      </label>
      <div class="wide"
        ><button :disabled="saving || loading || !loaded || !draft.title">{{
          saving ? '保存中…' : '保存事件'
        }}</button
        ><button
          type="button"
          :disabled="saving"
          @click="
            draft = null;
            notice = '';
          "
          >取消</button
        ></div
      >
    </form>
    <div class="filters"
      ><input v-model="search" aria-label="搜索日历" placeholder="搜索事件或条件" />
      <select v-model="status" aria-label="日历状态">
        <option value="">全部状态</option
        ><option value="watching">关注中</option>
        <option value="due">到期待复核</option
        ><option value="confirmed">已验证</option
        ><option value="cancelled">已取消</option>
      </select>
      <label v-if="status !== 'due'"
        ><input v-model="showPast" type="checkbox" />显示过去事件</label
      ></div
    >
    <div class="table-scroll"
      ><table
        ><thead
          ><tr
            ><th>时间</th><th>事件</th><th>观察与判定</th><th>结果</th
            ><th v-if="canSave">操作</th></tr
          ></thead
        ><tbody>
          <tr v-for="event in visible" :key="event.id"
            ><td
              >{{ event.precision === 'month' ? event.date.slice(0, 7) : event.date
              }}{{ event.precision === 'around' ? ' 前后' : ''
              }}<small>{{ countdown(event) }}</small></td
            ><td
              ><a
                v-if="event.sourceUrl"
                :href="event.sourceUrl"
                target="_blank"
                rel="noopener noreferrer"
                >{{ event.title }} ↗</a
              ><template v-else>{{ event.title }}</template></td
            ><td>{{ event.criterion || '—' }}</td
            ><td
              ><span>{{
                { watching: '关注中', confirmed: '已验证', cancelled: '已取消' }[event.status]
              }}</span
              ><p>{{ event.outcome }}</p></td
            ><td v-if="canSave"
              ><button :disabled="saving || loading || !!draft || !loaded" @click="edit(event)"
                >编辑</button
              ><button @click="remove(event)" :disabled="saving || loading || !!draft || !loaded"
                >移除</button
              ></td
            ></tr
          >
          <tr v-if="!visible.length"
            ><td colspan="5">{{
              loading ? '正在加载…' : events.length ? '没有符合条件的事件' : '暂无事件'
            }}</td></tr
          >
        </tbody></table
      ></div
    >
  </section>
</template>
<script setup lang="ts">
  import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue';
  import { useUserStore } from '@/store/modules/user';
  import { hasPermission } from '@/access/userAccess';
  import { loadWorkspace, saveWorkspace, type CalendarEvent } from '@/api/workspace';

  const events = ref<CalendarEvent[]>([]),
    draft = ref<CalendarEvent | null>(null),
    search = ref(''),
    showPast = ref(false),
    saving = ref(false),
    loading = ref(true),
    error = ref('');
  const user = useUserStore();
  const canSave = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'profile.update_self'),
  );
  const panel = ref<HTMLElement>(),
    loaded = ref(false),
    notice = ref(''),
    status = ref('');
  type Seed = Pick<CalendarEvent, 'id' | 'title' | 'criterion' | 'sourceUrl' | 'date'>;
  let pendingSeed: Seed | undefined;
  function addMarketEvent(seed: Seed) {
    panel.value?.scrollIntoView({ block: 'nearest' });
    if (!canSave.value) return;
    if (draft.value || saving.value) {
      notice.value = '请先保存或取消正在编辑的事件。';
      return;
    }
    if (loading.value || !loaded.value) {
      pendingSeed = seed;
      return;
    }
    const saved = events.value.find((e) => e.id === seed.id);
    if (saved) {
      edit(saved);
      notice.value = '已加入日历，可编辑原记录。';
    } else {
      edit({ ...seed, precision: 'day', status: 'watching', outcome: '' });
      notice.value = seed.date ? '请核对截止日期和判定条件。' : '原题未提供到期时间，请选择日期。';
    }
  }
  defineExpose({ addMarketEvent });
  let version = 0,
    generation = 0;
  const today = ref(new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Shanghai' }));
  const clock = setInterval(() => {
    today.value = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Shanghai' });
  }, 60000);
  onBeforeUnmount(() => {
    clearInterval(clock);
    generation++;
  });
  const visible = computed(() =>
    events.value
      .filter(
        (e) =>
          (status.value === 'due'
            ? e.status === 'watching' &&
              (e.precision === 'month'
                ? e.date.slice(0, 7) < today.value.slice(0, 7)
                : e.date <= today.value)
            : (!status.value || e.status === status.value) &&
              (showPast.value ||
                (e.precision === 'month'
                  ? e.date.slice(0, 7) >= today.value.slice(0, 7)
                  : e.date >= today.value))) &&
          (e.title + e.criterion + e.outcome)
            .toLowerCase()
            .includes(search.value.trim().toLowerCase()),
      )
      .sort((a, b) => a.date.localeCompare(b.date)),
  );
  function countdown(e: CalendarEvent) {
    if (e.precision === 'month') return '月份待定';
    const days = Math.round((Date.parse(e.date) - Date.parse(today.value)) / 86400000);
    return days === 0 ? '今天' : days > 0 ? `${days}天后` : `${-days}天前`;
  }
  async function load() {
    const active = ++generation;
    loading.value = true;
    loaded.value = false;
    error.value = '';
    try {
      const r = await loadWorkspace<CalendarEvent>('events');
      if (active !== generation) return;
      events.value = r.items;
      version = r.rowVersion;
      loaded.value = true;
      if (draft.value) {
        draft.value = null;
        notice.value = '已载入最新日历，请重新核对后编辑。';
      }
    } catch {
      if (active === generation) error.value = '事件日历读取失败。';
    } finally {
      if (active === generation) {
        loading.value = false;
        if (loaded.value && pendingSeed) {
          addMarketEvent(pendingSeed);
          pendingSeed = undefined;
        }
      }
    }
  }
  function edit(e?: CalendarEvent) {
    notice.value = '';
    draft.value = e
      ? { ...e }
      : {
          id: crypto.randomUUID(),
          date: today.value,
          precision: 'day',
          title: '',
          criterion: '',
          outcome: '',
          sourceUrl: '',
          status: 'watching',
        };
  }
  async function persist(next: CalendarEvent[]) {
    if (loading.value || saving.value || !loaded.value || !canSave.value) return false;
    const active = generation;
    saving.value = true;
    error.value = '';
    try {
      const r = await saveWorkspace('events', next, version);
      if (active !== generation) return false;
      events.value = r.items;
      version = r.rowVersion;
      return true;
    } catch {
      if (active === generation)
        error.value = '保存失败，请重试。若日历已在其他页面修改，重新载入会放弃本次编辑。';
      return false;
    } finally {
      if (active === generation) saving.value = false;
    }
  }
  async function commit() {
    if (!draft.value) return;
    const next = events.value.filter((e) => e.id !== draft.value!.id);
    next.push({ ...draft.value });
    if (await persist(next)) {
      if (draft.value.date < today.value) showPast.value = true;
      status.value = '';
      search.value = '';
      notice.value = '事件已保存';
      draft.value = null;
    }
  }
  async function remove(event: CalendarEvent) {
    if (!window.confirm('移除「' + event.title + '」？')) return;
    if (await persist(events.value.filter((e) => e.id !== event.id))) notice.value = '已移除事件';
  }
  onMounted(load);
  watch(
    () => user.getUserInfo.userId,
    () => {
      events.value = [];
      pendingSeed = undefined;
      notice.value = '';
      draft.value = null;
      saving.value = false;
      void load();
    },
  );
</script>
<style scoped>
  .event-calendar {
    min-width: 0;
    margin: 14px 0;
    padding: 14px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font-size: 13px;
  }

  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  h2 {
    margin: 0;
    font-size: 18px;
  }

  header p,
  small {
    color: #708397;
    font-size: 12px;
  }

  small {
    display: block;
    margin-top: 6px;
  }

  button,
  input,
  select,
  textarea {
    padding: 7px 10px;
    border: 1px solid #d7e2ed;
    border-radius: 6px;
    background: var(--strategy-surface);
    color: inherit;
    font: inherit;
  }

  button {
    margin-right: 5px;
    cursor: pointer;
  }

  button:disabled {
    opacity: 0.5;
  }

  form {
    display: grid;
    grid-template-columns: 1fr 1fr;
    margin: 14px 0;
    padding: 16px;
    border-radius: 8px;
    background: var(--strategy-surface-2);
    gap: 12px;
  }

  label {
    display: grid;
    min-width: 0;
    gap: 5px;
  }

  .wide {
    grid-column: 1/-1;
  }

  .filters {
    display: flex;
    gap: 16px;
    align-items: center;
    margin: 14px 0;
  }

  .filters label {
    display: flex;
    align-items: center;
  }

  .table-scroll {
    overflow: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }

  th {
    background: var(--strategy-surface-2);
    text-align: left;
  }

  th,
  td {
    padding: 12px;
    border-bottom: 1px solid #e6edf4;
    vertical-align: top;
  }

  td {
    min-width: 110px;
    max-width: 300px;
    overflow-wrap: anywhere;
    white-space: pre-wrap;
  }

  td:nth-child(3) {
    min-width: 230px;
  }

  a {
    color: #2864ec;
  }

  input,
  textarea,
  select {
    min-width: 0;
    max-width: 100%;
  }

  @media (max-width: 600px) {
    form {
      grid-template-columns: 1fr;
    }

    .filters {
      flex-wrap: wrap;
    }
  }
</style>
