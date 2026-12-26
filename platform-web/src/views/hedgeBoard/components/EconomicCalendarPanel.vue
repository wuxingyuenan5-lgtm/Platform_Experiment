<template>
  <section class="macro-calendar-panel" aria-labelledby="economic-calendar-heading">
    <header class="calendar-heading">
      <div>
        <h2 id="economic-calendar-heading">宏观日历</h2>
        <small
          ><a href="https://wallstreetcn.com/calendar" target="_blank" rel="noopener noreferrer"
            >华尔街见闻财经日历 ↗</a
          >
          · 北京时间<span v-if="updated"> · 更新于 {{ updated }}</span></small
        >
      </div>
      <div class="calendar-controls">
        <button type="button" @click="jumpToMarket">跳至行情 ↓</button>
        <div class="calendar-pager" role="group" aria-label="日历视图">
          <button type="button" :aria-pressed="mode === 'week'" @click="mode = 'week'">周览</button>
          <button type="button" :aria-pressed="mode === 'month'" @click="mode = 'month'"
            >月览</button
          >
        </div>
        <label
          >地区
          <select v-model="region">
            <option value="cn-us">中国和美国</option>
            <option value="all">全部地区</option>
            <option value="custom">自选地区</option>
            <option v-for="item in regions" :key="item" :value="item">{{ item }}</option>
          </select>
        </label>
        <label
          >重要性
          <select v-model="importance">
            <option value="key">仅重点</option>
            <option value="2">二星及以上</option>
            <option value="0">全部</option>
          </select>
        </label>
        <button type="button" :disabled="loading" @click="load">{{
          loading ? '读取中…' : '刷新'
        }}</button>
      </div>
    </header>
    <fieldset v-if="region === 'custom'" class="calendar-regions">
      <legend>自选地区</legend>
      <label v-for="item in regions" :key="item">
        <input v-model="customRegions" type="checkbox" :value="item" />{{ item }}
      </label>
    </fieldset>
    <div class="calendar-range">
      <strong>{{ range.start }} 至 {{ range.end }}</strong>
      <div class="calendar-pager">
        <button type="button" @click="navigate(-1)"
          >‹ {{ mode === 'week' ? '前七天' : '上月' }}</button
        >
        <button type="button" @click="anchor = null">{{
          mode === 'week' ? '回到今天' : '本月'
        }}</button>
        <button type="button" @click="navigate(1)"
          >{{ mode === 'week' ? '后七天' : '下月' }} ›</button
        >
      </div>
    </div>
    <small v-if="groups.length" class="calendar-summary">
      {{
        importance === 'key'
          ? filtered.length + ' 项重点'
          : filtered.length + ' 项 · ' + keyCount + ' 项重点'
      }}
    </small>
    <p v-if="issue" class="calendar-notice" role="alert">{{ issue }}</p>
    <nav v-if="mode === 'month' && groups.length" class="calendar-month" aria-label="月览分周">
      <button
        v-for="group in groups"
        :key="group.start"
        type="button"
        @click="jumpToWeek(group.start)"
      >
        <strong>{{ shortDate(group.start) }} – {{ shortDate(group.end) }}</strong>
        <small v-for="(title, index) in group.preview" :key="index" :title="title">
          {{ title }}
        </small>
      </button>
    </nav>
    <nav
      v-if="mode === 'week' && weekDays.length > 1"
      class="calendar-pager calendar-days"
      aria-label="按日查看事件"
    >
      <button type="button" :aria-pressed="!selectedDay" @click="selectedDay = ''">全部</button>
      <button
        v-for="item in weekDays"
        :key="item.date"
        type="button"
        :aria-pressed="selectedDay === item.date"
        @click="selectedDay = selectedDay === item.date ? '' : item.date"
      >
        {{ shortDate(item.date) }} {{ weekday(item.date) }} · {{ item.rows.length }}
      </button>
    </nav>
    <div
      v-if="groups.length"
      class="calendar-table"
      tabindex="0"
      role="region"
      aria-label="期间经济事件"
    >
      <table>
        <thead>
          <tr>
            <th scope="col">日期</th><th scope="col">时间</th><th scope="col">地区 · 事件</th>
            <th v-if="importance !== 'key'" scope="col">重点 · 来源星级</th
            ><th scope="col" class="values">前值</th> <th scope="col" class="values">预期</th
            ><th scope="col" class="values">公布值</th>
          </tr>
        </thead>
        <template v-for="group in groups" :key="group.start">
          <tbody v-if="mode === 'month'" :id="'calendar-week-' + group.start" class="calendar-week">
            <tr
              ><th :colspan="importance === 'key' ? 6 : 7"
                >{{ shortDate(group.start) }} — {{ shortDate(group.end) }}</th
              ></tr
            >
          </tbody>
          <tbody
            v-for="day in group.days"
            v-show="!selectedDay || day.date === selectedDay"
            :key="day.date"
            class="calendar-day"
          >
            <tr
              v-for="(row, index) in day.rows"
              :key="index"
              :class="{ 'key-event': row.keyEvent }"
            >
              <th
                v-if="index === 0"
                :rowspan="day.rows.length"
                scope="rowgroup"
                class="calendar-date"
              >
                {{ shortDate(day.date)
                }}<small>{{ day.date === today ? '今天 · ' : '' }}{{ weekday(day.date) }}</small>
              </th>
              <td>{{ row.time ?? '待定' }}</td>
              <td class="event-title"
                ><small>{{ row.region || row.country || '—' }}</small> {{ row.displayEvent }}</td
              >
              <td v-if="importance !== 'key'">
                <span class="importance">
                  <span v-if="row.keyEvent" class="key-badge">重点</span>
                  <small>{{ row.stars ? row.stars + ' 星' : '—' }}</small>
                </span>
              </td>
              <td class="values">{{ calendarValue(row.previous) }}</td>
              <td class="values">{{ calendarValue(row.forecast) }}</td>
              <td
                class="values actual"
                :class="{ pending: row.actual == null || row.actual === '未公布' }"
              >
                {{ calendarValue(row.actual) }}
              </td>
            </tr>
          </tbody>
        </template>
      </table>
    </div>
    <p v-else-if="loading || (snapshot && !issue)" class="calendar-empty" role="status">
      {{ loading ? '正在读取经济事件…' : '期间没有符合筛选条件的事件。' }}
    </p>
  </section>
