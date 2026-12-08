import type { EChartsOption, LineSeriesOption } from 'echarts';
import model from '../assets/huatai-timing.json';

type Numeric = number | null;
type Row = string[];
type Series = { dates: string[]; series: Array<{ name: string; values: Numeric[] }> };
type Performance = {
  name: string;
  annual: Numeric;
  volatility: Numeric;
  drawdown: Numeric;
  sharpe: Numeric;
  calmar: Numeric;
  ytd: Numeric;
  week: Numeric;
};
interface Figure {
  number: number;
  title: string;
  note?: string;
  table?: { headings: Row; rows: Row[] };
  option?: EChartsOption;
  layout?: 'flow' | 'macro' | 'allocation';
  half?: boolean;
}

export const asOf = model.asOf;

const percent = (value: Numeric | undefined) =>
  value == null ? '—' : (value * 100).toFixed(2) + '%';
const fixed = (value: Numeric | undefined, digits = 2) =>
  value == null ? '—' : value.toFixed(digits);
const sign = (value: Numeric) => (value == null ? '—' : value > 0 ? '+1' : value < 0 ? '−1' : '0');

function lines(
  data: Series,
  options: { crowd?: number; color?: string[]; relative?: boolean } = {},
): EChartsOption {
  const crowd = options.crowd;
  const series = options.relative
    ? [
        ...data.series,
        {
          name: '净值比',
          values: data.series[0].values.map((value, index) => {
            const baseline = data.series[1].values[index];
            return value != null && baseline ? value / baseline : null;
          }),
        },
      ]
    : data.series;
  return {
    animation: false,
    color: options.color ?? ['#a82d32', '#315e88', '#b57a39'],
    legend: { top: 2, textStyle: { fontSize: 11 }, type: 'scroll' },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (value) =>
        typeof value === 'number' ? (crowd == null ? value.toFixed(3) : percent(value)) : '—',
    },
    grid: { top: 35, bottom: 66, left: 53, right: options.relative ? 52 : 16 },
    xAxis: {
      type: 'category',
      data: data.dates,
      boundaryGap: false,
      axisLabel: { hideOverlap: true, fontSize: 10 },
    },
    yAxis: options.relative
      ? [
          { type: 'value', scale: true, name: '净值', nameTextStyle: { fontSize: 10 } },
          {
            type: 'value',
            scale: true,
            name: '比值',
            splitLine: { show: false },
            nameTextStyle: { fontSize: 10 },
          },
        ]
      : {
          type: 'value',
          scale: crowd == null,
          min: crowd == null ? undefined : 0,
          max: crowd == null ? undefined : 1,
          axisLabel: {
            formatter: (v: number) => (crowd == null ? v.toFixed(2) : Math.round(v * 100) + '%'),
          },
        },
    dataZoom: [
      { type: 'inside', zoomOnMouseWheel: 'ctrl', moveOnMouseMove: true },
      { type: 'slider', height: 19, bottom: 12, showDetail: false },
    ],
    series: series
      .map<LineSeriesOption>((line, i) => ({
        type: 'line',
        name: line.name,
        yAxisIndex: options.relative && i === 2 ? 1 : 0,
        data: line.values.map((value) => value ?? '-'),
        showSymbol: false,
        lineStyle: { width: 1.8, type: options.relative && i === 2 ? 'dashed' : 'solid' },
        areaStyle: crowd == null ? undefined : { opacity: 0.24 },
      }))
      .concat(
        crowd == null
          ? []
          : [
              {
                type: 'line',
                name: (crowd * 100).toFixed(0) + '%阈值',
                yAxisIndex: 0,
                data: data.dates.map(() => crowd),
                showSymbol: false,
                lineStyle: { width: 1.2, type: 'dashed' },
                areaStyle: undefined,
              },
            ],
      ),
  };
}

function table(number: number, title: string, headings: Row, rows: Row[], note?: string): Figure {
  return { number, title, table: { headings, rows }, note };
}

