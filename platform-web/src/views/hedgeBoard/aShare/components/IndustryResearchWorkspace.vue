<template>
  <section class="object-workspace industry-research" aria-label="行业综合研究">
    <div ref="directory" class="industry-directory">
      <IndexValuationGroupTable
        :group="industryGroup"
        :as-of="isPrimary ? industryValuation?.date || industryDate : industryDate"
        :charts="isPrimary ? valuationCharts : undefined"
        :key="industryLevel"
        :comparison-date="industryDate"
        :crowding-date="isPrimary ? crowdingSnapshot.date : undefined"
        :industry-comparison="industryComparison"
        @select="openValuation"
      >
        <template #heading>
          <nav class="object-tabs valuation-tabs" aria-label="行业分级">
            <button
              type="button"
              :aria-pressed="industryLevel === 'primary'"
              @click="industryLevel = 'primary'"
              >主要行业</button
            >
            <button
              ref="secondaryTab"
              type="button"
              :aria-pressed="industryLevel === 'secondary'"
              @click="industryLevel = 'secondary'"
              >细分行业</button
            >
          </nav>
          <div class="object-controls valuation-controls">
            <span
              v-if="industryDate && (!isPrimary || industryValuation?.date !== industryDate)"
              class="object-source"
            >
              <time :datetime="industryDate">{{ industryDate }}</time
              ><template v-if="industrySession"> · {{ industrySession }}</template
              ><template v-if="industryStale"> · 待更新</template>
            </span>
            <select
              v-if="industryLevel === 'primary'"
              v-model="primaryScope"
              aria-label="一级行业范围"
            >
              <option value="focus">关注行业</option>
              <option value="all">全部行业</option>
            </select>
            <template v-else>
              <select
                :value="selected?.code"
                :disabled="showWatchlist"
                aria-label="二级行业所属的一级行业"
                @change="selectIndustry"
              >
                <option v-for="row in industries" :key="row.code" :value="row.code">
                  {{ row.name }}
                </option>
              </select>
              <button
                type="button"
                class="object-button"
                :aria-pressed="showWatchlist"
                @click="showWatchlist = !showWatchlist"
                >自选对照（{{ watchlist.length }}）</button
              >
            </template>
          </div>
        </template>
        <template #note>
          <template v-if="isPrimary && valuationCharts.size">
            月末估值 · 当月至最新交易日<template
              v-if="valuationError || industryValuation?.status === 'stale'"
            >
              · 估值待更新</template
            >
          </template>
          <template v-else-if="isPrimary && valuationLoading">正在读取一级行业估值。</template>
          <template v-else-if="isPrimary">一级行业估值暂不可用。</template>
          <template v-else>二级行业指数估值历史未接入。</template>
          <template v-if="isPrimary && crowdingSnapshot.date">
            30 交易日拥挤度分位 ·
            <time :datetime="crowdingSnapshot.date">{{ crowdingSnapshot.date }}</time>
          </template>
        </template>
        <template #row-name="{ label, code }">
          <button
            v-if="industryLevel === 'primary'"
            type="button"
            class="industry-row-link"
            :aria-label="label + ' · 查看二级'"
            @click="openLevelTwo(code)"
            >{{ label }}</button
          >
          <template v-else>{{ label }}</template>
        </template>
        <template #row-code="{ code }">
          {{ code }}
          <template v-if="industryLevel === 'secondary'">
            <template v-if="showWatchlist"> · {{ levelTwoByCode.get(code)?.swL1Name }}</template>
            <button
              type="button"
              class="industry-favorite"
              :aria-label="'自选：' + levelTwoByCode.get(code)?.swL2Name"
              :aria-pressed="watchlist.includes(code)"
              @click="toggleWatchlist(code)"
              >{{ watchlist.includes(code) ? '移除' : '加入' }}</button
            >
          </template>
        </template>
        <template #empty>
          <template v-if="industryLevel === 'primary'">暂无已发布的一级行业数据</template>
          <template v-else-if="levelTwoError">
            {{ levelTwoError }}
            <button type="button" class="object-button" @click="loadLevelTwo">重试</button>
          </template>
          <template v-else-if="levelTwoLoading">正在读取二级行业…</template>
          <template v-else>{{ showWatchlist ? '暂无自选行业' : '暂无二级行业数据' }}</template>
        </template>
      </IndexValuationGroupTable>
      <p
        v-if="industryLevel === 'secondary' && levelTwoError && levelTwoRows.length"
        class="object-note"
        role="alert"
      >
        {{ levelTwoError }}
        <button type="button" class="object-button" @click="loadLevelTwo">重试</button>
      </p>
    </div>
    <StrengthRankings
      v-if="isPrimary"
      class="industry-rankings"
      label="申万一级行业强弱排行"
      :rows="industryRankRows"
      :date="data.industryStrength?.date"
      full-ranking
      @select="focusRankedIndustry"
    />
    <CrowdingResearchPanel
      v-if="selected"
      :data="data"
      view="industry"
      :industry-code="selected.code"
      :refresh-key="refreshKey"
    >
      <template #industry-strength>
        <ResearchScatter
          title="申万一级行业 · 强弱矩阵"
          alternate-title="申万一级行业景气对照"
          :points="strengthPoints"
          x-label="近20个交易日涨跌幅（%）"
          y-label="当日涨跌幅（%）"
          :x-bounds="strengthStats.xBounds"
          :y-bounds="strengthStats.yBounds"
          :quadrants="strengthStats.quadrants"
          :selected="selectedStrength?.id"
          show-names
          avoid-label-overlap
          @select="strengthFocus = $event"
        >
          <template #default>
            <span v-if="selectedStrength">
              {{ selectedStrength.name }} · 当日<template v-if="data.industryStrength?.date"
                >（{{ data.industryStrength.date }}）</template
              >
              {{ fmtPct(selectedStrength.y) }} · 近20个交易日
              {{ fmtPct(selectedStrength.x) }}
            </span>
            <span v-if="strengthCoverage"> · {{ strengthCoverage }}</span>
          </template>
          <template #alternate>
            <MarketMonitorPanel
              class="industry-growth"
              section="growth"
              embedded
              :refresh-key="refreshKey"
            />
          </template>
        </ResearchScatter>
      </template>
      <template #industry-heatmap>
        <div class="industry-heatmap">
          <template v-if="heatDates.length">
            <div class="object-controls">
              <select v-model="heatMetric" aria-label="热力图观察维度">
                <option value="turnover">等权换手率分位</option>
                <option value="amount">成交额占比分位</option>
              </select>
            </div>
            <div
              class="object-table heatmap-scroll"
              tabindex="0"
              role="region"
              aria-label="全行业拥挤度数据"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">行业 / 日期</th>
                    <th v-for="day in heatDates" :key="day" scope="col"
                      ><time :datetime="day" :title="day">{{ day.slice(5) }}</time></th
                    >
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in heatRows" :key="row.code">
                    <th scope="row">
                      <button
                        type="button"
                        :aria-pressed="industryCode(row.code) === selected?.code"
                        @click="emit('industry', industryCode(row.code))"
                        >{{ row.name }}</button
                      >
                    </th>
                    <td v-for="cell in row.cells" :key="cell.date" :style="cell.style">{{
                      cell.text
                    }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
          <p v-else class="object-note" :role="monitorLoading ? 'status' : undefined">
            {{ monitorLoading ? '正在读取全行业拥挤度…' : '暂无全行业拥挤度数据' }}
          </p>
        </div>
      </template>
      <template #industry-history="{ chart, rawRows, rawProvisional }">
        <section
          v-if="selected"
          ref="industryDetail"
          class="object-card industry-detail"
          aria-label="所选行业研究"
        >
          <section class="industry-overview" aria-label="行业概览">
            <header class="object-heading">
              <div
                ><h2
                  >{{ selected.name }} <small>{{ selected.code }}</small></h2
                ><p
                  >申万一级行业 · {{ data.structure?.date || '暂无观察日' }} 收盘 ·
                  {{ selected.count }}只股票</p
                ></div
              >
              <div class="object-controls">
                <input
                  v-model="industrySearch"
                  aria-label="搜索研究行业"
                  placeholder="行业 / 代码"
                />
                <select :value="selected.code" aria-label="当前研究行业" @change="selectIndustry">
                  <option v-for="row in filteredIndustries" :key="row.code" :value="row.code">
                    {{ row.name }} · {{ row.code }}
                  </option>
                </select>
                <button type="button" class="object-button" @click="openLevelTwo(selected.code)">
                  查看二级行业
                </button>
              </div>
            </header>
            <div v-if="observationError" class="object-note" role="alert">
              {{ observationError }}
              <button type="button" class="object-button" @click="emit('retry')">重试</button>
            </div>
            <p v-else-if="data.sectionStatus?.market === 'stale'" class="object-note">
              收盘数据待更新，当前显示最近观测。
            </p>
            <div v-if="monitorError" class="object-note" role="alert"
              >{{ monitorError }}
              <button class="object-button" @click="loadMonitor">重试</button></div
            >
            <p
              v-if="
                monitor?.sources.industry?.status === 'error' ||
                monitor?.sources.growth_netProfitYoy?.status === 'error'
              "
              class="object-note"
              >部分行业景气或拥挤度数据更新失败，以下保留最近观测。</p
            >
          </section>
          <section class="object-card industry-snapshot" aria-label="所选行业指标">
            <div class="object-tabs snapshot-tabs" role="group" aria-label="行业指标视图">
              <button
                type="button"
                :aria-pressed="snapshotView === 'market'"
                @click="snapshotView = 'market'"
              >
                市场截面
              </button>
              <button
                type="button"
                :aria-pressed="snapshotView === 'growth'"
                @click="snapshotView = 'growth'"
              >
                景气指标
              </button>
            </div>
            <dl v-if="snapshotView === 'market'" class="market-facts">
              <div class="market-fact"
                ><dt>PE / PB 中位数</dt>
                <dd>
                  {{ fmt(selected.medianPe) }} / {{ fmt(selected.medianPb) }}
                  <small class="fact-meta"
                    >正值样本：PE {{ selected.peCount }} / PB {{ selected.pbCount }}</small
                  >
                </dd></div
              >
              <div class="market-fact"
                ><dt>净利润同比中位数</dt>
                <dd :class="tone(profit?.value)">
                  {{ fmtPct(profit?.value) }}
                  <small class="fact-meta" v-if="profit?.date"
                    >{{ profit.date
                    }}<template v-if="profit.change != null">
                      · {{ fmt(profit.change) }} pp</template
                    ></small
                  >
                </dd></div
              >
              <div class="market-fact"
                ><dt>成交额占全A</dt><dd>{{ fmtPct(selected.amountSharePct) }}</dd></div
              >
              <div class="market-fact"
                ><dt>成交额占比 · 30交易日分位</dt>
                <dd>
                  {{ fmtPct(heat?.amount) }}
                  <small class="fact-meta" v-if="heat?.date">{{ heat.date }}</small>
                </dd></div
              >
              <div class="market-fact"
                ><dt>换手率中位数</dt><dd>{{ fmtPct(selected.medianTurnover) }}</dd></div
              >
              <div class="market-fact"
                ><dt>上涨股票占比</dt><dd>{{ fmtPct(selected.advancingPct) }}</dd></div
              >
              <div class="market-fact"
                ><dt>当日涨跌中位数</dt>
                <dd :class="tone(selected.medianReturn)">{{
                  fmtPct(selected.medianReturn)
                }}</dd></div
              >
              <div class="market-fact"
                ><dt>破净股票占比</dt><dd>{{ fmtPct(selected.belowBookPct) }}</dd></div
              >
              <div class="market-fact"
                ><dt>前20股成交集中度</dt><dd>{{ fmtPct(selected.top20AmountPct) }}</dd></div
              >
              <div class="market-fact"
                ><dt>前50股成交集中度</dt><dd>{{ fmtPct(selected.top50AmountPct) }}</dd></div
              >
            </dl>
            <section v-else aria-label="行业六项景气指标">
              <p class="growth-period">
                <span>财报同比中位数</span>
                <template v-if="growthPeriod">
                  <span
                    >本期 <time :datetime="growthPeriod.date">{{ growthPeriod.date }}</time></span
                  >
                  <span
                    >上期
                    <time :datetime="growthPeriod.previousDate">{{
                      growthPeriod.previousDate
                    }}</time></span
                  >
                </template>
              </p>
              <div class="growth-grid">
                <article v-for="row in growthRows" :key="row.key" class="growth-metric">
                  <h4>
                    <a
                      v-if="row.source?.sourceUrl"
                      :href="row.source.sourceUrl"
                      target="_blank"
                      rel="noopener noreferrer"
                      >{{ row.name }}</a
                    >
                    <template v-else>{{ row.name }}</template>
                  </h4>
                  <dl>
                    <div>
                      <dt>本期</dt>
                      <dd :class="tone(row.item?.value)">
                        {{ fmtPct(row.item?.value) }}
                        <time v-if="!growthPeriod && row.item?.date" :datetime="row.item.date">{{
                          row.item.date
                        }}</time>
                      </dd>
                    </div>
                    <div>
                      <dt>上期</dt>
                      <dd>
                        {{ fmtPct(row.item?.previous) }}
                        <time
                          v-if="!growthPeriod && row.item?.previousDate"
                          :datetime="row.item.previousDate"
                          >{{ row.item.previousDate }}</time
                        >
                      </dd>
                    </div>
                    <div>
                      <dt>变化（pp）</dt>
                      <dd :class="tone(row.item?.change)">{{ fmt(row.item?.change) }}</dd>
                    </div>
                  </dl>
                  <small v-if="row.source?.status === 'error'" class="fact-meta"
                    >更新失败，保留历史</small
                  >
                </article>
              </div>
              <p v-if="monitorLoading" class="object-source" role="status">正在读取行业景气…</p>
            </section>
          </section>
          <p v-if="rawRows.length && rawProvisional" class="industry-history-source object-source">
            {{ rawProvisional }} 尚未纳入整周分位
          </p>
          <div class="industry-history">
            <FinancingChart
              class="industry-activity-history"
              :title="`${selected.name} · 成交额占全A与换手率`"
              :rows="rawRows"
              :lines="industryActivityLines"
              :axis-names="['成交额占全A（%）', '等权换手率（%）']"
              :range-years="3"
              allow-table
            />
            <FinancingChart v-bind="chart" :range-years="3" />
          </div>
        </section>
      </template>
    </CrowdingResearchPanel>
    <p v-else class="object-note" :role="observationError ? 'alert' : 'status'">
      {{ observationError || '行业观察数据暂不可用。' }}
      <button v-if="observationError" type="button" class="object-button" @click="emit('retry')"
        >重试</button
      >
    </p>
  </section>
</template>
<script setup lang="ts">
  import {
    computed,
    defineAsyncComponent,
    nextTick,
    onBeforeUnmount,
    ref,
    shallowRef,
    watch,
  } from 'vue';
  import {
    getEquityObservatory,
    type EquityObservatory,
    type EquityValue,
  } from '@/api/equityObservatory';
  import IndexValuationGroupTable from '../../components/IndexValuationGroupTable.vue';
  import StrengthRankings from '../../components/StrengthRankings.vue';
  import {
    shenwanPrimaryMetrics,
    type ObservationGroup,
  } from '../../components/indexValuationSnapshot';
  import { valuationTableData } from '../../components/indexValuationStats';
  import FinancingChart, { type FinanceLine } from './FinancingChart.vue';
  import ResearchScatter from './ResearchScatter.vue';
  import { numeric, strengthScatterStats } from './researchFrameworkAnalysis';
  import { getAShareDashboard, type AShareDashboardResponse } from '@/api/hedgeResearch';
  import { useResearchViewState } from '../../composables/researchWorkspace';
  import { getMarketMonitor, type MarketMonitor, type MonitorItem } from '@/api/cnMarketMonitor';
  import { industryCode, industryCrowdingSnapshot } from './industryResearch';

  const MarketMonitorPanel = defineAsyncComponent(() => import('./MarketMonitorPanel.vue'));
  const CrowdingResearchPanel = defineAsyncComponent(() => import('./CrowdingResearchPanel.vue'));
  const props = defineProps<{
    data: EquityObservatory;
    industry: string;
    refreshKey: number;
    observationError?: string;
  }>();
  const emit = defineEmits<{
    industry: [code: string];
    valuation: [index: string, metric?: string];
    retry: [];
  }>();
  const industries = computed(() => props.data.structure?.industries || []);
  const industryLevel = useResearchViewState<'primary' | 'secondary'>('industry-level', 'primary');
  const isPrimary = computed(() => industryLevel.value === 'primary');
  const primaryScope = useResearchViewState<'focus' | 'all'>('industry-scope', 'all');
  const industryValuation = shallowRef<EquityObservatory>();
  const valuationLoading = ref(false);
  const valuationError = ref(false);
  const valuationCharts = computed(
    () => valuationTableData(industryValuation.value?.valuationCharts || []).chartsById,
  );
  watch(
    () => props.refreshKey,
    (_, __, onCleanup) => {
      const request = new AbortController();
      onCleanup(() => request.abort());
      valuationError.value = false;
      valuationLoading.value = true;
      void getEquityObservatory('cn', request.signal, 'industry-valuation')
        .then((response) => {
          if (!request.signal.aborted) industryValuation.value = response;
        })
        .catch(() => {
          if (!request.signal.aborted) valuationError.value = true;
        })
        .finally(() => {
          if (!request.signal.aborted) valuationLoading.value = false;
        });
    },
    { immediate: true },
  );
  function openValuation(index: string, metric?: string) {
    emit('valuation', index, metric);
  }
  const directory = ref<HTMLElement>();
  const industryDetail = ref<HTMLElement>();
  const secondaryTab = ref<HTMLButtonElement>();
  const primaryCodes = [
    '801150', // 医药生物
    '801120', // 食品饮料
    '801110', // 家用电器
    '801880', // 汽车
    '801780', // 银行
    '801790', // 非银金融
    '801080', // 电子
    '801750', // 计算机
    '801770', // 通信
    '801730', // 电力设备
    '801890', // 机械设备
    '801050', // 有色金属
  ];
  const industryColumns = [
    { key: 'count', label: '样本数', unit: '' },
    { key: 'medianReturn', label: '当日涨跌中位数', unit: '%' },
    { key: 'advancingPct', label: '上涨占比', unit: '%' },
    { key: 'medianPe', label: 'PE中位数', unit: '倍' },
    { key: 'medianPb', label: 'PB中位数', unit: '倍' },
    { key: 'belowBookPct', label: '破净占比', unit: '%' },
    { key: 'amountSharePct', label: '成交额占比', unit: '%' },
    { key: 'shareRank', label: '成交额30日分位', unit: '%' },
    { key: 'medianTurnover', label: '换手中位数', unit: '%' },
    { key: 'turnoverRank', label: '等权换手30日分位', unit: '%' },
    { key: 'sampleCount', label: '平台历史样本', unit: '' },
  ] as const;
  const primaryRows = computed(() => {
    if (primaryScope.value === 'all') return industries.value;
    const byCode = new Map(industries.value.map((row) => [industryCode(row.code), row]));
    return primaryCodes.flatMap((code) => {
      const row = byCode.get(code);
      return row ? [row] : [];
    });
  });
  const industryActivityLines: FinanceLine[] = [
    { key: 'amount', name: '成交额占全A', color: '#2864ec', unit: '%' },
    { key: 'turnover', name: '等权换手率', color: '#d84f5a', unit: '%', right: true },
    { key: 'close', name: '行业指数', color: '#111827', unit: '点', axis: 2, hideAxis: true },
  ];
  const selected = computed(
    () =>
      industries.value.find((row) => industryCode(row.code) === industryCode(props.industry)) ||
      industries.value[0],
  );
  const strengthPoints = computed(() =>
    (props.data.industryStrength?.rows || []).flatMap((row) => {
      const x = numeric(row.return20);
      const y = numeric(row.return1);
      return x == null || y == null ? [] : [{ id: row.code, name: row.name, x, y }];
    }),
  );
  function rankRatio(value?: EquityValue) {
    const percent = numeric(value);
    return percent == null ? null : percent / 100;
  }
  const industryRankRows = computed(() =>
    (props.data.industryStrength?.rows || []).map((row) => ({
      code: row.code,
      name: row.name,
      change: rankRatio(row.return1),
      change_5d: rankRatio(row.return5),
      change_20d: rankRatio(row.return20),
    })),
  );
  const strengthFocus = ref('');
  const strengthCoverage = computed(() => {
    const count = strengthPoints.value.length;
    const expected = props.data.industryStrength?.expected;
    return expected && count < expected ? `${count}/${expected} 个行业` : '';
  });
  const selectedStrength = computed(
    () =>
      strengthPoints.value.find((point) => point.id === strengthFocus.value) ||
      strengthPoints.value[0],
  );
  const strengthStats = computed(() => strengthScatterStats(strengthPoints.value));
  const snapshotView = ref<'market' | 'growth'>('market');
  const industrySearch = useResearchViewState('industry-search', '');
  const showWatchlist = ref(false);
  const watchlist = useResearchViewState<string[]>('industry-l2-watchlist', []);
  const levelTwo = shallowRef<AShareDashboardResponse['shenwan']>();
  const levelTwoError = ref('');
  const levelTwoLoading = ref(false);
  let levelTwoController: AbortController | undefined;
  let levelTwoRefreshKey: number | undefined;
  const levelTwoRows = computed(() =>
    (levelTwo.value?.data?.sw2All || []).filter((row) =>
      showWatchlist.value
        ? watchlist.value.includes(row.swL2Code)
        : industryCode(row.swL1Code) === industryCode(selected.value?.code),
    ),
  );
  const levelTwoByCode = computed(
    () => new Map(levelTwoRows.value.map((row) => [row.swL2Code, row])),
  );
  const industryGroup = computed<ObservationGroup>(() =>
    industryLevel.value === 'primary'
      ? {
          name: '主要行业',
          rows: primaryRows.value.map((row) => [
            row.name,
            row.code,
            shenwanPrimaryMetrics[industryCode(row.code)] || 'PB',
          ]),
        }
      : {
          name: '细分行业',
          rows: levelTwoRows.value.map((row) => [row.swL2Name, row.swL2Code, 'PB']),
        },
  );
  const industryComparison = computed(() => {
    if (industryLevel.value === 'primary') {
      const crowding = crowdingSnapshot.value.byIndustry;
      return {
        columns: industryColumns,
        values: new Map(
          primaryRows.value.map((row) => {
            const point = crowding.get(industryCode(row.code));
            return [
              row.code,
              {
                ...Object.fromEntries(industryColumns.map(({ key }) => [key, row[key]])),
                shareRank: point?.amount,
                turnoverRank: point?.turnover,
              },
            ];
          }),
        ),
      };
    }
    return {
      columns: industryColumns.map((column) =>
        column.key === 'medianReturn' ? { ...column, label: '成交额加权涨跌幅' } : column,
      ),
      values: new Map(
        levelTwoRows.value.map((row) => [
          row.swL2Code,
          { medianReturn: row.returnPct, amountSharePct: row.marketSharePct },
        ]),
      ),
    };
  });
  const industryDate = computed(() =>
    industryLevel.value === 'primary'
      ? props.data.structure?.date || ''
      : levelTwo.value?.meta.sourceTimestamp?.slice(0, 10) || '',
  );
  const industrySession = computed(() =>
    industryLevel.value === 'primary' && props.data.structure
      ? props.data.structure.closed
        ? '收盘'
        : '盘中'
      : '',
  );
  const industryStale = computed(() =>
    industryLevel.value === 'primary'
      ? props.data.sectionStatus?.market === 'stale'
      : levelTwo.value?.meta.isStale,
  );
  function toggleWatchlist(code: string) {
    watchlist.value = watchlist.value.includes(code)
      ? watchlist.value.filter((item) => item !== code)
      : [...watchlist.value, code];
  }
  async function loadLevelTwo() {
    levelTwoController?.abort();
    const current = new AbortController();
    levelTwoController = current;
    const refreshKey = props.refreshKey;
    levelTwoLoading.value = true;
    levelTwoError.value = '';
    try {
      const result = await getAShareDashboard(current.signal);
      if (!current.signal.aborted) {
        levelTwo.value = result.shenwan;
        levelTwoRefreshKey = refreshKey;
      }
    } catch {
      if (!current.signal.aborted) levelTwoError.value = '二级行业读取失败。';
    } finally {
      if (!current.signal.aborted) levelTwoLoading.value = false;
    }
  }
  watch(
    [industryLevel, () => props.refreshKey],
    ([level, refreshKey]) => {
      if (level === 'secondary' && (!levelTwo.value || levelTwoRefreshKey !== refreshKey))
        void loadLevelTwo();
    },
    { immediate: true },
  );
  function openLevelTwo(code: string) {
    emit('industry', code);
    showWatchlist.value = false;
    industryLevel.value = 'secondary';
    secondaryTab.value?.focus({ preventScroll: true });
    directory.value?.scrollIntoView({ block: 'start' });
  }
  onBeforeUnmount(() => levelTwoController?.abort());
  const filteredIndustries = computed(() => {
    const query = industrySearch.value.trim();
    return industries.value.filter(
      (row) => row.code === selected.value?.code || `${row.name} ${row.code}`.includes(query),
    );
  });
  function selectIndustry(event: Event) {
    emit('industry', (event.target as HTMLSelectElement).value);
    industrySearch.value = '';
  }
  async function focusRankedIndustry(code: string) {
    emit('industry', code);
    industrySearch.value = '';
    await nextTick();
    industryDetail.value?.scrollIntoView({ block: 'start' });
  }
  const monitor = shallowRef<MarketMonitor>();
  const monitorError = ref(''),
    monitorLoading = ref(false);
  let controller: AbortController | undefined;
  const findIndustry = (key: string) =>
    ((monitor.value?.sources[key]?.data as MonitorItem[]) || []).find(
      (row) => industryCode(row.code) === industryCode(selected.value?.code),
    );
  const profit = computed(() => findIndustry('growth_netProfitYoy'));
  const heatMetric = ref<'turnover' | 'amount'>('amount');
  const dailyIndustries = computed(
    () => (monitor.value?.sources.industry?.data as MonitorItem[]) || [],
  );
  const crowdingSnapshot = computed(() =>
    industryCrowdingSnapshot(dailyIndustries.value, props.data.structure?.date),
  );
  const heat = computed(() =>
    crowdingSnapshot.value.byIndustry.get(industryCode(selected.value?.code)),
  );
  const heatDates = computed(() =>
    [
      ...new Set(
        dailyIndustries.value.flatMap((row) => row.history?.map((point) => point.date) || []),
      ),
    ]
      .sort()
      .slice(-10)
      .reverse(),
  );
  const heatRows = computed(() =>
    dailyIndustries.value.map((row) => {
      const dates = new Map(row.history?.map((point) => [point.date, point[heatMetric.value]]));
      return {
        ...row,
        cells: heatDates.value.map((date) => {
          const raw = dates.get(date);
          const value = raw == null ? null : Number(raw);
          const background =
            value == null || !Number.isFinite(value)
              ? undefined
              : value >= 50
              ? `rgba(220,60,70,${0.06 + value / 500})`
              : `rgba(0,150,100,${0.06 + (100 - value) / 500})`;
          return {
            date,
            style: { background },
            text: value == null || !Number.isFinite(value) ? '—' : value.toFixed(0),
          };
        }),
      };
    }),
  );
  const growthMetrics = [
    ['netProfitYoy', '净利润同比'],
    ['orYoy', '营业收入同比'],
    ['opYoy', '营业利润同比'],
    ['trYoy', '营业总收入同比'],
    ['ebtYoy', '利润总额同比'],
    ['roeYoy', 'ROE同比增长率'],
  ];
  const growthRows = computed(() =>
    growthMetrics.map(([key, name]) => ({
      key,
      name,
      item: findIndustry('growth_' + key),
      source: monitor.value?.sources['growth_' + key],
    })),
  );
  const growthPeriod = computed(() => {
    const rows = growthRows.value;
    const date = rows[0]?.item?.date;
    const previousDate = rows[0]?.item?.previousDate;
    return date &&
      previousDate &&
      rows.every((row) => row.item?.date === date && row.item?.previousDate === previousDate)
      ? { date, previousDate }
      : undefined;
  });
  const fmt = (value: EquityValue | undefined) =>
    value == null || value === '' || !Number.isFinite(Number(value))
      ? '—'
      : Number(value).toFixed(2);
  const fmtPct = (value: EquityValue | undefined) => {
    const formatted = fmt(value);
    return formatted === '—' ? formatted : formatted + '%';
  };
  const tone = (value: EquityValue | undefined) =>
    value == null ? '' : Number(value) > 0 ? 'positive' : Number(value) < 0 ? 'negative' : '';
  async function loadMonitor() {
    controller?.abort();
    const current = (controller = new AbortController());
    monitorLoading.value = true;
    monitorError.value = '';
    try {
      const result = await getMarketMonitor(current.signal, [
        'industry',
        ...growthMetrics.map(([key]) => 'growth_' + key),
      ]);
      if (!current.signal.aborted) monitor.value = result;
    } catch {
      if (!current.signal.aborted) monitorError.value = '行业拥挤度与景气读取失败，已有数据保留。';
    } finally {
      if (!current.signal.aborted) monitorLoading.value = false;
    }
  }
  watch(() => props.refreshKey, loadMonitor, { immediate: true });
  onBeforeUnmount(() => controller?.abort());
</script>
<style scoped src="./objectResearch.css"></style>
<style scoped>
  .industry-directory {
    margin-bottom: 14px;
    scroll-margin-top: 72px;
  }

  .valuation-tabs {
    margin: 0;
    padding: 0;
    border: 0;
    background: transparent;
  }

  .valuation-tabs button {
    min-height: 30px;
    padding: 4px 10px;
  }

  .valuation-controls {
    gap: 8px;
  }

  .valuation-controls select,
  .valuation-controls .object-button {
    min-height: 30px;
  }

  .valuation-controls .object-button[aria-pressed='true'] {
    background: #eaf2ff;
    color: #1d4ed8;
  }

  .industry-row-link,
  .industry-favorite {
    padding: 0;
    border: 0;
    border-radius: 3px;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .industry-row-link:hover {
    text-decoration: underline;
  }

  .industry-favorite {
    margin-left: 6px;
    color: #1d4ed8;
  }

  .industry-growth {
    margin-top: 12px;
  }

  .industry-rankings {
    margin-bottom: 14px;
  }

  .industry-heatmap {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    block-size: var(--scatter-viewport-height);
    inline-size: 100%;
    min-inline-size: 0;
    contain: inline-size;
  }

  .industry-heatmap .object-controls {
    margin: 10px 0 8px;
  }

  .heatmap-scroll {
    min-block-size: 0;
    min-inline-size: 0;
    margin-top: 0;
  }

  .heatmap-scroll td {
    text-align: center;
  }

  .heatmap-scroll th button {
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: inherit;
    cursor: pointer;
  }

  .heatmap-scroll th button[aria-pressed='true'] {
    background: #eaf2ff;
    color: #1d4ed8;
  }

  .industry-snapshot {
    container-type: inline-size;
    padding: 14px 16px;
    font-variant-numeric: tabular-nums;
  }

  .snapshot-tabs {
    margin: 0 0 10px;
    padding: 0;
    border: 0;
    background: transparent;
  }

  .snapshot-tabs button {
    min-height: 30px;
    padding: 4px 10px;
    font-size: 13px;
  }

  .growth-period {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 16px;
    margin: 0 0 8px;
    color: #60758f;
    font-size: 12px;
  }

  .growth-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px 16px;
  }

  .growth-metric h4 {
    margin: 0 0 5px;
    color: #18324d;
    font-size: 13px;
    font-weight: 600;
  }

  .growth-metric h4 a {
    color: #245da0;
  }

  .growth-metric dl {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 4px;
    margin: 0;
  }

  .growth-metric time {
    display: block;
    color: #60758f;
    font-size: 11px;
    font-weight: 400;
  }

  .industry-detail {
    min-width: 0;
  }

  .industry-overview {
    margin-bottom: 14px;
  }

  .industry-history {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
    gap: 14px;
    margin-top: 14px;
  }

  .industry-history > :deep(.chart-expand:not(:has(:modal)) .financing-chart) {
    margin: 0;
  }

  .industry-history-source {
    margin: 14px 0 6px;
  }

  .industry-history-source + .industry-history {
    margin-top: 0;
  }

  .industry-activity-history :deep(.empty) {
    display: grid;
    box-sizing: border-box;
    height: 380px;
    margin: 0;
    place-items: center;
  }

  @media (max-width: 1000px) {
    .industry-history {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .industry-overview .object-controls input,
  .industry-overview .object-controls select {
    width: 150px;
  }

  .market-facts {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px 16px;
    margin: 0;
  }

  .market-fact,
  .growth-metric {
    min-width: 0;
    padding: 4px 0 7px;
    border-bottom: 1px solid #edf1f6;
  }

  .market-fact dt,
  .growth-metric dt {
    color: #60758f;
    font-size: 12px;
    line-height: 18px;
  }

  .market-fact dd,
  .growth-metric dd {
    margin: 0;
    color: #10233d;
    font-size: 13px;
    font-weight: 500;
    line-height: 20px;
  }

  .fact-meta {
    display: block;
    color: #60758f;
    font-size: 11px;
    font-weight: 400;
    line-height: 17px;
  }

  @container (min-width: 1260px) {
    .growth-grid {
      grid-template-columns: repeat(6, minmax(0, 1fr));
    }
  }

  @container (max-width: 840px) {
    .market-facts {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .growth-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @container (max-width: 520px) {
    .market-facts {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .growth-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (max-width: 480px) {
    .industry-snapshot {
      padding: 12px;
    }
  }

  .object-heading h2 small {
    color: #7b8da4;
    font-size: 12px;
    font-weight: 400;
  }
</style>