</template>

<script setup lang="ts">
  import {
    computed,
    onActivated,
    onBeforeUnmount,
    onDeactivated,
    onMounted,
    ref,
    shallowRef,
    watch,
  } from 'vue';
  import {
    getMacroCalendar,
    type MacroCalendarResponse,
    type MacroCalendarRow,
  } from '@/api/hedgeResearch';
  import { useResearchViewState } from '../composables/researchWorkspace';

  import { calendarImportance, calendarWindows, shiftCalendarDay } from './economicCalendar';

  const timeZone = 'Asia/Shanghai';
  const beijingDay = new Intl.DateTimeFormat('sv-SE', { timeZone });
  const shortWeekday = new Intl.DateTimeFormat('zh-CN', { weekday: 'short', timeZone });
  const snapshotTime = new Intl.DateTimeFormat('zh-CN', {
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone,
  });
  const today = ref(beijingDay.format(new Date()));
  let midnightTimer: number | undefined;
  function syncDay() {
    window.clearTimeout(midnightTimer);
    if (document.visibilityState === 'hidden') return;
    const now = new Date();
    today.value = beijingDay.format(now);
    const midnight = Date.parse(shiftCalendarDay(today.value, 1) + 'T00:00:00+08:00');
    midnightTimer = window.setTimeout(syncDay, midnight - now.getTime());
  }
  function startClock() {
    document.addEventListener('visibilitychange', syncDay);
    syncDay();
  }
  function stopClock() {
    document.removeEventListener('visibilitychange', syncDay);
    window.clearTimeout(midnightTimer);
  }
  onMounted(startClock);
  onActivated(startClock);
  onDeactivated(stopClock);
  const weekday = (day: string) => shortWeekday.format(new Date(day + 'T00:00:00Z'));
  const shortDate = (day: string) => day.slice(5).replace('-', '/');
  function calendarValue(value: string | number | null | undefined) {
    if (typeof value !== 'string') return value ?? '—';
    return value.replace(
      /^([+-]?\d+)\.(\d+)(%?)$/,
      (_value, whole: string, fraction: string, unit: string) => {
        const trimmed = fraction.replace(/0+$/, '');
        return whole + (trimmed ? '.' + trimmed : '') + unit;
      },
    );
  }

  const mode = useResearchViewState<'week' | 'month'>('economic-calendar-range-mode', 'week');
  // Persist manual navigation only. Returning to this workspace tomorrow should follow Beijing time.
  const anchor = useResearchViewState<string | null>('economic-calendar-range-anchor', null);
  const region = useResearchViewState('economic-calendar-region', 'cn-us');
  const customRegions = useResearchViewState<string[]>('economic-calendar-custom-regions', [
    '中国',
    '美国',
  ]);
  const importance = useResearchViewState('economic-calendar-importance', 'key');
  const snapshot = shallowRef<{
    rows: MacroCalendarRow[];
    missing: string[];
    fetchedAt: string;
    stale: boolean;
  }>();
  const loading = ref(false);
  const failed = ref(false);
  let ongoing: AbortController | null = null;

  const windows = computed(() => calendarWindows(mode.value, anchor.value ?? today.value));
  const range = computed(() => ({
    start: windows.value[0].start,
    end: windows.value.at(-1)!.end,
  }));
  const regions = computed(() => {
    const names = new Set([
      '中国',
      '美国',
      '日本',
      '英国',
      '欧元区',
      '加拿大',
      '澳大利亚',
      '新西兰',
      '瑞士',
    ]);
    for (const row of snapshot.value?.rows ?? []) {
      const name = row.region || row.country;
      if (name) names.add(name);
    }
    for (const name of customRegions.value) names.add(name);
    if (!['all', 'cn-us', 'custom'].includes(region.value)) names.add(region.value);
    return [...names];
  });
  const filtered = computed(() =>
    (snapshot.value?.rows ?? []).flatMap((row) => {
      const name = row.region || row.country;
      const matches =
        region.value === 'all' ||
        (region.value === 'custom' && customRegions.value.includes(name ?? '')) ||
        (region.value === 'cn-us' ? name === '中国' || name === '美国' : name === region.value);
      if (!matches) return [];
      const ranked = calendarImportance(row);
      if (importance.value === 'key' && !ranked.keyEvent) return [];
      if (importance.value === '2' && (ranked.stars ?? 0) < 2) return [];
      const displayEvent =
        ranked.fomcDecision && !/FOMC/i.test(row.event ?? '') ? `FOMC · ${row.event}` : row.event;
      return [{ ...row, ...ranked, displayEvent }];
    }),
  );
  const keyCount = computed(() => filtered.value.filter((row) => row.keyEvent).length);
  const groups = computed(() => {
    const byDay = new Map<string, typeof filtered.value>();
    for (const row of filtered.value) {
      const rows = byDay.get(row.date);
      if (rows) rows.push(row);
      else byDay.set(row.date, [row]);
    }
    return windows.value.flatMap((window) => {
      const days = [...byDay.entries()]
        .filter(([date]) => date >= window.start && date <= window.end)
        .map(([date, rows]) => ({ date, rows }));
      if (!days.length) return [];
      const featured = days.flatMap(({ rows }) => {
        const first = rows.find((row) => row.fomcDecision) ?? rows.find((row) => row.keyEvent);
        return first ? [first] : [];
      });
      const otherHeadlines = featured
        .filter((row) => !row.fomcDecision)
        .map((row) => row.event ?? '');
      const preview = featured.some((row) => row.fomcDecision)
        ? ['美联储 FOMC 利率决议', ...otherHeadlines].slice(0, 2)
        : otherHeadlines.slice(0, 2);
      return [{ ...window, days, preview }];
    });
  });
  const selectedDay = ref('');
  const weekDays = computed(() => groups.value.flatMap((group) => group.days));
  watch([weekDays, mode], () => {
    if (
      mode.value !== 'week' ||
      weekDays.value.length <= 1 ||
      !weekDays.value.some((day) => day.date === selectedDay.value)
    ) {
      selectedDay.value = '';
    }
  });
  function jumpToMarket(event: MouseEvent) {
    const panel = (event.currentTarget as HTMLElement).closest('.macro-calendar-panel');
    const market = panel?.parentElement?.querySelector<HTMLElement>('#macro-market');
    if (!market) return;
    market.tabIndex = -1;
    market.focus({ preventScroll: true });
    market.scrollIntoView({ block: 'start', inline: 'nearest' });
  }
  function jumpToWeek(day: string) {
    document.getElementById('calendar-week-' + day)?.scrollIntoView({
      block: 'start',
      inline: 'nearest',
    });
  }
  const updated = computed(() => {
    const ms = Date.parse(snapshot.value?.fetchedAt ?? '');
    return Number.isFinite(ms) ? snapshotTime.format(ms) : '';
  });
  const issue = computed(() => {
    if (failed.value)
      return snapshot.value ? '刷新失败，保留上次取得的事件。' : '日历暂时无法读取，请刷新重试。';
    const incomplete = snapshot.value?.missing;
    if (incomplete?.length) {
      const dates =
        incomplete.length <= 4
          ? incomplete.map(shortDate).join('、')
          : incomplete.length + ' 个日期';
      return dates + '的事件未完整取得。';
    }
    return snapshot.value?.stale ? '当前显示最近取得的事件。' : '';
  });
  function navigate(direction: number) {
    if (mode.value === 'week') {
      const next = shiftCalendarDay(range.value.start, direction * 7);
      anchor.value = next === today.value ? null : next;
    } else {
      const date = new Date(range.value.start + 'T00:00:00Z');
      date.setUTCMonth(date.getUTCMonth() + direction);
      const next = date.toISOString().slice(0, 10);
      anchor.value = next.slice(0, 7) === today.value.slice(0, 7) ? null : next;
    }
  }
  async function load() {
    ongoing?.abort();
    const controller = new AbortController();
    ongoing = controller;
    loading.value = true;
    failed.value = false;
    const requests = windows.value;
    const outcomes = await Promise.allSettled(
      requests.map((window) => getMacroCalendar(window, controller.signal)),
    );
    if (ongoing !== controller) return;
    loading.value = false;
    const rows: MacroCalendarRow[] = [];
    const missing: string[] = [];
    const snapshots: MacroCalendarResponse[] = [];
    outcomes.forEach((outcome, index) => {
      const { start, end } = requests[index];
      const result = outcome.status === 'fulfilled' ? outcome.value : null;
      if (
        result &&
        result.status !== 'error' &&
        result.startDate === start &&
        result.endDate === end
      ) {
        snapshots.push(result);
        rows.push(...result.rows.filter(({ date }) => date >= start && date <= end));
        const dates = result.errors
          ?.map(({ date }) => date)
          .filter((date): date is string => !!date);
        if (dates?.length) missing.push(...dates);
        if (result.status !== 'partial' || dates?.length) return;
      }
      for (let day = start; day <= end; day = shiftCalendarDay(day, 1)) missing.push(day);
    });
    if (!snapshots.length) failed.value = true;
    else {
      snapshot.value = {
        rows: rows.sort(
          (a, b) =>
            a.date.localeCompare(b.date) ||
            String(a.time ?? '99:99').localeCompare(String(b.time ?? '99:99')),
        ),
        missing: [...new Set(missing)],
        fetchedAt:
          snapshots
            .map(({ fetchedAt }) => fetchedAt)
            .filter(Boolean)
            .sort()[0] || '',
        stale: snapshots.some(({ status }) => status === 'stale'),
      };
    }
  }
  watch(
    () => range.value.start + ':' + range.value.end,
    () => {
      snapshot.value = undefined;
      void load();
    },
    { immediate: true },
  );
  onBeforeUnmount(() => {
    stopClock();
    ongoing?.abort();
    ongoing = null;
  });
