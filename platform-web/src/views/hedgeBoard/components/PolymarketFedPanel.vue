<template>
  <div class="fomc-panel object-workspace">
    <p v-if="loading" class="object-source" role="status">正在读取会议概率…</p>
    <p v-else-if="error" class="object-source" role="alert">{{ error }}</p>
    <p v-else-if="!meeting" class="object-source" role="status">暂无 FOMC 会议概率</p>
    <template v-else>
      <div class="object-controls fomc-controls">
        <label>
          FOMC 会议
          <select
            :value="meeting.id"
            aria-label="FOMC 会议"
            @change="selectedId = ($event.target as HTMLSelectElement).value"
          >
            <option v-for="item in orderedMeetings" :key="item.id" :value="item.id">
              {{ item.meetingDate }}{{ item.closed ? ' · 已结束' : '' }}
            </option>
          </select>
        </label>
        <div class="object-tabs" role="group" aria-label="图表范围">
          <button
            v-for="range in ranges"
            :key="range.days"
            type="button"
            :aria-pressed="selectedDays === range.days"
            @click="selectedDays = range.days"
          >
            {{ range.label }}
          </button>
        </div>
      </div>
      <div class="outcomes" role="group" aria-label="结果概率与图例">
        <button
          v-for="line in lines"
          :key="line.id"
          type="button"
          :aria-pressed="!hidden.has(line.id)"
          @click="toggle(line.id)"
        >
          <i :style="{ background: line.color }" aria-hidden="true"></i>
          <span>{{ line.name }}</span>
          <strong>{{ pct(line.probability) }}</strong>
        </button>
      </div>
      <p
        v-if="meeting.status === 'stale' || (!meeting.closed && feed?.fomcStatus === 'stale')"
        class="object-source"
        role="status"
        >历史数据待更新{{
          lastObservation ? ' · 最近观测 ' + lastObservation + ' 北京时间' : ''
        }}</p
      >
    </template>
    <div
      v-show="meeting && hasHistory"
      ref="chartHost"
      class="fomc-chart"
      role="img"
      :aria-label="meeting ? meeting.meetingDate + ' FOMC 各结果历史概率' : undefined"
    ></div>
    <template v-if="meeting && !loading && !error">
      <p v-if="!hasHistory" class="object-source" role="status">该会议暂无所选范围的历史数据。</p>
      <footer class="object-controls object-source">
        <a
          v-if="meeting.sourceUrl"
          :href="meeting.sourceUrl"
          target="_blank"
          rel="noopener noreferrer"
          >Polymarket 市场 ↗</a
        >
        <span v-if="updatedAt">报价更新 {{ updatedAt }} 北京时间</span>
      </footer>
    </template>
  </div>
