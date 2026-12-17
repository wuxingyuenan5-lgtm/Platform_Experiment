<template>
  <div class="supplement">
    <div v-if="busy || error || !rows.length" class="empty" role="status"
      >{{ title }} · {{ busy ? '读取中…' : error || '暂无可用观测' }}
      <button v-if="error" type="button" @click="load">重试</button></div
    >
    <FinancingChart
      v-else
      :key="active"
      :title="title"
      :rows="rows"
      :lines="lines"
      allow-table
      :note="note"
      :initial-range="topic === 'bond-spread' ? 1095 : 0"
    >
      <template v-if="views.length > 1" #toolbar>
        <div class="switches">
          <button
            v-for="(view, i) in views"
            :key="view.name"
            type="button"
            :aria-pressed="active === i"
            @click="active = i"
            >{{ view.name }}</button
          >
        </div>
      </template>
    </FinancingChart>
  </div>
</template>
<script setup lang="ts">
  import { computed, ref } from 'vue';
  import FinancingChart from '../aShare/components/FinancingChart.vue';
  import { useResearchTopic } from '../composables/useResearchTopic';

  interface View {
    name: string;
    unit: string;
    keys: string[][];
    bar?: boolean;
    definition?: string;
  }
  const props = defineProps<{ topic: 'deposits' | 'bond-spread' }>();
  const { data, snapshot, busy, error, load } = useResearchTopic<{
    rows: Record<string, string | number | null>[];
  }>(() => [props.topic]);
  const active = ref(0);
  const titles = {
    deposits: '人民币存款结构',
    'bond-spread': '中美 10 年期国债利差',
  };
  const title = titles[props.topic];
  const labels = [
    ['total', '各项存款'],
    ['household', '住户'],
    ['business', '非金融企业'],
  ];
  const household = [
    ['demand', '住户活期'],
    ['term', '住户定期及其他'],
  ];
  const balances = (list: string[][]) => list.map(([k, n]) => [k + 'Change', n]);
  const groups: Record<string, View[]> = {
    deposits: [
      { name: '余额', unit: '亿元', keys: labels },
      { name: '当月净增', unit: '亿元', keys: balances(labels), bar: true },
      { name: '住户结构', unit: '亿元', keys: household },
      { name: '住户净增', unit: '亿元', keys: balances(household), bar: true },
    ],
    'bond-spread': [
      {
        name: '中美利差',
        unit: 'bp',
        keys: [['spread', '中国减美国']],
        definition: '同一观测日的中国收益率减美国收益率',
      },
    ],
  };
  const views = groups[props.topic];
  const chosen = computed(() => views[active.value]);
  const rows = computed(() =>
    (data.value?.rows || [])
      .map((item) => {
        const row: { date: string; [key: string]: string | number | null } = {
          date: String(item.date),
        };
        for (const [k] of chosen.value.keys) row[k] = item[k] == null ? null : Number(item[k]);
        return row;
      })
      .filter((r) => chosen.value.keys.some(([k]) => r[k] != null)),
  );
  const lines = computed(() =>
    chosen.value.keys.map(([key, name], i) => ({
      key,
      name,
      unit: chosen.value.unit,
      color: ['#2563eb', '#df8f25', '#0e9f78'][i],
      bar: chosen.value.bar,
      barColor: 'series' as const,
      markLatest: true,
    })),
  );
  const sources = {
    deposits: '中国人民银行',
    'bond-spread': '中国财政部 / 美国国债',
  };
  const note = computed(() =>
    [
      sources[props.topic],
      chosen.value.definition,
      rows.value.length
        ? '截至 ' +
          rows.value[rows.value.length - 1].date.slice(0, props.topic === 'bond-spread' ? 10 : 7)
        : '',
      snapshot.value?.stale ? '本轮更新未完成，保留原数据' : '',
    ]
      .filter(Boolean)
      .join(' · '),
  );
</script>
<style scoped>
  .supplement {
    min-width: 0;
  }

  .switches {
    display: flex;
    gap: 2px;
    flex-wrap: wrap;
  }

  .switches button,
  .empty button {
    padding: 6px 10px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--strategy-text-2);
    font-size: 13px;
    cursor: pointer;
  }

  .switches button:hover,
  .switches button[aria-pressed='true'],
  .empty button {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .empty {
    padding: 16px;
    border-radius: var(--strategy-radius-card);
    background: var(--strategy-surface);
    color: var(--strategy-text-3);
  }
</style>
