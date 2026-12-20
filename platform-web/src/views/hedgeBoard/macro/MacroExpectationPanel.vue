<template>
  <section ref="motionPlot" class="macro-expectation-panel">
    <header class="panel-header">
      <div>
        <h2>Polymarket</h2>
      </div>
      <div class="panel-actions">
        <ResearchSourceState v-if="sourceMeta" :meta="sourceMeta" />
        <button type="button" :aria-expanded="calendarOpen" @click="toggleCalendar"
          >事件日历</button
        >
        <button type="button" :disabled="loading" @click="load(true)">{{
          loading ? '刷新中…' : '刷新'
        }}</button>
        <button
          type="button"
          :aria-expanded="expanded"
          aria-controls="macro-expectation-content"
          @click="expanded = !expanded"
          >{{ expanded ? '收起' : '展开' }}</button
        >
      </div>
    </header>

    <EventValidationCalendar v-if="calendarMounted" v-show="calendarOpen" ref="calendar" />
    <div v-if="expanded" id="macro-expectation-content">
      <div v-if="error" class="error-state" role="alert">{{ error }}</div>
      <div v-if="loading && !response" class="loading-state">正在读取市场预期数据…</div>
      <div v-else-if="events.length" class="category-list">
        <div class="event-tools">
          <input
            v-model="search"
            type="search"
            aria-label="搜索事件"
            placeholder="搜索事件或英文原题"
          />
          <select v-model="order" aria-label="事件排序">
            <option value="category">按主题分组</option>
            <option value="expiry">最早到期优先</option>
            <option value="change1d">1 日变动幅度优先</option>
            <option value="change7d">7 日变动幅度优先</option>
          </select>
          <select v-model="topic" aria-label="事件主题">
            <option value="">全部主题</option>
            <option v-for="category in categories" :key="category" :value="category">{{
              categoryLabel(category)
            }}</option>
          </select>
          <select v-model.number="expiresIn" aria-label="到期区间">
            <option :value="0">不限到期日</option
            ><option :value="7">7 日内到期</option>
            <option :value="30">30 日内到期</option>
          </select>
          <select v-model.number="range" aria-label="概率走势范围">
            <option :value="0">全部走势</option
            ><option :value="30">近 30 日走势</option>
            <option :value="7">近 7 日走势</option
            ><option :value="1">近 1 日走势</option>
          </select>
          <small role="status">{{ matched.length }} 项 · 北京时间</small>
        </div>
        <div v-if="!matched.length" class="category-empty">
          没有匹配的事件。<button type="button" @click="resetFilters">清空搜索</button>
        </div>
        <section
          v-for="group in groupedEvents"
          :key="group.category || order"
          class="category-section"
        >
          <header v-if="group.category"
            ><h3>{{ categoryLabel(group.category) }}</h3
            ><span>{{ group.events.length }}项</span></header
          >
          <div class="event-grid">
            <article v-for="event in group.events" :key="event.id" class="event-card">
              <div class="event-card__header">
                <span>{{ group.category ? '市场隐含概率' : categoryLabel(event.category) }}</span>
                <strong>{{ formatProbability(event.probability) }}</strong>
              </div>
              <h4 :title="event.originalLabel || undefined">{{ event.label }}</h4>
              <ProbabilityCurve
                v-if="event.chart.count"
                :chart="event.chart"
                :label="event.label"
              />
              <p v-if="event.chart.count < 2" class="history-empty">{{
                event.chart.count ? '仅有一次观测，尚无历史走势' : '暂无历史观测'
              }}</p>
              <div class="event-metrics">
                <span
                  >1日
                  <b :class="changeTone(event.chart.change1d)">{{
                    formatChange(event.chart.change1d)
                  }}</b></span
                >
                <span
                  >7日
                  <b :class="changeTone(event.chart.change7d)">{{
                    formatChange(event.chart.change7d)
                  }}</b></span
                >
                <span v-if="event.expiry !== null"
                  >{{ event.expiry <= now ? '已到期' : '到期' }}
                  <b>{{ formatTime(event.expiry) }}</b></span
                >
              </div>
              <footer>
                <span>{{
                  event.chart.lastAt == null
                    ? '暂无观测时间'
                    : '更新 ' + formatTime(event.chart.lastAt)
                }}</span>
                <button v-if="canSave" type="button" @click="addEvent(event)">加入日历</button>
                <a
                  :href="event.sourceUrl || response?.sourceUrl || dataFileUrl"
                  target="_blank"
                  rel="noopener noreferrer"
                  >查看来源</a
                >
              </footer>
            </article>
          </div>
        </section>
      </div>
      <div v-else-if="!error" class="empty-state" role="status">{{ emptyMessage }}</div>
    </div>
  </section>
