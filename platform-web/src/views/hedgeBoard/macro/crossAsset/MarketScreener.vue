<template>
  <section class="market-screen" aria-label="平台行情筛选">
    <div v-if="!compare" class="screening-controls">
      <label class="screening-search"
        >标的<input v-model.trim="filter.text" type="search" placeholder="代码、名称或类别"
      /></label>
      <label
        >变动口径<select v-model="filter.unit" @change="changeUnit"
          ><option value="%">涨跌幅（%）</option
          ><option value="bp">利率变动（bp）</option></select
        ></label
      >
      <label
        >形态<select v-model="filter.pattern" aria-label="走势形态">
          <option value="">不限形态</option
          ><option value="up">日、周、月均涨</option
          ><option value="down">日、周、月均跌</option>
          <option value="pullback">月涨周跌</option
          ><option value="rebound">月跌周涨</option>
          <option v-if="filter.unit === '%'" value="high">距 52 周高点 ≤ 5%</option>
          <option value="bull">均线多头排列</option
          ><option value="bear">均线空头排列</option>
        </select></label
      >
      <label
        >排名区间<select v-model="filter.metric">
          <option v-for="key in metrics" :key="key" :value="key">{{ changeColumns[key] }}</option>
        </select></label
      >
      <label
        >最低（{{ filter.unit }}）<input
          v-model.number="filter.floor"
          type="number"
          step="any"
          placeholder="不限"
      /></label>
      <label
        >最高（{{ filter.unit }}）<input
          v-model.number="filter.ceiling"
          type="number"
          step="any"
          placeholder="不限"
      /></label>
      <button @click="reset">重置</button>
      <button :disabled="loading" @click="load">{{ loading ? '读取中…' : '刷新行情' }}</button>
    </div>
    <p v-if="issues.length" role="alert" class="screening-warning"
      >{{ issues.join('、') }}暂不可用，仅显示其余市场。</p
    >
    <p v-if="loading && !rows.length" role="status">正在读取市场明细…</p>
    <template v-else>
      <div v-if="!compare" class="market-breadth" aria-label="各市场分布">
        <button
          v-for="group in groups"
          :key="group.id"
          :aria-pressed="filter.market === group.id"
          @click="filter.market = group.id"
        >
          <span
            >{{ group.label }} <small>{{ group.total }}</small></span
          >
          <b>{{ group.valid ? ((100 * group.up) / group.valid).toFixed(0) + '%' : '—' }}</b>
          <i
            ><i :style="{ width: (group.valid ? (group.up / group.valid) * 100 : 0) + '%' }"></i
          ></i>
          <small
            >{{ filter.metric === 'high' ? '距高点 ≤ 5%' : changeColumns[filter.metric] + '上涨' }}
            {{ group.up }} / {{ group.valid }}</small
          >
        </button>
      </div>
      <div class="screening-results">
        <strong role="status"
          >{{ compare ? '已选对比 · ' : '' }}{{ display.length }} 个标的 ·
          {{ changeColumns[filter.metric] }} {{ filter.desc ? '从高到低' : '从低到高' }}</strong
        >
        <label v-if="outdated && !compare"
          ><input v-model="filter.includeStale" type="checkbox" />含待更新（{{ outdated }}）</label
        >
        <div>
          <button :disabled="!picked.length" :aria-pressed="compare" @click="compare = !compare"
            >{{ compare ? '返回筛选' : '只看已选' }}（{{ picked.length }}）</button
          >
          <button v-if="picked.length" @click="picked = []">清空已选</button>
        </div>
      </div>
      <p v-if="invalidRange && !compare" role="alert">最低值不能高于最高值。</p>
      <div class="screening-table market-rows" role="region" aria-label="市场筛选结果" tabindex="0">
        <table>
          <thead
            ><tr
              ><th>标的 / 市场</th><th>近期走势</th>
              <th
                v-for="key in metrics"
                :key="key"
                :aria-sort="
                  filter.metric === key ? (filter.desc ? 'descending' : 'ascending') : undefined
                "
              >
                <button @click="sortBy(key)"
                  >{{ changeColumns[key] }}
                  {{ filter.metric === key ? (filter.desc ? '↓' : '↑') : '↕' }}</button
                >
              </th>
              <th>均线 <small>20/50 · 50/200</small></th
              ><th>观察日</th>
            </tr></thead
          >
          <tbody>
            <tr v-for="row in pageRows" :key="row.id" :class="{ picked: picked.includes(row.id) }">
              <th scope="row">
                <label>
                  <input
                    v-model="picked"
                    type="checkbox"
                    :value="row.id"
                    :aria-label="'选择 ' + row.symbol"
                  />
                  <span :title="row.name"
                    >{{ row.name
                    }}<small>{{ marketLabels[row.market] }} · {{ row.symbol }}</small></span
                  >
                </label>
              </th>
              <td>
                <svg v-if="row.line" viewBox="0 0 84 26" aria-hidden="true">
                  <polyline
                    :points="row.line"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.5"
                  />
                </svg>
                <template v-else>—</template>
              </td>
              <td
                v-for="key in metrics"
                :key="key"
                :class="{ rank: filter.metric === key }"
                :style="{ color: tone(row[key]) }"
                >{{ format(row[key]) }}</td
              >
              <td>{{ row.trend || '—' }} {{ row.longTrend || '—' }}</td>
              <td
                >{{ row.date || '日期缺失'
                }}<small
                  >{{
                    row.stale
                      ? '待更新 · '
                      : row.partial
                      ? '部分数据 · '
                      : row.intraday
                      ? '盘中 · '
                      : ''
                  }}{{ row.source }}</small
                ></td
              >
            </tr>
            <tr v-if="!display.length"
              ><td :colspan="metrics.length + 4" class="screening-empty"
                >{{ rows.length ? '没有符合条件的标的' : '暂无市场行情'
                }}<button v-if="rows.length" @click="reset">清除条件</button></td
              ></tr
            >
          </tbody>
        </table>
      </div>
      <footer>
        <span>各市场按自身观察日计算。占比按所选区间有值的标的统计，不同交易时段可能不同步。</span>
        <div v-if="pages > 1"
          ><button :disabled="page === 1" @click="page--">上一页</button>{{ page }} / {{ pages
          }}<button :disabled="page === pages" @click="page++">下一页</button></div
        >
      </footer>
    </template>
  </section>
