import type { MacroDashboardObservation, MacroDashboardSeries } from '@/api/hedgeResearch';

export const pmiAxis = {
  min: ({ min }: { min: number }) => Math.floor(Math.min(min, 49.5)),
  max: ({ max }: { max: number }) => Math.ceil(Math.max(max, 50.5)),
};

export const pmiReference = {
  silent: true,
  symbol: 'none' as const,
  lineStyle: { type: 'dashed' as const, color: '#a16a16', width: 1.4 },
  label: {
    position: 'insideEndTop' as const,
    formatter: '荣枯线 50',
    color: '#895711',
    backgroundColor: 'rgba(255, 251, 235, .94)',
    padding: [2, 4],
  },
  data: [{ yAxis: 50 }],
};

const DAY_MS = 86_400_000;

function observationLineData(observations: MacroDashboardObservation[]) {
  const dated = observations.some((point) => point.frequency !== undefined);
  const data: Array<[number, number | null, number?]> = [];
  const continuous = (a?: MacroDashboardObservation, b?: MacroDashboardObservation) =>
    a?.frequency === 'daily' &&
    b?.frequency === 'daily' &&
    a.value != null &&
    b.value != null &&
    Date.parse(b.date) - Date.parse(a.date) === DAY_MS;
  for (const [index, point] of observations.entries()) {
    const previous = observations[index - 1];
    const time = Date.parse(point.date);
    if (dated && previous && !continuous(previous, point)) {
      data.push([(time + Date.parse(previous.date)) / 2, null, 0]);
    }
    const value = point.value == null ? null : Number(point.value);
    const isolated = !continuous(previous, point) && !continuous(point, observations[index + 1]);
    data.push(dated ? [time, value, isolated ? 1 : 0] : [time, value]);
  }
  return { data, dated };
}

