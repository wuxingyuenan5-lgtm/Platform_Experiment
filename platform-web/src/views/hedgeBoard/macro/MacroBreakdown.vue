<template>
  <div class="research-topic breakdown"
    ><section class="rt-panel">
      <header class="rt-tools">
        <strong>{{ us ? '美国' : '中国' }} CPI / PPI / PMI 细分</strong>
        <span class="rt-muted"
          >{{ last?.date.slice(0, 7) }} · {{ source }} {{ pmi ? ' · 荣枯线 50' : ''
          }}{{ snapshot?.stale ? ' · 更新延迟' : '' }}</span
        >
        <a v-if="last" :href="last.links?.[category] || last.url" target="_blank" rel="noopener"
          >原始发布 ↗</a
        >
        <a v-if="last?.analysis" :href="last.analysis" target="_blank" rel="noopener">解读 ↗</a>
      </header>
      <div class="rt-tools filters">
        <div
          ><button
            v-for="key in ['cpi', 'ppi', 'pmi']"
            :key="key"
            class="rt-btn"
            :aria-pressed="topic === key"
            @click="switchTopic(key)"
            >{{ key.toUpperCase() }}</button
          ></div
        >
        <div
          ><button
            v-for="name in groups"
            :key="name"
            class="rt-btn"
            :aria-pressed="category === name"
            @click="
              category = name;
              selected = '';
            "
            >{{ name }}</button
          ></div
        >
        <div v-if="!pmi"
          ><button
            v-for="(name, i) in ['同比', '环比']"
            :key="name"
            class="rt-btn"
            :aria-pressed="metric === i"
            @click="metric = i"
            >{{ name }}</button
          ></div
        >
        <div class="period"
          ><button
            v-for="n in [12, 36, 0]"
            :key="n"
            class="rt-btn"
            :aria-pressed="range === n"
            @click="range = n"
            >{{ n ? n / 12 + '年' : '全部' }}</button
          ></div
        >
      </div>
      <div v-if="busy || error || !last" class="rt-feedback" role="status"
        >{{ busy ? '正在读取…' : error || '暂无数据' }}
        <button v-if="error" class="rt-btn" @click="load">重试</button></div
      >
      <template v-else>
        <div class="summary"
          ><span v-for="item in summary" :key="item[0]"
            >{{ item[0] }}
            <b :class="tone(item[1])"
              >{{ fmt(item[1]) }}{{ pmi || item[1] == null ? '' : '%' }}</b
            ></span
          ></div
        >
        <div class="rt-scroll">
          <table :aria-label="topic.toUpperCase() + ' ' + category">
            <thead
              ><tr
                ><th>{{ pmi ? '指标' : metric ? '分项（环比 %）' : '分项（同比 %）' }}</th>
                <th>{{ last.date.slice(0, 7) }}</th
                ><th title="当前读数与上月读数之差">较上月</th
                ><th v-if="!pmi">{{ metric ? '同比' : '环比' }}</th>
                <th v-for="r in view.slice(1)" :key="r.date">{{ r.date.slice(0, 7) }}</th></tr
              ></thead
            >
            <tbody
              ><tr v-for="row in table" :key="row.name" :class="{ chosen: selected === row.name }">
                <td
                  ><button
                    class="pick"
                    :title="'查看' + row.name + '走势'"
                    :aria-pressed="selected === row.name"
                    @click="selected = selected === row.name ? '' : row.name"
                    >{{ row.name }}</button
                  ></td
                >
                <td :class="tone(row.now)"
                  ><b>{{ fmt(row.now) }}</b></td
                >
                <td :class="tone(row.diff, true)">{{
                  row.diff === 0 ? '持平' : fmt(row.diff, true)
                }}</td>
                <td v-if="!pmi" :class="tone(row.other)">{{ fmt(row.other) }}</td>
                <td
                  v-for="(n, i) in row.history"
                  :key="i"
                  :class="tone(n)"
                  :title="row.name + ' · ' + view[i + 1].date.slice(0, 7)"
                  >{{ fmt(n) }}</td
                >
              </tr></tbody
            ></table
          >
        </div>
        <p class="rt-muted"
          >{{
            pmi
              ? us
                ? 'ISM 指数以 50 为界，供应商交付高于 50 表示交付变慢。'
                : '50 为荣枯线，供应商配送时间为逆指数。'
              : us
              ? '同比未季调，环比按 BLS 发布口径，部分分项未季调。较上月为百分点变化。'
              : '较上月为所选涨跌幅与上月之差（百分点）。'
          }}
          点击分项查看走势。</p
        >
        <FinancingChart
          v-if="selected && chartRows.some((r) => r.value != null)"
          :key="selected + metric + range"
          :title="selected"
          :rows="chartRows"
          :pmi="pmi"
          :initial-range="0"
          :lines="[
            {
              key: 'value',
              name: pmi ? selected : metric ? '环比' : '同比',
              unit: pmi ? '指数' : '%',
              color: '#2563eb',
            },
          ]"
          allow-table
        />
      </template> </section
  ></div>