</template>
<script setup lang="ts">
  import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import { getAShareDashboard, getMarketDetail } from '@/api/hedgeResearch';
  import { marketTerminalConfigs } from '../../nativeData/marketTerminal';
  import { useResearchViewState } from '../../composables/researchWorkspace';
  import {
    changeColumns,
    marketLabels,
    normalizeMarket,
    numeric,
    matchStructure,
    rankedRows,
    type MarketKey,
    type ChangeKey,
    type ScreenRow,
  } from './marketScreen';

  const markets = Object.keys(marketLabels) as MarketKey[];
  const metrics = computed(() =>
    (Object.keys(changeColumns) as ChangeKey[]).filter(
      (k) => filter.value.unit === '%' || k !== 'high',
    ),
  );
  const defaults = () => ({
    text: '',
    unit: '%',
    pattern: '',
    metric: 'month' as ChangeKey,
    desc: true,
    market: '' as MarketKey | '',
    floor: '' as string | number,
    ceiling: '' as string | number,
    includeStale: false,
  });
  const filter = useResearchViewState('market-screener', defaults());
  const route = useRoute();
  const router = useRouter();
  // Share public controls only. Free text and selections stay in the current workspace.
  function screenKey() {
    const f = filter.value;
    return [
      f.unit,
      f.metric,
      f.desc ? 'desc' : 'asc',
      f.market,
      f.pattern,
      f.floor,
      f.ceiling,
      f.includeStale ? 'all' : 'fresh',
    ].join('~');
  }
  watch(
    () => route.query.screen,
    (raw) => {
      if (
        typeof raw !== 'string' ||
        route.query.view !== 'cross-asset-screening' ||
        raw === screenKey()
      )
        return;
      const [unit, metric, order, market, pattern, floor, ceiling, scope] = raw.split('~');
      if (
        !['%', 'bp'].includes(unit) ||
        !Object.hasOwn(changeColumns, metric) ||
        (market && !markets.includes(market as MarketKey)) ||
        !['', 'up', 'down', 'pullback', 'rebound', 'high', 'bull', 'bear'].includes(pattern) ||
        (unit === 'bp' && (pattern === 'high' || metric === 'high')) ||
        ![floor, ceiling].every((n) => n === '' || Number.isFinite(Number(n))) ||
        !['asc', 'desc'].includes(order) ||
        !['all', 'fresh'].includes(scope)
      )
        return;
      filter.value = {
        ...defaults(),
        unit,
        metric: metric as ChangeKey,
        desc: order === 'desc',
        market: market as MarketKey | '',
        pattern,
        floor: floor === '' ? '' : Number(floor),
        ceiling: ceiling === '' ? '' : Number(ceiling),
        includeStale: scope === 'all',
      };
    },
    { immediate: true },
  );
  watch(screenKey, (screen) => {
    if (route.query.view === 'cross-asset-screening' && route.query.screen !== screen)
      void router.replace({ query: { ...route.query, screen } });
  });
  const picked = useResearchViewState<string[]>('market-picked', []);
  const rows = shallowRef<ScreenRow[]>([]),
    issues = ref<string[]>([]),
    loading = ref(false);
  const page = ref(1),
    compare = ref(false);
  const controller = new AbortController();
  const pageSize = 30;
  function line(values: (string | number)[]) {
    if (!values || values.length < 2 || values.some((v) => numeric(v) == null)) return '';
    const a = values.map(Number),
      min = Math.min(...a),
      max = Math.max(...a);
    return a
      .map(
        (v, i) =>
          ((i * 82) / (a.length - 1) + 1).toFixed(1) +
          ',' +
          (max === min ? 13 : 24 - ((v - min) * 22) / (max - min)).toFixed(1),
      )
      .join(' ');
  }
  const catalogue = new Map(
    markets.flatMap((m) =>
      marketTerminalConfigs[m].detailGroups.flatMap((group) =>
        group.rows.map((r) => [r.id, { name: r.name, group: group.label }] as const),
      ),
    ),
  );
  const data = computed(() =>
    rows.value
      .filter((r) => r.unit === filter.value.unit)
      .map((r) => {
        const def = catalogue.get(r.rowId);
        return {
          ...r,
          name: def?.name || (r.name === r.rowId ? r.symbol : r.name),
          group: def?.group || '',
        };
      }),
  );
  const outdated = computed(() => data.value.filter((r) => r.stale).length);
  const invalidRange = computed(
    () =>
      filter.value.floor !== '' &&
      filter.value.ceiling !== '' &&
      Number(filter.value.floor) > Number(filter.value.ceiling),
  );
  const pool = computed(() => data.value.filter((r) => filter.value.includeStale || !r.stale));
  const groups = computed(() =>
    (['', ...markets] as (MarketKey | '')[])
      .map((id) => {
        const subset = pool.value.filter((r) => !id || r.market === id);
        const values = subset
          .map((r) => r[filter.value.metric])
          .filter((n): n is number => n != null);
        return {
          id,
          label: id ? marketLabels[id] : '全部',
          total: subset.length,
          valid: values.length,
          up: values.filter((v) => (filter.value.metric === 'high' ? v >= -5 : v > 0)).length,
        };
      })
      .filter((g) => !g.id || g.total || filter.value.market === g.id),
  );
  const display = computed(() => {
    const { text, market, metric, desc, pattern, floor, ceiling } = filter.value;
    if (compare.value)
      return rankedRows(
        data.value.filter((row) => picked.value.includes(row.id)),
        metric,
        desc,
      );
    const keyword = text.toLowerCase();
    const filtered = pool.value.filter((r) => {
      const v = r[metric];
      return (
        (!market || market === r.market) &&
        (!keyword || [r.name, r.symbol, r.group].some((s) => s.toLowerCase().includes(keyword))) &&
        matchStructure(r, pattern) &&
        (floor === '' || (v != null && v >= Number(floor))) &&
        (ceiling === '' || (v != null && v <= Number(ceiling)))
      );
    });
    return rankedRows(filtered, metric, desc);
  });
  const pages = computed(() => Math.max(1, Math.ceil(display.value.length / pageSize)));
  const pageRows = computed(() =>
    display.value
      .slice((page.value - 1) * pageSize, page.value * pageSize)
      .map((r) => ({ ...r, line: line(r.spark) })),
  );
  watch(
    [filter, compare],
    () => {
      page.value = 1;
    },
    { deep: true },
  );
  watch(pages, (n) => {
    page.value = Math.min(n, page.value);
  });
  watch(
    () => picked.value.length,
    (n) => {
      if (!n) compare.value = false;
    },
  );
  function changeUnit() {
    filter.value = { ...defaults(), unit: filter.value.unit };
    picked.value = [];
  }
  function reset() {
    const unit = filter.value.unit;
    filter.value = defaults();
    if (unit !== '%') picked.value = [];
    compare.value = false;
  }
  function sortBy(key: ChangeKey) {
    filter.value.desc = filter.value.metric !== key || !filter.value.desc;
    filter.value.metric = key;
  }
  function format(n: number | null) {
    return n == null
      ? '—'
      : (n >= 0.005 ? '+' : '') + (Math.abs(n) < 0.005 ? '0.00' : n.toFixed(2)) + filter.value.unit;
  }
  function tone(n: number | null) {
    return n == null || Math.abs(n) < 0.005
      ? ''
      : n > 0
      ? 'var(--strategy-up)'
      : 'var(--strategy-down)';
  }
  async function load() {
    loading.value = true;
    const results = await Promise.allSettled(
      markets.map(async (m) => {
        const feed =
          m === 'aShare'
            ? await getAShareDashboard(controller.signal)
            : await getMarketDetail(m, controller.signal);
        return normalizeMarket(m, feed);
      }),
    );
    if (controller.signal.aborted) return;
    issues.value = results.flatMap((result, i) =>
      result.status === 'rejected' || !result.value.length ? [marketLabels[markets[i]]] : [],
    );
    rows.value = results.flatMap((result) => (result.status === 'fulfilled' ? result.value : []));
    if (!issues.value.length)
      picked.value = picked.value.filter((id) => data.value.some((r) => r.id === id));
    loading.value = false;
  }
  onMounted(() => void load());
  onBeforeUnmount(() => controller.abort());