</template>
<script setup lang="ts">
  import {
    computed,
    nextTick,
    onBeforeUnmount,
    onMounted,
    ref,
    shallowRef,
    watch,
    type Ref,
  } from 'vue';
  import type { EChartsOption } from 'echarts';
  import { getMacroExpectations, type MacroExpectationResponse } from '@/api/hedgeResearch';
  import { useECharts } from '@/hooks/web/useECharts';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { formatTime, probabilityValue } from '../macro/probabilityHistory';

  const loading = ref(true);
  const error = ref('');
  const feed = shallowRef<MacroExpectationResponse | null>(null);
  const selectedId = useResearchViewState('fomc-path:meeting', '');
  const selectedDays = useResearchViewState('fomc-path:days', 0);
  const hidden = ref(new Set<string>());
  const ranges = [
    { days: 30, label: '近30日' },
    { days: 90, label: '近90日' },
    { days: 0, label: '全部' },
  ];
  const outcomes: Record<string, [name: string, color: string]> = {
    'No change': ['维持', '#3a70b5'],
    '25 bps increase': ['加息25 bp', '#c34654'],
    '50+ bps increase': ['加息50 bp及以上', '#a2677b'],
    '25 bps decrease': ['降息25 bp', '#137d61'],
    '50+ bps decrease': ['降息50 bp及以上', '#619044'],
  };
  const orderedMeetings = computed(() =>
    [...(feed.value?.fomcMeetings ?? [])].sort((a, b) =>
      a.meetingDate.localeCompare(b.meetingDate),
    ),
  );
  const meeting = computed(
    () =>
      orderedMeetings.value.find((item) => item.id === selectedId.value) ??
      orderedMeetings.value.find(
        (item) => !item.closed && Date.parse(item.expiryAt) > Date.now(),
      ) ??
      orderedMeetings.value.at(-1),
  );
  watch(
    () => meeting.value?.id,
    () => {
      hidden.value = new Set();
    },
  );
  const updatedAt = computed(() => {
    const time = Date.parse(meeting.value?.updatedAt || '');
    return Number.isFinite(time) ? formatTime(time) : '';
  });
  const histories = computed(() =>
    (meeting.value?.outcomes ?? [])
      .map((line) => {
        const [name, color] = outcomes[line.label] ?? [line.label, '#7387a0'];
        const data = line.history
          .flatMap((point) => {
            const time = Date.parse(point.observedAt);
            const value = probabilityValue(point.probability);
            return Number.isFinite(time) && value !== null ? [[time, value]] : [];
          })
          .sort(([a], [b]) => a - b);
        return { id: line.id, name, color, probability: line.probability, data };
      })
      .sort((a, b) => b.probability - a.probability),
  );
  const lastSeen = computed(() =>
    Math.max(...histories.value.map((line) => line.data.at(-1)?.[0] ?? -Infinity)),
  );
  const lastObservation = computed(() =>
    Number.isFinite(lastSeen.value) ? formatTime(lastSeen.value) : '',
  );
  const lines = computed(() => {
    if (!selectedDays.value) return histories.value;
    const cutoff = lastSeen.value - selectedDays.value * 86400000;
    return histories.value.map((line) => ({
      ...line,
      data: line.data.filter(([time]) => time >= cutoff),
    }));
  });
  const hasHistory = computed(() => lines.value.some((line) => line.data.length > 0));
  const chartHost = ref<HTMLDivElement | null>(null);
  const chart = useECharts(chartHost as Ref<HTMLDivElement>, 'light');
  watch(
    [lines, hidden],
    async () => {
      await nextTick();
      if (!chartHost.value || !hasHistory.value) return;
      chart.setOptions(
        {
          animation: false,
          useUTC: true,
          grid: { top: 16, left: 48, right: 22, bottom: 30 },
          tooltip: {
            trigger: 'axis',
            renderMode: 'richText',
            confine: true,
            formatter: (params: unknown) => {
              const items = (Array.isArray(params) ? params : []) as Array<{
                data?: [number, number];
                seriesName?: string;
                marker?: string;
              }>;
              if (!items[0]?.data) return '';
              const date = formatTime(items[0].data[0]) + ' 北京时间';
              return [
                date,
                ...items
                  .filter((item) => item.data)
                  .map(
                    (item) =>
                      (item.marker || '') + (item.seriesName || '') + '  ' + pct(item.data![1]),
                  ),
              ].join('\n');
            },
          },
          xAxis: { type: 'time', splitNumber: 4, axisLabel: { hideOverlap: true } },
          yAxis: {
            type: 'value',
            min: 0,
            max: 100,
            interval: 25,
            axisLabel: { formatter: '{value}%' },
          },
          series: lines.value
            .filter((line) => !hidden.value.has(line.id))
            .map((line) => ({
              id: line.id,
              name: line.name,
              type: 'line',
              data: line.data,
              showSymbol: line.data.length < 2,
              symbolSize: 5,
              lineStyle: { width: 1.8, color: line.color },
              itemStyle: { color: line.color },
            })),
        } as EChartsOption,
        true,
      );
    },
    { flush: 'post' },
  );
  function pct(value: number) {
    const parsed = probabilityValue(value);
    if (parsed === null) return '—';
    return parsed.toFixed(parsed > 0 && parsed < 1 ? 2 : 1) + '%';
  }
  function toggle(id: string) {
    const next = new Set(hidden.value);
    next.has(id) ? next.delete(id) : next.add(id);
    hidden.value = next;
  }
  const controller = new AbortController();
  onBeforeUnmount(() => controller.abort());
  onMounted(async () => {
    try {
      const result = await getMacroExpectations({ signal: controller.signal, includeFomc: true });
      if (controller.signal.aborted) return;
      if (
        result.fomcStatus === 'error' ||
        (result.status === 'error' && !result.fomcMeetings?.length)
      )
        error.value = '会议概率读取失败';
      else feed.value = result;
    } catch {
      if (!controller.signal.aborted) error.value = '会议概率读取失败';
    } finally {
      loading.value = false;
    }
  });
</script>
<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .fomc-controls {
    justify-content: space-between;
  }

  .fomc-controls .object-tabs {
    margin: 0;
    padding: 3px;
  }

  .fomc-controls .object-tabs button {
    min-height: 30px;
    padding: 4px 9px;
  }

  .outcomes {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 12px 0;
  }

  .outcomes button {
    display: flex;
    align-items: center;
    gap: 7px;
    padding: 6px 9px;
    border: 1px solid var(--strategy-border, #d9e3ee);
    border-radius: 7px;
    background: var(--strategy-surface-2, #f7f9fc);
    color: inherit;
    font-size: 12px;
    cursor: pointer;
  }

  .outcomes button[aria-pressed='false'] {
    background: var(--strategy-surface, #fff);
    color: var(--strategy-text-3);
  }

  .outcomes button[aria-pressed='false'] i {
    opacity: 0.35;
  }

  .outcomes strong {
    font-variant-numeric: tabular-nums;
    color: var(--strategy-text-1);
  }

  .outcomes i {
    width: 9px;
    height: 4px;
    border-radius: 2px;
  }

  .fomc-chart {
    width: 100%;
    min-width: 0;
    height: 315px;
  }

  @media (max-width: 540px) {
    .fomc-chart {
      height: 260px;
    }
  }
</style>
