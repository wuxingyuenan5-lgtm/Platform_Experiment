import './macroSeriesChart.less';
import { useResearchViewState } from '../composables/researchWorkspace';
import { useDashboardRefresh } from '../useDashboardRefresh';
import { defineComponent, h, type PropType, ref, shallowRef } from 'vue';

import {
  getCommodityDashboardV1,
  getCryptoDashboardV1,
  getMacroDashboardV1,
  type MacroDashboardSeries,
} from '@/api/hedgeResearch';

import SourceSeriesPlot from './SourceSeriesPlot.vue';
import { curveAtDate, curveDates } from './curveHistory';
import { initialChartYears, macroDisplayLabel } from './macroChartDefaults';
import { unitText, frequencyText, regionalFlowColor } from './sourceSeriesOptions';

const COLORS = ['#165dff', '#0f8b6d', '#c7931a', '#7c3aed', '#dc2626', '#64748b', '#0891b2'];
const controlStyle = {
  border: '1px solid #dbe4ea',
  borderRadius: '7px',
  padding: '5px 10px',
  background: '#fff',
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
    const hidden = useResearchViewState(
      `macro:${props.groupId}:hidden`,
      new Set<string>(props.initiallyHiddenSeriesIds),
    );
    const search = useResearchViewState(`macro:${props.groupId}:search`, '');
    const tableView = useResearchViewState(
      `macro:${props.groupId}:tableView`,
      props.defaultTableView,
    );
    const tablePage = useResearchViewState(`macro:${props.groupId}:tablePage`, 0);
    const series = shallowRef<MacroDashboardSeries[]>([]);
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
        const dashboard = props.loadSeries
          ? undefined
          : await loader(isShfeCurve ? [props.groupId, 'shfeGoldCurveHistory'] : [props.groupId]);
        const group = props.loadSeries
          ? await props.loadSeries()
          : dashboard?.groups[props.groupId] ?? [];
        curveHistory.value = isShfeCurve ? dashboard?.groups.shfeGoldCurveHistory ?? group : [];
        series.value = props.preferredSeriesIds.length
          ? props.preferredSeriesIds
              .map((id) => group.find((item) => item.seriesId === id))
              .filter((item): item is MacroDashboardSeries => Boolean(item))
          : group;
        series.value = series.value.map((item) => ({
          ...item,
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
        const rows = series.value.filter((item) =>
          item.label.toLowerCase().includes(search.value.toLowerCase()),
        );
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
                        '项目',
                        props.groupId === 'treasuryYields' ? '年化收益率' : '数量',
                        '观测日期',
                      ].map((label) =>
                        h('th', { style: { textAlign: 'left', padding: '6px' } }, label),
                      ),
                    ),
                  ]),
                  h(
                    'tbody',
                    rows.map((item) =>
                      h('tr', [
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
                          item.latestValue === null
                            ? '—'
                            : `${Number(item.latestValue).toLocaleString('en-US', {
                                maximumFractionDigits: 8,
                              })} ${unitText(item.unit)}`,
                        ),
                        h(
                          'td',
                          { style: { padding: '6px', whiteSpace: 'nowrap' } },
                          `${item.observationDate ?? '—'}${item.isStale ? ' · 待更新' : ''}`,
                        ),
                      ]),
                    ),
                  ),
                ],
              ),
            ],
          ),
          h(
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

      const controls = h('div', { class: 'chart-legend source-chart-controls' }, [
        slots.controls?.(),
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
                style: {
                  ...controlStyle,
                  color: selectedYears.value === years ? '#165dff' : 'inherit',
                  background: selectedYears.value === years ? '#edf4ff' : '#fff',
                },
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
            style: controlStyle,
          },
          tableView.value ? '查看图表' : '查看数据',
        ),
      ]);
      const isAggregate = (item: MacroDashboardSeries) =>
        props.presentation === 'regional-stack' && item.seriesId.endsWith('_global');
      const colorFor = (item: MacroDashboardSeries, index: number) =>
        (props.groupId === 'cnyUsdt' && item.seriesId === 'cn_usdcnh_choice') ||
        item.seriesId === 'xauusd_daily_close' ||
        (props.groupId === 'fearGreed' && item.seriesId === 'binance_btc_spot')
          ? '#111111'
          : props.presentation === 'regional-stack'
          ? regionalFlowColor(item.seriesId)
          : COLORS[index % COLORS.length];
      const visible = plotted.filter(
        ({ item }) => !isAggregate(item) && !hidden.value.has(item.seriesId),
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
              'aria-pressed': isAggregate(item) ? undefined : !hidden.value.has(item.seriesId),
              disabled: visible.length === 1 && !hidden.value.has(item.seriesId),
              onClick: () => {
                if (isAggregate(item)) return;
                const next = new Set(hidden.value);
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
              h(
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
      const sourceFooter = h(
        'div',
        { class: 'source-series-footer' },
        [
          ...new Map(
            series.value.map((item) => [`${item.source}|${item.sourceUrl}`, item]),
          ).values(),
        ].map((item) =>
          h(
            'a',
            { href: item.sourceUrl || undefined, target: '_blank', rel: 'noopener noreferrer' },
            `来源：${item.source} · ${frequencyText(item.frequency)}${
              item.qualityFlags.includes('upstream_refresh_failed')
                ? ' · 最近采集失败，保留旧值'
                : ''
            }`,
          ),
        ),
      );
      if (tableView.value) {
        const tableSeries = plotted.filter(
          ({ item }) => isAggregate(item) || !hidden.value.has(item.seriesId),
        );
        const allDates = [
          ...new Set(tableSeries.flatMap(({ points }) => points.map((point) => point.date))),
        ]
          .sort()
          .reverse();
        const page = Math.min(tablePage.value, Math.max(0, Math.ceil(allDates.length / 40) - 1));
        const dates = allDates.slice(page * 40, (page + 1) * 40);
        const values = tableSeries.map(
          ({ item }) => new Map(item.observations.map((point) => [point.date, point.value])),
        );
        return h('div', { class: 'local-widget-stack macro-series-chart' }, [
          availability,
          controls,
          legend,
          h('div', { style: { overflow: 'auto', maxHeight: '320px' } }, [
            h('table', { style: { width: '100%', textAlign: 'right', fontSize: '12px' } }, [
              h('caption', `${allDates.length} 个观测日 · — 表示缺失`),
              h('thead', [
                h('tr', [
                  h('th', '日期'),
                  ...tableSeries.map(({ item }) =>
                    h('th', `${item.label} (${unitText(item.unit)})`),
                  ),
                ]),
              ]),
              h(
                'tbody',
                dates.map((date) =>
                  h('tr', [
                    h('td', date),
                    ...values.map((rows) =>
                      h('td', rows.get(date) == null ? '—' : String(rows.get(date))),
                    ),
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
