import './macroSeriesChart.less';
import { groupChartSources } from '@/utils/chartSources';
import { useResearchViewState } from '../composables/researchWorkspace';
import { useDashboardRefresh } from '../useDashboardRefresh';
import { defineAsyncComponent, defineComponent, h, type PropType, ref, shallowRef } from 'vue';

import {
  getCommodityDashboardV1,
  getCryptoDashboardV1,
  getMacroDashboardV1,
  type MacroDashboardSeries,
} from '@/api/hedgeResearch';

import SourceSeriesPlot from './SourceSeriesPlot.vue';
import { curveAtDate, curveDates } from './curveHistory';
import { initialChartYears, macroDisplayLabel } from './macroChartDefaults';
import { exportResearch } from '../exportResearch';
import {
  contractUnit,
  sharedObservationDay,
  readableValue,
  unitText,
  frequencyText,
  regionalFlowColor,
} from './sourceSeriesOptions';

const SeriesExplorer = defineAsyncComponent(
  () => import('@/views/dashboard/workspace/SeriesExplorer.vue'),
);
const COLORS = ['#165dff', '#0f8b6d', '#c7931a', '#7c3aed', '#dc2626', '#64748b', '#0891b2'];
const controlStyle = {
  border: '1px solid var(--edge, #dbe4ea)',
  borderRadius: '7px',
  padding: '5px 10px',
  background: 'var(--paper, #fff)',
  color: 'var(--body, #344655)',
  fontSize: '12px',
  lineHeight: '18px',
  cursor: 'pointer',
};

interface ChartPoint {
  date: string;
  time: number;
  value: number | null;
}

function seriesPoints(series: MacroDashboardSeries, years: number): ChartPoint[] {
  const cutoff = years === 0 ? -Infinity : Date.now() - years * 366 * 24 * 60 * 60 * 1000;
  return series.observations
    .map((item) => ({
      date: item.date,
      time: Date.parse(item.date),
      value: item.value === null ? null : Number(item.value),
    }))
    .filter(
      (item) =>
        Number.isFinite(item.time) &&
        (item.value === null || Number.isFinite(item.value)) &&
        item.time >= cutoff,
    );
}