</script>
<style scoped lang="less">
  .market-screen {
    min-width: 0;
    color: var(--strategy-text-2);
  }

  .market-screen .screening-controls input[type='number'] {
    width: 86px;
  }

  .market-breadth {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(116px, 1fr));
    gap: 8px;
    margin-top: 14px;
  }

  .market-screen .market-breadth button {
    display: grid;
    padding: 10px 12px;
    border-radius: 9px;
    border-color: var(--strategy-border);
    background: var(--strategy-surface);
    color: var(--strategy-text-2);
    text-align: left;
    gap: 5px;
    font-variant-numeric: tabular-nums;
  }

  .market-breadth button[aria-pressed='true'],
  .market-screen button[aria-pressed='true'] {
    border-color: var(--strategy-accent);
    background: var(--strategy-accent-soft);
  }

  .market-breadth b {
    color: var(--strategy-text-1);
    font-size: 19px;
    font-weight: 600;
  }

  .market-breadth i {
    display: block;
    height: 3px;
    border-radius: 4px;
    background: var(--strategy-border);
  }

  .market-breadth i i {
    background: var(--strategy-accent);
  }

  .market-breadth small,
  footer {
    color: var(--strategy-text-3);
    font-size: 11px;
  }

  .screening-results,
  footer,
  footer div,
  .screening-results div,
  .market-rows label {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  footer {
    flex-wrap: wrap;
    justify-content: space-between;
    margin-top: 10px;
    font-size: 12px;
  }

  .market-rows {
    max-height: 62vh;
    border-color: var(--strategy-border);
  }

  .market-rows svg {
    display: block;
    width: 80px;
    height: 25px;
    color: var(--strategy-accent);
  }

  .market-rows table {
    border-spacing: 0;
    border-collapse: separate;
  }

  .market-rows thead {
    position: sticky;
    z-index: 2;
    top: 0;
    background: var(--strategy-surface-2);
  }

  .market-rows th:first-child {
    position: sticky;
    z-index: 1;
    left: 0;
    background: var(--strategy-surface);
  }

  .market-rows thead th:first-child {
    background: var(--strategy-surface-2);
  }

  .market-rows th,
  .market-rows td {
    padding: 9px;
    border-color: var(--strategy-border);
    text-align: right;
  }

  .market-rows th:first-child,
  .market-rows td:last-child {
    text-align: left;
  }

  .market-rows span,
  .market-rows small {
    max-width: 188px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .market-rows .rank,
  .market-rows tr.picked td,
  .market-rows tr.picked th {
    background: var(--strategy-accent-soft);
  }

  .market-rows thead button {
    padding: 0;
    border: none;
    background: none;
    color: var(--strategy-text-2);
  }

  .market-rows label {
    cursor: pointer;
  }

  @media (max-width: 700px) {
    .market-breadth {
      display: flex;
      overflow: auto;
    }

    .market-breadth button {
      flex: 0 0 110px;
    }

    .market-rows span {
      max-width: 98px;
    }

    .screening-controls label {
      min-width: 0;
      max-width: 100%;
    }
  }
</style>