function curve(
  number: number,
  title: string,
  data: Series,
  options?: Parameters<typeof lines>[1],
  note?: string,
): Figure {
  return { number, title, option: lines(data, options), note };
}

function metrics(
  number: number,
  title: string,
  series: Series & { performance: Performance[] },
  note?: string,
): Figure {
  const names = [
    '区间 / 策略',
    '年化收益',
    '年化波动',
    '最大回撤',
    '夏普比率',
    'Calmar比率',
    'YTD',
    '近一周',
  ];
  const period = series.dates[0] + ' 至 ' + series.dates.at(-1);
  return table(
    number,
    title,
    names,
    series.performance.map((row) => [
      row.name,
      percent(row.annual),
      percent(row.volatility),
      percent(row.drawdown),
      fixed(row.sharpe),
      fixed(row.calmar),
      percent(row.ytd),
      percent(row.week),
    ]),
    period + (note ? ' · ' + note : ''),
  );
}

function scores(number: number, title: string, result: Series): Figure {
  const headers = ['日期', '万得全A', ...result.series.map((index) => index.name)];
  const rows = result.dates.map((date, i) => [
    date,
    '—',
    ...result.series.map((s) => fixed(s.values[i])),
  ]);
  rows.push([
    '当期维度覆盖',
    '—',
    ...result.series.map(
      (s) => model.timing.coverage[s.name as keyof typeof model.timing.coverage] + '/12',
    ),
  ]);
  return table(number, title, headers, rows);
}

const inputs = [
  ['市盈率／股息率相对10年国债收益率', '同一指数'],
  ['上证50ETF期权偏度', '历史长度不足'],
  ['成交量、成交额与持仓沽购比', '无完整输入'],
  ['股指期货前20席位多空持仓', '无完整输入'],
  ['ETF期权持仓沽购比', '无完整输入'],
  ['全市场融资买入额', '全市场共用'],
  ['全市场资金净流入', '全市场共用'],
  ['布林带、20日价格偏离', '同一指数'],
  ['20/60日换手偏离', '沪深总换手'],
  ['涨停股占比、60日换手波动', '沪深市场'],
  ['20日ADX、20日新高频率', '用指数新高代替个股广度'],
  ['上证50ETF近月平值隐波', '代理跨行权价隐波'],
];
const inputRows = model.timing.dimensions.map((dimension, i) => [
  dimension.group,
  dimension.name,
  ...inputs[i],
]);
const dividend = model.dividend.votes;
const size = model.size.votes;

export const allocation = model.etf.view;
export const quadrants = model.etf.quadrants;