export default defineComponent({
  name: 'MacroSeriesChart',
  props: {
    groupId: { type: String, required: true },
    loadSeries: Function as PropType<() => Promise<MacroDashboardSeries[]>>,
    initiallyHiddenSeriesIds: { type: Array as PropType<string[]>, default: () => [] },
    initiallyVisibleSeriesIds: Array as PropType<string[]>,
    barSeriesIds: { type: Array as PropType<string[]>, default: () => [] },
    rightAxisSeriesIds: { type: Array as PropType<string[]>, default: () => [] },
    presentation: {
      type: String as PropType<
        | 'time'
        | 'distribution'
        | 'curve'
        | 'regional-stack'
        | 'gold-drivers'
        | 'treasury-comparison'
      >,
      default: 'time',
    },
    defaultTableView: { type: Boolean, default: false },
    years: { type: Number, default: 5 },
    rangeOptions: Array as PropType<number[]>,
    unitLabel: { type: String, default: '' },
    independentAxes: { type: Boolean, default: false },
    curveValueLabel: { type: String, default: '结算价' },
    preferredSeriesIds: { type: Array as PropType<string[]>, default: () => [] },
    dataDomain: { type: String as PropType<'macro' | 'commodity' | 'crypto'>, default: 'macro' },
  },
  setup(props, { slots }) {
    const selectedYears = useResearchViewState(
      `macro:${props.groupId}:selectedYears`,
      initialChartYears(props.groupId, props.dataDomain, props.presentation),
    );
    const hidden = useResearchViewState<Set<string> | null>(`macro:${props.groupId}:hidden`, null);
    const showUnreported = ref(false);
    const search = useResearchViewState(`macro:${props.groupId}:search`, '');
    const tableView = useResearchViewState(
      `macro:${props.groupId}:tableView`,
      props.defaultTableView,
    );
    const tablePage = useResearchViewState(`macro:${props.groupId}:tablePage`, 0);
    const series = shallowRef<MacroDashboardSeries[]>([]);
    const exploring = ref(false);
    const treasuryChanges = shallowRef<MacroDashboardSeries[]>([]);
    const treasuryCosts = shallowRef<MacroDashboardSeries[]>([]);
    const treasuryHoldingsHistory = shallowRef<MacroDashboardSeries[]>([]);
    const expandedTreasury = ref<string>();
    const curveHistory = shallowRef<MacroDashboardSeries[]>([]);
    const selectedCurveDate = useResearchViewState(`macro:${props.groupId}:selectedCurveDate`, '');
    const status = ref<'loading' | 'ready' | 'error'>('loading');

    useDashboardRefresh(async () => {
      try {
        const loader =
          props.dataDomain === 'commodity'
            ? getCommodityDashboardV1
            : props.dataDomain === 'crypto'
            ? getCryptoDashboardV1
            : getMacroDashboardV1;
        const isShfeCurve = props.groupId === 'shfeGoldCurve';
        const groups = [props.groupId];
        const treasuryDetails =
          props.groupId === 'treasuries'
            ? ['treasuryChanges', 'treasuryCosts']
            : props.groupId === 'ethReserves'
            ? ['ethReserveChanges', 'ethReserveCosts']
            : [];
        groups.push(...treasuryDetails);
        if (isShfeCurve) groups.push('shfeGoldCurveHistory');
        if (props.groupId === 'treasuries') groups.push('treasuryHoldingsHistory');
        const dashboard = props.loadSeries ? undefined : await loader(groups);
        const group = props.loadSeries
          ? await props.loadSeries()
          : dashboard?.groups[props.groupId] ?? [];
        curveHistory.value = isShfeCurve ? dashboard?.groups.shfeGoldCurveHistory ?? group : [];
        treasuryChanges.value = dashboard?.groups[treasuryDetails[0]] ?? [];
        treasuryCosts.value = dashboard?.groups[treasuryDetails[1]] ?? [];
        treasuryHoldingsHistory.value = dashboard?.groups.treasuryHoldingsHistory ?? [];
        series.value = props.preferredSeriesIds.length
          ? props.preferredSeriesIds
              .map((id) => group.find((item) => item.seriesId === id))
              .filter((item): item is MacroDashboardSeries => Boolean(item))
          : group;
        series.value = series.value.map((item) => ({
          ...item,
          unit: contractUnit(item),
          label: macroDisplayLabel(props.groupId, item.seriesId, item.label),
        }));
        if (props.presentation === 'regional-stack') {
          series.value = series.value.map((item) => ({
            ...item,
            label: item.label
              .replace(/\s*·\s*黄金\s*ETF\s*资金流\s*$/i, '')
              .replace('（区域合计）', '(区域合计)'),
          }));
        }
        if (props.groupId === 'majorFx' || props.groupId === 'rmbFx') {
          const unit = props.groupId === 'majorFx' ? '美元/单位外币' : '人民币/美元';
          series.value = series.value.map((item) => ({ ...item, unit }));
        }
        status.value = series.value.length ? 'ready' : 'error';
      } catch (error) {
        console.warn('[hedgeBoard] dashboard group unavailable', props.groupId, error);
        status.value = 'error';
      }
    });

    return () => {
      if (status.value === 'loading') return h('div', { class: 'local-empty' }, '正在加载数据…');
      if (status.value === 'error') return h('div', { class: 'local-empty' }, '该组数据暂不可用。');
      const flags = series.value.flatMap((item) => item.qualityFlags || []);
      const availabilityText =
        props.dataDomain !== 'crypto'
          ? ''
          : flags.includes('source_discontinued')
          ? '来源已停止更新，保留历史快照。'
          : flags.includes('upstream_refresh_failed')
          ? '最近采集未成功，保留最后有效数据；数据日期见各序列。'
          : series.value.some((item) => item.isStale)
          ? '当前数据已超过更新时限，保留最后有效数据。'
          : '';
      const availability = availabilityText
        ? h(
            'p',
            {
              role: 'status',
              class: 'source-availability',
              style: {
                padding: '8px 12px',
                margin: '0',
                fontSize: '12px',
                color: '#8b641d',
                background: '#fff8e8',
              },
            },
            availabilityText,
          )
        : null;
      if (props.presentation === 'curve') {
        const latestDate = series.value[0]?.observationDate ?? '';
        const dates = curveDates(curveHistory.value, latestDate);
        const selectedDate = dates.includes(selectedCurveDate.value)
          ? selectedCurveDate.value
          : latestDate;
        const rows = dates.length
          ? curveAtDate(curveHistory.value, series.value, selectedDate, latestDate)
          : series.value;
        const values = rows.map((item) =>
          item.latestValue === null ? NaN : Number(item.latestValue),
        );
        const complete =
          values.every((value) => Number.isFinite(value)) &&
          values.length >= 2 &&
          rows.every((row) => /^AU\d{4}$/.test(row.label));
        return h('div', { class: 'local-widget-stack macro-series-chart' }, [
          availability,
          h(
            'div',
            { class: 'chart-legend' },
            `${selectedDate} · 上期所${props.curveValueLabel} · ${props.unitLabel || '元/克'}${
              selectedDate === latestDate && rows.some((item) => item.isStale) ? ' · 待更新' : ''
            }`,
          ),
          complete
            ? h(SourceSeriesPlot, {
                stateKey: props.groupId,
                mode: 'curve',
                series: rows,
                colors: [props.unitLabel === '%' ? '#a14fba' : '#1689a4'],
                unitLabel: props.unitLabel || '元/克',
              })
            : h('div', { class: 'local-empty' }, '该日期的期限结构数据不完整。'),
          dates.length
            ? h('div', { class: 'curve-history', style: { display: 'grid', gap: '6px' } }, [
                h('label', { style: { fontSize: '12px', color: '#627488' } }, [
                  `观测日期：${selectedDate}`,
                  h('input', {
                    type: 'range',
                    min: 0,
                    max: dates.length - 1,
                    step: 1,
                    value: dates.indexOf(selectedDate),
                    disabled: dates.length < 2,
                    'aria-label': '沪金期限结构观测日期',
                    'aria-valuetext': selectedDate,
                    style: { display: 'block', width: '100%' },
                    onInput: (event: Event) => {
                      selectedCurveDate.value =
                        dates[Number((event.target as HTMLInputElement).value)];
                    },
                  }),
                ]),
                h(
                  'div',
                  {
                    style: {
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontSize: '11px',
                      color: '#627488',
                    },
                  },
                  [h('span', dates[0]), h('span', dates[dates.length - 1])],
                ),
              ])
            : null,
          h('details', [
            h('summary', { style: { cursor: 'pointer', fontSize: '12px' } }, '查看合约数据'),
            h('table', { style: { width: '100%', fontSize: '12px', textAlign: 'left' } }, [
              h('thead', [
                h(
                  'tr',
                  [
                    '合约',
                    `${props.curveValueLabel}（${props.unitLabel || '元/克'}）`,
                    '交易日',
                  ].map((label) => h('th', label)),
                ),
              ]),
              h(
                'tbody',
                rows.map((item) =>
                  h('tr', [
                    h('td', item.label),
                    h('td', String(item.latestValue)),
                    h('td', item.observationDate ?? '—'),
                  ]),
                ),
              ),
            ]),
          ]),
        ]);
      }
      if (
        props.presentation === 'distribution' &&
        (tableView.value || !['wgcPurchases', 'wgcReserves'].includes(props.groupId))
      ) {
        const isTreasury = ['treasuries', 'ethReserves'].includes(props.groupId);
        const asset = props.groupId === 'ethReserves' ? 'ETH' : 'BTC';
        const isGold = ['wgcReserves', 'wgcPurchases'].includes(props.groupId);
        const matches = series.value.filter((item) =>
          item.label.toLowerCase().includes(search.value.toLowerCase()),
        );
        const hasValue = (item: MacroDashboardSeries) =>
          item.latestValue != null &&
          item.latestValue !== '' &&
          Number.isFinite(Number(item.latestValue));
        const omitted = isGold ? matches.filter((item) => !hasValue(item)).length : 0;
        const rows = !omitted || showUnreported.value ? matches : matches.filter(hasValue);
        const changes = new Map(treasuryChanges.value.map((item) => [item.seriesId, item]));
        const costs = new Map(treasuryCosts.value.map((item) => [item.seriesId, item]));
        const balances = new Map(
          treasuryHoldingsHistory.value.map((item) => [item.seriesId, item]),
        );
        const cellStyle = { padding: '6px', whiteSpace: 'nowrap' };
        const formatAmount = (
          value: MacroDashboardSeries['latestValue'],
          unit: string,
          signed = false,
        ) =>
          value == null
            ? '—'
            : `${Number(value).toLocaleString('en-US', {
                maximumFractionDigits: 8,
                signDisplay: signed ? 'exceptZero' : 'auto',
              })} ${unitText(unit)}`;
        const formatChange = (value: MacroDashboardSeries['latestValue']) =>
          formatAmount(value, asset, true);
        const formatCost = (value: MacroDashboardSeries['latestValue']) =>
          value == null
            ? '—'
            : Number(value).toLocaleString('en-US', {
                style: 'currency',
                currency: 'USD',
              });
        const relatedLink = (label: string, href?: string | null, title?: string) =>
          href
            ? h('a', { href, title, target: '_blank', rel: 'noopener noreferrer' }, label)
            : label;
        if (props.groupId === 'wgcReserves' || props.groupId === 'wgcPurchases') {
          const quantity = (item: MacroDashboardSeries) =>
            item.latestValue === null || !Number.isFinite(Number(item.latestValue))
              ? -Infinity
              : Number(item.latestValue);
          rows.sort((a, b) => quantity(b) - quantity(a));
        }
        const maxValue = Math.max(1, ...series.value.map((item) => Number(item.latestValue ?? 0)));
        return h('div', { class: 'local-widget-stack macro-series-chart' }, [
          availability,
          h('div', { class: 'chart-legend source-chart-controls' }, [
            slots.controls?.(),
            h(
              'span',
              `${rows.length} / ${series.value.length} 项 · ${series.value[0]?.source ?? ''}`,
            ),
            h('input', {
              value: search.value,
              placeholder: '筛选项目',
              'aria-label': '筛选项目',
              style: { ...controlStyle, cursor: 'text', minWidth: '160px' },
              onInput: (event: Event) => {
                search.value = (event.target as HTMLInputElement).value;
              },
            }),
            omitted
              ? h(
                  'button',
                  {
                    type: 'button',
                    style: controlStyle,
                    'aria-pressed': showUnreported.value,
                    onClick: () => {
                      showUnreported.value = !showUnreported.value;
                    },
                  },
                  (showUnreported.value ? '收起' : '展开') + omitted + ' 项无值记录',
                )
              : null,
            ['wgcReserves', 'wgcPurchases'].includes(props.groupId)
              ? h(
                  'button',
                  {
                    type: 'button',
                    style: controlStyle,
                    onClick: () => {
                      tableView.value = false;
                    },
                  },
                  '查看图表',
                )
              : null,
          ]),
          h(
            'div',
            { class: 'distribution-scroll', style: { maxHeight: '330px', overflow: 'auto' } },
            [
              h(
                'table',
                { style: { width: '100%', borderCollapse: 'collapse', fontSize: '12px' } },
                [
                  h('thead', [
                    h(
                      'tr',
                      [
                        isTreasury ? '公司' : '项目',
                        isTreasury
                          ? `${asset} 持仓`
                          : props.groupId === 'treasuryYields'
                          ? '年化收益率'
                          : '数量',
                        ...(isTreasury ? ['平均成本', '最新增持／减持', '披露日期'] : []),
                        isTreasury ? '持仓日期' : '观测日期',
                      ].map((label) =>
                        h('th', { style: { textAlign: 'left', padding: '6px' } }, label),
                      ),
                    ),
                  ]),
                  h(
                    'tbody',
                    rows.flatMap((item) => {
                      const change = changes.get(item.seriesId + '_change');
                      const balance = balances.get(item.seriesId + '_history');
                      const cost = costs.get(item.seriesId + '_cost');
                      const canExpand =
                        isTreasury &&
                        Boolean(
                          balance?.observations.length ||
                            item.observations.some(({ date }) => date !== item.observationDate) ||
                            change?.observations.some(
                              ({ date }) => date !== change.observationDate,
                            ),
                        );
                      const expanded = expandedTreasury.value === item.seriesId;
                      const summary = h('tr', { key: item.seriesId }, [
                        h(
                          'td',
                          {
                            style: {
                              padding: '6px',
                              background: `linear-gradient(to right, ${
                                Number(item.latestValue) < 0 ? '#dc262615' : '#165dff15'
                              } ${Math.min(
                                100,
                                (100 * Math.abs(Number(item.latestValue ?? 0))) / maxValue,
                              )}%, transparent 0)`,
                            },
                          },
                          [
                            canExpand
                              ? h(
                                  'button',
                                  {
                                    class: 'treasury-history-toggle',
                                    type: 'button',
                                    'aria-label': `${expanded ? '收起' : '展开'} ${
                                      item.label
                                    } 历史`,
                                    'aria-expanded': expanded,
                                    onClick: () => {
                                      expandedTreasury.value = expanded ? undefined : item.seriesId;
                                    },
                                  },
                                  expanded ? '▾' : '▸',
                                )
                              : isTreasury
                              ? h('span', {
                                  class: 'treasury-history-toggle',
                                  'aria-hidden': 'true',
                                })
                              : null,
                            h(
                              'a',
                              {
                                href: item.sourceUrl || undefined,
                                target: '_blank',
                                rel: 'noopener noreferrer',
                              },
                              item.label,
                            ),
                          ],
                        ),
                        h(
                          'td',
                          {
                            style: { padding: '6px', whiteSpace: 'nowrap' },
                            title: String(item.latestValue ?? '—'),
                          },
                          formatAmount(item.latestValue, item.unit),
                        ),
                        ...(isTreasury
                          ? [
                              h('td', { style: cellStyle }, formatCost(cost?.latestValue)),
                              h(
                                'td',
                                { style: { padding: '6px', whiteSpace: 'nowrap' } },
                                formatChange(change?.latestValue ?? null),
                              ),
                              h(
                                'td',
                                { style: { padding: '6px', whiteSpace: 'nowrap' } },
                                change?.sourceUrl
                                  ? h(
                                      'a',
                                      {
                                        href: change.sourceUrl,
                                        target: '_blank',
                                        rel: 'noopener noreferrer',
                                      },
                                      change.observationDate ?? '—',
                                    )
                                  : change?.observationDate ?? '—',
                              ),
                            ]
                          : []),
                        h(
                          'td',
                          { style: { padding: '6px', whiteSpace: 'nowrap' } },
                          `${item.observationDate ?? '—'}${item.isStale ? ' · 待更新' : ''}`,
                        ),
                      ]);
                      if (!canExpand || !expanded) return [summary];

                      const historicalBalances = new Map(
                        [balance, item].flatMap(
                          (source) =>
                            source?.observations.map(
                              ({ date, value }) => [date, { value, source }] as const,
                            ) ?? [],
                        ),
                      );
                      const historicalChanges = new Map(
                        change?.observations.map(({ date, value }) => [date, value]),
                      );
                      const historicalCosts = new Map(
                        cost?.observations.map(({ date, value }) => [date, value]),
                      );
                      const dates = [
                        ...new Set([...historicalBalances.keys(), ...historicalChanges.keys()]),
                      ]
                        .filter((date) => date !== item.observationDate)
                        .sort((a, b) => b.localeCompare(a));
                      return [
                        summary,
                        ...dates.map((date) => {
                          const holding = historicalBalances.get(date);
                          const movement = historicalChanges.get(date);
                          return h(
                            'tr',
                            { class: 'treasury-history-row', key: `${item.seriesId}:${date}` },
                            [
                              h('td', { style: { ...cellStyle, paddingLeft: '28px' } }, item.label),
                              h(
                                'td',
                                { style: cellStyle },
                                formatAmount(holding?.value, item.unit),
                              ),
                              h('td', { style: cellStyle }, formatCost(historicalCosts.get(date))),
                              h('td', { style: cellStyle }, formatChange(movement)),
                              h(
                                'td',
                                { style: cellStyle },
                                historicalChanges.has(date)
                                  ? relatedLink(
                                      date,
                                      change?.observationDate === date
                                        ? change.sourceUrl
                                        : undefined,
                                    )
                                  : '—',
                              ),
                              h(
                                'td',
                                { style: cellStyle },
                                holding
                                  ? relatedLink(
                                      date,
                                      holding.source.sourceUrl,
                                      holding.source.source,
                                    )
                                  : '—',
                              ),
                            ],
                          );
                        }),
                      ];
                    }),
                  ),
                ],
              ),
            ],
          ),
          isTreasury
            ? null
            : h(
                'small',
                { style: { color: '#64748b' } },
                series.value.some((item) =>
                  item.qualityFlags.includes('addresses_not_people_or_entities'),
                )
                  ? '每周 UTXO 地址快照，按来源余额区间统计；地址不等于持币人数或独立实体。'
                  : series.value.some((item) =>
                      item.qualityFlags.includes('observation_date_is_collection_date'),
                    )
                  ? '日期为本次采集日期，各企业披露时间可能不同；仅覆盖来源列出的企业。'
                  : series.value.some((item) =>
                      item.qualityFlags.includes('source_updated_date_not_uniform_holdings_date'),
                    )
                  ? '日期为来源最后更新日期，各机构披露与核验方式不同；过期数据保留待更新提示。'
                  : props.groupId === 'wgcReserves'
                  ? 'WGC 最新公开季度截面；各国申报存在时滞，— 表示源站尚无数值。国家记录不等于全球储备总量。'
                  : ['wgcPurchases', 'treasuryYields'].includes(props.groupId)
                  ? ''
                  : '按 UTXO 最后移动时价格分桶，不等同于投资者实际买入成本。',
              ),
        ]);
      }
      const plotted = series.value.map((item) => ({
        item,
        points: seriesPoints(item, selectedYears.value),
      }));
      const allPoints = plotted
        .flatMap((item) => item.points)
        .filter((point): point is ChartPoint & { value: number } => point.value !== null);

      const sharedDay = props.groupId === 'cnyUsdt' ? '' : sharedObservationDay(series.value);
      const controls = h('div', { class: 'chart-legend source-chart-controls' }, [
        slots.controls?.(),
        sharedDay ? h('small', '共同观测日 · ' + sharedDay) : null,
        ...(
          props.rangeOptions ??
          (props.dataDomain === 'macro' ? [0.25, 1, 3, 5, 10, 0] : [0.25, 1, 3, 0])
        )
          .filter((years) => props.dataDomain === 'macro' || years === 3 || years <= props.years)
          .map((years) =>
            h(
              'button',
              {
                type: 'button',
                'aria-pressed': selectedYears.value === years,
                onClick: () => {
                  selectedYears.value = years;
                  tablePage.value = 0;
                },
              },
              years === 0 ? '全部' : years === 0.25 ? '3个月' : `${years}年`,
            ),
          ),
        h(
          'button',
          {
            type: 'button',
            'aria-pressed': tableView.value,
            onClick: () => {
              tableView.value = !tableView.value;
            },
          },
          tableView.value ? '查看图表' : '查看数据',
        ),
      ]);
      const isAggregate = (item: MacroDashboardSeries) =>
        props.presentation === 'regional-stack' && item.seriesId.endsWith('_global');
      const colorFor = (item: MacroDashboardSeries, index: number) => {
        if (props.groupId === 'cnyUsdt') {
          return item.seriesId === 'usdcnh' ? '#111111' : '#165dff';
        }
        return ['xauusd_daily_close', 'tardis_deribit_btc_index', 'flowmonkey_ibit_close'].includes(
          item.seriesId,
        ) ||
          (['fearGreed', 'etfPremium', 'deribitOptions'].includes(props.groupId) &&
            item.seriesId === 'binance_btc_spot')
          ? '#111111'
          : props.presentation === 'regional-stack'
          ? regionalFlowColor(item.seriesId)
          : COLORS[index % COLORS.length];
      };
      const initialVisible = props.initiallyVisibleSeriesIds;
      const hiddenSeries =
        hidden.value ??
        new Set(
          initialVisible && plotted.some(({ item }) => initialVisible.includes(item.seriesId))
            ? plotted.map(({ item }) => item.seriesId).filter((id) => !initialVisible.includes(id))
            : props.initiallyHiddenSeriesIds,
        );
      const visible = plotted.filter(
        ({ item }) => !isAggregate(item) && !hiddenSeries.has(item.seriesId),
      );
      const format = (value: number) =>
        new Intl.NumberFormat('en-US', {
          maximumFractionDigits:
            props.groupId === 'stablecoinComposition' ? 2 : Math.abs(value) < 0.01 ? 8 : 4,
          notation: props.groupId === 'stablecoinComposition' ? 'compact' : 'standard',
        }).format(value);

      const legend = h(
        'div',
        { class: 'source-series-summary' },
        plotted.map(({ item }, index) =>
          h(
            isAggregate(item) ? 'div' : 'button',
            {
              key: item.seriesId,
              type: 'button',
              class: 'source-series-legend',
              'aria-pressed': isAggregate(item) ? undefined : !hiddenSeries.has(item.seriesId),
              disabled: visible.length === 1 && !hiddenSeries.has(item.seriesId),
              onClick: () => {
                if (isAggregate(item)) return;
                const next = new Set(hiddenSeries);
                next.has(item.seriesId) ? next.delete(item.seriesId) : next.add(item.seriesId);
                hidden.value = next;
              },
            },
            [
              h('i', { style: { backgroundColor: colorFor(item, index) } }),
              h('span', { class: 'source-series-summary__name' }, item.label),
              h(
                'strong',
                {},
                `${item.latestValue == null ? '—' : format(Number(item.latestValue))} ${unitText(
                  item.unit,
                )}`,
              ),
              sharedDay && props.groupId !== 'cnyUsdt'
                ? null
                : h(
                    'small',
                    {},
                    `${item.observationDate ?? '—'}${
                      props.groupId === 'cnyUsdt' &&
                      item.seriesId.startsWith('okx_') &&
                      item.retrievedAt
                        ? ' · 采集 ' +
                          new Date(item.retrievedAt).toLocaleString('zh-CN', {
                            timeZone: 'Asia/Shanghai',
                            month: '2-digit',
                            day: '2-digit',
                            hour: '2-digit',
                            minute: '2-digit',
                            hour12: false,
                          })
                        : ''
                    }${item.isStale ? ' · 数据待更新' : ''}`,
                  ),
            ],
          ),
        ),
      );
      const sourceLinks = groupChartSources(series.value).map(({ key, name, url, items }) => {
        const frequencies = [...new Set(items.map((item) => frequencyText(item.frequency)))];
        const showFrequency = props.groupId !== 'fedHawkDove' && props.groupId !== 'fedBalance';
        const failed = items.filter((item) =>
          item.qualityFlags.includes('upstream_refresh_failed'),
        ).length;
        const failureText = failed
          ? failed < items.length
            ? ' · 部分序列最近采集失败，保留旧值'
            : ' · 最近采集失败，保留旧值'
          : '';
        const label =
          '来源：' +
          (key === 'fred' ? 'FRED' : name) +
          (showFrequency ? ' · ' + frequencies.join(' / ') : '') +
          failureText;
        return url
          ? h('a', { key, href: url, target: '_blank', rel: 'noopener noreferrer' }, label)
          : h('span', { key }, label);
      });
      const sourceFooter = h('div', { class: 'source-series-footer' }, [
        ...sourceLinks,
        !props.loadSeries && series.value.length
          ? h(
              'button',
              {
                type: 'button',
                style: controlStyle,
                onClick: () => {
                  exploring.value = true;
                },
              },
              '数据详情与对比',
            )
          : null,
        exploring.value
          ? h(SeriesExplorer, {
              domain: props.dataDomain,
              keys: series.value.map((s) => s.seriesId),
              onClose: () => {
                exploring.value = false;
              },
            })
          : null,
      ]);
      if (tableView.value) {
        const tableSeries = plotted.filter(
          ({ item }) => isAggregate(item) || !hiddenSeries.has(item.seriesId),
        );
        const datedSeries =
          props.groupId === 'deribitOptions'
            ? plotted.filter(({ item }) => item.seriesId.startsWith('deribit_'))
            : tableSeries;
        const allDates = [
          ...new Set(datedSeries.flatMap(({ points }) => points.map((point) => point.date))),
        ]
          .sort()
          .reverse();
        const page = Math.min(tablePage.value, Math.max(0, Math.ceil(allDates.length / 40) - 1));
        const dates = allDates.slice(page * 40, (page + 1) * 40);
        const values = tableSeries.map(
          ({ item }) => new Map(item.observations.map((point) => [point.date, point.value])),
        );
        const sources = new Map(
          datedSeries.flatMap(({ item }) =>
            item.observations.flatMap(({ date, source }) =>
              source ? [[date, source] as const] : [],
            ),
          ),
        );
        return h('div', { class: 'local-widget-stack macro-series-chart' }, [
          availability,
          controls,
          legend,
          h(
            'button',
            {
              type: 'button',
              style: controlStyle,
              disabled: !allDates.length,
              onClick: () => {
                const byDay = tableSeries.map(
                  ({ item }) => new Map(item.observations.map((r) => [r.date, r])),
                );
                exportResearch(props.groupId, [
                  [
                    '观测日',
                    ...tableSeries.flatMap(({ item }) => [
                      item.label + ' (' + unitText(item.unit) + ')',
                      item.label + ' 来源',
                    ]),
                  ],
                  ...allDates.map((day) => [
                    day,
                    ...byDay.flatMap((points, i) => {
                      const point = points.get(day);
                      return [point?.value, point?.source ?? tableSeries[i].item.source];
                    }),
                  ]),
                ]);
              },
            },
            '导出当前区间（全部页）',
          ),
          h('div', { style: { overflow: 'auto', maxHeight: '320px' } }, [
            h('table', { style: { width: '100%', textAlign: 'right', fontSize: '12px' } }, [
              h('caption', `${allDates.length} 个观测日 · — 表示缺失`),
              h('thead', [
                h('tr', [
                  h('th', '日期'),
                  ...tableSeries.map(({ item }) =>
                    h('th', `${item.label} (${unitText(item.unit)})`),
                  ),
                  sources.size ? h('th', '期权数据来源') : null,
                ]),
              ]),
              h(
                'tbody',
                dates.map((date) =>
                  h('tr', [
                    h('td', date),
                    ...values.map((rows) =>
                      h(
                        'td',
                        { title: String(rows.get(date) ?? '—') },
                        readableValue(rows.get(date)),
                      ),
                    ),
                    sources.size ? h('td', sources.get(date) ?? '—') : null,
                  ]),
                ),
              ),
            ]),
          ]),
          h('div', { class: 'source-table-pages' }, [
            h(
              'button',
              {
                type: 'button',
                style: controlStyle,
                disabled: page === 0,
                onClick: () => {
                  tablePage.value = page - 1;
                },
              },
              '上一页',
            ),
            h('span', `${allDates.length ? page + 1 : 0} / ${Math.ceil(allDates.length / 40)}`),
            h(
              'button',
              {
                type: 'button',
                style: controlStyle,
                disabled: (page + 1) * 40 >= allDates.length,
                onClick: () => {
                  tablePage.value = page + 1;
                },
              },
              '下一页',
            ),
          ]),
          sourceFooter,
        ]);
      }
      return h('div', { class: 'local-widget-stack macro-series-chart' }, [
        availability,
        controls,
        legend,
        allPoints.length
          ? h(SourceSeriesPlot, {
              stateKey: props.groupId,
              syncTime: props.dataDomain === 'crypto',
              compactTimeAxis: [
                'stablecoinComposition',
                'stablecoins',
                'cnyUsdt',
                'goldOpenInterest',
              ].includes(props.groupId),
              series: visible.map(({ item, points }) => {
                const dates = new Set(points.map((point) => point.date));
                return {
                  ...item,
                  observations: item.observations.filter((row) => dates.has(row.date)),
                };
              }),
              barSeriesIds: ['wgcPurchases', 'wgcReserves'].includes(props.groupId)
                ? visible.map(({ item }) => item.seriesId)
                : props.barSeriesIds,
              colors: visible.map(({ item }) => colorFor(item, series.value.indexOf(item))),
              mode:
                props.presentation === 'distribution'
                  ? 'distribution'
                  : props.groupId.startsWith('binanceCombined')
                  ? 'binance'
                  : props.groupId === 'stablecoinComposition'
                  ? 'stablecoins'
                  : props.presentation === 'gold-drivers'
                  ? 'gold-drivers'
                  : props.presentation === 'regional-stack'
                  ? 'regional-stack'
                  : props.presentation === 'treasury-comparison'
                  ? 'treasury-comparison'
                  : 'time',
              unitLabel: props.unitLabel,
              independentAxes: props.independentAxes,
              rightAxisSeriesIds: props.rightAxisSeriesIds,
            })
          : h('div', { class: 'local-empty' }, '当前窗口没有观测，可切换其他范围。'),
        sourceFooter,
      ]);
    };
  },
});
