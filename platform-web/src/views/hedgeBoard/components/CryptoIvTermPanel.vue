<template>
  <div class="iv-panel">
    <div v-if="loading" class="iv-panel__state">加载中…</div>
    <div v-else-if="!snapshot" class="iv-panel__state iv-panel__state--error">
      {{ error || '暂无 IV 数据' }}
      <button type="button" class="iv-panel__action" @click="refresh(true)">重试</button>
    </div>
    <div v-else class="iv-panel__body">
      <!-- 顶部标题 + 时间戳 + 视图切换按钮 -->
      <header class="iv-panel__header">
        <h4 class="iv-panel__title">ATM IV · 期限结构</h4>
        <div class="iv-panel__mode">
          <button
            type="button"
            class="iv-panel__mode-btn"
            :class="{ 'iv-panel__mode-btn--active': mode === 'table' }"
            aria-label="表格视图"
            :aria-pressed="mode === 'table'"
            @click="mode = 'table'"
          >
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <rect x="1.5" y="3" width="13" height="2" rx="0.5" />
              <rect x="1.5" y="7" width="13" height="2" rx="0.5" />
              <rect x="1.5" y="11" width="13" height="2" rx="0.5" />
            </svg>
          </button>
          <button
            type="button"
            class="iv-panel__mode-btn"
            :class="{ 'iv-panel__mode-btn--active': mode === 'chart' }"
            aria-label="折线视图"
            :aria-pressed="mode === 'chart'"
            @click="mode = 'chart'"
          >
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <polyline
                points="1,13 4,7 7,9 10,3 15,8"
                fill="none"
                stroke="currentColor"
                stroke-width="1.6"
                stroke-linejoin="round"
                stroke-linecap="round"
              />
            </svg>
          </button>
        </div>
      </header>
      <div class="iv-panel__toolbar">
        <div role="group" aria-label="IV 历史范围">
          <button
            v-for="range in RANGES"
            :key="range.days"
            type="button"
            class="iv-panel__action"
            :aria-pressed="days === range.days"
            @click="days = range.days"
            >{{ range.label }}</button
          >
        </div>
        <button
          type="button"
          class="iv-panel__action"
          :disabled="refreshing"
          @click="refresh(true)"
        >
          {{ refreshing ? '检查中…' : '检查更新' }}
        </button>
      </div>
      <p class="iv-panel__timestamp">{{ fetchedLabel }}</p>
      <p v-if="hasMonthly" class="iv-panel__timestamp">
        日度用线，<a
          href="https://docs.tardis.dev/historical-data-details/deribit"
          target="_blank"
          rel="noopener noreferrer"
          >Tardis 月初样本</a
        >用圆点。
      </p>
      <p v-if="notice" class="iv-panel__notice" role="status">{{ notice }}</p>
      <div class="iv-panel__meta">
        <button
          v-for="tenor in TENORS"
          :key="tenor"
          type="button"
          class="iv-panel__legend"
          :aria-pressed="visibleTenors.includes(tenor)"
          :disabled="visibleTenors.length === 1 && visibleTenors.includes(tenor)"
          @click="toggleTenor(tenor)"
        >
          <span class="iv-panel__legend-dot" :style="{ background: TENOR_COLORS[tenor] }"></span>
          <span class="iv-panel__legend-name">{{ tenor }}</span>
          <strong>{{ formatIv(current.get(tenor)?.iv) }}</strong>
          <small v-if="current.get(tenor)">到期 {{ current.get(tenor)?.expiry }}</small>
        </button>
      </div>
      <details v-if="missingDates.length" class="iv-panel__coverage"
        ><summary>历史有 {{ missingDates.length }} 个日期存在缺失</summary
        >{{ missingDates.join('、') }}</details
      >

      <!-- 表格视图 -->
      <div v-if="mode === 'table'" class="iv-panel__table-wrap">
        <table class="iv-panel__table">
          <thead>
            <tr>
              <th>期限</th>
              <th>当前</th>
              <th>区间最低</th>
              <th>区间最高</th>
              <th>已归档最低</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="tenor in visibleTenors" :key="tenor">
              <td class="iv-panel__tenor" :style="{ color: TENOR_COLORS[tenor] }">
                <span
                  class="iv-panel__tenor-dot"
                  :style="{ background: TENOR_COLORS[tenor] }"
                ></span>
                {{ tenor }}
              </td>
              <td class="iv-panel__iv">{{ formatIv(current.get(tenor)?.iv) }}</td>
              <td class="iv-panel__iv iv-panel__iv--low">{{ formatIv(stats[tenor]?.rangeLow) }}</td>
              <td class="iv-panel__iv iv-panel__iv--high">{{
                formatIv(stats[tenor]?.rangeHigh)
              }}</td>
              <td class="iv-panel__iv iv-panel__iv--lowest">{{
                formatIv(stats[tenor]?.historyLow)
              }}</td>
            </tr>
          </tbody>
        </table>
        <p class="iv-panel__footnote">区间统计使用选定范围内的日度观测及月初样本，缺失期限留空。</p>
      </div>

      <!-- 折线视图 -->
      <div v-else class="iv-panel__chart-wrap">
        <SourceSeriesPlot
          v-if="chartSeries.some((item) => item.observations.some(({ value }) => value !== null))"
          :key="days"
          :state-key="`btc-iv:${days}`"
          :series="chartSeries"
          :colors="chartSeries.map((item) => TENOR_COLORS[item.label])"
          unit-label="%"
        />
        <p v-else class="iv-panel__state">{{
          refreshing ? '历史加载中…' : '所选范围暂无 IV 历史'
        }}</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
  import { computed, ref } from 'vue';

  import {
    getCryptoDashboardV1,
    getCryptoIvHistory,
    getCryptoIvSnapshot,
    type CryptoIvHistoryPoint,
    type CryptoIvSnapshotData,
    type MacroDashboardSeries,
  } from '@/api/hedgeResearch';

  import SourceSeriesPlot from '../charts/SourceSeriesPlot.vue';
  import { useDashboardRefresh } from '../useDashboardRefresh';

  const TENORS = ['1M', '3M', '6M', '1Y'] as const;
  type Tenor = (typeof TENORS)[number];
  const RANGES = [
    { days: 30, label: '近30日' },
    { days: 90, label: '近90日' },
    { days: 0, label: '全部' },
  ];
  const TENOR_COLORS: Record<string, string> = {
    '1M': '#165dff',
    '3M': '#b77700',
    '6M': '#058568',
    '1Y': '#8554c6',
  };

  const loading = ref(true);
  const error = ref('');
  const snapshot = ref<CryptoIvSnapshotData | null>(null);
  const days = ref(90);
  const mode = ref<'table' | 'chart'>('chart');
  const visibleTenors = ref<Tenor[]>([...TENORS]);
  const refreshing = ref(false);
  const historyError = ref('');
  const histories = ref<Partial<Record<Tenor, CryptoIvHistoryPoint[]>>>({});
  const monthlyHistory = ref<MacroDashboardSeries[]>([]);
  const hasMonthly = computed(() => monthlyHistory.value.length > 0);
  let loadedCapture: string | null = null;
  const current = computed(() => new Map(snapshot.value?.tenors.map((item) => [item.tenor, item])));
  const cutoff = computed(() => {
    const end = snapshot.value?.observedAt;
    return end && days.value ? Date.parse(end) - (days.value - 1) * 86_400_000 : -Infinity;
  });
  type IvPoint = CryptoIvHistoryPoint & { frequency?: 'daily' | 'monthly'; source?: string };
  const inRange = (rows: IvPoint[]) =>
    rows.filter(({ observedAt }) => Date.parse(observedAt) >= cutoff.value);
  const merged = computed(() => {
    const result = new Map<Tenor, IvPoint[]>();
    for (const tenor of TENORS) {
      const days = new Map<string, IvPoint>();
      const archive = monthlyHistory.value.find((item) => item.label === tenor);
      for (const point of archive?.observations ?? []) {
        days.set(point.date, {
          observedAt: point.date,
          iv: point.value == null ? null : Number(point.value),
          frequency: 'monthly',
          source: 'Tardis · 月初',
        });
      }
      for (const point of histories.value[tenor] ?? []) {
        if (point.iv != null || !days.has(point.observedAt)) {
          days.set(point.observedAt, { ...point, frequency: 'daily', source: 'Deribit · 日度' });
        }
      }
      result.set(
        tenor,
        [...days.values()].sort((a, b) => a.observedAt.localeCompare(b.observedAt)),
      );
    }
    return result;
  });
  const validValues = (rows: CryptoIvHistoryPoint[]) =>
    rows.flatMap(({ iv }) => (iv == null ? [] : [iv]));
  const stats = computed(() =>
    Object.fromEntries(
      TENORS.map((tenor) => {
        const rows = merged.value.get(tenor) ?? [];
        const range = validValues(inRange(rows));
        const all = validValues(rows);
        return [
          tenor,
          {
            rangeLow: range.length ? Math.min(...range) : null,
            rangeHigh: range.length ? Math.max(...range) : null,
            historyLow: all.length ? Math.min(...all) : null,
          },
        ];
      }),
    ),
  );
  const missingDates = computed(() =>
    [
      ...new Set(
        visibleTenors.value.flatMap((tenor) =>
          inRange(merged.value.get(tenor) ?? [])
            .filter((row) => row.iv == null)
            .map((row) => row.observedAt),
        ),
      ),
    ].sort(),
  );

  function toggleTenor(tenor: Tenor) {
    const selected = visibleTenors.value;
    visibleTenors.value = selected.includes(tenor)
      ? selected.filter((item) => item !== tenor)
      : TENORS.filter((item) => item === tenor || selected.includes(item));
  }

  async function refresh(reloadHistories = false) {
    if (refreshing.value) return;
    refreshing.value = true;
    try {
      const { data } = await getCryptoIvSnapshot();
      snapshot.value = data;
      error.value = '';
      const capture = data.fetchedAt ?? data.observedAt ?? '';
      if (!reloadHistories && loadedCapture === capture) return;
      const [results, archive] = await Promise.all([
        Promise.allSettled(TENORS.map((t) => getCryptoIvHistory(t, 730))),
        getCryptoDashboardV1(['deribitIvMonthly']).catch(() => null),
      ]);
      if (archive) monthlyHistory.value = archive.groups.deribitIvMonthly ?? [];
      const next = { ...histories.value };
      const failed: Tenor[] = [];
      results.forEach((result, index) => {
        const tenor = TENORS[index];
        if (result.status === 'fulfilled') next[tenor] = result.value.data.history;
        else failed.push(tenor);
      });
      histories.value = next;
      historyError.value = failed.length
        ? `${failed.join(' / ')} 历史读取失败，可检查更新重试。`
        : '';
      if (!failed.length && archive) loadedCapture = capture;
    } catch {
      error.value = 'IV 更新读取失败，可检查更新重试。';
    } finally {
      loading.value = false;
      refreshing.value = false;
    }
  }

  function formatIv(v: number | null | undefined): string {
    if (v == null) return '—';
    return `${v.toFixed(2)}%`;
  }

  const fetchedLabel = computed(() => {
    const fetched = snapshot.value?.fetchedAt;
    if (!fetched)
      return snapshot.value?.observedAt ? `观测日 ${snapshot.value.observedAt}` : '暂无快照';
    return `采集于 ${new Date(fetched).toLocaleString('zh-CN', {
      timeZone: 'Asia/Shanghai',
      hour12: false,
    })}（北京时间）`;
  });
  const notice = computed(() => {
    if (error.value || historyError.value) return error.value || historyError.value;
    const value = snapshot.value;
    if (value?.status === 'no_data') return '尚未采集到 IV 快照。';
    if (value?.status === 'stale') return '最近采集失败，保留最后成功快照。';
    if (value?.fetchedAt && Date.now() - Date.parse(value.fetchedAt) > 30 * 3_600_000)
      return '日度 IV 快照待更新。';
    return '';
  });

  const chartSeries = computed<MacroDashboardSeries[]>(() =>
    visibleTenors.value.map((tenor) => ({
      seriesId: `deribit_iv_${tenor}`,
      label: tenor,
      status: 'ready',
      unit: 'percent',
      frequency: 'daily',
      timezone: 'UTC',
      source: 'Deribit',
      sourceUrl: 'https://www.deribit.com/',
      isStale: false,
      methodologyVersion: 'iv-history',
      qualityFlags: [],
      observations: inRange(merged.value.get(tenor) ?? []).map((point) => ({
        date: point.observedAt,
        value: point.iv,
        frequency: point.frequency,
        source: point.source,
      })),
    })),
  );
  useDashboardRefresh(refresh);
