<template>
  <div class="etf-flow-panel">
    <div v-if="loading" class="etf-flow-panel__state">加载中…</div>
    <div v-else-if="error" class="etf-flow-panel__state etf-flow-panel__state--error">
      {{ error }}
    </div>
    <div v-else-if="days.length === 0" class="etf-flow-panel__state">暂无 ETF 资金流数据</div>
    <div v-else class="etf-flow-panel__body">
      <div class="etf-flow-panel__header">
        <div
          v-if="days.length > 1"
          class="etf-flow-panel__range-buttons"
          role="group"
          :aria-label="`${assetLabel} ETF 历史范围`"
        >
          <button type="button" :class="{ active: preset === 90 }" @click="setPreset(90)"
            >近90日</button
          >
          <button type="button" :class="{ active: preset === 365 }" @click="setPreset(365)"
            >近1年</button
          >
          <button type="button" :class="{ active: preset === 1095 }" @click="setPreset(1095)"
            >3年</button
          >
          <button type="button" :class="{ active: preset === null }" @click="setPreset(null)"
            >全部</button
          >
        </div>
        <div class="etf-flow-panel__mode">
          <button
            type="button"
            :aria-pressed="mode === 'table'"
            @click="mode = mode === 'chart' ? 'table' : 'chart'"
          >
            {{ mode === 'table' ? '查看图表' : '查看数据' }}
          </button>
        </div>
      </div>

      <div v-if="mode === 'chart'" class="etf-flow-panel__chart-wrap">
        <svg
          ref="motionPlot"
          class="etf-flow-panel__chart"
          :viewBox="`0 0 ${chart.width} ${chart.height}`"
          @mousemove="onChartMove"
          @mouseleave="hoverIndex = null"
          v-on="navigation"
          role="img"
          :aria-label="`${assetLabel} ETF 日资金流与价格图`"
        >
          <line
            v-if="hoverIndex != null && chart.bars[hoverIndex]"
            :x1="chart.bars[hoverIndex].x + chart.bars[hoverIndex].width / 2"
            :x2="chart.bars[hoverIndex].x + chart.bars[hoverIndex].width / 2"
            :y1="chart.pad.top"
            :y2="chart.height - chart.pad.bottom"
            stroke="#758497"
            stroke-dasharray="4 3"
          />
          <g v-for="tick in chart.priceTicks" :key="tick.value">
            <line
              :x1="chart.pad.left"
              :x2="chart.width - chart.pad.right"
              :y1="tick.y"
              :y2="tick.y"
              class="etf-flow-panel__grid"
            />
            <text
              :x="chart.pad.left - 8"
              :y="tick.y + 4"
              text-anchor="end"
              class="etf-flow-panel__axis etf-flow-panel__axis--price"
            >
              {{ tick.label }}
            </text>
          </g>
          <line
            v-if="chart.zeroY >= chart.pad.top && chart.zeroY <= chart.height - chart.pad.bottom"
            :x1="chart.pad.left"
            :x2="chart.width - chart.pad.right"
            :y1="chart.zeroY"
            :y2="chart.zeroY"
            class="etf-flow-panel__zero"
          />
          <defs>
            <clipPath :id="clipId">
              <rect
                :x="chart.pad.left"
                :y="chart.pad.top"
                :width="chart.width - chart.pad.right - chart.pad.left"
                :height="chart.height - chart.pad.top - chart.pad.bottom"
              />
            </clipPath>
          </defs>
          <g :clip-path="`url(#${clipId})`">
            <g data-chart-kind="bar" :style="{ transformOrigin: `0px ${chart.zeroY}px` }">
              <rect
                v-for="bar in chart.bars"
                :key="bar.date"
                :x="bar.x"
                :y="bar.y"
                :width="bar.width"
                :height="bar.height"
                :class="['etf-flow-panel__bar', { 'is-outflow': bar.value < 0 }]"
                rx="1.5"
              >
                <title>{{ bar.date }}：{{ formatFlow(bar.value) }} {{ flowUnit }}</title>
              </rect>
            </g>
          </g>
          <g data-chart-kind="line" :clip-path="`url(#${clipId})`">
            <path
              v-if="showPrice && chart.priceLine"
              :d="chart.priceLine"
              class="etf-flow-panel__price-line"
            />
            <g v-if="showPrice && chart.hasPriceAxis">
              <circle
                v-for="point in chart.isolatedPrices"
                :key="point.date"
                :cx="point.x"
                :cy="point.y"
                r="2.5"
                fill="#111111"
              >
                <title>{{ point.date }}：{{ assetLabel }} {{ formatPrice(point.price) }}</title>
              </circle>
            </g>
          </g>
          <g v-for="tick in chart.xTicks" :key="tick.label">
            <text
              :x="tick.x"
              :y="chart.height - chart.pad.bottom + 20"
              text-anchor="middle"
              class="etf-flow-panel__axis"
            >
              {{ tick.label }}
            </text>
          </g>
          <text
            v-if="
              showPrice &&
              chart.lastPrice != null &&
              chart.priceLabelY >= chart.pad.top &&
              chart.priceLabelY <= chart.height - chart.pad.bottom
            "
            :x="chart.pad.left + 8"
            :y="chart.priceLabelY"
            text-anchor="start"
            class="etf-flow-panel__price-label"
          >
            {{ assetLabel }} {{ formatPrice(chart.lastPrice) }}
          </text>
        </svg>
        <div
          v-if="hoverDay"
          role="status"
          class="etf-flow-panel__hover"
          :style="{
            left: `${Math.min(
              70,
              Math.max(5, ((hoverIndex ?? 0) / Math.max(1, visibleDays.length - 1)) * 100),
            )}%`,
          }"
          >{{ hoverDay.date }} · {{ assetLabel }}
          {{ hoverDay.price == null ? '—' : formatPrice(Number(hoverDay.price)) }} · 净流量
          {{ formatFlow(hoverDay.totalFlow ?? hoverDay.flows.Total) }} {{ flowUnit }}</div
        >
        <div class="etf-flow-panel__chart-legend">
          <span><i class="is-flow"></i>日净流入 / 流出（{{ flowUnit }}）</span>
          <button
            v-if="chart.hasPriceAxis"
            type="button"
            :aria-pressed="showPrice"
            :class="{ 'is-hidden': !showPrice }"
            @click="showPrice = !showPrice"
            ><i class="is-price"></i>{{ assetLabel }} 价格（美元 · 左轴）</button
          >
        </div>
        <div v-if="days.length > 1" class="etf-flow-panel__range">
          <div class="etf-flow-panel__range-labels" aria-hidden="true">
            <span>{{ days[startIndex]?.date ?? '—' }}</span>
            <span>{{ days[endIndex]?.date ?? '—' }}</span>
          </div>
          <div class="etf-flow-panel__range-viewport">
            <svg viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true">
              <polyline :points="overviewPoints" />
            </svg>
            <span class="etf-flow-panel__range-rail" aria-hidden="true"></span>
            <span
              class="etf-flow-panel__range-selection"
              :style="{
                '--range-start': `${rangeStartPercent}%`,
                '--range-end': `${rangeEndPercent}%`,
              }"
              aria-hidden="true"
            ></span>
            <input
              v-model.number="startIndex"
              class="etf-flow-panel__range-thumb etf-flow-panel__range-thumb--start"
              type="range"
              min="0"
              :max="maxIndex"
              :aria-label="`${assetLabel} ETF 起始日期`"
              @input="onStartInput"
            />
            <input
              v-model.number="endIndex"
              class="etf-flow-panel__range-thumb etf-flow-panel__range-thumb--end"
              type="range"
              min="0"
              :max="maxIndex"
              :aria-label="`${assetLabel} ETF 结束日期`"
              @input="onEndInput"
            />
          </div>
        </div>
      </div>

      <div v-else>
        <p class="etf-table-meta"
          >{{ days[startIndex]?.date }} — {{ days[endIndex]?.date }} · 日净流量（{{ flowUnit }}）</p
        >
        <div
          class="etf-flow-panel__table-wrap"
          role="region"
          aria-label="日资金流明细"
          tabindex="0"
        >
          <table class="etf-flow-panel__table">
            <thead>
              <tr>
                <th class="etf-flow-panel__corner">日期</th><th>{{ assetLabel }}（美元）</th>
                <th
                  v-for="ticker in tickers"
                  :key="ticker"
                  :class="{ 'is-total': ticker === 'Total' }"
                >
                  {{ ticker }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="day in displayDays" :key="day.date">
                <th class="etf-flow-panel__date">{{ day.date }}</th>
                <td>{{ day.price == null ? '—' : formatPrice(Number(day.price)) }}</td>
                <td
                  v-for="ticker in tickers"
                  :key="ticker"
                  :class="[
                    'etf-flow-panel__cell',
                    flowClass(day.flows[ticker]),
                    { 'is-total': ticker === 'Total' },
                  ]"
                >
                  {{ formatFlow(day.flows[ticker]) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div
          v-if="pages > 1"
          class="etf-flow-panel__range-buttons etf-table-pages"
          aria-label="资金流数据分页"
        >
          <button type="button" :disabled="tablePage === 0" @click="tablePage--">上一页</button>
          <span>{{ tablePage + 1 }} / {{ pages }}</span>
          <button type="button" :disabled="tablePage + 1 >= pages" @click="tablePage++"
            >下一页</button
          >
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
  import { useChartReveal } from '@/hooks/web/chartMotion';
  import { computed, onMounted, ref, useId, watch } from 'vue';
  import { useSvgChartNavigation } from '@/utils/lib/svgChartNavigation';

  import {
    getCryptoEtfFlow,
    type CryptoEtfAsset,
    type CryptoEtfFlowData,
  } from '@/api/hedgeResearch';

  const props = withDefaults(defineProps<{ asset?: CryptoEtfAsset }>(), {
    asset: 'btc',
  });

  const loading = ref(true);
  const error = ref('');
  const data = ref<CryptoEtfFlowData | null>(null);
  const hoverIndex = ref<number | null>(null);
  const hoverDay = computed(() =>
    hoverIndex.value == null ? null : visibleDays.value[hoverIndex.value],
  );
  function onChartMove(event: MouseEvent) {
    const box = (event.currentTarget as SVGElement).getBoundingClientRect();
    const axisX = ((event.clientX - box.left) / box.width) * chart.value.width;
    const fraction =
      (axisX - chart.value.pad.left) /
      (chart.value.width - chart.value.pad.left - chart.value.pad.right);
    hoverIndex.value = Math.max(
      0,
      Math.min(visibleDays.value.length - 1, Math.round(fraction * (visibleDays.value.length - 1))),
    );
  }
  const mode = ref<'chart' | 'table'>('chart');
  const showPrice = ref(true);

  const tickers = computed(() => data.value?.tickers ?? []);
  const days = computed(() => data.value?.days ?? []);
  const assetLabel = computed(() => (props.asset === 'eth' ? 'ETH' : 'BTC'));
  const flowUnit = computed(() => data.value?.flowUnit || assetLabel.value);
  const startIndex = ref(0);
  const endIndex = ref(0);
  const preset = ref<number | null>(90);
  let resetPreset: number | null = 90;
  const maxIndex = computed(() => Math.max(0, days.value.length - 1));
  const rangeStartPercent = computed(() =>
    maxIndex.value ? (startIndex.value / maxIndex.value) * 100 : 0,
  );
  const rangeEndPercent = computed(() =>
    maxIndex.value ? (endIndex.value / maxIndex.value) * 100 : 100,
  );
  const overviewPoints = computed(() => {
    const values = days.value.map((day) => Number(day.totalFlow ?? day.flows.Total ?? 0) || 0);
    const finite = values.filter(Number.isFinite);
    if (!finite.length) return '';
    const min = Math.min(...finite);
    const max = Math.max(...finite);
    return values
      .map((value, index) => {
        const x = (index / Math.max(values.length - 1, 1)) * 100;
        const y = max === min ? 10 : 18 - ((value - min) / (max - min)) * 16;
        return `${x.toFixed(2)},${y.toFixed(2)}`;
      })
      .join(' ');
  });

  watch(
    () => [days.value.length, days.value.at(-1)?.date],
    () => {
      const max = maxIndex.value;
      if (preset.value != null) {
        endIndex.value = max;
        startIndex.value = presetStart(preset.value);
      } else {
        endIndex.value = max;
        startIndex.value = 0;
      }
    },
    { immediate: true },
  );

  const visibleDays = computed(() => days.value.slice(startIndex.value, endIndex.value + 1));
  const tablePage = ref(0);
  const pages = computed(() => Math.ceil(visibleDays.value.length / 40));
  const displayDays = computed(() => {
    const end = visibleDays.value.length - tablePage.value * 40;
    return visibleDays.value.slice(Math.max(0, end - 40), end).reverse();
  });
  watch([startIndex, endIndex], () => (tablePage.value = 0));

  const motionPlot = ref<SVGElement>();
  const reveal = useChartReveal(motionPlot);
  const clipId = useId();
  const manualFlow = ref<[number, number] | null>(null);
  const manualPrice = ref<[number, number] | null>(null);
  watch(
    [data, preset, showPrice, mode],
    (current, previous) => {
      if (
        current[1] === null &&
        previous &&
        current[0] === previous[0] &&
        current[2] === previous[2] &&
        current[3] === previous[3]
      )
        return;
      void reveal(visibleDays.value.length * 2);
    },
    { flush: 'post' },
  );

  const chart = computed(() => {
    const width = 920;
    const height = 310;
    const pad = {
      left: 74,
      right: 18,
      top: 18,
      bottom: 38,
    };
    const innerWidth = width - pad.left - pad.right;
    const innerHeight = height - pad.top - pad.bottom;
    const flowRows = visibleDays.value.map((day) => ({
      date: day.date,
      value: Number(day.totalFlow ?? day.flows.Total ?? 0) || 0,
      price: day.price == null ? null : Number(day.price),
    }));
    const flowMaxAbs = Math.max(1, ...flowRows.map((row) => Math.abs(row.value)));
    const flowLimit = (flowMaxAbs * innerHeight) / (2 * Math.max(24, innerHeight * 0.34));
    const [flowMin, flowMax] = manualFlow.value ?? [-flowLimit, flowLimit];
    const y = (value: number) =>
      pad.top + innerHeight - ((value - flowMin) / (flowMax - flowMin)) * innerHeight;
    const priced = flowRows.filter(
      (row): row is typeof row & { price: number } =>
        row.price != null && Number.isFinite(row.price),
    );
    // Render actual observations at their ETF dates, breaking the path at
    // missing prices instead of hiding an otherwise valid sparse history.
    const hasPriceAxis = priced.length > 0;
    const hasPriceLine = priced.length > 0;
    const visiblePrices = hasPriceAxis ? priced : [];
    const rawPriceMin = priced.length ? Math.min(...priced.map((row) => row.price)) : 0;
    const rawPriceMax = priced.length ? Math.max(...priced.map((row) => row.price)) : 1;
    const pricePadding = Math.max((rawPriceMax - rawPriceMin) * 0.08, rawPriceMax * 0.01, 0.01);
    const [priceMin, priceMax] = manualPrice.value ?? [
      Math.max(0, rawPriceMin - pricePadding),
      rawPriceMax + pricePadding,
    ];
    const priceSpan = Math.max(priceMax - priceMin, 0.01);
    const priceY = (value: number) =>
      pad.top + innerHeight - ((value - priceMin) / priceSpan) * innerHeight;
    const x = (index: number) =>
      pad.left +
      (flowRows.length <= 1 ? innerWidth / 2 : (index / (flowRows.length - 1)) * innerWidth);
    const barWidth = Math.max(1.5, Math.min(8, (innerWidth / Math.max(flowRows.length, 1)) * 0.7));
    // Scale daily bars against their own range so small net flows remain
    // visible beside the independent price axis.
    const bars = flowRows.map((row, index) => {
      const zeroY = y(0);
      const yValue = y(row.value);
      return {
        date: row.date,
        value: row.value,
        x: x(index) - barWidth / 2,
        y: Math.min(yValue, zeroY),
        width: barWidth,
        height: Math.max(1, Math.abs(zeroY - yValue)),
      };
    });
    let previousPrice = false;
    const priceLine = hasPriceLine
      ? flowRows
          .map((row, index) => {
            if (!hasPriceLine || row.price == null || !Number.isFinite(row.price)) {
              previousPrice = false;
              return '';
            }
            const command = previousPrice ? 'L' : 'M';
            previousPrice = true;
            return `${command} ${x(index).toFixed(2)} ${priceY(row.price).toFixed(2)}`;
          })
          .filter(Boolean)
          .join(' ')
      : '';
    const priceTicks = hasPriceAxis
      ? Array.from({ length: 5 }, (_, index) => {
          const value = priceMin + (priceSpan * index) / 4;
          return { value, y: priceY(value), label: formatPrice(value) };
        })
      : [];
    const xTicks = flowRows.length
      ? Array.from({ length: Math.min(7, flowRows.length) }, (_, index) => {
          const rowIndex = Math.round(
            (index * (flowRows.length - 1)) / Math.max(1, Math.min(6, flowRows.length - 1)),
          );
          return { x: x(rowIndex), label: flowRows[rowIndex].date.slice(5) };
        })
      : [];
    const lastPrice = visiblePrices.at(-1)?.price ?? null;
    const isolatedPrices = flowRows.flatMap((row, index) => {
      if (row.price == null || !Number.isFinite(row.price)) return [];
      const hasNeighbor = [flowRows[index - 1]?.price, flowRows[index + 1]?.price].some(
        (value) => value != null && Number.isFinite(value),
      );
      return hasNeighbor
        ? []
        : [{ date: row.date, price: row.price, x: x(index), y: priceY(row.price) }];
    });
    return {
      width,
      height,
      pad,
      bars,
      priceTicks,
      xTicks,
      zeroY: y(0),
      priceLine,
      hasPriceAxis,
      hasPriceLine,
      isolatedPrices,
      pricedCount: priced.length,
      lastPrice,
      priceLabelY: lastPrice == null ? pad.top : priceY(lastPrice) - 8,
      priceRange: [priceMin, priceMax] as [number, number],
      flowRange: [flowMin, flowMax] as [number, number],
    };
  });

  const navigation = useSvgChartNavigation({
    plot: () => ({
      left: chart.value.pad.left,
      right: chart.value.width - chart.value.pad.right,
      top: chart.value.pad.top,
      bottom: chart.value.height - chart.value.pad.bottom,
    }),
    x: () => [startIndex.value, endIndex.value],
    setX: ([start, end]) => {
      const first = Math.round(start);
      const last = Math.round(end);
      if (first === startIndex.value && last === endIndex.value) return;
      startIndex.value = first;
      endIndex.value = last;
      preset.value = null;
    },
    xLimit: () => [0, maxIndex.value],
    resetX: () => setPreset(resetPreset),
    left: {
      enabled: () => showPrice.value && chart.value.hasPriceAxis,
      get: () => chart.value.priceRange,
      set: (range) => {
        manualPrice.value = range;
      },
    },
    right: {
      get: () => chart.value.flowRange,
      set: (range) => {
        manualFlow.value = range;
      },
    },
    onChange: () => {
      reveal.cancel();
      hoverIndex.value = null;
    },
  });

  function setPreset(size: number | null) {
    resetPreset = size;
    preset.value = size;
    endIndex.value = maxIndex.value;
    startIndex.value = size == null ? 0 : presetStart(size);
  }

  function presetStart(size: number) {
    if (size !== 1095) return Math.max(0, maxIndex.value - size + 1);
    const latest = days.value.at(-1)?.date;
    if (!latest) return 0;
    const cutoff = new Date(`${latest}T00:00:00Z`);
    cutoff.setUTCFullYear(cutoff.getUTCFullYear() - 3);
    const index = days.value.findIndex((day) => day.date >= cutoff.toISOString().slice(0, 10));
    return Math.max(0, index);
  }

  function onStartInput(event: Event) {
    reveal.cancel();
    const value = Number((event.target as HTMLInputElement).value);
    if (!Number.isFinite(value)) return;
    preset.value = null;
    startIndex.value = Math.min(value, Math.max(0, endIndex.value - 1));
  }

  function onEndInput(event: Event) {
    reveal.cancel();
    const value = Number((event.target as HTMLInputElement).value);
    if (!Number.isFinite(value)) return;
    preset.value = null;
    endIndex.value = Math.max(value, Math.min(maxIndex.value, startIndex.value + 1));
  }

  function formatFlow(value: number | null | undefined): string {
    if (value == null) return '—';
    if (Math.abs(value) < 0.05) return '0.0';
    const sign = value > 0 ? '+' : '';
    return `${sign}${value.toFixed(1)}`;
  }

  function formatPrice(value: number): string {
    if (!Number.isFinite(value)) return '—';
    return value >= 1000
      ? value.toLocaleString('en-US', { maximumFractionDigits: 0 })
      : value.toFixed(2);
  }

  function flowClass(value: number | null | undefined): string {
    if (value == null) return 'is-na';
    if (value > 0.05) return 'is-inflow';
    if (value < -0.05) return 'is-outflow';
    return 'is-flat';
  }

  onMounted(async () => {
    try {
      const response = await getCryptoEtfFlow(props.asset);
      data.value = response.data;
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'ETF 资金流数据获取失败';
    } finally {
      loading.value = false;
    }
  });
</script>

<style scoped lang="less">
  .etf-flow-panel__chart-wrap {
    position: relative;
    overflow: hidden;
    border: 1px solid var(--strategy-border, #e5ebf3);
    border-radius: 10px;
    background: var(--strategy-surface, #fff);
  }

  .etf-flow-panel__hover {
    position: absolute;
    z-index: 2;
    top: 35px;
    max-width: 260px;
    padding: 12px;
    border: 1px solid #dbe4ec;
    background: white;
    box-shadow: 0 3px 12px #0002;
    font-size: 12px;
    white-space: normal;
    pointer-events: none;
  }

  .etf-flow-panel {
    min-height: 180px;
    padding: 6px 2px;
  }

  .etf-flow-panel__state {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 160px;
    color: var(--strategy-text-faint, #667085);
    font-size: 13px;
  }

  .etf-flow-panel__state--error {
    color: var(--strategy-danger, #df4d4d);
  }

  .etf-flow-panel__body {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .etf-flow-panel__header {
    display: flex;
    align-items: flex-start;
    justify-content: flex-end;
    gap: 16px;
  }

  .etf-flow-panel__mode {
    display: inline-flex;
    flex: 0 0 auto;
    overflow: hidden;
    border: 1px solid var(--strategy-border, #dfe7f0);
    border-radius: 9px;
    background: var(--strategy-surface-muted, #f5f8fc);
  }

  .etf-flow-panel__mode button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 30px;
    padding: 0 10px;
    border: 0;
    border-right: 1px solid var(--strategy-border, #dfe7f0);
    background: transparent;
    color: var(--strategy-text-faint, #667085);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }

  .etf-flow-panel__mode button[aria-pressed='true'] {
    background: var(--strategy-accent-soft, #eaf1ff);
    color: var(--strategy-accent-strong, #315bb8);
  }

  .etf-table-meta {
    margin-bottom: 6px;
    color: #5e7186;
    font-size: 12px;
  }

  .etf-table-pages {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
  }

  .etf-flow-panel__chart {
    display: block;
    width: 100%;
    min-height: 250px;
    padding: 6px 8px 0;
  }

  .etf-flow-panel__grid {
    stroke-width: 1;
    stroke: var(--strategy-border-soft, #edf2f7);
  }

  .etf-flow-panel__zero {
    stroke-width: 1;
    stroke-dasharray: 4 4;
    stroke: var(--strategy-border-strong, #c9d4e2);
  }

  .etf-flow-panel__axis {
    fill: var(--strategy-text-faint, #667085);
    font-size: 11px;
  }

  .etf-flow-panel__axis--price {
    fill: #111;
  }

  .etf-flow-panel__bar {
    opacity: 0.72;
    fill: #f97980;
  }

  .etf-flow-panel__bar.is-outflow {
    fill: #53b987;
  }

  .etf-flow-panel__price-line {
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke: #111;
    fill: none;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .etf-flow-panel__price-label {
    fill: #111;
    font-size: 11px;
    font-weight: 700;
  }

  .etf-flow-panel__chart-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    padding: 0 14px 10px;
    color: var(--strategy-text-faint, #667085);
    font-size: 11px;
  }

  .etf-flow-panel__chart-legend span,
  .etf-flow-panel__chart-legend button {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .etf-flow-panel__chart-legend button {
    padding: 0;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .etf-flow-panel__chart-legend button.is-hidden {
    opacity: 0.45;
  }

  .etf-flow-panel__chart-legend button:focus-visible {
    outline: 2px solid #111;
    outline-offset: 4px;
  }

  .etf-flow-panel__chart-legend i {
    width: 9px;
    height: 9px;
    border-radius: 2px;
  }

  .etf-flow-panel__chart-legend i.is-flow {
    background: var(--strategy-accent, #3b82c4);
  }

  .etf-flow-panel__chart-legend i.is-price {
    border-radius: 50%;
    background: #111;
  }

  .etf-flow-panel__range {
    display: grid;
    gap: 5px;
    margin: 0 14px 12px;
  }

  .etf-flow-panel__range-labels {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    min-height: 14px;
    overflow: hidden;
    color: var(--strategy-text-faint, #7b8da4);
    font-size: 10px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .etf-flow-panel__range-viewport {
    position: relative;
    height: 24px;
    overflow: hidden;
  }

  .etf-flow-panel__range-viewport svg {
    position: absolute;
    inset: 1px 0;
    width: 100%;
    height: calc(100% - 2px);
    pointer-events: none;
  }

  .etf-flow-panel__range-viewport polyline {
    stroke-width: 1.2;
    stroke-linecap: round;
    stroke: rgb(137 167 233 / 80%);
    fill: none;
    stroke-linejoin: round;
  }

  .etf-flow-panel__range-rail,
  .etf-flow-panel__range-selection {
    position: absolute;
    top: 50%;
    height: 12px;
    transform: translateY(-50%);
    border-radius: 999px;
  }

  .etf-flow-panel__range-rail {
    right: 0;
    left: 0;
    border: 1px solid rgb(192 205 227 / 92%);
    background: rgb(225 235 252 / 30%);
    box-shadow: inset 0 1px 1px rgb(255 255 255 / 72%);
  }

  .etf-flow-panel__range-selection {
    left: var(--range-start);
    width: max(4%, calc(var(--range-end) - var(--range-start)));
    border: 1px solid rgb(142 171 235 / 88%);
    background: rgb(202 218 251 / 45%);
    box-shadow: inset 0 0 0 1px rgb(255 255 255 / 35%);
    pointer-events: none;
  }

  .etf-flow-panel__range-thumb {
    position: absolute;
    z-index: 2;
    top: 0;
    left: 0;
    width: 100%;
    height: 24px;
    margin: 0;
    appearance: none;
    background: transparent;
    pointer-events: none;
  }

  .etf-flow-panel__range-thumb::-webkit-slider-runnable-track {
    height: 12px;
    background: transparent;
  }

  .etf-flow-panel__range-thumb::-moz-range-track {
    height: 12px;
    background: transparent;
  }

  .etf-flow-panel__range-thumb::-webkit-slider-thumb {
    width: 6px;
    height: 14px;
    margin-top: -1px;
    appearance: none;
    border: 1px solid rgb(146 171 230 / 90%);
    border-radius: 999px;
    background: #fff;
    box-shadow: 0 1px 2px rgb(124 145 186 / 20%);
    cursor: ew-resize;
    pointer-events: auto;
  }

  .etf-flow-panel__range-thumb::-moz-range-thumb {
    width: 6px;
    height: 14px;
    border: 1px solid rgb(146 171 230 / 90%);
    border-radius: 999px;
    background: #fff;
    box-shadow: 0 1px 2px rgb(124 145 186 / 20%);
    cursor: ew-resize;
    pointer-events: auto;
  }

  .etf-flow-panel__range-thumb--start {
    z-index: 3;
  }

  .etf-flow-panel__range-buttons {
    display: flex;
    gap: 5px;
    flex-wrap: wrap;
  }

  .etf-flow-panel__range-buttons button {
    padding: 4px 8px;
    border: 1px solid var(--strategy-border, #d9e3ee);
    border-radius: 5px;
    background: transparent;
    color: var(--strategy-text-2, #354d68);
    font-size: 12px;
    cursor: pointer;
  }

  .etf-flow-panel__range-buttons button.active {
    border-color: #c9dbf7;
    background: var(--strategy-accent-soft, #eaf2ff);
    color: var(--strategy-accent, #1d4ed8);
  }

  .etf-flow-panel__table-wrap {
    overflow-x: auto;
    border: 1px solid var(--strategy-border, #e5ebf3);
    border-radius: 10px;
  }

  .etf-flow-panel__table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    white-space: nowrap;
  }

  .etf-flow-panel__table th,
  .etf-flow-panel__table td {
    padding: 7px 9px;
    border-bottom: 1px solid var(--strategy-border-soft, #edf2f7);
    text-align: right;
  }

  .etf-flow-panel__table thead th {
    position: sticky;
    top: 0;
    background: var(--strategy-table-head-bg, #f7f9fc);
    color: var(--strategy-text-2, #2f3e52);
    font-weight: 700;
  }

  .etf-flow-panel__table thead th.is-total {
    color: var(--strategy-accent-strong, #c94848);
  }

  .etf-flow-panel__table tbody tr:last-child th,
  .etf-flow-panel__table tbody tr:last-child td {
    border-bottom: none;
  }

  .etf-flow-panel__corner,
  .etf-flow-panel__date {
    position: sticky;
    z-index: 1;
    left: 0;
    background: var(--strategy-surface-muted, #f5f8fc);
    color: var(--strategy-text-2, #2f3e52);
    font-weight: 700;
    text-align: left !important;
  }

  .etf-flow-panel__cell {
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }

  .etf-flow-panel__cell.is-total {
    border-left: 1px solid var(--strategy-border-strong, #d7e0ec);
    font-weight: 800;
  }

  .etf-flow-panel__cell.is-inflow {
    color: var(--strategy-accent-strong, #c94848);
  }

  .etf-flow-panel__cell.is-outflow {
    color: var(--strategy-success, #189b50);
  }

  .etf-flow-panel__cell.is-flat {
    color: var(--strategy-text-faint, #667085);
  }

  .etf-flow-panel__cell.is-na {
    color: var(--strategy-border-strong, #d7e0ec);
  }

  @media (max-width: 640px) {
    .etf-flow-panel__header {
      flex-direction: column;
    }

    .etf-flow-panel__mode {
      align-self: flex-end;
    }
  }
</style>
