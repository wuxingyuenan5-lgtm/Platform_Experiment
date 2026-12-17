<template>
  <section class="composition research-topic" aria-label="指数成分与行业权重">
    <div class="rt-panel">
      <div class="rt-tools">
        <strong>指数成分与行业权重</strong>
        <select v-if="data" v-model="selected" aria-label="权重指数">
          <option v-for="index in data.indices" :key="index.code" :value="index.code"
            >{{ index.name }} · {{ index.code }}</option
          >
        </select>
        <span v-if="current" class="rt-muted"
          >{{ current.source }} · {{ current.current.date
          }}{{ current.previous ? ' · 对比 ' + current.previous.date : '' }}
          {{ current.stale ? ' · 本轮更新失败，保留上期' : '' }}</span
        >
        <span v-if="data?.failed.length" class="rt-muted"
          >{{ data.failed.length }} 条指数待更新</span
        >
      </div>
      <div v-if="busy || error || !current" class="rt-feedback" role="status"
        >{{ busy ? '正在读取权重…' : error || '暂未披露'
        }}<button v-if="error" class="rt-btn" @click="load">重试</button></div
      >
      <div v-else class="columns" :class="{ single: !sectors.length }">
        <section class="weight-list">
          <div class="weight-heading"
            ><h4>前十权重</h4><span>合计 {{ pct(sum) }}</span></div
          >
          <div class="weight-row header">
            <span>本期成分</span><span></span><span>本期</span><span>上期</span>
          </div>
          <div
            v-for="(row, i) in stocks"
            :key="row.code"
            class="weight-row"
            :title="row.name + ' · ' + row.code"
          >
            <span class="stock"
              ><small>{{ i + 1 }}</small
              >{{ row.name }}</span
            >
            <span class="track"
              ><i :style="{ width: (row.current / maxStock) * 100 + '%' }"></i
              ><em
                v-if="row.previous != null"
                :style="{ left: (row.previous / maxStock) * 100 + '%' }"
              ></em
            ></span>
            <span>{{ pct(row.current) }}</span
            ><span>{{ pct(row.previous) }}</span>
          </div>
          <p v-if="current.previous" class="rt-muted"
            >竖线对应上期同一成分的权重。上期未进入前十的留空。</p
          >
          <p v-if="!sectors.length" class="rt-muted"
            >来源仅披露前十成分权重，无法计算全指数行业占比。</p
          >
        </section>
        <section v-if="sectors.length" class="weight-list" :class="{ 'has-prior': hasPrior }">
          <div class="weight-heading"
            ><h4>{{ hasPrior ? '行业变化' : '行业权重' }}</h4
            ><span>申万一级</span>
            <button v-if="sectors.length > 10" type="button" @click="expanded = !expanded">{{
              expanded ? '收起' : '全部 ' + sectors.length + ' 个行业'
            }}</button>
          </div>
          <div class="weight-row header">
            <span>行业</span>
            <template v-if="hasPrior">
              <span>本期</span><span>变化（百分点）</span><span class="bar-label">变动幅度</span>
            </template>
            <template v-else>
              <span class="bar-label">本期权重</span><span>本期</span><span>上期</span>
            </template>
          </div>
          <div
            v-for="row in sectors.slice(0, expanded ? sectors.length : 10)"
            :key="row.name"
            class="weight-row"
            :title="row.name + ' · 本期 ' + pct(row.current) + ' · 上期 ' + pct(row.previous)"
          >
            <span>{{ row.name }}</span>
            <template v-if="hasPrior">
              <span>{{ pct(row.current) }}</span>
              <span :class="{ loss: row.delta < 0, gain: row.delta > 0 }">{{
                (row.delta > 0 ? '+' : '') + row.delta.toFixed(3)
              }}</span>
            </template>
            <span class="track" :class="{ center: hasPrior }">
              <i :class="hasPrior ? (row.delta < 0 ? 'loss' : 'gain') : ''" :style="bar(row)"></i>
            </span>
            <template v-if="!hasPrior"
              ><span>{{ pct(row.current) }}</span
              ><span>—</span></template
            >
          </div>
          <p v-if="!hasPrior" class="rt-muted">仅有一期完整披露，下一期发布后可比较变化。</p>
        </section>
      </div>
    </div>
  </section>
