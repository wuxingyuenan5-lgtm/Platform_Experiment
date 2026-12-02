<template>
  <div class="fedwatch-panel object-workspace">
    <p v-if="loading" class="object-source" role="status">正在读取会议概率…</p>
    <p v-else-if="error" class="object-source" role="alert">{{ error }}</p>
    <p v-else-if="!meetings.length" class="object-source" role="status">暂无会议概率</p>
    <template v-else>
      <div class="fomc-meta object-controls">
        <strong>下次会议 {{ nextMeetingLabel }}</strong>
        <span>目标利率 {{ currentTarget ?? '—' }}</span>
        <span v-if="data?.quoteAsOf">期货结算 {{ data.quoteAsOf }}</span>
      </div>
      <div class="object-summary probability-summary" aria-label="下次会议概率">
        <article
          v-for="item in outcomes"
          :key="item.key"
          :class="{ 'probability-leader': item.key === leader }"
        >
          <span>{{ item.label }}</span>
          <strong :class="item.key">{{ formatProbability(nextSummary[item.key]) }}</strong>
        </article>
      </div>
      <div
        class="object-table probability-table"
        tabindex="0"
        role="region"
        aria-label="各次会议的目标利率区间概率"
      >
        <table>
          <thead>
            <tr
              ><th scope="col">会议日期</th>
              <th v-for="range in ranges" :key="range" scope="col">{{ displayRange(range) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(meeting, index) in meetings" :key="meeting.date">
              <th scope="row">{{ meeting.date }} <small v-if="index === 0">下次</small></th>
              <td v-for="range in ranges" :key="range" :class="cellClass(meeting, range)">
                {{ formatProbability(meeting.probabilities[range]) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="fomc-footer object-controls">
        <span class="object-source"
          >{{
            data?.methodology === 'cme_aggregated_v1' ? '按 CME 口径由期货结算价推算' : '历史口径'
          }}<template v-if="settlementSource"> · {{ settlementSource }}</template></span
        >
        <span v-if="updatedTime" class="object-source">更新 {{ updatedTime }} 北京时间</span>
        <span v-if="data?.missingMeetings?.length" class="object-source"
          >{{ data.missingMeetings.length }} 场远期会议待计算</span
        >
      </div>
      <details v-if="data?.zqPricing?.length">
        <summary>联邦基金期货结算价</summary>
        <div class="object-table" tabindex="0" role="region" aria-label="联邦基金期货结算价">
          <table>
            <thead
              ><tr
                ><th scope="col">合约</th
                ><th v-for="quote in data.zqPricing" :key="quote.code" scope="col">{{
                  quote.code
                }}</th></tr
              ></thead
            >
            <tbody
              ><tr
                ><th scope="row">结算价</th
                ><td v-for="quote in data.zqPricing" :key="quote.code">{{
                  quote.settle == null ? '—' : quote.settle.toFixed(5).replace(/0$/, '')
                }}</td></tr
              ></tbody
            >
          </table>
        </div>
      </details>
    </template>
  </div>
</template>

<script setup lang="ts">
  import { computed, onMounted, ref } from 'vue';

  import { getMacroFedwatch, type FedWatchData, type FedWatchMeeting } from '@/api/hedgeResearch';

  const loading = ref(true);
  const error = ref('');
  const data = ref<FedWatchData | null>(null);

  const meetings = computed(() => data.value?.meetings ?? []);
  const currentTarget = computed(() => data.value?.currentTarget ?? null);
  const observedAt = computed(() => data.value?.observedAt ?? null);
  const settlementSource = computed(() => data.value?.settlementSource ?? null);

  const nextMeetingLabel = computed(() => meetings.value[0]?.date || '—');
  const outcomes = [
    { key: 'ease', label: '降息' },
    { key: 'noChange', label: '维持' },
    { key: 'hike', label: '加息' },
  ] as const;
  const updatedTime = computed(() => {
    if (!observedAt.value) return '';
    const value = new Date(observedAt.value);
    return Number.isFinite(value.getTime())
      ? value.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
      : '';
  });

  /** 当前目标利率下限（bps，整数），用于判断 ease/no_change/hike */
  const currentTargetLowerBps = computed<number | null>(() => {
    const v = currentTarget.value;
    if (!v) return null;
    const m = v.match(/(\d+(?:\.\d+)?)%?-(\d+(?:\.\d+)?)%?/);
    if (!m) return null;
    return Math.round(parseFloat(m[1]) * 100);
  });

  /** 首场会议三段汇总（降息/维持/加息） */
  const nextSummary = computed(() => {
    const m = meetings.value[0];
    const lower = currentTargetLowerBps.value;
    if (!m || lower == null) return { ease: null, noChange: null, hike: null };
    let ease = 0;
    let noChange = 0;
    let hike = 0;
    for (const [key, v] of Object.entries(m.probabilities ?? {})) {
      const probability = normalizeProbability(v);
      if (probability <= 0) continue;
      const rngLower = parseLower(key);
      if (rngLower < lower) ease += probability;
      else if (rngLower === lower) noChange += probability;
      else hike += probability;
    }
    return {
      ease,
      noChange,
      hike: Math.min(hike, 100 - noChange),
    };
  });

  /** 首场会议中哪段最大（用于 leader 高亮） */
  const leader = computed<'ease' | 'noChange' | 'hike' | null>(() => {
    const s = nextSummary.value;
    if (
      s.noChange == null ||
      s.ease == null ||
      s.hike == null ||
      s.noChange + s.ease + s.hike < 0.5
    )
      return null;
    if (s.hike >= s.noChange && s.hike >= s.ease) return 'hike';
    if (s.noChange >= s.ease) return 'noChange';
    return 'ease';
  });

  /** 所有出现过的目标利率区间（升序，自然顺序），保证 8 列固定 */
  const ranges = computed(() => {
    const set = new Set<string>();
    for (const meeting of meetings.value) {
      for (const key of Object.keys(meeting.probabilities ?? {})) set.add(key);
    }
    return [...set].sort((a, b) => parseLower(a) - parseLower(b));
  });

  function parseLower(label: string): number {
    const raw = Number(label.split('-')[0].replace('%', ''));
    if (!Number.isFinite(raw)) return 0;
    // The API uses basis points in matrix keys (375-400), while the current
    // target is a percentage range (3.75%-4.00%). Normalize both to bps.
    return raw < 20 ? Math.round(raw * 100) : raw;
  }

  function displayRange(range: string) {
    const endpoints = range.split('-');
    if (endpoints.length !== 2 || endpoints.some((part) => !/^\d+(?:\.\d+)?%?$/.test(part)))
      return range;
    const unit = range.includes('%') || range.includes('.') ? 1 : 100;
    return (
      endpoints.map((part) => (Number(part.replace('%', '')) / unit).toFixed(2)).join('–') + '%'
    );
  }

  function formatProbability(value: number | undefined | null): string {
    return value == null ? '—' : normalizeProbability(value).toFixed(2) + '%';
  }

  function normalizeProbability(value: number | undefined): number {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed <= 0) return 0;
    // The API contract is percentage points, including values below 1%.
    return Math.min(parsed, 100);
  }

  function cellClass(meeting: FedWatchMeeting, range: string): string {
    const v = meeting.probabilities?.[range];
    if (v == null || v <= 0) return 'probability-zero';
    const probs = Object.values(meeting.probabilities ?? {})
      .map((x) => normalizeProbability(x))
      .filter((x) => x > 0);
    if (probs.length === 0) return '';
    const max = Math.max(...probs);
    if (normalizeProbability(v) >= max && max >= 0.5) return 'probability-max';
    return '';
  }

  onMounted(async () => {
    try {
      const response = await getMacroFedwatch();
      data.value = response.data;
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'FedWatch 数据获取失败';
    } finally {
      loading.value = false;
    }
  });
</script>

<style scoped src="../aShare/components/objectResearch.css"></style>
<style scoped>
  .fomc-meta {
    align-items: baseline;
    margin-bottom: 10px;
    font-size: 12px;
  }

  .fomc-meta strong {
    color: var(--strategy-text-1);
    font-size: 14px;
  }

  .fomc-meta span,
  small {
    color: var(--strategy-text-3, #60758f);
  }

  .probability-summary {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin: 0;
  }

  .probability-summary article {
    padding: 8px 12px;
    background: var(--strategy-surface-2, #f7f9fc);
  }

  .probability-summary article.probability-leader {
    background: var(--strategy-accent-soft, #eaf2ff);
  }

  .probability-summary strong {
    margin: 2px 0 0;
    font-size: clamp(17px, 2vw, 24px);
  }

  .probability-summary .ease {
    color: #127253;
  }

  .probability-summary .hike {
    color: #ab3444;
  }

  .probability-table {
    border: 1px solid var(--strategy-border, #d9e3ee);
    border-radius: 8px;
    background: white;
  }

  .probability-table th,
  .probability-table td {
    padding: 7px 10px;
  }

  .probability-table tr > :first-child {
    position: sticky;
    left: 0;
    background: var(--strategy-surface-2, #f7f9fc);
  }

  .probability-zero {
    color: var(--strategy-text-4, #7b8da4);
  }

  .probability-max {
    background: var(--strategy-accent-soft, #eaf2ff);
    color: #1d4ed8;
    font-weight: 650;
  }

  .fomc-footer {
    margin: 4px 0;
    column-gap: 14px;
    row-gap: 0;
  }

  summary {
    color: var(--strategy-text-3, #60758f);
    font-size: 12px;
    cursor: pointer;
  }
</style>