</script>

<style scoped lang="less">
  @media (max-width: 600px) {
    .iv-panel {
      padding: 0 14px 16px;
    }

    .iv-panel__timestamp {
      margin: 0;
      color: var(--strategy-text-faint);
      font-size: 12px;
    }

    .iv-panel__legend {
      min-height: 64px;
    }

    .iv-panel__table th,
    .iv-panel__table td {
      padding: 10px 8px;
      white-space: nowrap;
    }
  }

  .iv-panel {
    min-height: 220px;
    padding: 0 20px 18px;
  }

  .iv-panel__state {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 160px;
    color: var(--strategy-text-faint, #667085);
    font-size: 13px;
  }

  .iv-panel__state--error {
    color: var(--strategy-danger, #df4d4d);
  }

  .iv-panel__body {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  /* --- Header --- */
  .iv-panel__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 30px;
  }

  .iv-panel__title {
    margin: 0;
    color: var(--strategy-text-1, #13243d);
    font-size: 14px;
    font-weight: 700;
  }

  .iv-panel__mode {
    display: inline-flex;
    overflow: hidden;
    border: 1px solid var(--strategy-border, #e5ebf3);
    border-radius: 6px;
  }

  .iv-panel__mode-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 30px;
    padding: 0;
    transition: all 0.12s;
    border: 0;
    background: var(--strategy-surface-muted, #f5f8fc);
    color: var(--strategy-text-2, #2f3e52);
    cursor: pointer;
  }

  .iv-panel__mode-btn + .iv-panel__mode-btn {
    border-left: 1px solid var(--strategy-border, #e5ebf3);
  }

  .iv-panel__mode-btn:hover {
    background: #fff;
  }

  .iv-panel__mode-btn--active {
    background: #fff;
    box-shadow: inset 0 -2px 0 var(--strategy-accent-strong, #0b3f9e);
    color: var(--strategy-accent-strong, #0b3f9e);
  }

  .iv-panel__meta {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 8px;
    margin: 2px 0 4px;
    color: var(--strategy-text-faint, #667085);
    font-size: 12px;
  }

  .iv-panel__meta-time {
    color: var(--strategy-text-2, #2f3e52);
    font-weight: 600;
  }

  .iv-panel__toolbar,
  .iv-panel__toolbar [role='group'] {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .iv-panel__toolbar {
    justify-content: space-between;
  }

  .iv-panel__action {
    padding: 5px 10px;
    border: 1px solid #dbe4ea;
    border-radius: 7px;
    background: #fff;
    color: #405870;
    cursor: pointer;
  }

  .iv-panel__action[aria-pressed='true'] {
    background: #edf4ff;
    color: #165dff;
  }

  .iv-panel__notice {
    margin: 0;
    color: #8b641d;
    font-size: 12px;
  }

  .iv-panel__legend {
    display: grid;
    grid-template-columns: 8px minmax(0, 1fr);
    align-content: start;
    min-height: 72px;
    padding: 10px 12px;
    border: 1px solid #e5ecf3;
    border-radius: 8px;
    background: #f8fafc;
    text-align: left;
    cursor: pointer;
    gap: 3px 8px;
    font-variant-numeric: tabular-nums;
  }

  .iv-panel__legend[aria-pressed='false'] {
    opacity: 0.5;
  }

  .iv-panel__legend strong,
  .iv-panel__legend small {
    grid-column: 2;
  }

  .iv-panel__legend strong {
    color: #20384d;
    font-size: 14px;
  }

  .iv-panel__legend small {
    color: #738497;
    font-size: 11px;
  }

  .iv-panel__legend-name {
    color: #60758a;
  }

  .iv-panel__legend-dot {
    width: 8px;
    height: 8px;
    margin-top: 5px;
    border-radius: 2px;
  }

  /* --- 表格 --- */
  .iv-panel__table-wrap {
    overflow-x: auto;
    border: 1px solid var(--strategy-border, #e5ebf3);
    border-radius: 10px;
  }

  .iv-panel__table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }

  .iv-panel__table th,
  .iv-panel__table td {
    padding: 14px;
    border-bottom: 1px solid var(--strategy-border-soft, #edf2f7);
    text-align: center;
  }

  .iv-panel__table thead th {
    background: var(--strategy-table-head-bg, #f7f9fc);
    color: var(--strategy-text-2, #2f3e52);
    font-weight: 700;
  }

  .iv-panel__table tbody tr:last-child td {
    border-bottom: none;
  }

  .iv-panel__tenor {
    font-weight: 700;
    text-align: left !important;
  }

  .iv-panel__tenor-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 6px;
    border-radius: 2px;
  }

  .iv-panel__iv {
    color: var(--strategy-text-1, #13243d);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  .iv-panel__iv--low,
  .iv-panel__iv--lowest {
    color: #5b8def;
  }

  .iv-panel__iv--high {
    color: #e88a3f;
  }

  .iv-panel__footnote {
    margin: 0;
    padding-top: 10px;
    border-top: 1px solid #e8eef4;
    color: var(--strategy-text-faint, #667085);
    font-size: 11px;
    line-height: 1.5;
  }

  .iv-panel__coverage {
    color: var(--strategy-text-3);
    font-size: 12px;
    line-height: 1.6;
  }

  /* --- 折线 --- */
  .iv-panel__chart-wrap {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .iv-panel__chart {
    width: 100%;
    height: auto;
    border: 1px solid var(--strategy-border, #e5ebf3);
    border-radius: 10px;
    background: #fff;
  }

  .iv-panel__grid {
    stroke-width: 1;
    stroke: var(--strategy-border-soft, #edf2f7);
  }

  .iv-panel__axis {
    fill: var(--strategy-text-faint, #667085);
    font-size: 10px;
  }

  .iv-panel__series-label {
    font-size: 10px;
    font-weight: 700;
  }
</style>
