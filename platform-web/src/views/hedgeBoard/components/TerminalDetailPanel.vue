<template>
  <section ref="motionPlot" class="market-terminal__detail">
    <div class="market-terminal__panel-head market-terminal__panel-head--detail">
      <div
        v-if="marketId === 'global'"
        class="global-view-toggle"
        role="group"
        aria-label="全球行情视图"
      >
        <button
          type="button"
          class="market-terminal__toolbar-btn"
          :aria-pressed="!heatmap"
          @click="heatmap = false"
          >行情</button
        >
        <button
          type="button"
          class="market-terminal__toolbar-btn"
          :aria-pressed="heatmap"
          @click="heatmap = true"
          >收益热图</button
        >
      </div>
      <label v-if="heatmap" class="column-picker"
        >比较范围
        <select v-model="dateScope" aria-label="收益热图比较范围">
          <option value="latest">各市场最新</option>
          <option v-for="[day, count] in coverageByDay" :key="day" :value="day">
            同日 · {{ day }}（{{ count }}/{{ marketRows.length }}）
          </option>
        </select>
      </label>
      <label v-else-if="!editMode" class="column-picker"
        >显示列
        <select v-model="columnScope" aria-label="行情显示列">
          <option value="all">全部指标</option>
          <option value="core">核心行情</option>
          <option value="returns">区间涨跌</option>
          <option value="trend">均线与趋势</option>
        </select>
      </label>
      <template v-if="missingRows.length === 1">
        <button
          type="button"
          class="market-terminal__toolbar-btn coverage-button"
          @click="locateRow(missingRows[0])"
          >1 项待更新</button
        >
      </template>
      <details v-else-if="missingRows.length" class="coverage-list">
        <summary>{{ missingRows.length }} 项待更新</summary>
        <ul>
          <li v-for="item in missingRows" :key="item.id">
            <button type="button" class="market-terminal__toolbar-btn" @click="locateRow(item)">{{
              item.name
            }}</button>
          </li>
        </ul>
      </details>
      <button
        v-if="!editMode && shownGroups.length"
        class="market-terminal__toolbar-btn"
        type="button"
        title="按筛选和排序导出全部分组与指标，含折叠行"
        @click="exportRows"
        >导出全部指标</button
      >
      <div v-if="!readonly" class="market-terminal__detail-actions">
        <button
          type="button"
          class="market-terminal__toolbar-btn"
          :disabled="editingBlocked"
          @click="toggleEditMode"
        >
          {{ editMode ? '完成编辑' : '编辑标的' }}
        </button>
        <button
          v-if="editMode"
          type="button"
          class="market-terminal__toolbar-btn"
          @click="openAddForm"
        >
          添加标的
        </button>
        <button
          v-if="editMode && hasSavedOverrides"
          type="button"
          class="market-terminal__toolbar-btn is-danger"
          @click="resetGroups"
        >
          恢复默认
        </button>
      </div>
    </div>

    <p v-if="layoutMessage" role="status">{{ layoutMessage }}</p>
    <div v-if="editMode" class="market-terminal__editor-tip">
      标的列表按当前账号保存。可以添加、删除和排序；未接通的标的显示暂无数据。
    </div>

    <section v-if="editMode && addFormVisible" class="market-terminal__editor-card">
      <div class="market-terminal__editor-grid">
        <label class="market-terminal__editor-field">
          <span>所属分组</span>
          <select v-model="addForm.groupLabel">
            <option v-for="group in editableGroups" :key="group.label" :value="group.label">
              {{ group.label }}
            </option>
          </select>
        </label>

        <label class="market-terminal__editor-field">
          <span>名称</span>
          <input v-model.trim="addForm.name" type="text" placeholder="例如：比特币" />
        </label>

        <label class="market-terminal__editor-field">
          <span>代码</span>
          <input
            v-model.trim="addForm.symbol"
            type="text"
            :placeholder="
              marketId === 'aShare' ? '例如：600036 或 000001.SZ' : '例如：BTCUSD / SPY'
            "
          />
        </label>

        <label class="market-terminal__editor-field market-terminal__editor-field--wide">
          <span>TradingView 代码</span>
          <input
            v-model.trim="addForm.tvSymbol"
            type="text"
            placeholder="例如：COINBASE:BTCUSD，可留空"
          />
        </label>
      </div>

      <div class="market-terminal__editor-actions">
        <button type="button" class="market-terminal__toolbar-btn" @click="submitAddRow">
          保存新增
        </button>
        <button type="button" class="market-terminal__toolbar-btn" @click="closeAddForm">
          取消
        </button>
      </div>
    </section>

    <p v-if="heatmap && !shownGroups.length && marketRows.length" role="status">
      当前快照没有 {{ dateScope }} 的可比记录。
      <button type="button" class="market-terminal__toolbar-btn" @click="dateScope = 'latest'"
        >查看各市场最新</button
      >
    </p>
    <dialog ref="details" class="indicator-dialog" aria-label="行情全部指标">
      <form method="dialog"
        ><button autofocus>关闭</button
        ><strong>{{ detailRow?.name }} {{ detailRow?.symbol }}</strong></form
      >
      <template v-if="detailRow">
        <p>{{
          [
            detailRow.observationDate,
            detailRow.asOf,
            detailRow.source,
            detailRow.currency,
            detailRow.dataStatus,
          ]
            .filter(Boolean)
            .join(' · ')
        }}</p>
        <dl
          ><template v-for="column in detailColumns" :key="column.key">
            <dt>{{ column.label }}</dt
            ><dd>
              <svg
                v-if="
                  column.key.startsWith('spark') && sparkValues(detailRow, column.key).length > 1
                "
                width="96"
                height="24"
              >
                <polyline
                  stroke="currentColor"
                  fill="none"
                  :points="compactSparkline(sparkValues(detailRow, column.key), 96, 24)"
                />
              </svg>
              <template v-else>{{ rowValue(detailRow, column.key) || '—' }}</template>
            </dd></template
          ></dl
        > </template
      ><p v-else>该行已更新，请重新选择。</p>
    </dialog>
    <div
      ref="tableShell"
      @scroll="savePosition"
      @keydown="moveColumn"
      class="market-terminal__table-shell"
      tabindex="0"
      role="region"
      :aria-label="MARKET_DETAIL_TITLE"
    >
      <table
        class="market-terminal__table"
        :class="{
          'market-terminal__table--heatmap': heatmap,
          'table-compact': !heatmap && !editMode && ['core', 'returns'].includes(columnScope),
        }"
      >
        <thead>
          <tr>
            <th v-for="column in tableColumns" :key="column.key" :class="alignClass(column.align)">
              <button
                v-if="isSortableColumn(column.key)"
                type="button"
                class="market-terminal__head-sort"
                :class="{ 'is-active': tableSortState?.key === column.key }"
                @click="toggleTableSort(column.key)"
              >
                <span>{{ column.label }}</span>
                <b>{{ sortIndicator(tableSortState, column.key) }}</b>
              </button>
              <span v-else>{{ column.label }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <template v-for="group in shownGroups" :key="group.label">
            <tr class="market-terminal__group-row">
              <td :colspan="tableColumns.length">
                <div class="market-terminal__group-meta">
                  <button
                    type="button"
                    class="market-terminal__group-toggle"
                    @click="toggleGroup(group.label)"
                  >
                    <span>{{ isGroupExpanded(group.label) ? '▼' : '▶' }}</span>
                    {{ group.label }}
                  </button>
                  <span v-if="editMode" class="market-terminal__group-count"
                    >{{ group.rows.length }} 项</span
                  >
                </div>
              </td>
            </tr>

            <tr
              v-for="row in isGroupExpanded(group.label) ? sortedGroupRows(group) : []"
              :key="row.id"
              class="market-terminal__table-row"
              :data-terminal-row="marketId === 'global' ? row.id : undefined"
              :tabindex="marketId === 'global' ? -1 : undefined"
            >
              <td class="market-terminal__name-cell">
                <button
                  v-if="canOpenTickerChart(row.symbol, row.tvSymbol)"
                  type="button"
                  class="market-terminal__ticker-button"
                  @click="openTickerChart(row.symbol, row.name, row.tvSymbol)"
                >
                  <div class="market-terminal__name-wrap">
                    <strong>{{ row.name }}</strong>
                    <span>{{ row.symbol }}</span>
                  </div>
                </button>
                <div v-else class="market-terminal__name-wrap">
                  <strong>{{ row.name }}</strong>
                  <span>{{ row.symbol }}</span>
                </div>

                <small
                  v-if="row.dataStatus || row.observationDate"
                  class="market-terminal__row-meta"
                  :title="[row.source, row.asOf, row.currency].filter(Boolean).join(' · ')"
                >
                  {{
                    (row.frequency === 'monthly'
                      ? row.observationDate?.slice(0, 7)
                      : row.observationDate) || '暂无日期'
                  }}
                  ·
                  {{
                    row.qualityFlags?.includes('trading_ended')
                      ? '已停止交易'
                      : row.dataStatus === 'stale'
                      ? '待更新'
                      : row.dataStatus === 'partial' || row.dataStatus === 'degraded'
                      ? '数据不完整'
                      : row.dataStatus === 'no_data'
                      ? '暂无数据'
                      : row.priceKind === 'intraday'
                      ? '盘中'
                      : row.priceKind === 'close'
                      ? '收盘'
                      : '最近观测'
                  }}
                  <span v-if="row.currency"> · {{ row.currency }}</span>
                </small>
                <button
                  v-if="!editMode"
                  type="button"
                  class="row-details"
                  :aria-label="row.name + '全部指标'"
                  @click="showDetails(row.id)"
                  >全部指标</button
                >
                <div v-if="editMode && !isPinned(row.symbol)" class="market-terminal__row-tools">
                  <button
                    type="button"
                    class="market-terminal__row-tool"
                    @click="moveRow(group.label, row.id, 'up')"
                  >
                    上移
                  </button>
                  <button
                    type="button"
                    class="market-terminal__row-tool"
                    @click="moveRow(group.label, row.id, 'down')"
                  >
                    下移
                  </button>
                  <button
                    type="button"
                    class="market-terminal__row-tool is-danger"
                    @click="removeRow(group.label, row.id)"
                  >
                    删除
                  </button>
                </div>
              </td>

              <td
                v-for="{ key, label } in sparkColumns"
                :key="key"
                class="market-terminal__spark-cell is-center"
              >
                <span
                  v-if="sparkValues(row, key).length < 2"
                  class="market-terminal__spark-unavailable"
                  :title="`暂无可靠的 ${label}历史数据`"
                  >—</span
                >
                <button
                  v-else-if="canOpenTickerChart(row.symbol, row.tvSymbol)"
                  type="button"
                  class="market-terminal__spark-button"
                  @click="openTickerChart(row.symbol, row.name, row.tvSymbol)"
                >
                  <svg
                    class="market-terminal__sparkline"
                    viewBox="0 0 96 24"
                    preserveAspectRatio="none"
                  >
                    <polyline
                      data-chart-kind="line"
                      :points="compactSparkline(sparkValues(row, key), 96, 24)"
                      :class="sparkStrokeClass(row.d1)"
                    />
                  </svg>
                </button>
                <svg
                  v-else
                  class="market-terminal__sparkline"
                  viewBox="0 0 96 24"
                  preserveAspectRatio="none"
                >
                  <polyline
                    data-chart-kind="line"
                    :points="compactSparkline(sparkValues(row, key), 96, 24)"
                    :class="sparkStrokeClass(row.d1)"
                  />
                </svg>
              </td>

              <td v-if="tableColumnKeys.has('price')" class="is-right">{{ row.price }}</td>
              <td
                v-if="tableColumnKeys.has('d1')"
                class="is-center"
                :class="heatmap ? heatmapClass(row.d1) : undefined"
              >
                <span :class="heatmap ? undefined : ['market-chip', chipTone(row.d1)]">{{
                  isNonDailyMacro(row) ? '不适用' : row.d1
                }}</span>
              </td>
              <td
                v-if="tableColumnKeys.has('ytd')"
                class="is-center"
                :class="heatmap ? heatmapClass(row.ytd) : undefined"
              >
                <span :class="heatmap ? undefined : ['market-chip', chipTone(row.ytd)]">{{
                  row.ytd
                }}</span>
              </td>
              <td v-if="tableColumnKeys.has('qtd')" class="is-center"
                ><span class="market-chip" :class="chipTone(row.qtd)">{{ row.qtd }}</span></td
              >
              <td
                v-if="tableColumnKeys.has('w1')"
                class="is-center"
                :class="heatmap ? heatmapClass(row.w1) : undefined"
              >
                <span :class="heatmap ? undefined : ['market-chip', chipTone(row.w1)]">{{
                  marketId === 'macro' && row.frequency === 'monthly' ? '不适用' : row.w1
                }}</span>
              </td>
              <td v-if="tableColumnKeys.has('m1')" :class="columnClasses('m1', row.m1)">
                <span :class="heatmap ? undefined : ['market-chip', chipTone(row.m1)]">{{
                  row.m1
                }}</span>
              </td>
              <td v-if="tableColumnKeys.has('y1')" :class="columnClasses('y1', row.y1)">
                <span :class="heatmap ? undefined : ['market-chip', chipTone(row.y1)]">{{
                  row.y1
                }}</span>
              </td>
              <td v-if="tableColumnKeys.has('high')" class="market-terminal__high-cell-td">
                <div class="market-terminal__high-cell">
                  <div class="market-terminal__high-track">
                    <i
                      :style="{ width: `${highWidth(row.high)}%` }"
                      :class="sparkStrokeClass(row.high)"
                    ></i>
                  </div>
                  <span :class="toneClass(marketMoveTone(row.high) || undefined)">{{
                    row.high
                  }}</span>
                </div>
              </td>
              <td
                v-if="visibleSignalKeys.length && isNonDailyMacro(row)"
                :colspan="visibleSignalKeys.length"
                class="is-center"
              >
                <span class="market-terminal__row-meta">日频均线不适用</span>
              </td>
              <template v-else>
                <td
                  v-for="signalKey in visibleSignalKeys"
                  :key="signalKey"
                  class="is-center"
                  :class="arrowClass(row[signalKey])"
                  :title="row[signalKey] === '＝' ? '持平' : undefined"
                >
                  {{ normalizeArrow(row[signalKey]) }}
                </td>
              </template>
            </tr>
          </template>
        </tbody>
      </table>
    </div>

    <section
      v-if="rotationButtonLabel && rotationHeatmap?.length"
      class="market-terminal__rotation"
    >
      <button type="button" class="market-terminal__rotation-button" @click="toggleRotation">
        <span>{{ rotationExpanded ? '▼' : '▶' }}</span>
        {{ rotationButtonLabel }}
      </button>

      <div v-if="rotationExpanded" class="market-terminal__rotation-heatmap">
        <table class="market-terminal__rotation-table">
          <thead>
            <tr>
              <th>
                <button
                  type="button"
                  class="market-terminal__rotation-sort"
                  :class="{ 'is-active': rotationSortState?.key === 'symbol' }"
                  @click="toggleRotationSort('symbol')"
                >
                  <span>板块</span>
                  <b>{{ sortIndicator(rotationSortState, 'symbol') }}</b>
                </button>
              </th>
              <th v-for="column in rotationColumns" :key="column.key">
                <button
                  type="button"
                  class="market-terminal__rotation-sort"
                  :class="{ 'is-active': rotationSortState?.key === column.key }"
                  @click="toggleRotationSort(column.key)"
                >
                  <span>{{ column.label }}</span>
                  <b>{{ sortIndicator(rotationSortState, column.key) }}</b>
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in sortedRotationRows" :key="row.id">
              <td class="market-terminal__rotation-name">
                <strong>{{ row.symbol }}</strong>
                <span>{{ row.label }}</span>
              </td>
              <td :class="heatmapClass(row.d1)">{{ row.d1 }}</td>
              <td :class="heatmapClass(row.w1)">{{ row.w1 }}</td>
              <td :class="heatmapClass(row.m1)">{{ row.m1 }}</td>
              <td :class="heatmapClass(row.ytd)">{{ row.ytd }}</td>
              <td :class="heatmapClass(row.y1)">{{ row.y1 }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <Teleport to="body" :disabled="chartModalInTable">
      <div
        v-if="chartModal.visible"
        class="market-terminal-chart-modal"
        @click.self="closeTickerChart"
        @keydown.esc.stop.prevent="closeTickerChart"
      >
        <div class="market-terminal-chart-modal__dialog">
          <div class="market-terminal-chart-modal__header">
            <div>
              <p class="market-terminal-chart-modal__eyebrow">{{ chartModal.symbol }}</p>
              <h3>{{ chartModal.name || chartModal.symbol }} 走势图</h3>
            </div>
            <button
              ref="chartCloseButton"
              type="button"
              class="market-terminal-chart-modal__close"
              @click="closeTickerChart"
            >
              关闭
            </button>
          </div>

          <div class="market-terminal-chart-modal__body">
            <div v-if="chartModal.error" class="market-terminal-chart-modal__state is-error">
              {{ chartModal.error }}
            </div>
            <div
              v-else-if="chartModal.loading"
              class="market-terminal-chart-modal__state is-loading"
            >
              正在加载 {{ chartModal.symbol }} 的走势图...
            </div>
            <div ref="chartContainerRef" class="market-terminal-chart-modal__widget"></div>
          </div>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<script setup lang="ts">
  import { marketMoveTone } from '../charts/marketMoveTone';
  import { useChartReveal } from '@/hooks/web/chartMotion';
  import {
    watch as watchMotion,
    computed,
    nextTick,
    onBeforeUnmount,
    onDeactivated,
    onMounted,
    ref,
    watch,
  } from 'vue';
  import { mountTickerChart } from './tickerChart';
  import { prepareTradingView } from './tradingViewResources';
  import { useResearchTable } from '../composables/researchTable';
  import { exportResearch } from '../exportResearch';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import { getMarketLayout, saveMarketLayout, type MarketLayoutGroup } from '@/api/hedgeResearch';
  import { useUserStore } from '@/store/modules/user';
  import { MARKET_DETAIL_TITLE } from '../nativeData/marketDetailCatalog';

  import type {
    RotationHeatmapRow,
    TerminalMarketId,
    TerminalTableColumn,
    TerminalTableGroup,
    TerminalTableRow,
    TerminalTone,
  } from '../nativeData/marketTerminal';

  interface ChartModalState {
    visible: boolean;
    loading: boolean;
    symbol: string;
    name: string;
    tvSymbol: string;
    error: string;
  }

  interface SortState {
    key: string;
    direction: 'desc' | 'asc';
  }

  interface AddFormState {
    groupLabel: string;
    name: string;
    symbol: string;
    tvSymbol: string;
  }

  const props = withDefaults(
    defineProps<{
      readonly?: boolean;
      columns: TerminalTableColumn[];
      groups: TerminalTableGroup[];
      pinnedGroup?: TerminalTableGroup;
      quotesBySymbol?: Record<string, Partial<TerminalTableRow>>;
      marketId?: TerminalMarketId;
      rotationButtonLabel?: string;
      rotationHeatmap?: RotationHeatmapRow[];
    }>(),
    {
      marketId: 'us',
      rotationButtonLabel: '',
      rotationHeatmap: () => [],
    },
  );

  const userStore = useUserStore();
  const savedLayout = ref<MarketLayoutGroup[] | null>(null);
  const layoutVersion = ref(0);
  const layoutLoading = ref(true);
  const layoutSaving = ref(false);
  const layoutMessage = ref('');
  let layoutRequestId = 0;
  const signalColumnKeys = ['d10', 'd20', 'd50', 'd200', 'x2050'] as const;
  const rotationColumns = [
    { key: 'd1', label: '1D' },
    { key: 'w1', label: '1W' },
    { key: 'm1', label: '1M' },
    { key: 'ytd', label: 'YTD' },
    { key: 'y1', label: '1Y' },
  ] as const;

  const editableGroups = ref<TerminalTableGroup[]>([]);
  const expandedGroups = useResearchViewState<Record<string, boolean>>(
    `terminal:${props.marketId}:expandedGroups`,
    {},
  );
  const tableSortState = useResearchViewState<SortState | null>(
    `terminal:${props.marketId}:tableSortState`,
    null,
  );
  const rotationExpanded = ref(true);
  const rotationSortState = useResearchViewState<SortState | null>(
    `terminal:${props.marketId}:rotationSortState`,
    null,
  );
  const editMode = ref(false);
  const addFormVisible = ref(false);
  onMounted(() => prepareTradingView());
  const chartContainerRef = ref<HTMLDivElement | null>(null);
  const chartModal = ref<ChartModalState>({
    visible: false,
    loading: false,
    symbol: '',
    name: '',
    tvSymbol: '',
    error: '',
  });
  const addForm = useResearchViewState<AddFormState>('terminal:' + props.marketId + ':add', {
    groupLabel: '',
    name: '',
    symbol: '',
    tvSymbol: '',
  });

  let disposeTickerChart: (() => void) | undefined;

  const hasSavedOverrides = computed(() => savedLayout.value !== null);
  const editingBlocked = computed(() => layoutLoading.value || layoutSaving.value);

  async function loadLayout() {
    const requestId = ++layoutRequestId;
    savedLayout.value = null;
    layoutVersion.value = 0;
    layoutLoading.value = !props.readonly;
    layoutSaving.value = false;
    editMode.value = false;
    addFormVisible.value = false;
    layoutMessage.value = '';
    hydrateGroups();
    if (props.readonly) return;
    try {
      const result = await getMarketLayout(props.marketId);
      if (requestId !== layoutRequestId) return;
      savedLayout.value = result.groups;
      layoutVersion.value = result.rowVersion;
      layoutLoading.value = false;
      hydrateGroups();
    } catch {
      if (requestId === layoutRequestId) layoutMessage.value = '标的列表暂不可用，请刷新后重试';
    }
  }

  const pinnedSymbols = computed(
    () => new Set(props.pinnedGroup?.rows.map(({ symbol }) => symbol.toUpperCase())),
  );
  const isPinned = (symbol: string) => pinnedSymbols.value.has(symbol.toUpperCase());
  const displayGroups = computed<TerminalTableGroup[]>(() => {
    const pinned = props.pinnedGroup;
    if (!pinned?.rows.length) return editableGroups.value;
    const sameGroup = editableGroups.value.find((group) => group.label === pinned.label);
    return [
      { ...pinned, rows: [...pinned.rows, ...(sameGroup?.rows ?? [])] },
      ...editableGroups.value.filter((group) => group.label !== pinned.label),
    ];
  });

  const globalHeatmap = useResearchViewState('global-return-heatmap', false);
  const heatmap = computed({
    get: () => props.marketId === 'global' && globalHeatmap.value,
    set: (value: boolean) => {
      globalHeatmap.value = value;
    },
  });
  const columnScope = useResearchViewState(
    `terminal:${props.marketId}:columnScope`,
    window.matchMedia('(max-width: 840px)').matches ? 'core' : 'all',
  );
  const marketRows = computed(() => displayGroups.value.flatMap((g) => g.rows));
  const coverageByDay = computed(() => {
    const counts = new Map<string, number>();
    for (const row of marketRows.value) {
      const day = row.observationDate;
      if (day && row.dataStatus === 'ready') counts.set(day, (counts.get(day) || 0) + 1);
    }
    return [...counts.entries()].sort(([a], [b]) => b.localeCompare(a));
  });
  const dateScope = useResearchViewState('global-heatmap-date', 'latest');
  const shownGroups = computed(() => {
    if (!heatmap.value || dateScope.value === 'latest') return displayGroups.value;
    return displayGroups.value
      .map((g) => ({
        ...g,
        rows: g.rows.filter(
          (r) => r.observationDate === dateScope.value && r.dataStatus === 'ready',
        ),
      }))
      .filter((g) => g.rows.length);
  });
  const { tableShell, savePosition, moveColumn, details, selected, showDetails } = useResearchTable(
    'terminal:' + props.marketId,
    () => !!shownGroups.value.length && !layoutLoading.value,
  );
  const detailRow = computed(() => marketRows.value.find((row) => row.id === selected.value));
  const detailColumns = computed(() => props.columns.filter((c) => c.key !== 'name'));
  function rowValue(row: TerminalTableRow, key: string) {
    if (key.startsWith('spark')) return sparkValues(row, key).join(' ');
    const signal = signalColumnKeys.some((k) => k === key);
    if ((signal || key === 'd1') && isNonDailyMacro(row)) return '不适用';
    const raw = String(row[key as keyof TerminalTableRow] ?? '');
    return signal ? normalizeArrow(raw) : raw;
  }
  function exportRows() {
    exportResearch(props.marketId + '-行情', [
      [
        '分组',
        '名称',
        '代码',
        '观测日期',
        '更新时点',
        '来源',
        '币种',
        '状态',
        ...detailColumns.value.map((c) => c.label),
      ],
      ...shownGroups.value.flatMap((g) =>
        sortedGroupRows(g).map((r) => [
          g.label,
          r.name,
          r.symbol,
          r.observationDate,
          r.asOf,
          r.source,
          r.currency,
          r.dataStatus,
          ...detailColumns.value.map((c) => rowValue(r, c.key)),
        ]),
      ),
    ]);
  }
  const tableColumns = computed(() => {
    const columns = props.columns;
    if (heatmap.value)
      return columns.filter(({ key }) => ['name', 'd1', 'ytd', 'w1', 'm1', 'y1'].includes(key));
    if (editMode.value || columnScope.value === 'all') return columns;
    if (columnScope.value === 'core')
      return columns.filter(({ key }) => ['name', 'price', 'd1', 'w1', 'm1', 'ytd'].includes(key));
    if (columnScope.value === 'returns')
      return columns.filter(({ key }) =>
        ['name', 'price', 'd1', 'ytd', 'qtd', 'w1', 'm1', 'y1', 'high'].includes(key),
      );
    return columns.filter(({ key }) => !['ytd', 'qtd', 'w1', 'm1', 'y1'].includes(key));
  });
  const tableColumnKeys = computed(() => new Set(tableColumns.value.map(({ key }) => key)));
  const sparkColumns = computed(() =>
    tableColumns.value.filter(({ key }) => key === 'spark' || key === 'spark360d'),
  );
  const visibleSignalKeys = computed(() =>
    signalColumnKeys.filter((key) => tableColumnKeys.value.has(key)),
  );
  const isNonDailyMacro = (row: TerminalTableRow) =>
    props.marketId === 'macro' && ['monthly', 'weekly'].includes(row.frequency ?? '');

  function columnClasses(key: 'm1' | 'y1', value: string) {
    return [
      alignClass(tableColumns.value.find((column) => column.key === key)?.align),
      heatmap.value ? heatmapClass(value) : undefined,
    ];
  }
  const missingRows = computed(() =>
    props.marketId !== 'global'
      ? []
      : displayGroups.value.flatMap(({ label, rows }) =>
          rows
            .filter((row) => row.dataStatus && row.dataStatus !== 'ready')
            .map(({ id, name }) => ({ id, name, group: label })),
        ),
  );
  async function locateRow(item: { id: string; group: string }) {
    dateScope.value = 'latest';
    expandedGroups.value[item.group] = true;
    await nextTick();
    const row = tableShell.value?.querySelector<HTMLElement>(
      '[data-terminal-row="' + CSS.escape(item.id) + '"]',
    );
    row?.scrollIntoView({ block: 'center', inline: 'nearest' });
    row?.focus({ preventScroll: true });
  }

  const sortedRotationRows = computed(() => {
    const rows = [...props.rotationHeatmap];
    const state = rotationSortState.value;
    if (!state) return rows;
    return rows.sort((left, right) =>
      compareValues(
        readRotationValue(left, state.key),
        readRotationValue(right, state.key),
        state.direction,
      ),
    );
  });

  watch(
    () => [props.groups, props.quotesBySymbol, props.marketId, props.pinnedGroup] as const,
    () => {
      hydrateGroups();
    },
    { immediate: true, deep: true },
  );

  function hydrateGroups() {
    const fallbackGroups = cloneGroups(props.groups);
    const savedGroups = props.readonly
      ? null
      : (savedLayout.value?.map(normalizeGroup).filter(Boolean) as TerminalTableGroup[] | null);
    const groups = savedGroups ? reconcileSavedGroups(fallbackGroups, savedGroups) : fallbackGroups;
    editableGroups.value = pinnedSymbols.value.size
      ? groups.flatMap((group) => {
          const rows = group.rows.filter((row) => !isPinned(row.symbol));
          return rows.length || !group.rows.length ? [{ ...group, rows }] : [];
        })
      : groups;
    expandedGroups.value = Object.fromEntries(
      displayGroups.value.map((group) => [group.label, expandedGroups.value[group.label] ?? true]),
    );
    if (!addForm.value.groupLabel) {
      addForm.value.groupLabel = editableGroups.value[0]?.label || '';
    }
  }

  function cloneGroups(groups: TerminalTableGroup[]) {
    return groups.map((group) => ({
      label: group.label,
      rows: group.rows.map((row) => ({
        ...row,
        spark: [...row.spark],
      })),
    }));
  }

  // Account storage owns only identities and ordering; prices always come from the API.
  function reconcileSavedGroups(
    liveGroups: TerminalTableGroup[],
    savedGroups: TerminalTableGroup[],
  ): TerminalTableGroup[] {
    const liveById = new Map(
      liveGroups.flatMap((group) => group.rows.map((row) => [row.id, row] as const)),
    );
    const liveBySymbol = new Map(
      liveGroups.flatMap((group) => group.rows.map((row) => [row.symbol, row] as const)),
    );
    return savedGroups.map((group) => ({
      ...group,
      rows: group.rows.map((savedRow) => {
        if (props.marketId === 'aShare' && !liveById.has(savedRow.id)) {
          const symbol = savedRow.symbol.trim().toUpperCase();
          const hint = savedRow.tvSymbol?.trim().toUpperCase();
          const key =
            /^\d{6}$/.test(symbol) &&
            /^(SH|SSE|SZ|SZSE|BJ|BSE|CSI):?\d{6}$/.test(hint ?? '') &&
            hint?.endsWith(symbol)
              ? hint
              : symbol;
          return { ...savedRow, ...props.quotesBySymbol?.[key] };
        }
        const liveRow = liveById.get(savedRow.id) || liveBySymbol.get(savedRow.symbol);
        return liveRow
          ? { ...savedRow, ...liveRow, id: savedRow.id }
          : { ...savedRow, ...props.quotesBySymbol?.[savedRow.symbol] };
      }),
    }));
  }

  function normalizeGroup(group: any): TerminalTableGroup | null {
    if (!group || typeof group.label !== 'string' || !Array.isArray(group.rows)) return null;
    return {
      label: group.label,
      rows: group.rows
        .map((row: any, index: number) => normalizeRow(group.label, row, index))
        .filter(Boolean) as TerminalTableRow[],
    };
  }

  function normalizeRow(groupLabel: string, row: any, index: number): TerminalTableRow | null {
    if (!row || typeof row.name !== 'string' || typeof row.symbol !== 'string') return null;
    const spark: number[] = [];
    return {
      id:
        typeof row.id === 'string'
          ? row.id
          : `${props.marketId}-${groupLabel}-${row.symbol}-${index}`,
      name: row.name,
      symbol: row.symbol,
      tvSymbol: typeof row.tvSymbol === 'string' ? row.tvSymbol : '',
      spark,
      price: '—',
      d1: '—',
      ytd: '—',
      qtd: '—',
      w1: '—',
      m1: '—',
      y1: '—',
      high: '—',
      d10: '—',
      d20: '—',
      d50: '—',
      d200: '—',
      x2050: '—',
      x50200: '—',
    };
  }

  async function persistGroups(reset = false) {
    if (editingBlocked.value) return;
    const requestId = layoutRequestId;
    const marketId = props.marketId;
    layoutSaving.value = true;
    layoutMessage.value = '正在保存…';
    const groups = reset
      ? null
      : editableGroups.value.map((group) => ({
          label: group.label,
          rows: group.rows.map(({ id, name, symbol, tvSymbol }) => ({
            id,
            name,
            symbol,
            tvSymbol,
          })),
        }));
    try {
      const result = await saveMarketLayout(marketId, groups, layoutVersion.value);
      if (requestId !== layoutRequestId) return;
      savedLayout.value = result.groups;
      layoutVersion.value = result.rowVersion;
      layoutMessage.value = '已保存到当前账号';
      hydrateGroups();
    } catch (error) {
      if (requestId !== layoutRequestId) return;
      if ((error as { status?: number }).status === 409) {
        await loadLayout();
        layoutMessage.value = '列表已在其他页面更新，请重新检查后编辑';
      } else {
        hydrateGroups();
        layoutMessage.value = '保存失败，本次修改未保存，请重试';
      }
    } finally {
      if (requestId === layoutRequestId) layoutSaving.value = false;
    }
  }

  watch(
    () => [props.marketId, props.readonly, userStore.getUserInfo.userId],
    () => {
      void loadLayout();
    },
    { immediate: true },
  );

  function toggleEditMode() {
    if (editingBlocked.value) return;
    editMode.value = !editMode.value;
    if (!editMode.value) {
      addFormVisible.value = false;
    }
  }

  function openAddForm() {
    if (editingBlocked.value) return;
    addFormVisible.value = true;
    if (!editableGroups.value.some((group) => group.label === addForm.value.groupLabel))
      addForm.value.groupLabel = editableGroups.value[0]?.label || '';
  }

  function closeAddForm() {
    addForm.value = { groupLabel: '', name: '', symbol: '', tvSymbol: '' };
    addFormVisible.value = false;
  }

  function submitAddRow() {
    if (editingBlocked.value) return;
    const groupLabel = addForm.value.groupLabel.trim();
    const name = addForm.value.name.trim();
    const symbol = addForm.value.symbol.trim();
    if (!groupLabel || !name || !symbol) return;
    if (isPinned(symbol)) {
      layoutMessage.value = `${symbol.toUpperCase()} 已在经济指标中显示`;
      return;
    }

    const targetGroup = editableGroups.value.find((group) => group.label === groupLabel);
    if (!targetGroup) return;

    targetGroup.rows.push({
      id: `${props.marketId}-${symbol}-${Date.now()}`,
      name,
      symbol,
      tvSymbol: addForm.value.tvSymbol.trim(),
      spark: [],
      price: '—',
      d1: '—',
      ytd: '—',
      qtd: '—',
      w1: '—',
      m1: '—',
      y1: '—',
      high: '—',
      d10: '—',
      d20: '—',
      d50: '—',
      d200: '—',
      x2050: '—',
      x50200: '—',
    });

    persistGroups();
    closeAddForm();
  }

  function removeRow(groupLabel: string, rowId: string) {
    if (editingBlocked.value) return;
    const group = editableGroups.value.find((item) => item.label === groupLabel);
    if (!group) return;
    group.rows = group.rows.filter((row) => row.id !== rowId);
    persistGroups();
  }

  function moveRow(groupLabel: string, rowId: string, direction: 'up' | 'down') {
    if (editingBlocked.value) return;
    const group = editableGroups.value.find((item) => item.label === groupLabel);
    if (!group) return;
    const currentIndex = group.rows.findIndex((row) => row.id === rowId);
    if (currentIndex === -1) return;
    const nextIndex = direction === 'up' ? currentIndex - 1 : currentIndex + 1;
    if (nextIndex < 0 || nextIndex >= group.rows.length) return;
    const [current] = group.rows.splice(currentIndex, 1);
    group.rows.splice(nextIndex, 0, current);
    persistGroups();
  }

  function resetGroups() {
    if (editingBlocked.value) return;
    void persistGroups(true);
    addFormVisible.value = false;
  }

  function toggleGroup(label: string) {
    expandedGroups.value[label] = !expandedGroups.value[label];
  }

  function isGroupExpanded(label: string) {
    return expandedGroups.value[label] ?? true;
  }

  function toggleTableSort(key: string) {
    const current = tableSortState.value;
    if (!current || current.key !== key) {
      tableSortState.value = { key, direction: 'desc' };
      return;
    }
    if (current.direction === 'desc') {
      tableSortState.value = { key, direction: 'asc' };
      return;
    }
    tableSortState.value = null;
  }

  function toggleRotation() {
    rotationExpanded.value = !rotationExpanded.value;
  }

  function toggleRotationSort(key: string) {
    const current = rotationSortState.value;
    if (!current || current.key !== key) {
      rotationSortState.value = { key, direction: 'desc' };
      return;
    }
    if (current.direction === 'desc') {
      rotationSortState.value = { key, direction: 'asc' };
      return;
    }
    rotationSortState.value = null;
  }

  function sortIndicator(state: SortState | null | undefined, key: string) {
    if (!state || state.key !== key) return '↕';
    return state.direction === 'desc' ? '↓' : '↑';
  }

  function sortedGroupRows(group: TerminalTableGroup) {
    const rows = [...group.rows];
    const state = tableSortState.value;
    if (!state || !tableColumnKeys.value.has(state.key)) return rows;
    return rows.sort((left, right) =>
      compareValues(
        readTableValue(left, state.key),
        readTableValue(right, state.key),
        state.direction,
      ),
    );
  }

  function isSortableColumn(key: string) {
    return key !== 'spark' && key !== 'spark360d';
  }

  function sparkValues(row: TerminalTableRow, key: string) {
    return key === 'spark360d' ? row.spark360d ?? [] : row.spark;
  }

  function readTableValue(row: TerminalTableRow, key: string) {
    if (key === 'name') return row.name;
    if (key === 'symbol') return row.symbol;
    if (key === 'price') return parseDisplayNumber(row.price);
    if (key === 'high') return parseDisplayNumber(row.high);
    if (['d1', 'ytd', 'qtd', 'w1', 'm1', 'y1'].includes(key))
      return parseDisplayNumber(row[key as keyof TerminalTableRow] as string);
    if (['d10', 'd20', 'd50', 'd200', 'x2050'].includes(key))
      return arrowScore(row[key as keyof TerminalTableRow] as string);
    return String(row[key as keyof TerminalTableRow] ?? '');
  }

  function readRotationValue(row: RotationHeatmapRow, key: string) {
    if (key === 'symbol') return `${row.symbol} ${row.label}`;
    return parseDisplayNumber(row[key as keyof RotationHeatmapRow] as string);
  }

  function compareValues(left: string | number, right: string | number, direction: 'desc' | 'asc') {
    const multiplier = direction === 'desc' ? -1 : 1;
    if (typeof left === 'number' && typeof right === 'number') {
      return (left - right) * multiplier;
    }
    return String(left).localeCompare(String(right), 'zh-Hans-CN') * multiplier;
  }

  function parseDisplayNumber(value: string) {
    const normalized = value.replace(/,/g, '').replace('%', '').trim().toUpperCase();
    if (normalized.endsWith('T')) return Number.parseFloat(normalized) * 1_000_000_000_000;
    if (normalized.endsWith('B')) return Number.parseFloat(normalized) * 1_000_000_000;
    if (normalized.endsWith('M')) return Number.parseFloat(normalized) * 1_000_000;
    return Number.parseFloat(normalized);
  }

  function arrowScore(value: string) {
    if (isUnavailable(value)) return 0;
    return parseTone(value) === 'negative' ? -1 : 1;
  }

  function parseTone(value: string): TerminalTone {
    return value.trim().startsWith('-') || value.includes('▼') ? 'negative' : 'positive';
  }

  function toneClass(tone?: TerminalTone) {
    return tone ? `is-${tone}` : '';
  }

  function chipTone(value: string) {
    const tone = marketMoveTone(value);
    return tone ? (tone === 'negative' ? 'is-down' : 'is-up') : '';
  }

  function normalizeArrow(value: string) {
    if (value === '＝') return value;
    if (isUnavailable(value)) return '—';
    return parseTone(value) === 'negative' ? '▼' : '▲';
  }

  function arrowClass(value: string) {
    if (value === '＝' || isUnavailable(value)) return '';
    return parseTone(value) === 'negative' ? 'is-arrow-down' : 'is-arrow-up';
  }

  function isUnavailable(value: string) {
    return value.trim() === '—';
  }

  function heatmapClass(value: string) {
    const tone = marketMoveTone(value);
    return ['market-terminal__rotation-cell', tone && 'is-' + tone + '-cell'];
  }

  function alignClass(align?: 'left' | 'right' | 'center') {
    if (align === 'right') return 'is-right';
    if (align === 'center') return 'is-center';
    return '';
  }

  function compactSparkline(series: number[], width: number, height: number) {
    const min = Math.min(...series);
    const max = Math.max(...series);

    return series
      .map((value, index) => {
        const x = (index / Math.max(series.length - 1, 1)) * width;
        const y =
          max === min ? height / 2 : height - 1 - ((value - min) / (max - min)) * (height - 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }

  function sparkStrokeClass(value: string) {
    const tone = marketMoveTone(value);
    return tone ? (tone === 'negative' ? 'is-stroke-down' : 'is-stroke-up') : 'is-stroke-neutral';
  }

  function highWidth(value: string) {
    const numeric = Number.parseFloat(value.replace('%', ''));
    const distance = Number.isFinite(numeric) ? Math.abs(numeric) : 0;
    return Math.max(36, Math.min(100, 100 - distance * 1.35));
  }

  const GLOBAL_TICKER_TO_TV_SYMBOL: Record<string, string> = {
    EWA: 'AMEX:EWA',
    EWC: 'AMEX:EWC',
    EWQ: 'AMEX:EWQ',
    EWG: 'AMEX:EWG',
    EWH: 'AMEX:EWH',
    EWI: 'AMEX:EWI',
    EWJ: 'AMEX:EWJ',
    EWN: 'AMEX:EWN',
    EWS: 'AMEX:EWS',
    EWP: 'AMEX:EWP',
    EWL: 'AMEX:EWL',
    EWU: 'AMEX:EWU',
    ARGT: 'AMEX:ARGT',
    EWZ: 'AMEX:EWZ',
    ECH: 'AMEX:ECH',
    MCHI: 'NASDAQ:MCHI',
    INDA: 'BATS:INDA',
    EIDO: 'AMEX:EIDO',
    EWM: 'AMEX:EWM',
    EWW: 'AMEX:EWW',
    EPHE: 'AMEX:EPHE',
    EPOL: 'AMEX:EPOL',
    IMOEX: 'MOEX:IMOEX',
    EZA: 'AMEX:EZA',
    EWY: 'AMEX:EWY',
    EWT: 'AMEX:EWT',
    THD: 'AMEX:THD',
    TUR: 'AMEX:TUR',
    VNM: 'AMEX:VNM',
    EFA: 'AMEX:EFA',
    EEM: 'AMEX:EEM',
    IEMG: 'NASDAQ:IEMG',
    VEA: 'AMEX:VEA',
    VWO: 'AMEX:VWO',
    VIGI: 'NYSEARCA:VIGI',
    AIA: 'NASDAQ:AIA',
  };
  function resolveTradingViewSymbol(marketId: TerminalMarketId, symbol: string, tvSymbol?: string) {
    if (tvSymbol) return tvSymbol;
    const normalized = symbol.trim().toUpperCase();
    if (marketId === 'global') {
      return GLOBAL_TICKER_TO_TV_SYMBOL[normalized] ?? '';
    }
    return '';
  }

  function canOpenTickerChart(symbol: string, tvSymbol?: string) {
    return Boolean(resolveTradingViewSymbol(props.marketId, symbol, tvSymbol));
  }

  const chartModalInTable = ref(false);
  const chartCloseButton = ref<HTMLButtonElement>();
  let chartTrigger: HTMLElement | null = null;

  async function openTickerChart(symbol: string, name: string, tvSymbolOverride?: string) {
    const tvSymbol = resolveTradingViewSymbol(props.marketId, symbol, tvSymbolOverride);
    if (!tvSymbol) return;

    chartModalInTable.value = Boolean(motionPlot.value?.closest('dialog:modal'));
    chartTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    chartModal.value = {
      visible: true,
      loading: true,
      symbol,
      name,
      tvSymbol,
      error: '',
    };

    try {
      await nextTick();
      if (!chartModal.value.visible || chartModal.value.tvSymbol !== tvSymbol) return;
      chartCloseButton.value?.focus({ preventScroll: true });
      disposeTickerChart?.();
      if (!chartContainerRef.value) return;
      disposeTickerChart = mountTickerChart(chartContainerRef.value, tvSymbol, (error) => {
        chartModal.value.loading = false;
        chartModal.value.error = error || '';
      });
    } catch (error) {
      chartModal.value.loading = false;
      chartModal.value.error = error instanceof Error ? error.message : '图表加载失败';
    }
  }

  function closeTickerChart() {
    disposeTickerChart?.();
    disposeTickerChart = undefined;
    chartModal.value.visible = false;
    chartModal.value.loading = false;
    chartModal.value.error = '';
    chartTrigger?.focus({ preventScroll: true });
    chartTrigger = null;

    if (chartContainerRef.value) {
      chartContainerRef.value.innerHTML = '';
    }
  }
  onDeactivated(closeTickerChart);

  onBeforeUnmount(() => {
    ++layoutRequestId;
    disposeTickerChart?.();
  });
  const motionPlot = ref<HTMLElement | SVGElement>();
  const reveal = useChartReveal(motionPlot);
  watchMotion(displayGroups, () => void reveal(), { flush: 'post', deep: true });
</script>

<style scoped src="./researchDetails.css"></style>
<style lang="less" scoped>
  .market-terminal__detail,
  .market-terminal__rotation {
    padding: 12px;
    border: 1px solid rgb(201 213 226 / 72%);
    border-radius: 18px;
    background: linear-gradient(180deg, rgb(255 255 255 / 98%), rgb(243 248 252 / 96%)), #fff;
    box-shadow: 0 14px 28px rgb(15 23 42 / 4%);
  }

  .market-terminal__rotation {
    margin-top: 14px;
  }

  .market-terminal__panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .market-terminal__panel-head--detail {
    justify-content: flex-end;
    margin-bottom: 12px;
  }

  .market-terminal__detail-actions,
  .market-terminal__editor-actions,
  .market-terminal__row-tools {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .market-terminal__toolbar-btn,
  .market-terminal__row-tool {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 6px 12px;
    border: 1px solid rgb(201 213 226 / 82%);
    border-radius: 999px;
    background: rgb(247 251 253 / 96%);
    color: #35586e;
    font-size: 12px;
    font-weight: 700;
  }

  .market-terminal__toolbar-btn.is-danger,
  .market-terminal__row-tool.is-danger {
    color: #14725e;
  }

  .market-terminal__editor-tip {
    margin-bottom: 12px;
    padding: 10px 12px;
    border: 1px solid rgb(201 213 226 / 72%);
    border-radius: 12px;
    background: rgb(244 249 252 / 92%);
    color: #6e8395;
    font-size: 12px;
    line-height: 1.6;
  }

  .market-terminal__editor-card {
    margin-bottom: 12px;
    padding: 12px;
    border: 1px solid rgb(201 213 226 / 72%);
    border-radius: 14px;
    background: rgb(250 252 254 / 94%);
  }

  .market-terminal__editor-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 10px;
  }

  .market-terminal__editor-field {
    display: grid;
    gap: 6px;
  }

  .market-terminal__editor-field--wide {
    grid-column: span 3;
  }

  .market-terminal__editor-field span {
    color: #6e8395;
    font-size: 11px;
    font-weight: 700;
  }

  .market-terminal__editor-field input,
  .market-terminal__editor-field select {
    width: 100%;
    padding: 8px 10px;
    border: 1px solid rgb(201 213 226 / 82%);
    border-radius: 10px;
    background: #fff;
    color: #18313c;
    font-size: 12px;
  }

  .market-terminal__detail {
    min-width: 0;
    max-width: 100%;
  }

  .market-terminal__row-meta {
    display: block;
    margin-top: 4px;
    color: #657b8b;
    font-size: 10px;
    white-space: nowrap;
  }

  .market-terminal__table-shell:focus-visible {
    outline: 2px solid #147d92;
    outline-offset: 2px;
  }

  .market-terminal__table-shell,
  .market-terminal__rotation-heatmap {
    min-width: 0;
    max-width: 100%;
    overflow-x: auto;
  }

  .column-picker {
    display: inline-flex;
    gap: 6px;
    align-items: center;
    color: var(--strategy-text-2);
    font-size: 12px;
    white-space: nowrap;
  }

  .column-picker select {
    padding: 4px 8px;
    border: 1px solid var(--strategy-border);
    border-radius: 4px;
    background: var(--strategy-surface);
    color: var(--strategy-text-1);
  }

  .market-terminal__table-shell {
    max-height: clamp(300px, 64vh, 850px);
    overflow: auto;
    scroll-padding: 48px 0 0 162px;
    border: 1px solid var(--strategy-border, #d9e3ee);
    border-radius: var(--strategy-radius-control, 8px);
    background: var(--strategy-surface, #fff);
  }

  .market-terminal__table {
    width: 100%;
    min-width: 1400px;
    border-collapse: collapse;
    background: var(--strategy-surface, #fff);
    font-size: 12px;
  }

  .market-terminal__table th,
  .market-terminal__table td {
    padding: 10px;
    border-bottom: 1px solid var(--strategy-border, #d9e3ee);
  }

  .market-terminal__table th {
    background: var(--strategy-surface-2, #f7f9fc);
    color: var(--strategy-text-3, #60758f);
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
  }

  .market-terminal__group-row td {
    padding: 10px;
    background: var(--strategy-surface-2, #f7f9fc);
  }

  .market-terminal__table-row:hover > :not(.is-positive-cell, .is-negative-cell) {
    background: var(--strategy-surface-2, #f7f9fc);
  }

  .market-terminal__group-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-start;
    gap: 12px;
  }

  .market-terminal__group-toggle,
  .market-terminal__rotation-button,
  .market-terminal__rotation-sort {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    border: none;
    background: transparent;
  }

  .market-terminal__group-toggle,
  .market-terminal__rotation-button {
    color: #18313c;
    font-size: 13px;
    font-weight: 700;
  }

  .market-terminal__group-count {
    color: #7b8ea0;
    font-size: 11px;
    font-weight: 700;
  }

  .market-terminal__head-sort {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    width: 100%;
    padding: 0;
    border: none;
    background: transparent;
    color: inherit;
    font: inherit;
  }

  .market-terminal__head-sort.is-active,
  .market-terminal__head-sort:hover {
    color: #35586e;
  }

  .market-terminal__rotation-sort {
    justify-content: center;
    width: 100%;
    padding: 6px 10px;
    border: 1px solid rgb(201 213 226 / 70%);
    border-radius: 999px;
    color: #73879a;
    font-size: 11px;
    font-weight: 700;
  }

  .market-terminal__rotation-sort.is-active,
  .market-terminal__rotation-sort:hover {
    border-color: rgb(96 125 159 / 56%);
    background: rgb(236 243 249 / 90%);
    color: #35586e;
  }

  .market-terminal__ticker-button,
  .market-terminal__spark-button {
    padding: 0;
    border: none;
    background: transparent;
  }

  .market-terminal__ticker-button {
    display: block;
    width: 100%;
    text-align: left;
  }

  .market-terminal__name-wrap {
    display: grid;
    gap: 4px;
  }

  .market-terminal__name-wrap strong {
    color: #18313c;
  }

  .market-terminal__name-wrap span {
    display: inline-flex;
    width: fit-content;
    padding: 2px 6px;
    border: 1px solid rgb(201 213 226 / 70%);
    border-radius: 6px;
    color: #73879a;
    font-size: 11px;
    font-weight: 700;
  }

  .market-terminal__row-tools {
    margin-top: 8px;
  }

  .market-terminal__row-tool {
    padding: 2px 8px;
    font-size: 11px;
  }

  .market-terminal__sparkline {
    width: 72px;
    height: 24px;
  }

  .market-terminal__sparkline polyline {
    vector-effect: non-scaling-stroke;
    stroke-width: 1.5;
    stroke-linecap: round;
    fill: none;
    stroke-linejoin: round;
  }

  .market-terminal__high-cell-td {
    padding-right: 12px;
    padding-left: 12px;
  }

  .market-terminal__high-cell {
    display: flex;
    position: relative;
    align-items: center;
    width: 100%;
    min-width: 136px;
    gap: 8px;
  }

  .market-terminal__high-track {
    flex: 1;
    width: 100%;
    min-width: 0;
    height: 4px;
    overflow: hidden;
    border-radius: 999px;
    background: rgb(148 163 184 / 18%);
  }

  .market-terminal__high-cell span {
    flex: 0 0 52px;
    width: 52px;
    text-align: right;
  }

  .market-terminal__high-track i {
    display: block;
    height: 100%;
  }

  .market-chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 60px;
    padding: 4px 8px;
    border: 1px solid transparent;
    border-radius: 8px;
    background: transparent;
    font-weight: 700;
  }

  .global-view-toggle {
    display: flex;
    gap: 4px;
  }

  .global-view-toggle button[aria-pressed='true'] {
    border-color: #8db2e3;
    background: #eaf2ff;
    color: #245da3;
  }

  .market-terminal__table.table-compact {
    min-width: 630px;
  }

  .market-terminal__table thead th {
    position: sticky;
    z-index: 3;
    top: 0;
  }

  .market-terminal__table .market-terminal__name-cell,
  .market-terminal__table thead th:first-child {
    position: sticky;
    left: 0;
    max-width: min(210px, 42vw);
    box-shadow: 1px 0 var(--strategy-border);
  }

  .market-terminal__table .market-terminal__name-cell {
    z-index: 2;
    background: var(--strategy-surface);
  }

  .market-terminal__table thead th:first-child {
    z-index: 4;
  }

  .market-terminal__table--heatmap {
    min-width: 560px;
  }

  .coverage-button,
  .coverage-list {
    color: #805514;
  }

  .coverage-list summary {
    cursor: pointer;
  }

  .coverage-list ul {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 8px;
    margin: 4px 0;
    padding: 0;
    list-style: none;
  }

  .market-terminal__table-row:focus {
    outline: 2px solid #326db3;
    outline-offset: -2px;
  }

  .market-chip.is-up {
    border-color: rgb(223 75 71 / 20%);
    background: rgb(223 75 71 / 12%);
    color: var(--strategy-up, #df4b47);
  }

  .market-chip.is-down {
    border-color: rgb(14 159 120 / 20%);
    background: rgb(14 159 120 / 12%);
    color: var(--strategy-down, #0e9f78);
  }

  .market-terminal__rotation-table {
    width: 100%;
    min-width: 920px;
    margin-top: 12px;
    border-collapse: collapse;
  }

  .market-terminal__rotation-table th,
  .market-terminal__rotation-table td {
    padding: 10px 12px;
    border: 1px solid rgb(201 213 226 / 68%);
    font-size: 12px;
    text-align: center;
  }

  .market-terminal__rotation-name {
    text-align: left !important;
  }

  .market-terminal__rotation-name strong,
  .market-terminal__rotation-name span {
    display: block;
  }

  .market-terminal__rotation-name span {
    margin-top: 4px;
    color: #73879a;
    font-size: 11px;
  }

  .market-terminal__rotation-cell {
    font-weight: 700;
  }

  .market-terminal__rotation-cell.is-positive-cell {
    background: rgb(223 75 71 / 18%);
    color: #a83237;
  }

  .market-terminal__rotation-cell.is-negative-cell {
    background: rgb(14 159 120 / 16%);
    color: #14725e;
  }

  .is-right {
    text-align: right;
  }

  .is-center {
    text-align: center;
  }

  .is-stroke-neutral {
    stroke: #778da3;
  }

  .is-positive,
  .is-stroke-up,
  .is-arrow-up {
    stroke: var(--strategy-up, #df4b47);
    color: var(--strategy-up, #df4b47);
  }

  .is-negative,
  .is-stroke-down,
  .is-arrow-down {
    stroke: var(--strategy-down, #0e9f78);
    color: var(--strategy-down, #0e9f78);
  }

  .market-terminal-chart-modal {
    display: flex;
    position: fixed;
    z-index: 2000;
    align-items: center;
    justify-content: center;
    padding: 24px;
    background: rgb(15 23 42 / 18%);
    inset: 0;
    backdrop-filter: blur(8px);
  }

  .market-terminal-chart-modal__dialog {
    width: min(72vw, calc(100vw - 48px));
    max-width: 1440px;
    min-height: min(78vh, 860px);
    padding: 22px 22px 18px;
    border: 1px solid rgb(201 213 226 / 90%);
    border-radius: 28px;
    background: linear-gradient(180deg, rgb(255 255 255 / 99%), rgb(244 249 252 / 98%)), #fff;
    box-shadow: 0 28px 80px rgb(15 23 42 / 14%);
  }

  .market-terminal-chart-modal__header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 18px;
    margin-bottom: 12px;
  }

  .market-terminal-chart-modal__eyebrow {
    margin: 0 0 6px;
    color: #7b8ea0;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
  }

  .market-terminal-chart-modal__header h3 {
    margin: 0;
    color: #18313c;
    font-size: clamp(24px, 2.2vw, 42px);
    line-height: 1.08;
  }

  .market-terminal-chart-modal__close {
    padding: 10px 16px;
    border: 1px solid rgb(201 213 226 / 90%);
    border-radius: 999px;
    background: rgb(247 251 253 / 98%);
    color: #35586e;
    font-size: 13px;
    font-weight: 700;
  }

  .market-terminal-chart-modal__body {
    position: relative;
    min-height: min(calc(78vh - 140px), 720px);
    overflow: hidden;
    border: 1px solid rgb(201 213 226 / 82%);
    border-radius: 20px;
    background: linear-gradient(180deg, rgb(252 254 255 / 98%), rgb(244 248 251 / 98%));
  }

  .market-terminal-chart-modal__state {
    display: flex;
    position: absolute;
    z-index: 1;
    align-items: center;
    justify-content: center;
    min-height: min(calc(78vh - 140px), 720px);
    padding: 24px;
    background: linear-gradient(180deg, rgb(251 253 255 / 98%), rgb(243 248 252 / 98%));
    color: #73879a;
    font-size: 14px;
    font-weight: 600;
    inset: 0;
  }

  .market-terminal-chart-modal__state.is-error {
    color: #c55a4b;
  }

  .market-terminal-chart-modal__widget {
    height: min(calc(78vh - 140px), 720px);
  }

  .market-terminal-chart-modal__state.is-loading {
    min-height: 0;
    padding: 6px 10px;
    border-radius: 6px;
    font-size: 12px;
    pointer-events: none;
    inset: 8px 8px auto auto;
  }

  :deep(.tradingview-widget-container),
  :deep(.tradingview-widget-container__widget) {
    width: 100%;
    height: 100%;
  }

  @media (max-width: 960px) {
    .market-terminal__editor-grid {
      grid-template-columns: 1fr;
    }

    .market-terminal__editor-field--wide {
      grid-column: span 1;
    }
  }
</style>
