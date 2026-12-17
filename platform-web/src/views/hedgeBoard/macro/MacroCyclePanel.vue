<template>
  <section class="cycle-analysis" :aria-label="chartTitle">
    <h2 v-if="!hideHeading">{{ chartTitle }}</h2>
    <p v-if="loading && !data" role="status">正在读取周期研究数据…</p>
    <p v-if="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <div
      v-if="view === 'rotation'"
      class="cycle-controls rotation-tabs"
      role="group"
      aria-label="跨资产轮动视图"
    >
      <button :aria-pressed="rotationTab === 'strength'" @click="rotationTab = 'strength'"
        >相对强弱</button
      >
      <button :aria-pressed="rotationTab === 'relationships'" @click="rotationTab = 'relationships'"
        >相关性</button
      >
    </div>
    <CrossAssetRelationships
      v-if="view === 'rotation' && rotationTab === 'relationships' && data"
      :data="data"
    />
    <template v-else-if="data">
      <p v-if="sourceWarnings.length" class="definition" role="status">{{
        sourceWarnings.join('；')
      }}</p>
      <ChartExpand :title="chartTitle">
        <div class="cycle-panel">
          <template v-if="view === 'economy'">
            <div class="cycle-controls">
              <label
                >阶段条件
                <select v-model="condition" aria-label="阶段表现条件">
                  <option v-for="(item, id) in conditions" :key="id" :value="id">{{
                    item.label
                  }}</option>
                </select>
              </label>
              <label
                >历史起始年
                <select v-model.number="startYear" aria-label="周期历史起始年">
                  <option :value="1950">全历史</option
                  ><option :value="2005">2005</option>
                  <option :value="2015">2015</option
                  ><option :value="2020">2020</option>
                </select>
              </label>
              <label
                >收益区间
                <select v-model.number="horizon" aria-label="阶段收益区间">
                  <option :value="0">阶段当月</option
                  ><option :value="3">随后3个月</option>
                  <option :value="6">随后6个月</option>
                </select>
              </label>
            </div>
            <div v-if="isEconomicCondition" class="cycle-cards">
              <article
                ><span>最新共同观测月</span
                ><strong>{{ latestRegime?.month || '—' }}</strong></article
              >
              <article>
                <span>增长 / 通胀变化</span>
                <strong>{{
                  latestRegime
                    ? pct(latestRegime.growthDelta, 'pp') +
                      ' / ' +
                      pct(latestRegime.inflationDelta, 'pp')
                    : '—'
                }}</strong>
                <small>同比增速较3个月前变化</small>
              </article>
              <article>
                <span>当前阶段</span
                ><strong class="phase">{{
                  latestRegime ? phaseNames[latestRegime.regime] || '边界持平' : '历史不足'
                }}</strong>
              </article>
            </div>
            <CycleChart
              v-if="isEconomicCondition"
              :options="economicChart"
              label="增长与通胀周期轨迹"
            />
            <div class="cycle-controls phase-heading">
              <h3>阶段收益</h3>
              <button :aria-expanded="showDetails" @click="showDetails = !showDetails">{{
                showDetails ? '收起明细' : '查看明细'
              }}</button>
            </div>
            <div class="cycle-table" tabindex="0" role="region" aria-label="阶段收益">
              <table>
                <thead
                  ><tr>
                    <th>阶段</th><th>资产</th><th>样本数</th><th>中位数</th><th>上涨比例</th>
                    <th v-if="showDetails">平均收益</th><th v-if="showDetails">25%—75%分位</th>
                  </tr></thead
                >
                <tbody
                  ><tr v-for="r in phaseReturns" :key="r.asset + r.name">
                    <th>{{ r.name }}</th
                    ><td>{{ r.asset }}</td
                    ><td>{{ r.n }}</td> <td>{{ pct(r.median) }}</td
                    ><td>{{ pct(r.win) }}</td> <td v-if="showDetails">{{ pct(r.mean) }}</td
                    ><td v-if="showDetails">{{ pct(r.low) }} / {{ pct(r.high) }}</td>
                  </tr></tbody
                >
              </table>
            </div>
            <details class="definition">
              <summary>阶段判定与收益口径</summary>
              <p
                >{{
                  selectedCondition.note
                }}
                两项指标各自与3个月前比较，连续四个月齐全才划分阶段，变化为零的月份列为持平。随后3／6个月的收益样本可能重叠，使用当前留存的修订数据。</p
              >
            </details>
          </template>
          <template v-else-if="view === 'policy'">
            <div class="cycle-controls"
              ><label
                >方向
                <select v-model.number="policyDirection" aria-label="政策周期方向"
                  ><option :value="-1">首次转为降息</option
                  ><option :value="1">首次转为加息</option></select
                ></label
              ><label
                >资产
                <select v-model="policyAsset" aria-label="政策周期资产"
                  ><option v-for="s in usdAssets" :key="s.id" :value="s.id">{{
                    s.label
                  }}</option></select
                ></label
              ></div
            >
            <div class="cycle-cards"
              ><article
                ><span>最新目标区间上限</span
                ><strong>{{ pct(policy.latest?.value ?? null) }}</strong
                ><small>{{ policy.latest?.date || '—' }}</small></article
              ><article
                ><span>最近一次利率调整</span><strong>{{ policy.lastChange || '—' }}</strong
                ><small>{{ policyPhase }}</small></article
              ><article
                ><span>样本内方向切换</span><strong>{{ policyEvents.length }} 次</strong
                ><small>序列始于2008年；不拼接此前政策口径</small></article
              ></div
            >
            <CycleChart :options="policyChart" label="政策方向切换前后资产走势" />
            <div class="cycle-table" tabindex="0" role="region" aria-label="政策周期事件收益"
              ><table
                ><thead
                  ><tr
                    ><th>生效日</th><th>目标上限</th><th>随后1个月</th><th>随后3个月</th
                    ><th>随后6个月</th><th>随后12个月</th></tr
                  ></thead
                ><tbody
                  ><tr v-for="e in policyEvents" :key="e.date"
                    ><th>{{ e.date }}</th
                    ><td>{{ pct(e.rate) }}</td
                    ><td v-for="n in [1, 3, 6, 12]" :key="n">{{
                      pct(eventReturn(assetPoints(policyAsset), e.date, n))
                    }}</td></tr
                  ></tbody
                ></table
              ></div
            >
            <p class="definition"
              >目标区间上限发生反向调整时识别一轮首次加息/降息；首次可见调整也列出，样本左端可能截断更早阶段。以生效日前最后一个收盘为基准，终点取目标日及其后7日内首个观测。图展示−90至+365日内有价格覆盖的事件；未到期留空。生效日与市场预期形成时点不同，历史事件数量有限。</p
            >
          </template>
          <template v-else>
            <div class="cycle-controls"
              ><label
                >相对强弱窗口
                <select v-model.number="rotationMonths" aria-label="跨资产轮动窗口"
                  ><option :value="3">3个月</option
                  ><option :value="6">6个月</option
                  ><option :value="12">12个月</option></select
                ></label
              ></div
            >
            <h3>美元口径跨资产轮动 · 截至 {{ rotationData.latest?.month || '—' }}</h3>
            <div class="cycle-table" tabindex="0" role="region" aria-label="最新跨资产强弱排名"
              ><table
                ><thead
                  ><tr><th>排名</th><th>资产</th><th>区间价格收益</th></tr></thead
                ><tbody
                  ><tr v-for="(r, i) in rotationData.latest?.ranks || []" :key="r.id"
                    ><td>{{ i + 1 }}</td
                    ><th>{{ label(r.id) }}</th
                    ><td>{{ pct(r.value) }}</td></tr
                  ></tbody
                ></table
              ></div
            >
            <CycleChart :options="rotationChart" label="跨资产滚动收益与领先切换" />
            <p class="definition"
              >圆点标记领先资产切换。SPY、GLD使用收盘价，BTC使用跨交易所美元日均价。排名采用共同完整月份的美元价格收益。</p
            >
          </template>
        </div>
      </ChartExpand>
      <details class="cycle-panel"
        ><summary>数据来源与实际覆盖</summary
        ><div class="cycle-table"
          ><table
            ><thead
              ><tr
                ><th>序列</th><th>来源</th><th>首个有效日</th><th>最新有效日</th><th>状态</th></tr
              ></thead
            ><tbody
              ><tr v-for="s in sourceRows" :key="s.id"
                ><th>{{ s.label }}</th
                ><td
                  ><a :href="s.sourceUrl || undefined" target="_blank" rel="noreferrer">{{
                    s.source || '—'
                  }}</a></td
                ><td>{{ s.start || '—' }}</td
                ><td>{{ s.end || '—' }}</td
                ><td>{{
                  s.status === 'ready' && !s.isStale ? '已读取' : '待更新 / 不完整'
                }}</td></tr
              ></tbody
            ></table
          ></div
        ></details
      >
    </template>
  </section>