</template>
<script setup lang="ts">
  import '../components/researchTopics.less';
  import { computed, ref } from 'vue';
  import FinancingChart from '../aShare/components/FinancingChart.vue';
  import { useResearchTopic } from '../composables/useResearchTopic';

  type Release = {
    date: string;
    url: string;
    analysis?: string;
    links?: Record<string, string>;
    groups: Record<string, Record<string, (string | null)[]>>;
  };
  const props = defineProps<{ us: boolean }>();
  const topic = ref('cpi'),
    pmi = computed(() => topic.value === 'pmi'),
    category = ref('总览'),
    metric = ref(0),
    range = ref(12),
    selected = ref('');
  const source = computed(() => (props.us ? (pmi.value ? 'ISM' : '美国劳工统计局') : '国家统计局'));
  function switchTopic(key: string) {
    if (topic.value === key) return;
    topic.value = key;
    category.value = key === 'pmi' ? '制造业分项' : '总览';
    metric.value = 0;
    selected.value = '';
  }
  const { data, snapshot, busy, error, load } = useResearchTopic<{ rows: Release[] }>(() => [
    (props.us ? 'us-' : '') + topic.value,
  ]);
  const all = computed(() => [...(data.value?.rows || [])].reverse());
  const releases = computed(() =>
    props.us && pmi.value ? all.value.filter((r) => r.groups[category.value]) : all.value,
  );
  const last = computed(() => releases.value[0]);
  const groups = computed(() =>
    props.us && pmi.value ? ['制造业分项', '服务业分项'] : Object.keys(last.value?.groups || {}),
  );
  const view = computed(() => {
    const rows = releases.value;
    if (!rows.length) return [];
    const byMonth = new Map(rows.map((r) => [r.date.slice(0, 7), r]));
    const cursor = new Date(rows[0].date);
    const earliest = rows[rows.length - 1].date.slice(0, 7);
    const result: Release[] = [];
    while (!range.value || result.length < range.value) {
      const month = cursor.toISOString().slice(0, 7);
      if (month < earliest) break;
      result.push(byMonth.get(month) ?? { date: month + '-01', url: '', groups: {} });
      cursor.setUTCMonth(cursor.getUTCMonth() - 1, 1);
    }
    return result;
  });
  function num(v: string | null | undefined) {
    return v == null ? null : Number(v);
  }
  function val(r: Release | undefined, name: string, i = metric.value) {
    return num(r?.groups[category.value]?.[name]?.[i]);
  }
  const summary = computed<[string, number | null][]>(() => {
    const g = last.value?.groups;
    if (props.us && pmi.value) {
      return [
        ['制造业', num(g?.制造业分项?.['制造业 PMI']?.[0])],
        ['服务业', num(g?.服务业分项?.['服务业 PMI']?.[0])],
      ];
    }
    if (props.us) {
      return (
        topic.value === 'cpi'
          ? ['CPI', '核心 CPI', '食品', '能源']
          : ['PPI', '核心 PPI', '最终需求商品', '最终需求服务']
      ).map((k) => [k, num(g?.总览?.[k]?.[metric.value])]);
    }
    if (pmi.value)
      return [
        ['制造业', num(g?.制造业分项?.['制造业 PMI']?.[0])],
        ['非制造业', num(g?.非制造业?.商务活动?.[0])],
        ['综合产出', num(g?.综合?.['综合 PMI 产出指数']?.[0])],
      ];
    return (
      topic.value === 'cpi'
        ? ['CPI', '核心 CPI', '食品', '非食品']
        : ['PPI', '生产资料', '生活资料', 'PPIRM']
    ).map((k) => [k, num(g?.总览?.[k]?.[metric.value])]);
  });
  const table = computed(() => {
    const names = new Set(view.value.flatMap((r) => Object.keys(r.groups[category.value] || {})));
    return [...names].map((name) => {
      const now = val(last.value, name),
        prev = val(view.value[1], name);
      return {
        name,
        now,
        diff: now == null || prev == null ? null : Math.round((now - prev) * 10) / 10,
        other: val(last.value, name, 1 - metric.value),
        history: view.value.slice(1).map((r) => val(r, name)),
      };
    });
  });
  const chartRows = computed(() =>
    view.value
      .map((r) => ({
        date: r.date,
        value: val(r, selected.value),
        qualityNote: source.value + ' · ' + r.date.slice(0, 7),
      }))
      .reverse(),
  );
  function tone(n: number | null, change = false) {
    const base = pmi.value && !change ? 50 : 0;
    return n == null ? '' : n > base ? 'rise' : n < base ? 'fall' : '';
  }
  function fmt(n: number | null, change = false) {
    return n == null ? '—' : (n > 0 && (!pmi.value || change) ? '+' : '') + n.toFixed(1);
  }
</script>
<style scoped>
  .breakdown {
    grid-column: 1 / -1;
  }

  .filters > div,
  .summary {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }

  .filters .period {
    margin-left: auto;
  }

  .filters .rt-btn {
    padding: 4px 9px;
  }

  .summary {
    gap: 8px 20px;
    margin-bottom: 12px;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  .rt-tools a {
    color: var(--strategy-accent);
    font-size: 12px;
  }

  .rt-scroll table {
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .rt-scroll :is(th, td):first-child {
    position: sticky;
    z-index: 2;
    left: 0;
    max-width: min(250px, 40vw);
    background: var(--strategy-surface);
    text-align: left;
    white-space: normal;
  }

  .rt-scroll thead th:first-child {
    z-index: 4;
  }

  .pick {
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    text-align: left;
    cursor: pointer;
  }

  .pick:hover,
  .pick[aria-pressed='true'] {
    color: var(--strategy-accent);
  }

  .rt-scroll .chosen td {
    background: var(--strategy-accent-soft);
  }

  .rise,
  .rt-scroll td.rise {
    color: #d13c45;
  }

  .fall,
  .rt-scroll td.fall {
    color: #00845b;
  }

  p {
    margin: 10px 0 0;
  }
</style>