</template>
<script setup lang="ts">
  import { computed, ref, watch } from 'vue';
  import { useResearchTopic } from '../../composables/useResearchTopic';
  import '../../components/researchTopics.less';

  interface Weight {
    code: string;
    name: string;
    weight: string;
  }
  interface Batch {
    date: string;
    top: Weight[];
    industries: Record<string, string>;
  }
  interface Index {
    code: string;
    name: string;
    source: string;
    current: Batch;
    previous: Batch | null;
    stale: boolean;
  }
  const props = defineProps<{ refreshKey: number }>();
  const selected = ref('000300'),
    expanded = ref(false);
  const { data, busy, error, load } = useResearchTopic<{ indices: Index[]; failed: string[] }>(
    () => ['composition', undefined, props.refreshKey],
  );
  watch(data, (d) => {
    if (d?.indices.length && !d.indices.some((i) => i.code === selected.value))
      selected.value = d.indices[0].code;
  });
  watch(selected, () => (expanded.value = false));
  const current = computed(() => data.value?.indices.find((i) => i.code === selected.value));
  const stocks = computed(() =>
    (current.value?.current.top || []).map((row) => {
      const prior = current.value?.previous?.top.find((v) => v.code === row.code);
      return { ...row, current: Number(row.weight), previous: prior ? Number(prior.weight) : null };
    }),
  );
  const maxStock = computed(() =>
    Math.max(0.001, ...stocks.value.map((r) => Math.max(r.current, r.previous || 0))),
  );
  const sum = computed(() => stocks.value.reduce((t, r) => t + r.current, 0));
  const hasPrior = computed(() => !!Object.keys(current.value?.previous?.industries || {}).length);
  const sectors = computed(() => {
    const now = current.value?.current.industries || {},
      before = current.value?.previous?.industries || {};
    if (!Object.keys(now).length) return [];
    return [...new Set([...Object.keys(now), ...Object.keys(before)])]
      .map((name) => {
        const weight = Number(now[name] || 0),
          prev = hasPrior.value ? Number(before[name] || 0) : null;
        return {
          name,
          current: weight,
          previous: prev,
          delta: Math.round((weight - (prev || 0)) * 1000) / 1000,
        };
      })
      .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
  });
  const maxChange = computed(() => Math.max(0.001, ...sectors.value.map((r) => Math.abs(r.delta))));
  function bar(row: { delta: number }) {
    const size = (Math.abs(row.delta) / maxChange.value) * (hasPrior.value ? 50 : 100);
    return {
      left: (hasPrior.value ? (row.delta < 0 ? 50 - size : 50) : 0) + '%',
      width: size + '%',
    };
  }
  function pct(v: number | null) {
    return v == null ? '—' : v.toFixed(3) + '%';
  }
</script>
<style scoped lang="less">
  .composition {
    font-variant-numeric: tabular-nums;
  }

  .columns {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 425px), 1fr));
    gap: 16px 34px;
  }

  .columns.single {
    grid-template-columns: 1fr;
  }

  .weight-list {
    min-width: 0;
  }

  .weight-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding: 8px 0;
    color: var(--strategy-text-3);
    font-size: 12px;
    gap: 12px;
  }

  .weight-heading h4 {
    margin: 0;
    color: var(--strategy-text-1);
    font-size: 15px;
  }

  .weight-heading button {
    margin-left: auto;
    border: 0;
    background: none;
    color: var(--strategy-accent);
    cursor: pointer;
  }

  .weight-row {
    display: grid;
    grid-template-columns: 104px minmax(42px, 1fr) 66px 90px;
    align-items: center;
    min-height: 37px;
    border-bottom: 1px solid var(--strategy-border);
    font-size: 13px;
    text-align: right;
    gap: 9px;
  }

  .weight-row.header {
    background: var(--strategy-surface-2);
    color: var(--strategy-text-3);
    font-size: 12px;
  }

  .weight-row > span:first-child {
    overflow: hidden;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .weight-row.header > .bar-label {
    text-align: center;
  }

  .has-prior .weight-row {
    grid-template-columns: 104px 66px 90px minmax(42px, 1fr);
  }

  .stock small {
    display: inline-block;
    width: 22px;
    font-size: 11px;
  }

  .track {
    position: relative;
    height: 9px;
    border-radius: 2px;
    background: var(--strategy-surface-2);
  }

  .track i,
  .track em {
    position: absolute;
    top: 0;
    left: 0;
    height: 100%;
    border-radius: 2px;
  }

  .track i {
    background: #4278dc;
  }

  .track em,
  .track.center::after {
    content: '';
    position: absolute;
    top: -3px;
    width: 2px;
    height: 15px;
    background: #607590;
  }

  .track.center::after {
    left: 50%;
    width: 1px;
  }

  .track i.loss {
    background: var(--strategy-down);
  }

  .track i.gain {
    background: var(--strategy-up);
  }

  span.loss {
    color: var(--strategy-down);
  }

  span.gain {
    color: var(--strategy-up);
  }

  .weight-list p {
    margin: 10px 0 0;
  }

  @media (max-width: 600px) {
    .weight-row {
      grid-template-columns: 85px minmax(20px, 1fr) 58px 65px;
      gap: 4px;
      font-size: 12px;
    }

    .has-prior .weight-row {
      grid-template-columns: 85px 58px 78px minmax(20px, 1fr);
    }

    .stock small {
      width: 17px;
    }
  }
</style>