export const sections: Array<{ id: string; title: string; summary: string; figures: Figure[] }> = [
  {
    id: 'market',
    title: 'A股多维打分模型',
    summary:
      'A等权合成当日可用维度。B在追高、抄底、追空、逃顶路径内，按滚动表现选用可用维度的前2/3。万得全A缺原序列，净值以中证全指为标的。',
    figures: [
      table(
        1,
        'A股多维打分体系指标概览',
        ['大类维度', '子维度', '平台输入', '覆盖口径'],
        inputRows,
      ),
      scores(2, 'A模型近两周打分结果', model.timing.a),
      scores(3, 'B模型近两周打分结果', model.timing.b),
      curve(4, 'A股多维打分模型净值走势', model.timing.curve, {
        color: ['#252934', '#c5874e', '#a82d32'],
      }),
      metrics(5, 'A股多维打分模型区间业绩', model.timing.curve, '收盘信号于T+2生效 · 未计交易成本'),
    ],
  },
  {
    id: 'dividend',
    title: '红利风格择时',
    summary:
      '中证红利相对中证全指的动量与10Y−1Y国债利差按45组均线投票。银行间质押回购成交量缺历史，按可用两项合成。',
    figures: [
      curve(6, '红利风格择时模型净值曲线', model.dividend.curve),
      metrics(7, '红利风格择时模型区间业绩', model.dividend.curve, '未计交易成本'),
      table(
        8,
        '红利风格择时模型近10日信号',
        ['日期', '相对动量', '期限利差', '回购成交量', '模型方向'],
        dividend.dates.map((date, i) => {
          const direction = dividend.series[3].values[i];
          return [
            date,
            ...dividend.series.slice(0, 3).map((s) => sign(s.values[i])),
            direction == null ? '—' : direction > 0 ? '中证红利' : '中证全指',
          ];
        }),
      ),
    ],
  },
  {
    id: 'size',
    title: '大小盘风格择时',
    summary:
      '中证2000代理万得微盘股。使用六组期限的动量差与成交额比估计拥挤，近20日触发阈值时，以较短均线判断方向。',
    figures: [
      {
        ...curve(
          9,
          '大盘风格拥挤度（低于10%触发）',
          { dates: model.size.crowding.dates, series: [model.size.crowding.series[0]] },
          { crowd: 0.1, color: ['#a82d32', '#a57c5d'] },
        ),
        half: true,
      },
      {
        ...curve(
          10,
          '小盘风格拥挤度（高于90%触发）',
          { dates: model.size.crowding.dates, series: [model.size.crowding.series[1]] },
          { crowd: 0.9, color: ['#315e88', '#a57c5d'] },
        ),
        half: true,
      },
      curve(11, '大小盘风格择时模型净值曲线', model.size.curve),
      metrics(12, '大小盘风格择时模型区间业绩', model.size.curve, '未计交易成本'),
      table(
        13,
        '大小盘风格择时模型近10日信号',
        ['日期', '模型运行的拥挤区间', '趋势模型观点'],
        size.dates.map((date, i) => {
          const regime = size.series[0].values[i];
          const direction = size.series[1].values[i];
          return [
            date,
            regime == null ? '—' : regime > 0 ? '高拥挤' : '低拥挤',
            direction == null ? '—' : direction > 0 ? '小盘' : direction < 0 ? '大盘' : '均衡',
          ];
        }),
      ),
    ],
  },
  {
    id: 'industry',
    title: '行业轮动模型',
    summary:
      '在' +
      model.industry.universe +
      '个申万一级行业上，按季度用IC、IC胜率和NDCG筛选因子，每周选择综合得分前五等权。',
    figures: [
      curve(14, '行业轮动模型净值曲线', model.industry.curve, { relative: true }),
      metrics(15, '行业轮动模型区间业绩', model.industry.curve, '未计交易成本'),
      table(
        16,
        '行业轮动模型最近8周选择',
        ['信号日', '第1名', '第2名', '第3名', '第4名', '第5名'],
        model.industry.holdings.map((row) => [row.date, ...row.names]),
      ),
      { number: 17, title: '多目标因子筛选步骤', layout: 'flow' },
      table(
        18,
        '因子输入',
        ['输入', '观测', '应用'],
        [
          ['行业收盘', '申万行业周线', '动量、波动、相对价格'],
          ['行业成交额份额', '行业周度成交额占比', '活跃度、量价共振'],
          ['行业市净率', '上一可用月末估值随周度价格变化推算', '低估值、估值与价格回归'],
        ],
      ),
      table(
        19,
        '最新一期入选因子及权重',
        ['因子', '方向', '|IC|', 'IC胜率', 'NDCG@5', '权重'],
        model.industry.factors.map((row) => [
          row.name,
          row.direction > 0 ? '正向' : '反向',
          fixed(row.ic, 3),
          percent(row.win),
          fixed(row.ndcg, 3),
          percent(row.weight),
        ]),
      ),
    ],
  },
  {
    id: 'etf',
    title: '多资产ETF组合',
    summary:
      '月末用可得的PMI、CPI相对前三月均值识别宏观状态，结合资产动量风险预算与攻守组合分配ETF权重。',
    figures: [
      { number: 20, title: '宏观风险预算的资产类别', layout: 'macro', half: true },
      { number: 21, title: '宏观风险预算的ETF配置', layout: 'allocation', half: true },
      curve(22, '多资产ETF组合净值曲线', model.etf.curve),
      metrics(23, '多资产ETF组合区间业绩', model.etf.curve, '模拟组合按买卖金额各计1‰'),
    ],
  },
];