</template>
<script setup lang="ts">
  import { computed, onBeforeUnmount, ref, shallowRef } from 'vue';
  import type { EChartsOption } from 'echarts';
  import { readCycleInputs, type CycleInputs } from '@/api/researchCycles';
  import { useDashboardRefresh } from '../useDashboardRefresh';
  import ChartExpand from '../components/ChartExpand.vue';
  import CycleChart from '../components/CycleChart.vue';
  import CrossAssetRelationships from './CrossAssetRelationships.vue';
  import { macroCycleViews, type MacroCycleView } from './cycleViews';
  import {
    cleanPoints,
    conditionalReturns,
    dayNumber,
    economicRegimes,
    monthRange,
    eventReturn,
    policyTurns,
    rotation,
  } from '../charts/cycleAnalysis';

  const props = defineProps<{
    initialCondition?: 'gold';
    initialRotationTab?: 'relationships';
    mode: MacroCycleView;
    hideHeading?: boolean;
  }>();
  const view = computed(() => props.mode),
    data = shallowRef<CycleInputs>(),
    loading = ref(false),
    error = ref('');
  let controller: AbortController | undefined;
  onBeforeUnmount(() => controller?.abort());
  async function load() {
    loading.value = true;
    controller?.abort();
    const request = new AbortController();
    controller = request;
    try {
      const result = await readCycleInputs(request.signal);
      if (!request.signal.aborted) {
        data.value = result;
        error.value = '';
      }
    } catch {
      if (!request.signal.aborted) error.value = '周期数据读取失败';
    } finally {
      if (!request.signal.aborted) loading.value = false;
    }
  }
  useDashboardRefresh(load);
  const conditions = {
    us: {
      label: '美国增长与通胀',
      keys: ['usGrowth', 'usInflation'],
      axes: ['增长', '通胀'],
      assets: ['us-spy', 'us-gld', 'btc-usd'],
      note: '增长取美国工业生产同比，通胀取美国CPI同比。',
    },
    cn: {
      label: '中国增长与通胀',
      keys: ['cnGrowth', 'cnInflation'],
      axes: ['增长', '通胀'],
      assets: ['cn-hs300'],
      note: '增长取中国工业增加值同比，通胀取中国CPI同比。',
    },
    gold: {
      label: '实际利率与美元',
      keys: ['realYield', 'dollar'],
      axes: ['实际利率', '美元指数'],
      assets: ['us-gld'],
      note: '以GLD代表黄金价格表现。',
    },
    cnCredit: {
      label: '工业利润与社融',
      keys: ['cnProfit', 'cnCredit'],
      axes: ['工业利润同比', '社融存量同比'],
      assets: ['cn-hs300'],
      note: '工业利润采用工业企业累计利润同比。',
    },
    btc: {
      label: '美元净流动性与实际利率',
      keys: ['liquidity', 'realYield'],
      axes: ['美元净流动性', '实际利率'],
      assets: ['btc-usd'],
      note: 'BTC收益采用跨交易所美元日均价。',
    },
  };
  const condition = ref<keyof typeof conditions>(props.initialCondition ?? 'us'),
    showDetails = ref(false),
    rotationTab = ref<'strength' | 'relationships'>(props.initialRotationTab ?? 'strength'),
    startYear = ref(2005),
    horizon = ref(0),
    policyDirection = ref(-1),
    policyAsset = ref('us-spy'),
    rotationMonths = ref(6);
  const indicator = (key: string) => data.value?.indicators[key]?.observations || [];
  const assetPoints = (id: string) => data.value?.assets[id]?.observations || [];
  const labels: Record<string, string> = {
    'us-spy': '美股 SPY',
    'us-gld': '黄金 ETF · GLD',
    'btc-usd': 'BTC / USD',
    'cn-hs300': '沪深300',
  };
  const label = (id: string) => labels[id] || id;
  const pct = (v: number | null, unit = '%') => (v == null ? '—' : v.toFixed(2) + unit);
  const usdAssets = computed(() =>
    ['us-spy', 'us-gld', 'btc-usd'].map((id) => ({
      id,
      label: label(id),
      observations: assetPoints(id),
    })),
  );
  const selectedCondition = computed(() => conditions[condition.value]);
  const isEconomicCondition = computed(() => condition.value === 'us' || condition.value === 'cn');
  const regimes = computed(() => {
    const [first, second] = selectedCondition.value.keys;
    return economicRegimes(indicator(first), indicator(second));
  });
  const latestRegime = computed(() => regimes.value.at(-1));
  const visibleRegimes = computed(() =>
    regimes.value.filter((r) => Number(r.month.slice(0, 4)) >= startYear.value),
  );
  const phaseNames = computed(() => {
    const [first, second] = selectedCondition.value.axes;
    return [
      first + '↑ / ' + second + '↓',
      first + '↑ / ' + second + '↑',
      first + '↓ / ' + second + '↑',
      first + '↓ / ' + second + '↓',
    ];
  });
  const phaseReturns = computed(() =>
    selectedCondition.value.assets.flatMap((id) =>
      conditionalReturns(assetPoints(id), visibleRegimes.value, horizon.value).map((r, i) => ({
        ...r,
        name: phaseNames.value[i],
        asset: label(id),
      })),
    ),
  );
  const policy = computed(() => policyTurns(indicator('policy')));
  const policyEvents = computed(() =>
    policy.value.events.filter((e) => e.direction === policyDirection.value),
  );
  const policyPhase = computed(() =>
    !policy.value.lastChange || !policy.value.latest
      ? '暂无可识别调整'
      : (dayNumber(policy.value.latest.date) - dayNumber(policy.value.lastChange) >= 90
          ? '暂停调整≥90日 · '
          : '') + (policy.value.direction > 0 ? '最近方向：加息' : '最近方向：降息'),
  );
  const rotationData = computed(() => rotation(usdAssets.value, rotationMonths.value));
  const leaderChanges = computed(() =>
    rotationData.value.history.filter(
      (row, i, history) => i > 0 && row.ranks[0].id !== history[i - 1].ranks[0].id,
    ),
  );
  const baseChart = {
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v: unknown) => {
        const value = Array.isArray(v) ? v.at(-1) : v;
        return pct(value == null ? null : Number(value), view.value === 'economy' ? ' pp' : '%');
      },
    },
    legend: { type: 'scroll' },
    grid: { left: 65, right: 25, top: 45, bottom: 70 },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 20, bottom: 10 }],
  };
  const economicChart = computed<EChartsOption>(
    () =>
      ({
        ...baseChart,
        xAxis: { type: 'category', data: economicTimeline.value.map((r) => r.month) },
        yAxis: { type: 'value', name: '变化 · pp' },
        series: [
          {
            name: '增长同比变化',
            type: 'line',
            showSymbol: false,
            data: economicTimeline.value.map((r) => r.growthDelta),
          },
          {
            name: '通胀同比变化',
            type: 'line',
            showSymbol: false,
            data: economicTimeline.value.map((r) => r.inflationDelta),
          },
        ],
      } as EChartsOption),
  );
  const economicTimeline = computed(() => {
    const rows = visibleRegimes.value,
      map = new Map(rows.map((r) => [r.month, r]));
    return monthRange(rows[0]?.month, rows.at(-1)?.month).map((month) => ({
      month,
      growthDelta: map.get(month)?.growthDelta ?? null,
      inflationDelta: map.get(month)?.inflationDelta ?? null,
    }));
  });
  const policyChart = computed<EChartsOption>(
    () =>
      ({
        ...baseChart,
        xAxis: { type: 'value', name: '距生效日日历天', min: -90, max: 365 },
        yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
        series: policyEvents.value.flatMap((e) => {
          const p = cleanPoints(assetPoints(policyAsset.value)),
            base = p.filter((x) => x.date < e.date).at(-1);
          if (!base || dayNumber(e.date) - dayNumber(base.date) > 7) return [];
          const visible = p.filter(
            (x) =>
              dayNumber(x.date) - dayNumber(e.date) >= -90 &&
              dayNumber(x.date) - dayNumber(e.date) <= 365,
          );
          return [
            {
              name: e.date,
              type: 'line',
              showSymbol: false,
              connectNulls: false,
              data: visible.flatMap((x, i, a) => {
                const day = dayNumber(x.date) - dayNumber(e.date),
                  gap = i > 0 && dayNumber(x.date) - dayNumber(a[i - 1].date) > 7;
                return [...(gap ? [[day - 1, null]] : []), [day, (x.value / base.value - 1) * 100]];
              }),
            },
          ];
        }),
      } as EChartsOption),
  );
  const rotationChart = computed<EChartsOption>(
    () =>
      ({
        ...baseChart,
        xAxis: { type: 'category', data: rotationTimeline.value.map((r) => r.month) },
        yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
        series: usdAssets.value.map((s) => ({
          name: s.label,
          type: 'line',
          showSymbol: false,
          data: rotationTimeline.value.map(
            (r) => r.ranks.find((v) => v.id === s.id)?.value ?? null,
          ),
          markPoint: {
            symbol: 'circle',
            symbolSize: 9,
            label: { show: false },
            tooltip: {
              formatter: (event: { name: string; value?: number }) =>
                event.name + ' · ' + pct(event.value ?? null),
            },
            data: leaderChanges.value
              .filter((r) => r.ranks[0].id === s.id)
              .map((r) => ({
                name: r.month + ' · ' + s.label + '领先',
                coord: [r.month, r.ranks[0].value],
                value: r.ranks[0].value,
              })),
          },
        })),
      } as EChartsOption),
  );
  const rotationTimeline = computed(() => {
    const rows = rotationData.value.history,
      map = new Map(rows.map((r) => [r.month, r]));
    return monthRange(rows[0]?.month, rows.at(-1)?.month).map((month) => ({
      month,
      ranks: map.get(month)?.ranks || [],
    }));
  });
  const chartTitle = computed(
    () => macroCycleViews.find((item) => item.key === view.value)?.label || '周期分析',
  );
  const sourceRows = computed(() =>
    [
      ...Object.entries(data.value?.indicators || {}),
      ...Object.entries(data.value?.assets || {}),
    ].map(([id, s]) => {
      const points = cleanPoints(s.observations || [], false);
      return { ...s, id, start: points[0]?.date, end: points.at(-1)?.date };
    }),
  );
  const sourceWarnings = computed(() => {
    const ids =
      view.value === 'economy'
        ? [...selectedCondition.value.keys, ...selectedCondition.value.assets]
        : view.value === 'policy'
        ? ['policy', policyAsset.value]
        : ['us-spy', 'us-gld', 'btc-usd'];
    return sourceRows.value
      .filter((s) => ids.includes(s.id) && (s.status !== 'ready' || s.isStale))
      .map(
        (s) => `${labels[s.id] || s.label || s.id}：${s.end || '暂无有效数据'} · 待更新 / 不完整`,
      );
  });
</script>
<style scoped lang="less" src="../components/cyclePanels.less"></style>
<style scoped>
  .phase {
    font-size: 17px;
  }

  .phase-heading {
    justify-content: space-between;
  }

  .rotation-tabs {
    margin-bottom: 12px;
  }
</style>
