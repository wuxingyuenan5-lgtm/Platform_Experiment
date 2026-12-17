<template>
  <div class="carry-grid">
    <CrossSpreadCarrySummary />
    <section class="carry-card" aria-labelledby="cross-funding-title">
      <ChartExpand title="资金费率走势" v-slot="{ expanded }">
        <header>
          <div
            ><h3 id="cross-funding-title">资金费率走势</h3><span>Bybit XAUTUSDT · 已结算</span></div
          >
        </header>
        <div class="carry-controls">
          <ResearchRangeTabs
            :model-value="fundingWindow"
            label="资金费率时间范围"
            @update:model-value="selectFundingWindow"
          />
          <ResearchResolutionSelect v-model="fundingResolution" label="资金费率时间级别" />
          <button
            v-if="fundingRows.length"
            type="button"
            :aria-pressed="showFundingData"
            @click="showFundingData = !showFundingData"
            >{{ showFundingData ? '返回图表' : '查看数据' }}</button
          >
        </div>
        <div
          v-if="fundingRows.length && showFundingData"
          class="table-scroll"
          :class="{ expanded }"
        >
          <table aria-label="已结算资费数据">
            <thead
              ><tr
                ><th scope="col">时间（北京时间）</th><th scope="col">资金费率</th
                ><th scope="col">结算次数</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="[at, rate, count] in fundingRows.slice().reverse()" :key="at">
                <td>{{ time.format(at) }}</td
                ><td>{{ (Number(rate) * 100).toFixed(6) }}%</td><td>{{ count }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else-if="fundingRows.length" class="carry-plot" :class="{ expanded }">
          <FundingAnalysisChart
            label="Bybit XAUTUSDT 已结算资金费率走势"
            unit="%"
            :bucket-ms="fundingBucket"
            :series="fundingSeries"
          />
        </div>
        <p v-else class="carry-empty" :role="fundingRequestFailed ? 'alert' : 'status'">
          {{ fundingStatus }}
          <button v-if="fundingRequestFailed" type="button" @click="fundingRetry++">重试</button>
        </p>
      </ChartExpand>
    </section>
    <section class="carry-card" aria-labelledby="cross-swap-title">
      <ChartExpand title="库存费走势" v-slot="{ expanded }">
        <header>
          <div
            ><h3 id="cross-swap-title">库存费走势</h3
            ><span
              >MT5 XAUUSD+ · 每日最后观测<span v-if="latestInventory">
                · 三倍计费日 {{ weekdays[latestInventory.rolloverDay] }}</span
              ></span
            ></div
          >
        </header>
        <div class="carry-controls">
          <ResearchRangeTabs v-model="inventoryWindow" label="库存费时间范围" />
          <button
            v-if="inventoryRows.length"
            type="button"
            :aria-pressed="showInventoryData"
            @click="showInventoryData = !showInventoryData"
            >{{ showInventoryData ? '返回图表' : '查看数据' }}</button
          >
        </div>
        <div
          v-if="inventoryRows.length && showInventoryData"
          class="table-scroll"
          :class="{ expanded }"
        >
          <table aria-label="库存费数据">
            <thead
              ><tr
                ><th scope="col">观测时间（北京时间）</th><th scope="col">多头</th
                ><th scope="col">空头</th><th scope="col">单位</th
                ><th scope="col">三倍计费日</th></tr
              ></thead
            >
            <tbody>
              <tr v-for="row in inventoryRows" :key="row.observedAt">
                <td>{{ time.format(Date.parse(row.observedAt)) }}</td
                ><td>{{ row.long }}</td
                ><td>{{ row.short }}</td
                ><td>{{ inventoryUnit(row.mode) }}</td
                ><td>{{ weekdays[row.rolloverDay] }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else-if="latestInventory" class="carry-plot" :class="{ expanded }">
          <FundingAnalysisChart
            label="MT5 多头与空头库存费走势"
            :unit="inventoryUnit(latestInventory.mode)"
            :bucket-ms="dayMs"
            :series="inventorySeries"
          />
          <p v-if="inventoryModeChanged" class="inventory-note">图中展示采用最新计费模式的观测。</p>
        </div>
        <p v-else class="carry-empty" :role="inventoryRequestFailed ? 'alert' : 'status'">
          {{ inventoryStatus }}
          <button v-if="inventoryRequestFailed" type="button" @click="inventoryRetry++"
            >重试</button
          >
        </p>
      </ChartExpand>
    </section>
  </div>
</template>

<script setup lang="ts">
  import { computed, ref, shallowRef, watch } from 'vue';
  import {
    researchCrossSpreadInventoryFees,
    researchFundingAnalysis,
    type FundingAnalysisWindow,
    type ResearchResolution,
  } from '@/api/platform/strategyResearch';
  import { useKeepAliveActive } from '@/hooks/web/useKeepAliveActive';

  import ChartExpand from '@/views/hedgeBoard/components/ChartExpand.vue';
  import CrossSpreadCarrySummary from './CrossSpreadCarrySummary.vue';
  import ResearchRangeTabs from '../../shared/ResearchRangeTabs.vue';
  import ResearchResolutionSelect from '../../shared/ResearchResolutionSelect.vue';
  import FundingAnalysisChart from '../../funding-carry/components/FundingAnalysisChart.vue';

  type FundingRow = [number, string, number];
  type InventoryRow = NonNullable<
    NonNullable<
      Awaited<ReturnType<typeof researchCrossSpreadInventoryFees>>['data']
    >['inventoryFees']
  >[number];
  const fundingRows = shallowRef<FundingRow[]>([]);
  const inventoryRows = shallowRef<InventoryRow[]>([]);
  const fundingStatus = ref('正在读取资金费率…');
  const inventoryStatus = ref('正在读取库存费…');
  const inventoryWindow = ref<FundingAnalysisWindow>('90d');
  const fundingWindow = ref<FundingAnalysisWindow>('90d');
  const fundingResolution = ref<ResearchResolution>('15m');
  let recentResolution: ResearchResolution = '15m';
  const fundingBucket = ref(900_000);
  const showFundingData = ref(false);
  const showInventoryData = ref(false);
  const fundingRequestFailed = ref(false);
  const inventoryRequestFailed = ref(false);
  const fundingRetry = ref(0);
  const inventoryRetry = ref(0);
  const time = new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    dateStyle: 'short',
    timeStyle: 'short',
  });

  function selectFundingWindow(window: FundingAnalysisWindow) {
    if (window === fundingWindow.value) return;
    const longWindow = (value: FundingAnalysisWindow) => value === 'all' || value === '3y';
    if (longWindow(window) && !longWindow(fundingWindow.value)) {
      recentResolution = fundingResolution.value;
      fundingResolution.value = '1d';
    } else if (!longWindow(window) && longWindow(fundingWindow.value)) {
      fundingResolution.value = recentResolution;
    }
    fundingWindow.value = window;
  }

  const active = useKeepAliveActive();
  const swapUnits: Partial<Record<number, string>> = {
    '0': '关闭',
    '1': '点',
    '2': '标的基础币种',
    '3': '保证金币种',
    '4': '账户币种',
  };
  const inventoryUnit = (mode: number) => swapUnits[mode] ?? '原始值';
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

  const fundingSeries = computed(() => [
    {
      name: '已结算资费',
      points: fundingRows.value.map(([at, rate]): [number, number] => [at, Number(rate) * 100]),
      color: '#087457',
      bars: true,
    },
  ]);
  const dayMs = 86_400_000;
  const beijingOffsetMs = 8 * 3_600_000;
  const latestInventory = computed(() => inventoryRows.value[0]);
  const inventoryModeChanged = computed(() =>
    inventoryRows.value.some((row) => row.mode !== latestInventory.value?.mode),
  );
  const inventorySeries = computed(() => {
    const points = inventoryRows.value
      .filter((row) => row.mode === latestInventory.value?.mode)
      .reverse()
      .map((row) => {
        const observedAt = Date.parse(row.observedAt);
        const dayStart = Math.floor((observedAt + beijingOffsetMs) / dayMs) * dayMs;
        return { at: dayStart - beijingOffsetMs, long: Number(row.long), short: Number(row.short) };
      });
    return [
      {
        name: '多头库存费',
        points: points.map(({ at, long }): [number, number] => [at, long]),
        color: '#b4232c',
        bars: true,
      },
      {
        name: '空头库存费',
        points: points.map(({ at, short }): [number, number] => [at, short]),
        color: '#087457',
        bars: true,
      },
    ];
  });

  watch(
    [active, fundingWindow, fundingResolution, fundingRetry],
    ([isActive, window, resolution], _, onCleanup) => {
      if (!isActive) return;
      const controller = new AbortController();
      const { signal } = controller;
      onCleanup(() => controller.abort());
      fundingRows.value = [];
      fundingStatus.value = '正在读取资金费率…';
      fundingRequestFailed.value = false;
      void researchFundingAnalysis('settlements', 'XAUT', window, resolution, signal)
        .then(({ data }) => {
          if (signal.aborted) return;
          fundingRows.value = (data?.funding ?? []) as FundingRow[];
          if (typeof data?.bucketMs === 'number') fundingBucket.value = data.bucketMs;
          fundingStatus.value = '所选范围暂无已结算资费。';
        })
        .catch(() => {
          if (signal.aborted) return;
          fundingRequestFailed.value = true;
          fundingStatus.value = '资金费率暂不可用。';
        });
    },
    { immediate: true },
  );

  watch(
    [active, inventoryWindow, inventoryRetry],
    ([isActive, window], _, onCleanup) => {
      if (!isActive) return;
      const controller = new AbortController();
      const { signal } = controller;
      onCleanup(() => controller.abort());
      inventoryRows.value = [];
      inventoryStatus.value = '正在读取库存费…';
      inventoryRequestFailed.value = false;
      void researchCrossSpreadInventoryFees(window, signal)
        .then(({ data }) => {
          if (signal.aborted) return;
          inventoryRows.value = data?.inventoryFees ?? [];
          inventoryStatus.value = '所选范围暂无库存费观测。';
        })
        .catch(() => {
          if (signal.aborted) return;
          inventoryRequestFailed.value = true;
          inventoryStatus.value = '库存费暂不可用。';
        });
    },
    { immediate: true },
  );