</template>

<script setup lang="ts">
  import { useChartReveal } from '@/hooks/web/chartMotion';
  import { watch, computed, nextTick, onMounted, onBeforeUnmount, ref, shallowRef } from 'vue';
  import { hasPermission } from '@/access/userAccess';
  import { useUserStore } from '@/store/modules/user';
  import EventValidationCalendar from '../components/EventValidationCalendar.vue';
  import {
    getMacroExpectations,
    type MacroExpectationEvent,
    type MacroExpectationResponse,
    type ResearchSourceMeta,
  } from '@/api/hedgeResearch';
  import ResearchSourceState from '../research/components/ResearchSourceState.vue';

  import { probabilityHistory, probabilityValue, formatTime } from './probabilityHistory';
  import ProbabilityCurve from './ProbabilityCurve.vue';
  import { useResearchSnapshots, useResearchViewState } from '../composables/researchWorkspace';

  const snapshots = useResearchSnapshots();
  const controller = new AbortController();
  onBeforeUnmount(() => controller.abort());
  const dataFileUrl = 'https://polymarket.com/markets';

  const response = shallowRef<MacroExpectationResponse | null>(null);
  const search = useResearchViewState('expectations-search', '');
  const topic = useResearchViewState('expectations-topic', '');
  const range = useResearchViewState('expectations-range', 0);
  const expiresIn = useResearchViewState('expectations-expiry', 0);
  const now = ref(Date.now());
  const clock = setInterval(() => {
    now.value = Date.now();
  }, 60000);
  onBeforeUnmount(() => clearInterval(clock));
  const user = useUserStore();
  const canSave = computed(() =>
    hasPermission(user.getAuthentication?.permissions || [], 'profile.update_self'),
  );
  const calendarOpen = ref(false),
    calendarMounted = ref(false);
  const calendar = ref<InstanceType<typeof EventValidationCalendar>>();
  function toggleCalendar() {
    calendarMounted.value = true;
    calendarOpen.value = !calendarOpen.value;
  }
  async function addEvent(event: (typeof events.value)[number]) {
    if (!calendarOpen.value) toggleCalendar();
    await nextTick();
    calendar.value?.addMarketEvent({
      id: 'polymarket-' + event.id,
      title: event.label.slice(0, 160),
      date: event.expiry == null ? '' : formatTime(event.expiry).slice(0, 10),
      sourceUrl: event.sourceUrl || '',
      criterion: [
        event.originalLabel,
        (event.chart.lastAt == null ? '' : formatTime(event.chart.lastAt) + ' 北京时间 · ') +
          '市场隐含概率 ' +
          formatProbability(event.probability),
        event.expiry == null ? '' : '到期 ' + formatTime(event.expiry) + ' 北京时间',
      ]
        .filter(Boolean)
        .join('\n'),
    });
  }
  function resetFilters() {
    search.value = '';
    topic.value = '';
    expiresIn.value = 0;
  }
  const order = useResearchViewState<'category' | 'expiry' | 'change1d' | 'change7d'>(
    'expectations-order',
    'category',
  );
  const loading = ref(false);
  const error = ref('');
  const props = defineProps<{ initiallyExpanded?: boolean }>();
  const expanded = ref(props.initiallyExpanded ?? true);

  const events = computed(() =>
    (response.value?.events || []).map((event) => {
      const expiry = Date.parse(event.expiryAt || '');
      return {
        ...event,
        chart: probabilityHistory(event.history, range.value),
        expiry: Number.isFinite(expiry) ? expiry : null,
      };
    }),
  );
  const sourceMeta = computed<ResearchSourceMeta | null>(() => {
    if (!response.value) return null;
    const status: ResearchSourceMeta['status'] = error.value
      ? 'stale'
      : response.value.status === 'not_configured'
      ? 'no_data'
      : response.value.status;
    return {
      source: response.value.source,
      sourceTimestamp: response.value.updatedAt,
      fetchedAt: response.value.updatedAt,
      status,
      isStale: status === 'stale',
      message:
        response.value.status === 'not_configured' ? '官方数据源尚未配置，未生成替代概率' : null,
    };
  });
  const emptyMessage = computed(() => {
    if (!response.value) return '暂无可用的市场预期事件。';
    return {
      ready: '暂无可用的市场预期事件。',
      no_data: '当前配置未产生可用的市场预期数据。',
      not_configured: '市场预期官方数据源尚未配置。',
      stale: '上一份有效数据暂无事件。',
      error: '市场预期数据暂不可用。',
    }[response.value.status];
  });
  const categories = computed(() => [...new Set(events.value.map((event) => event.category))]);
  const matched = computed(() => {
    const keyword = search.value.trim().toLowerCase();
    return events.value.filter(
      (event) =>
        (!topic.value || topic.value === event.category) &&
        (!expiresIn.value ||
          (event.expiry != null &&
            event.expiry > now.value &&
            event.expiry - now.value <= expiresIn.value * 86400000)) &&
        [event.label, event.originalLabel, categoryLabel(event.category)].some((name) =>
          name?.toLowerCase().includes(keyword),
        ),
    );
  });
  const groupedEvents = computed(() => {
    const sort = order.value;
    if (sort === 'category') {
      return categories.value
        .map((category) => ({
          category,
          events: matched.value.filter((event) => event.category === category),
        }))
        .filter((group) => group.events.length);
    }
    const rank = (event: (typeof events.value)[number]) => {
      if (sort === 'expiry') return event.expiry ?? Infinity;
      const change = event.chart[sort];
      return change === null ? Infinity : -Math.abs(change);
    };
    return [{ category: null, events: [...matched.value].sort((a, b) => rank(a) - rank(b)) }];
  });

  async function load(force = false) {
    loading.value = true;
    error.value = '';
    try {
      const next =
        (!force && snapshots.get<MacroExpectationResponse>('expectations')) ||
        (await getMacroExpectations({ signal: controller.signal, refresh: force }));
      if (controller.signal.aborted) return;
      if (next.status === 'error') throw new Error('事件概率来源不可用');
      response.value = next;
      if (
        topic.value &&
        !categories.value.includes(topic.value as MacroExpectationEvent['category'])
      )
        topic.value = '';
      snapshots.set('expectations', next);
    } catch {
      if (controller.signal.aborted) return;
      error.value = response.value
        ? '刷新失败，仍显示上次读取的事件。'
        : '事件概率读取失败，请重试。';
    } finally {
      loading.value = false;
    }
  }

  function categoryLabel(category: MacroExpectationEvent['category']) {
    return {
      monetary_policy: '货币政策',
      macro: '宏观经济',
      geopolitics: '地缘政治',
      election: '选举与政策',
    }[category];
  }

  function formatProbability(value: string | number) {
    const parsed = probabilityValue(value);
    return parsed == null ? '—' : `${parsed.toFixed(1)}%`;
  }

  function formatChange(value: number | null) {
    return value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(1)}pp`;
  }

  function changeTone(value: number | null) {
    return value == null ? '' : value > 0 ? 'is-positive' : value < 0 ? 'is-negative' : '';
  }

  onMounted(() => void load());
  const motionPlot = ref<HTMLElement | SVGElement>();
  const reveal = useChartReveal(motionPlot);
  watch([response, expanded], () => void reveal(), { flush: 'post' });
</script>

<style scoped lang="less">
  .macro-expectation-panel {
    margin: 14px 0 32px;
    padding: 18px;
    border: 1px solid var(--strategy-border);
    border-radius: 14px;
    background: var(--strategy-surface);
    box-shadow: 0 4px 16px rgb(15 23 42 / 4.5%);
  }

  .panel-header,
  .panel-actions,
  .category-section > header,
  .event-card__header,
  .event-metrics,
  .event-card footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .panel-header {
    align-items: flex-start;
  }

  .panel-header p {
    margin: 0 0 3px;
    color: var(--strategy-text-4);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.12em;
  }

  h2,
  h3,
  h4 {
    margin: 0;
    color: var(--strategy-text-1);
  }

  h2 {
    font-size: 18px;
  }

  h3 {
    font-size: 15px;
  }

  h4 {
    min-height: 44px;
    margin-top: 10px;
    font-size: 14px;
    line-height: 1.55;
  }

  .panel-actions {
    flex-wrap: wrap;
    justify-content: flex-end;
  }

  .event-tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    color: var(--strategy-text-3);
  }

  .event-tools input {
    width: min(280px, 100%);
    min-width: 0;
  }

  .event-tools small {
    margin-left: auto;
    font-size: 12px;
  }

  .event-tools input,
  .event-tools select,
  .panel-actions button {
    height: 34px;
    padding: 0 12px;
    border: 1px solid var(--strategy-border);
    border-radius: 8px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-2);
  }

  button,
  select {
    cursor: pointer;
  }

  .category-empty button {
    border: 0;
    background: transparent;
    color: var(--strategy-accent-strong);
  }

  .event-card h4 {
    overflow-wrap: anywhere;
  }

  .category-list {
    display: grid;
    gap: 18px;
    margin-top: 18px;
  }

  .category-section > header {
    margin-bottom: 10px;
  }

  .category-section > header span {
    color: var(--strategy-text-4);
    font-size: 12px;
  }

  .category-empty {
    padding: 14px;
    border: 1px dashed var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .event-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 11px;
  }

  .event-card {
    min-width: 0;
    padding: 13px;
    border: 1px solid var(--strategy-border);
    border-radius: 11px;
    background: var(--strategy-surface-2);
  }

  .event-card__header span {
    overflow: hidden;
    color: var(--strategy-text-3);
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .event-card__header strong {
    color: var(--strategy-accent-strong);
    font-size: 24px;
    font-variant-numeric: tabular-nums;
  }

  .history-empty {
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .event-metrics {
    flex-wrap: wrap;
    justify-content: flex-start;
  }

  .event-metrics span {
    color: var(--strategy-text-4);
    font-size: 12px;
  }

  .event-metrics b {
    color: var(--strategy-text-2);
    font-weight: 700;
  }

  .event-card footer {
    flex-wrap: wrap;
    margin-top: 10px;
    padding-top: 9px;
    border-top: 1px solid var(--strategy-border);
    color: var(--strategy-text-4);
    font-size: 12px;
  }

  .event-card footer a,
  .event-card footer button {
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--strategy-accent-strong);
  }

  .is-positive {
    color: var(--strategy-up) !important;
  }

  .is-negative {
    color: var(--strategy-down) !important;
  }

  .error-state,
  .loading-state,
  .empty-state {
    margin-top: 14px;
    padding: 28px;
    border-radius: 10px;
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    text-align: center;
  }

  .error-state {
    color: #dc2626;
  }

  @media (max-width: 1150px) {
    .event-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 720px) {
    .macro-expectation-panel {
      margin: 10px 0;
      padding: 12px;
    }

    .event-tools input {
      width: 100%;
    }

    .panel-actions {
      justify-content: flex-start;
    }

    .panel-header {
      flex-direction: column;
    }

    .event-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
