<template>
  <div class="macro-narratives">
    <p v-if="error" role="alert"
      >宏观主题读取失败。<button type="button" :disabled="loading" @click="load">重试</button></p
    >
    <p v-if="!data" role="status">{{ loading ? '正在读取宏观主题…' : '暂无宏观主题数据' }}</p>
    <template v-else>
      <section class="narrative-section">
        <div class="section-head">
          <nav class="segmented" aria-label="宏观状态视图">
            <button
              v-for="tab in evidenceTabs"
              :key="tab.id"
              type="button"
              :aria-pressed="evidenceView === tab.id"
              @click="evidenceView = tab.id"
              >{{ tab.label }}</button
            >
          </nav>
          <div
            v-if="evidenceView === 'evidence'"
            class="segmented"
            role="group"
            aria-label="宏观状态地区"
          >
            <button
              v-for="region in regions"
              :key="region.id"
              type="button"
              :aria-pressed="market === region.id"
              @click="market = region.id"
              >{{ region.label }}</button
            >
          </div>
        </div>
        <template v-if="evidenceView === 'evidence'">
          <div class="state-heading"
            ><strong>{{ regime }}</strong
            ><span>3期均值相对前3期变化</span></div
          >
          <div class="evidence-grid"
            ><article v-for="row in state?.evidence" :key="row.dimension"
              ><small>{{ row.dimension }}</small
              ><b
                >{{ row.value === null ? '—' : num(Number(row.value)) }}
                <em>{{ row.value === null ? '' : displayUnit(row.unit) }}</em></b
              ><p>{{ row.label || '暂无对应指标' }}</p
              ><span
                >{{ row.date || '暂无观测' }} ·
                {{
                  row.status === 'ready'
                    ? '可用'
                    : row.status === 'no_data'
                    ? '待补充'
                    : '来源待更新'
                }}</span
              ><div v-if="row.delta !== null">3期变化 {{ signed(Number(row.delta)) }}</div
              ><a
                v-if="safeUrl(row.url)"
                :href="safeUrl(row.url)"
                target="_blank"
                rel="noopener noreferrer"
                >{{ row.source || '参考来源' }} ↗</a
              ></article
            ></div
          >
        </template>
        <div v-else-if="evidenceView === 'framework'" class="evidence-tab-content lens-grid">
          <article v-for="lens in lenses" :key="lens.name">
            <b>{{ lens.name }}</b>
            <p>{{ lens.meaning }}</p>
            <small>{{ lens.evidence }}</small>
          </article>
        </div>
        <div v-else class="evidence-tab-content methodology">
          <p
            >价格用20期收益率，利率与利差用20期差值。使用此前最多252期、至少126期的同类变化计算标准分数。多指标主题按标示方向等权合成，取共同观测日。</p
          >
          <p
            >地图纵轴是强度相对5个有效观测前的变化。地图仅采用距离所选日期14天内的观测。连续观测间隔超过14天后重建样本，轨迹遇超过7天的空档断线。</p
          >
          <p
            >宏观状态使用月末有效观测，连续6个月齐备后比较最近3个月与前3个月的均值。月内日频数据使用最近有效值，历史数据采用当前修订版本。</p
          >
        </div>
      </section>

      <section class="narrative-section map-section">
        <ResearchScatter
          title="宏观叙事地图"
          :points="map.points"
          :x-bounds="[-map.domain.x, map.domain.x]"
          :y-bounds="[-map.domain.y, map.domain.y]"
          :axis-decimals="1"
          :quadrants="quadrants"
          :selected="selected"
          x-label="20期变化强度（σ）"
          y-label="5期强度变化（σ）"
          name-label="主题"
          show-names
          avoid-label-overlap
          @select="select"
        >
          <template #controls>
            <label>
              观察日期
              <input
                type="date"
                aria-label="叙事地图日期"
                :min="data.dates[0]"
                :max="data.asOf || undefined"
                :value="end"
                @change="setDate(($event.target as HTMLInputElement).value)"
              />
            </label>
          </template>
          <template #data>
            <div class="map-table-wrap" tabindex="0" role="region" aria-label="宏观叙事地图数据"
              ><table
                ><thead
                  ><tr
                    ><th>主题</th><th>定价强度</th><th>5期变化</th><th>观测日</th
                    ><th>代理含义</th></tr
                  ></thead
                ><tbody
                  ><tr
                    v-for="row in sortedRows"
                    :key="row.driver.id"
                    :class="{ chosen: selected === row.driver.id }"
                    ><th
                      ><button @click="select(row.driver.id)"
                        ><i :style="{ background: row.color }"></i>{{ row.driver.label }}</button
                      ></th
                    ><td>{{ signed(row.point.score) }}σ</td
                    ><td>{{ signed(row.point.momentum!) }}σ</td><td>{{ row.point.date }}</td
                    ><td>{{ row.driver.meaning }}</td></tr
                  ></tbody
                ></table
              ></div
            >
          </template>
        </ResearchScatter>
      </section>

      <section class="narrative-section">
        <div class="section-head"
          ><div><h3>叙事强度轨迹</h3><p>同一主题颜色与地图一致，点击主题可聚焦曲线。</p></div
          ><div class="segmented"
            ><button
              v-for="period in periods"
              :key="period.value"
              :aria-pressed="years === period.value"
              @click="years = period.value"
              >{{ period.label }}</button
            ></div
          ></div
        >
        <div class="curve-legend"
          ><button :aria-pressed="!selected" @click="selected = ''">显示全部</button
          ><button
            v-for="(driver, index) in data.drivers"
            :key="driver.id"
            :aria-pressed="selected === driver.id"
            @click="select(driver.id)"
            ><i :style="{ background: colorFor(index) }"></i>{{ driver.label }}</button
          ></div
        >
        <div class="trajectory"
          ><MacroNarrativeLines
            :drivers="data.drivers"
            :end="end"
            :years="years"
            :selected="selected"
        /></div>
      </section>

      <section v-if="chosen" class="narrative-section" aria-label="叙事构成明细"
        ><div class="section-head"
          ><div
            ><h3>{{ chosen.label }}</h3
            ><p>{{ chosen.meaning }}</p></div
          ><button @click="selected = ''">取消聚焦</button></div
        ><div class="source-list"
          ><article v-for="source in chosen.sources" :key="source.id"
            ><b>{{ source.label }}</b
            ><span
              >{{ source.direction > 0 ? '正向' : '反向' }} ·
              {{ source.transform === 'ratio' ? '价格比值变化' : '数值差变化' }}</span
            ><small
              >{{ source.date || '暂无历史' }} ·
              {{ source.status === 'ready' ? '' : '数据待更新 · ' }}{{ source.source }}</small
            ><a
              v-if="safeUrl(source.url)"
              :href="safeUrl(source.url)"
              target="_blank"
              rel="noopener noreferrer"
              >参考来源 ↗</a
            ></article
          ></div
        ></section
      >
    </template>
  </div>