</script>

<style scoped>
  .calendar-regions {
    display: flex;
    flex-wrap: wrap;
    gap: 5px 12px;
    margin: 10px 0;
    padding: 6px 10px 10px;
    border: 1px solid #dbe4ed;
    border-radius: 6px;
    font-size: 12px;
  }

  .calendar-regions label {
    display: inline-flex;
    gap: 4px;
    align-items: center;
  }

  .macro-calendar-panel {
    min-width: 0;
    margin-bottom: 18px;
    padding: 20px;
    border: 1px solid #dbe4ed;
    border-radius: 12px;
    background: #fff;
    color: #20364b;
  }

  .calendar-heading,
  .calendar-range,
  .calendar-controls,
  .calendar-pager {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
  }

  .calendar-heading,
  .calendar-range {
    justify-content: space-between;
  }

  h2 {
    margin: 0 0 3px;
    font-size: 18px;
  }

  small,
  label,
  .calendar-empty {
    color: #526a80;
    font-size: 12px;
  }

  a {
    color: inherit;
  }

  button,
  select {
    padding: 4px 9px;
    border: 1px solid #d4dfe9;
    border-radius: 6px;
    background: #fff;
    color: #284963;
    font: inherit;
    cursor: pointer;
  }

  button:focus-visible,
  select:focus-visible {
    outline: 2px solid #387ed8;
    outline-offset: 1px;
  }

  button:disabled {
    opacity: 0.65;
    cursor: wait;
  }

  .calendar-controls,
  .calendar-pager {
    font-size: 12px;
  }

  .calendar-controls label {
    display: flex;
    align-items: center;
    gap: 5px;
  }

  .calendar-range {
    margin: 14px 0 8px;
    padding-top: 12px;
    border-top: 1px solid #e3eaf2;
    font-size: 13px;
  }

  button[aria-pressed='true'] {
    border-color: #aac6e9;
    background: #edf4ff;
    color: #245da3;
    font-weight: 600;
  }

  .calendar-summary {
    display: block;
    margin-bottom: 8px;
  }

  .calendar-notice {
    margin: 8px 0;
    color: #8a5626;
    font-size: 13px;
  }

  .calendar-month {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 144px), 1fr));
    gap: 6px;
    margin-bottom: 10px;
  }

  .calendar-month button {
    min-width: 0;
    padding: 6px 8px;
    text-align: left;
  }

  .calendar-month small {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .calendar-days {
    flex-wrap: wrap;
    gap: 4px;
    margin: 6px 0;
  }

  .calendar-table {
    max-width: 100%;
    overflow: auto;
  }

  table {
    width: 100%;
    min-width: 605px;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  thead th {
    color: #526a80;
    font-size: 12px;
    white-space: nowrap;
  }

  th,
  td {
    padding: 7px 9px;
    border-bottom: 1px solid #edf1f5;
    text-align: left;
  }

  td:not(.event-title) {
    white-space: nowrap;
  }

  .values {
    text-align: right;
  }

  .calendar-week th {
    background: #edf3f9;
    color: #385779;
    font-size: 12px;
  }

  .calendar-date {
    min-width: 76px;
    color: #40566f;
    vertical-align: top;
    white-space: nowrap;
  }

  .calendar-date small {
    display: block;
    font-weight: 400;
  }

  .calendar-day + .calendar-day tr:first-child > * {
    border-top: 2px solid #e5ebf2;
  }

  .event-title {
    font-weight: 500;
  }

  .key-event .event-title {
    color: #173e6b;
    font-weight: 650;
  }

  .event-title small {
    margin-right: 4px;
    font-weight: 400;
  }

  .importance {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .key-badge {
    padding: 1px 5px;
    border-radius: 4px;
    background: #eaf2ff;
    color: #245d9f;
    font-size: 11px;
  }

  .actual {
    font-weight: 600;
  }

  .actual.pending {
    color: #65758a;
    font-size: 12px;
    font-weight: 400;
  }

  @media (max-width: 640px) {
    .macro-calendar-panel {
      padding: 12px;
    }

    .calendar-table th,
    .calendar-table td {
      padding: 6px 4px;
    }

    .calendar-date {
      min-width: 52px;
    }

    .event-title {
      width: min(43vw, 160px);
    }
  }
</style>