</script>

<style scoped lang="less">
  .carry-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;

    @media (max-width: 900px) {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .carry-card {
    align-self: start;
    min-width: 0;
    padding: 16px 20px;
    border: 1px solid var(--strategy-border);
    border-radius: var(--strategy-radius-panel);
    background: var(--strategy-surface);
  }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px 12px;
    padding-inline-end: 38px;
  }

  h3 {
    margin: 0;
    font-size: 17px;
  }

  header span {
    color: var(--strategy-text-2);
    font-size: 12px;
  }

  .carry-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin: 12px 0 8px;
  }

  .carry-controls > button,
  .carry-empty button {
    padding: 5px 9px;
    border: 1px solid var(--strategy-border);
    border-radius: 6px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
    font-size: 12px;
  }

  .carry-plot.expanded {
    --funding-chart-height: max(360px, calc(100dvh - 200px));
  }

  .table-scroll {
    max-height: 330px;
    overflow: auto;
  }

  .table-scroll.expanded {
    max-height: calc(100dvh - 200px);
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  th,
  td {
    padding: 7px 10px;
    border-bottom: 1px solid var(--strategy-border);
    text-align: right;
    white-space: nowrap;
  }

  :is(th, td):first-child {
    text-align: left;
  }

  th {
    position: sticky;
    top: 0;
    background: var(--strategy-surface-muted);
  }

  .carry-empty {
    display: grid;
    min-height: 330px;
    color: var(--strategy-text-2);
    place-items: center;
  }

  .inventory-note {
    margin: 6px 0 0;
    color: var(--strategy-text-2);
    font-size: 12px;
  }
</style>