</template>
<script setup lang="ts">
  import { computed, onMounted, onBeforeUnmount, ref } from 'vue';
  import { getMacroNarratives, type MacroNarratives } from '@/api/macroNarratives';
  import { colorFor, narrativeMap } from './narrativeOptions';
  import ResearchScatter from '../aShare/components/ResearchScatter.vue';
  import MacroNarrativeLines from './MacroNarrativeLines.vue';

  const data = ref<MacroNarratives | null>(null),
    loading = ref(false),
    error = ref(false);
  const dateIndex = ref(0),
    selected = ref(''),
    market = ref('us'),
    years = ref(1);
  const evidenceTabs = [
    { id: 'evidence', label: '宏观状态 · 最新证据' },
    { id: 'framework', label: '宏观叙事观察框架' },
    { id: 'methodology', label: '指标构成与计算口径' },
  ] as const;
  const evidenceView = ref<(typeof evidenceTabs)[number]['id']>('evidence');
  const regions = [
    { id: 'us', label: '美国' },
    { id: 'cn', label: '中国' },
  ];
  const periods = [
    { value: 0.25, label: '近90日' },
    { value: 1, label: '1年' },
    { value: 3, label: '3年' },
    { value: 5, label: '5年' },
  ];
  const controller = new AbortController();
  async function load() {
    if (loading.value) return;
    loading.value = true;
    error.value = false;
    try {
      data.value = await getMacroNarratives(controller.signal);
      dateIndex.value = Math.max(0, data.value.dates.length - 1);
    } catch {
      if (!controller.signal.aborted) error.value = true;
    } finally {
      loading.value = false;
    }
  }
  onMounted(load);
  onBeforeUnmount(() => controller.abort());
  const end = computed(() => data.value?.dates[dateIndex.value] || data.value?.asOf || '');
  function setDate(value: string) {
    const dates = data.value?.dates || [];
    const index = dates.findIndex((d) => d > value);
    dateIndex.value = index === -1 ? Math.max(0, dates.length - 1) : Math.max(0, index - 1);
  }
  const map = computed(() => narrativeMap(data.value?.drivers || [], end.value));
  const quadrants = computed(() => {
    const counts = { 强势升温: 0, 弱势修复: 0, 强势降温: 0, 弱势回落: 0 };
    for (const { point } of map.value.rows) {
      if (point.score >= 0) counts[point.momentum! >= 0 ? '强势升温' : '强势降温']++;
      else counts[point.momentum! >= 0 ? '弱势修复' : '弱势回落']++;
    }
    return counts;
  });
  const displayUnit = (unit: string) =>
    (({ percent: '%', index: '指数', usd_million: '百万美元' } as Record<string, string>)[unit] ||
    unit);
  const sortedRows = computed(() =>
    [...map.value.rows].sort((a, b) => b.point.score - a.point.score),
  );
  const chosen = computed(() => data.value?.drivers.find((d) => d.id === selected.value));
  const state = computed(() => data.value?.states.find((s) => s.market === market.value));
  const regime = computed(() => {
    const rows = state.value?.evidence || [],
      growth = rows.find((r) => r.dimension === '增长'),
      inflation = rows.find((r) => r.dimension === '通胀');
    if (growth?.delta == null || inflation?.delta == null) return '增长／通胀证据不足';
    const g = Number(growth.delta),
      i = Number(inflation.delta);
    if (Math.abs(g) < 0.1 || Math.abs(i) < 0.05) return '增长／通胀方向交错';
    return g > 0
      ? i < 0
        ? '增长改善 · 通胀回落（Goldilocks观察）'
        : '增长改善 · 通胀上行（Reflation观察）'
      : i < 0
      ? '增长放缓 · 通胀回落（Disinflationary Slowdown观察）'
      : '增长放缓 · 通胀上行（Stagflation观察）';
  });
  const num = (v: number) =>
    Number.isFinite(v) ? v.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) : '—';
  const signed = (v: number) => `${v > 0 ? '+' : ''}${num(v)}`;
  const safeUrl = (url: string | null | undefined) =>
    url && /^https?:\/\//i.test(url) ? url : undefined;
  function select(id: string) {
    selected.value = selected.value === id ? '' : id;
  }
  const lenses = [
    {
      name: 'Goldilocks · 温和增长',
      meaning: '增长改善，通胀回落',
      evidence: '观察PMI、消费与核心通胀是否一致。',
    },
    {
      name: 'Reflation · 再通胀',
      meaning: '增长与通胀同时改善／上行',
      evidence: '区分需求修复与供给冲击。',
    },
    {
      name: 'Overheating / Higher-for-longer',
      meaning: '需求过强、通胀偏高，政策高利率维持更久',
      evidence: '增长方向之外，还需价格水平与政策证据。',
    },
    {
      name: 'Disinflationary Slowdown',
      meaning: '增长放缓，通胀回落',
      evidence: '观察久期、信用与风险资产的分歧。',
    },
    {
      name: 'Stagflation · 滞胀',
      meaning: '增长放缓，通胀上行',
      evidence: '核对能源、工资与需求证据。',
    },
    {
      name: 'Liquidity Crisis · 流动性压力',
      meaning: '融资和信用条件恶化、去杠杆',
      evidence: '观察融资利差、信用利差与波动率。',
    },
    {
      name: 'Liquidity Reflation',
      meaning: '增长尚弱，流动性率先改善',
      evidence: '货币与金融条件先于实体修复。',
    },
    {
      name: 'Fiscal Reflation',
      meaning: '财政扩张推动需求与通胀',
      evidence: '需要财政脉冲；国债发行量不能单独证明。',
    },
    {
      name: 'Productivity Boom · 生产率繁荣',
      meaning: '供给效率改善，增长与通胀约束缓和',
      evidence: '需要生产率、单位劳动力成本等独立证据。',
    },
  ];