export function buildSourceCurveOptions(
  rows: MacroDashboardSeries[],
  color: string,
  unit = '元/克',
) {
  const data = rows.map((item, index) => ({
    label: { position: index === 0 ? 'right' : 'top' },
    value: [
      Date.UTC(2000 + Number(item.label.slice(2, 4)), Number(item.label.slice(4, 6)) - 1, 1),
      Number(item.latestValue),
    ],
    name: item.label,
    original: item.latestValue,
  }));
  return {
    animation: false,
    useUTC: true,
    grid: { left: 12, right: 24, top: 46, bottom: 30, containLabel: true },
    tooltip: {
      trigger: 'item',
      confine: true,
      renderMode: 'richText',
      formatter: (point: { data: { name: string; original: unknown } }) =>
        `${point.data.name}\n${point.data.original} ${unit}`,
    },
    xAxis: {
      type: 'time',
      splitNumber: 5,
      minInterval: 60 * 24 * 60 * 60 * 1000,
      axisLabel: {
        fontSize: 12,
        color: '#627488',
        hideOverlap: true,
        formatter: (value: number) => new Date(value).toISOString().slice(2, 7),
      },
      axisLine: { lineStyle: { color: '#d7e0e9' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      scale: true,
      name: unit,
      splitNumber: 4,
      nameTextStyle: { fontSize: 12, color: '#627488' },
      axisLabel: { fontSize: 12, color: '#627488' },
      splitLine: { lineStyle: { color: '#edf1f5' } },
    },
    series: [
      {
        type: 'line',
        data,
        connectNulls: false,
        smooth: false,
        symbolSize: 7,
        lineStyle: { color, width: 2 },
        itemStyle: { color },
        label: {
          show: true,
          position: 'top',
          fontSize: 12,
          formatter: (point: { dataIndex: number; data: { original: unknown } }) =>
            point.dataIndex === 0 || point.dataIndex === data.length - 1
              ? String(point.data.original)
              : '',
        },
        labelLayout: { hideOverlap: true },
      },
    ],
  };
}

const UNITS: Record<string, string> = {
  price: '价格',
  usd: 'USD',
  thousand_units_saar: '千套（季调年率）',
  units_saar: '套（季调年率）',
  months: '个月',
  jpy_billion_2015: '十亿日元（2015年不变价）',
  basis_points: 'bp',
  thousand_persons: '千人',
  percent: '%',
  percentage_points: '百分点',
  index: '指数',
  addresses: '地址',
  ratio: '倍',
  contracts: '手',
  tonnes: '吨',
  'troy oz': '金衡盎司',
  usd_million: '百万美元',
  cny_100million: '亿元',
  usd_100million: '亿美元',
  hours: '小时',
  fx_rate: '汇率',
  cny_per_unit: '元',
  'USD million': '百万美元',
  usd_billion: '十亿美元',
  usd_trillion: '万亿美元',
  persons: '人',
  'USD billion': '十亿美元',
  'USD tn': '万亿美元',
  'USD/share': '美元/份',
};
export function readableValue(raw: unknown): string {
  if (raw == null || raw === '') return '—';
  const n = Number(raw);
  if (!Number.isFinite(n)) return String(raw);
  if (n !== 0 && Math.abs(n) < 1e-8) return n.toExponential(4);
  return n.toLocaleString('en-US', { maximumFractionDigits: Math.abs(n) < 0.01 ? 8 : 4 });
}
export const unitText = (unit: string) => UNITS[unit] ?? unit;
export const frequencyText = (frequency: string) =>
  ({
    daily: '日度',
    daily_business_day: '交易日',
    daily_weekly_release: '日度（周度发布）',
    daily_last_collected_snapshot: '每日最新快照',
    weekly: '周度',
    monthly: '月度',
    quarterly: '季度',
    hourly: '小时',
    intraday: '日内',
    event: '政策调整',
    disclosure_event: '持仓变动',
  }[frequency] ?? frequency);

export function buildSourceSeriesOptions(
  series: MacroDashboardSeries[],
  colors: string[],
  overrideUnit?: string,
  barSeriesIds: string[] = [],
  rightAxisSeriesIds: string[] = [],
  isPmi = false,
) {
  const axes = new Map<string, MacroDashboardSeries[]>();
  const axisKey = (item: MacroDashboardSeries) =>
    rightAxisSeriesIds.includes(item.seriesId) ? `right:${item.unit}` : item.unit;
  for (const item of series) {
    const key = axisKey(item);
    axes.set(key, [...(axes.get(key) ?? []), item]);
  }
  const axisKeys = [...axes.keys()].sort(
    (a, b) => Number(a.startsWith('right:')) - Number(b.startsWith('right:')),
  );
  return {
    animation: false,
    useUTC: true,
    color: colors,
    grid: {
      left: 12,
      right: 18 + Math.max(0, axisKeys.length - 2) * 65,
      top: 36,
      bottom: 78,
      containLabel: true,
    },
    tooltip: {
      trigger: 'axis',
      confine: true,
      renderMode: 'richText',
      backgroundColor: '#fff',
      borderColor: '#dbe4ec',
      textStyle: { color: '#24384b', fontSize: 12 },
      axisPointer: { type: 'line', lineStyle: { color: '#8496ab', type: 'dashed' } },
      formatter: (input: unknown) => {
        const items = (Array.isArray(input) ? input : [input]) as Array<{
          seriesIndex: number;
          data: [number, number | null];
        }>;
        return items
          .map((p) => {
            const source = series[p.seriesIndex];
            if (!source || !Array.isArray(p.data)) return '';
            const observation = source.observations.find((r) => Date.parse(r.date) === p.data[0]);
            if (!observation && p.data[1] == null) return '';
            const day = observation?.date ?? new Date(p.data[0]).toISOString().slice(0, 10);
            const original = observation?.value;
            const label = source.label.match(/.{1,24}/gu)?.join('\n') ?? source.label;
            const provenance = observation?.source ? `\n${observation.source}` : '';
            return `${day}\n${label}\n${
              original == null || original === '' ? '—' : String(original)
            } ${unitText(source.unit)}${provenance}`;
          })
          .filter(Boolean)
          .join('\n\n');
      },
    },
    xAxis: {
      type: 'time',
      splitNumber: 4,
      boundaryGap: false,
      axisLine: { lineStyle: { color: '#d7e0e9' } },
      axisTick: { show: false },
      axisLabel: { color: '#627488', fontSize: 12, hideOverlap: true },
      splitLine: { show: false },
    },
    yAxis: axisKeys.map((key, index) => ({
      type: 'value',
      name: unitText(axisKeys.length === 1 && overrideUnit ? overrideUnit : axes.get(key)![0].unit),
      position: index === 0 && !key.startsWith('right:') ? 'left' : 'right',
      offset: Math.max(0, index - 1) * 65,
      nameGap: 16,
      nameTextStyle: { color: '#627488', fontSize: 12 },
      ...(isPmi ? pmiAxis : {}),
      scale: !axes.get(key)!.some((item) => barSeriesIds.includes(item.seriesId)),
      splitNumber: 4,
      axisLabel: {
        color: '#627488',
        fontSize: 12,
        hideOverlap: true,
        formatter: (value: number) =>
          new Intl.NumberFormat('en-US', {
            maximumFractionDigits: Math.abs(value) < 0.01 ? 6 : 2,
            notation: Math.abs(value) >= 1000000 ? 'compact' : 'standard',
          }).format(value),
      },
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { show: index === 0, lineStyle: { color: '#edf1f5' } },
    })),
    dataZoom: [
      {
        type: 'slider',
        bottom: 10,
        height: 24,
        start: 0,
        end: 100,
        filterMode: 'filter',
        borderColor: '#dce5ee',
        fillerColor: 'rgba(22,93,255,0.1)',
        backgroundColor: '#f5f8fb',
        handleStyle: { color: '#477bc2' },
        textStyle: { fontSize: 11, color: '#627488' },
        showDetail: true,
      },
    ],
    series: series.map((item, index) => {
      const { data, dated } = observationLineData(item.observations);
      return {
        ...(isPmi && index === 0 ? { markLine: pmiReference } : {}),
        id: item.seriesId,
        name: item.label,
        type: barSeriesIds.includes(item.seriesId) ? 'bar' : 'line',
        step: ['event', 'disclosure_event'].includes(item.frequency) ? 'end' : false,
        barMaxWidth: 24,
        barMinWidth: item.frequency === 'monthly' ? 5 : 1,
        yAxisIndex: axisKeys.indexOf(axisKey(item)),
        data,
        ...(dated ? { encode: { x: 0, y: 1 } } : {}),
        connectNulls: false,
        smooth: false,
        showSymbol: dated || item.observations.filter((r) => r.value != null).length <= 1,
        symbol: 'circle',
        symbolSize: dated ? (value: [number, number | null, number]) => (value[2] ? 5 : 0) : 6,
        lineStyle: {
          width: item.seriesId === 'xauusd_daily_close' ? 2.2 : 1.6,
          color: item.seriesId === 'xauusd_daily_close' ? '#111111' : colors[index],
        },
        itemStyle: {
          color:
            barSeriesIds.includes(item.seriesId) &&
            !['us_nonfarm_change', 'us_adp_change'].includes(item.seriesId)
              ? (point: { value: [number, number | null] }) =>
                  item.seriesId === 'wgc_central_bank_quarterly_purchases'
                    ? '#32aed4'
                    : Number(point.value[1]) > 0
                    ? '#df4b47'
                    : Number(point.value[1]) < 0
                    ? '#0e9f78'
                    : '#778da3'
              : item.seriesId === 'xauusd_daily_close'
              ? '#111111'
              : colors[index],
        },
        emphasis: { focus: 'series' },
      };
    }),
  };
}

export function buildTreasuryComparisonOptions(series: MacroDashboardSeries[], colors: string[]) {
  const base = buildSourceSeriesOptions(series, colors);
  const times = series.flatMap(({ observations }) =>
    observations.map(({ date }) => Date.parse(date)).filter(Number.isFinite),
  );
  const min = times.length ? Math.min(...times) : undefined;
  const max = times.length ? Math.max(...times) : undefined;
  return {
    ...base,
    grid: [
      { left: 54, right: 24, top: 35, height: '44%' },
      { left: 54, right: 24, top: '59%', bottom: 70 },
    ],
    xAxis: [0, 1].map((gridIndex) => ({
      ...base.xAxis,
      gridIndex,
      min,
      max,
      axisLabel: { ...base.xAxis.axisLabel, show: gridIndex === 1 },
    })),
    yAxis: ['收益率（%）', '期限利差（bp）'].map((name, gridIndex) => ({
      ...base.yAxis[0],
      gridIndex,
      name,
      position: 'left',
    })),
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    dataZoom: base.dataZoom.map((zoom) => ({ ...zoom, xAxisIndex: [0, 1] })),
    series: base.series.map((line, index) => {
      const axisIndex = series[index].unit === 'basis_points' ? 1 : 0;
      return { ...line, xAxisIndex: axisIndex, yAxisIndex: axisIndex };
    }),
  };
}

/** Each inventory series retains its own scale while sharing the observation window. */
export function buildIndependentSeriesOptions(
  series: MacroDashboardSeries[],
  colors: string[],
  overrideUnit?: string,
) {
  const base = buildSourceSeriesOptions(series, colors, overrideUnit);
  const times = series
    .flatMap((item) => item.observations.map((row) => Date.parse(row.date)))
    .filter(Number.isFinite);
  const rowHeight = 89 / Math.max(series.length, 1);
  return {
    ...base,
    title: series.map((item, index) => ({
      text: item.label,
      left: 80,
      top: `${2 + index * rowHeight}%`,
      textStyle: { fontSize: 12, fontWeight: 500, color: colors[index] },
    })),
    grid: series.map((_, index) => ({
      left: 12,
      right: 22,
      top: `${8 + index * rowHeight}%`,
      height: `${rowHeight - 9}%`,
      containLabel: true,
    })),
    xAxis: series.map((_, index) => ({
      ...base.xAxis,
      gridIndex: index,
      min: times.length ? Math.min(...times) : undefined,
      max: times.length ? Math.max(...times) : undefined,
    })),
    yAxis: series.map((item, index) => ({
      ...base.yAxis[0],
      gridIndex: index,
      name: unitText(overrideUnit || item.unit),
      nameTextStyle: { color: colors[index], fontSize: 11 },
      axisLabel: { ...base.yAxis[0].axisLabel, color: colors[index] },
      scale: true,
      splitNumber: 3,
    })),
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    dataZoom: base.dataZoom.map((zoom) => ({
      ...zoom,
      xAxisIndex: series.map((_, index) => index),
    })),
    series: base.series.map((item, index) => ({
      ...item,
      xAxisIndex: index,
      yAxisIndex: index,
    })),
  };
}

export function regionalFlowColor(seriesId: string): string {
  if (seriesId === 'xauusd_daily_close') return '#111111';
  const palette: Record<string, string> = {
    global: '#165dff',
    north_america: '#165dff',
    europe: '#0f8b6d',
    asia: '#e6b422',
    other: '#dc2626',
  };
  return (
    Object.entries(palette).find(([region]) => seriesId.endsWith(`_${region}`))?.[1] ?? '#64748b'
  );
}

export function buildRegionalStackOptions(series: MacroDashboardSeries[]) {
  const plotted = series.filter((item) => !item.seriesId.endsWith('_global'));
  const regions = plotted.filter((item) => item.seriesId.startsWith('wgc_etf_'));
  const base = buildSourceSeriesOptions(
    plotted,
    plotted.map((item) => regionalFlowColor(item.seriesId)),
    undefined,
    regions.map((item) => item.seriesId),
  );
  const dates = [
    ...new Set(regions.flatMap((item) => item.observations.map((row) => row.date))),
  ].sort();
  return {
    ...base,
    xAxis: { ...base.xAxis, boundaryGap: ['2%', '2%'] },
    tooltip: { ...base.tooltip, axisPointer: { type: 'shadow' } },
    series: base.series.map((item, index) => {
      if (!plotted[index].seriesId.startsWith('wgc_etf_')) {
        return { ...item, emphasis: { disabled: true, focus: 'none' } };
      }
      const values = new Map(plotted[index].observations.map((row) => [row.date, row.value]));
      return {
        ...item,
        type: 'bar',
        itemStyle: { color: regionalFlowColor(plotted[index].seriesId) },
        stack: 'regional-flow',
        stackStrategy: 'samesign',
        // Keep regional colours stable as the axis tooltip crosses stacked bars.
        emphasis: { disabled: true, focus: 'none' },
        barMaxWidth: 24,
        lineStyle: undefined,
        showSymbol: false,
        data: dates.map((date) => [
          Date.parse(date),
          values.get(date) == null ? null : Number(values.get(date)),
        ]),
      };
    }),
  };
}

export function buildGoldDriversOptions(series: MacroDashboardSeries[], colors: string[]) {
  const base = buildSourceSeriesOptions(series, colors);
  const lowerIds = new Set(['us_treasury_10y', 'us_10y_breakeven', 'us_10y_real_yield']);
  const hasDxy = series.some((s) => s.seriesId === 'dxy');
  const times = series
    .flatMap((s) => s.observations.map((r) => Date.parse(r.date)))
    .filter(Number.isFinite);
  const axis = (name: string, gridIndex: number, position: string, offset = 0) => ({
    ...base.yAxis[0],
    type: 'value',
    name,
    gridIndex,
    position,
    offset,
    scale: true,
    splitLine: { show: position === 'left', lineStyle: { color: '#edf1f5' } },
  });
  return {
    ...base,
    grid: [
      { left: 12, right: hasDxy ? 90 : 18, top: 40, height: '40%', containLabel: true },
      { left: 12, right: hasDxy ? 90 : 18, top: '57%', bottom: 78, containLabel: true },
    ],
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: [0, 1].map((gridIndex) => ({
      ...base.xAxis,
      gridIndex,
      min: times.length ? Math.min(...times) : undefined,
      max: times.length ? Math.max(...times) : undefined,
      axisLabel: { ...base.xAxis.axisLabel, show: gridIndex === 1 },
    })),
    yAxis: [
      {
        ...axis('USD/oz', 0, 'left'),
        type: 'log',
        min: (extent: { min: number }) => extent.min * 0.97,
        max: (extent: { max: number }) => extent.max * 1.03,
        axisLabel: { ...base.yAxis[0]?.axisLabel, showMinLabel: true, showMaxLabel: true },
      },
      axis('利差（百分点）', 0, 'right'),
      { ...axis('DXY', 0, 'right', 65), show: hasDxy },
      axis('%', 1, 'left'),
    ],
    dataZoom: base.dataZoom.map((zoom) => ({ ...zoom, xAxisIndex: [0, 1] })),
    series: base.series.map((item, index) => ({
      ...item,
      xAxisIndex: lowerIds.has(series[index].seriesId) ? 1 : 0,
      yAxisIndex: lowerIds.has(series[index].seriesId)
        ? 3
        : series[index].seriesId === 'dxy'
        ? 2
        : series[index].seriesId === 'us_treasury_30y_10y_spread'
        ? 1
        : 0,
    })),
  };
}
export function buildDistributionOptions(series: MacroDashboardSeries[]) {
  const rows = [...series]
    .filter((s) => s.latestValue != null)
    .sort((a, b) => Number(b.latestValue) - Number(a.latestValue));
  return {
    animation: false,
    grid: { left: 16, right: 16, top: 30, bottom: 90, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true },
    xAxis: {
      type: 'category',
      data: rows.map((s) => s.label),
      axisLabel: { rotate: 40, hideOverlap: true },
    },
    yAxis: { type: 'value', name: unitText(rows[0]?.unit ?? 'tonnes'), scale: false },
    dataZoom: [
      {
        type: 'slider',
        start: 0,
        end: rows.length > 30 ? Math.min(100, (30 / rows.length) * 100) : 100,
        filterMode: 'filter',
      },
    ],
    series: [
      {
        type: 'bar',
        name: '数量',
        data: rows.map((s) => Number(s.latestValue)),
        itemStyle: { color: '#32aed4' },
      },
    ],
  };
}

export function contractUnit(item: MacroDashboardSeries) {
  // BTCUSDT/ETHUSDT spot and sumOpenInterestValue are quoted in the contract's quote asset.
  return /^binance_(btc|eth)_(spot|open_interest)$/.test(item.seriesId) ? 'USDT' : item.unit;
}
export function sharedObservationDay(items: MacroDashboardSeries[]) {
  const first = items[0];
  return items.length > 1 &&
    first.observationDate &&
    items.every(
      (s) =>
        s.observationDate === first.observationDate &&
        s.frequency === first.frequency &&
        s.timezone === first.timezone &&
        !s.isStale &&
        s.latestValue != null,
    )
    ? first.observationDate
    : '';
}
export function buildBinanceOptions(series: MacroDashboardSeries[], colors: string[]) {
  const dates = series
    .flatMap((s) => s.observations.map((r) => Date.parse(r.date)))
    .filter(Number.isFinite);
  const first = Math.min(...dates);
  const last = Math.max(...dates);
  const windowSeries = series.map((item) => {
    const points = new Map(item.observations.map((r) => [r.date, r]));
    const observations = Array.from(
      { length: dates.length ? 1 + (last - first) / 86400000 : 0 },
      (_, i) => {
        const date = new Date(first + 86400000 * i).toISOString().slice(0, 10);
        return points.get(date) ?? { date, value: null };
      },
    );
    return { ...item, unit: contractUnit(item), observations };
  });
  const base = buildSourceSeriesOptions(
    windowSeries,
    colors,
    undefined,
    series.filter((s) => s.seriesId.includes('funding')).map((s) => s.seriesId),
  );
  const gridFor = (id: string) =>
    id.includes('funding') ? 2 : id.includes('open_interest') ? 1 : 0;
  return {
    ...base,
    grid: [
      { left: 16, right: 20, top: 28, height: '32%', containLabel: true },
      { left: 16, right: 20, top: '48%', height: '18%', containLabel: true },
      { left: 16, right: 20, top: '72%', bottom: 80, containLabel: true },
    ],
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: [0, 1, 2].map((gridIndex) => ({
      ...base.xAxis,
      min: dates.length ? Math.min(...dates) : undefined,
      max: dates.length ? Math.max(...dates) : undefined,
      gridIndex,
      axisLabel: { ...base.xAxis.axisLabel, show: gridIndex === 2 },
    })),
    yAxis: [0, 1, 2].map((gridIndex) => ({
      ...base.yAxis[0],
      gridIndex,
      scale: gridIndex !== 2,
      splitNumber: 3,
      name: ['价格 · USDT', '未平仓量 · USDT', '资金费率 · %'][gridIndex],
    })),
    dataZoom: base.dataZoom.map((z) => ({ ...z, xAxisIndex: [0, 1, 2] })),
    series: base.series.map((item, i) => ({
      ...item,
      xAxisIndex: gridFor(series[i].seriesId),
      yAxisIndex: gridFor(series[i].seriesId),
      lineStyle: {
        ...item.lineStyle,
        color: gridFor(series[i].seriesId) === 0 ? '#111111' : colors[i],
      },
    })),
  };
}

export function buildStablecoinOptions(series: MacroDashboardSeries[], colors: string[]) {
  const dates = [...new Set(series.flatMap((s) => s.observations.map((r) => r.date)))].sort();
  const aligned = series.map((s) => {
    const values = new Map(s.observations.map((r) => [r.date, r.value]));
    return { ...s, observations: dates.map((date) => ({ date, value: values.get(date) ?? null })) };
  });
  const base = buildSourceSeriesOptions(aligned, colors);
  return {
    ...base,
    series: base.series.map((s) => ({
      ...s,
      stack: 'market-cap',
      areaStyle: { opacity: 0.5 },
      showSymbol: false,
    })),
  };
}