</script>
<style scoped lang="less">
  .macro-narratives {
    display: grid;
    min-width: 0;
    color: #17334d;
    font-size: 13px;
    gap: 18px;

    button,
    input {
      font: inherit;
    }

    button {
      padding: 6px 10px;
      border: 1px solid #d7e2ed;
      border-radius: 7px;
      background: #fff;
      color: inherit;
      cursor: pointer;
    }

    button[aria-pressed='true'] {
      border-color: #93b6ef;
      background: #e9f1ff;
      color: #1d4ed8;
    }

    button:focus-visible,
    input:focus-visible,
    g:focus-visible {
      outline: 2px solid #4c8bff;
      outline-offset: 3px;
    }

    h2,
    h3,
    p {
      margin: 0;
    }

    h2 {
      margin: 3px 0;
      font-size: 23px;
    }

    h3 {
      font-size: 16px;
    }

    p {
      margin-top: 6px;
      color: #708397;
      line-height: 1.7;
    }

    a {
      color: #326cbc;
    }

    i {
      display: inline-block;
      width: 7px;
      height: 7px;
      margin-right: 6px;
      border-radius: 50%;
    }

    small {
      font-size: 11px;
    }
  }

  .section-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 15px;
  }

  .narrative-section {
    min-width: 0;
    padding: 20px;
    border: 1px solid #dbe5ee;
    border-radius: 13px;
    background: #fff;
  }

  .segmented {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  .evidence-tab-content {
    margin-top: 16px;
  }

  .methodology {
    display: grid;
    gap: 9px;
    max-width: 85ch;
  }

  .state-heading {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    margin: 20px 0 14px;
    gap: 15px;

    strong {
      font-size: 18px;
    }

    span {
      color: #8393a5;
      font-size: 11px;
    }
  }

  .evidence-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 9px;

    article {
      min-width: 0;
      padding: 12px;
      border: 1px solid #e1e8f1;
      border-radius: 9px;
      background: #f8fafd;
    }

    b {
      display: block;
      margin: 8px 0;
      font-size: 19px;
    }

    em {
      font-size: 10px;
      font-style: normal;
    }

    span,
    small,
    div,
    a {
      display: block;
      font-size: 10px;
      line-height: 1.7;
    }

    p {
      min-height: 34px;
      font-size: 11px;
    }

    .evidence-grid a {
      overflow-wrap: anywhere;
    }
  }

  .trajectory {
    margin-top: 15px;
    overflow: hidden;
    border: 1px solid #d9e3ee;
    border-radius: 10px;
    background: #fbfcfe;
  }

  .map-section {
    padding: 0;
    border: 0;
    background: transparent;
  }

  .map-table-wrap {
    max-height: 100%;
    overflow: auto;

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }

    th,
    td {
      padding: 9px;
      border-bottom: 1px solid #e8edf3;
      text-align: left;
      white-space: nowrap;
    }

    thead {
      position: sticky;
      top: 0;
      background: #f5f8fc;
    }

    tbody th {
      font-weight: 500;
    }

    button {
      padding: 0;
      border: 0;
      background: transparent;
    }

    .chosen {
      background: #f0f5ff;
    }
  }

  .curve-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 15px;

    button {
      padding: 4px 7px;
      font-size: 11px;
    }
  }

  .source-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    margin-top: 14px;

    article {
      display: grid;
      padding: 13px;
      border-radius: 8px;
      background: #f7f9fc;
      gap: 7px;
    }

    span,
    small {
      color: #728397;
    }
  }

  .lens-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 16px;

    article {
      padding: 14px;
      border: 1px solid #e4eaf1;
      border-radius: 8px;
    }

    small {
      display: block;
      margin-top: 8px;
      color: #8796a7;
      line-height: 1.6;
    }
  }

  summary {
    font-weight: 600;
    cursor: pointer;
  }

  @media (max-width: 1100px) {
    .evidence-grid {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .lens-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 650px) {
    .narrative-section:not(.map-section) {
      padding: 12px;
    }

    .evidence-grid,
    .lens-grid,
    .source-list {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>
