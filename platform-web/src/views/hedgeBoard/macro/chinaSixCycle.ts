import reference from './china-six-cycle-reference.json';
import snapshot from './china-six-cycle-model.json';

type Cell = string | number | null;
export interface CycleSeries {
  name: string;
  values: Array<number | null>;
  axis?: number;
}

interface NumericCyclePanel {
  type: 'line' | 'bar' | 'phase' | 'stack' | 'pie';
  labels: string[];
  series: CycleSeries[];
  unit: string;
  title?: string;
}

interface TableCyclePanel {
  type: 'table' | 'heat' | 'clock';
  labels: string[];
  rows: Cell[][];
  unit?: string;
  title?: string;
}

export type CyclePanel =
  | NumericCyclePanel
  | TableCyclePanel
  | { type: 'flow'; nodes: [string, string][]; title?: string };

type FigureData = { basis: 'rule' | 'value' | 'read' | 'trace'; panels: CyclePanel[] };
type Strategy = {
  nav: NumericCyclePanel;
  performance: TableCyclePanel;
  stageReturns: NumericCyclePanel;
  weights: NumericCyclePanel | null;
};
type ModelSnapshot = {
  asOf: string;
  creditRange: string[];
  monthly: NumericCyclePanel;
  factorPanels: NumericCyclePanel[];
  policies: TableCyclePanel;
  local: Partial<Record<'asset' | 'style' | 'sector', Strategy>>;
  archive: Partial<Record<'asset' | 'style' | 'sector', Strategy>>;
  var: Record<'1' | '3' | '6', CyclePanel[]>;
  fiscal: Record<'0' | '1' | '2', NumericCyclePanel>;
  probabilities: NumericCyclePanel | null;
  probabilityCoverage?: { first: string; last: string; samples: number; target: string };
};

export const sixCycleModel = snapshot as unknown as ModelSnapshot;

export const sixCycleStages = [
  {
    id: 1,
    name: '信用扩张',
    directions: [1, 1, -1],
    assets: 'A股 50%、黄金 50%',
    style: '成长',
    sectors: 'TMT 50%、消费 50%',
  },
  {
    id: 2,
    name: '经济复苏',
    directions: [1, 1, 1],
    assets: 'A股 100%',
    style: '成长',
    sectors: 'TMT、消费、制造各约 33%',
  },
  {
    id: 3,
    name: '货币退潮',
    directions: [-1, 1, 1],
    assets: 'A股 100%',
    style: '成长',
    sectors: 'TMT、消费、制造各约 33%',
  },
  {
    id: 4,
    name: '信用退潮',
    directions: [-1, -1, 1],
    assets: '债券 100%',
    style: '价值',
    sectors: '周期 50%、金融 50%',
  },
  {
    id: 5,
    name: '经济放缓',
    directions: [-1, -1, -1],
    assets: '债券 50%、黄金 50%',
    style: '价值',
    sectors: '金融 50%、稳定 50%',
  },
  {
    id: 6,
    name: '货币扩张',
    directions: [1, -1, -1],
    assets: '债券 50%、黄金 50%',
    style: '价值',
    sectors: '金融 50%、稳定 50%',
  },
] as const;

export function matchSixCycleStage(money: number, credit: number, growth: number) {
  return sixCycleStages.find(
    ({ directions }) =>
      directions[0] === money && directions[1] === credit && directions[2] === growth,
  );
}

const figureTitles = [
  '通胀不同水平和方向下沪深300未来6个月收益统计',
  '全球流动性与各大类资产走势',
  '我国间接融资占比',
  '财政赤字率分段下7–10年期国债净价收益统计',
  '财政赤字率分段下沪深300收益统计',
  '股债商价格同比序列',
  '普林格资产周期划分结果',
  '货币传导机制',
  '货币、信用与增长的周期轮动',
  '中国经济六周期设计',
  '货币投放与利率传导',
  '各渠道货币数量投放',
  '各指标多空超额统计',
  '货币因子计算流程',
  '货币因子扩散指数',
  '信用指标扩张／收缩状态下万得全A年化收益',
  '信用指标扩张／收缩状态下7–10年期国债净价年化收益',
  '中长期贷款脉冲和信用因子',
  '经济循环代表指标',
  '各增长类指标相关系数矩阵',
  '增长指标上行／下行状态下万得全A年化收益',
  '增长指标上行／下行状态下7–10年期国债净价年化收益',
  'PMI脉冲和增长因子',
  '中国经济六周期划分结果',
  '各阶段平均持续时间',
  '各阶段时间占比',
  '大类资产六周期表现',
  '基于六周期的大类资产配置仓位设计',
  '基于六周期的大类资产配置策略表现',
  '风格指数六周期表现',
  '行业中性大小盘、成长与价值相对风格周期收益',
  '国证大小盘与成长价值四象限指数周期收益',
  '基于六周期的风格指数配置策略表现',
  '消费板块六周期表现',
  '制造板块六周期表现',
  '周期板块六周期表现',
  'TMT板块六周期表现',
  '金融板块六周期表现',
  '稳定板块六周期表现',
  '基于六周期的行业板块配置仓位设计',
  '基于六周期的行业配置策略表现',
  '中国经济六周期配置时钟',
  '风险预算框架下六周期配置策略表现',
  '风险预算策略各阶段资产平均仓位',
  'FOF配置策略分年表现',
  '美国投资时钟划分',
  '美国投资时钟资产表现',
  '各部门杠杆率同比差分',
  '各项债券净融资额及发债规模TTM同比',
  '财政赤字率与广义赤字率',
  '各财政指标扩张／收缩下万得全A收益统计',
  '中、美、日财政赤字率分段下股票收益统计',
  '中、美、日财政赤字率',
  '彭博经济学家一致预期',
  'VAR模型货币、信用与增长因子预测',
  '基于VAR模型的六周期未来推演',
  '资产价格隐含周期概率',
  '中信一级行业六周期表现',
  '各类风格因子六周期表现',
];

const pairedFigures = new Set([
  2, 3, 4, 5, 6, 7, 12, 13, 16, 17, 21, 22, 25, 26, 31, 32, 34, 35, 36, 37, 38, 39, 44, 45, 46, 47,
  48, 49, 50, 51,
]);

export const sixCycleFigures = figureTitles.map((title, index) => {
  const number = index + 1;
  return {
    number,
    title: `图表${number} ${title}`,
    ...(reference as unknown as Record<string, FigureData>)[number],
    wide: !pairedFigures.has(number),
  };
});

export const sixCycleChapters = [
  {
    id: 'design',
    label: '周期设计',
    topics: [
      {
        title: '情景选择',
        figures: [1, 7],
        note: '研报比较通胀、财政刺激与资产隐含状态后，选择沿国内货币传导链观察三类宏观变量。',
      },
      {
        title: '传导机制与六阶段',
        figures: [8, 10],
        note: '央行投放货币，银行派生信用，资金进入实体部门后作用于经济增长。研报以一年期国债利率同比差取负、中长期贷款脉冲和中采PMI脉冲提取周期信号。',
      },
    ],
  },
  {
    id: 'factors',
    label: '因子与划分',
    topics: [
      {
        title: '货币方向因子',
        figures: [11, 15],
        note: '过去90天内，七类政策工具按降息或降准记 +1、收紧记 −1，无变动记 0，同类别只记一次。市场利率用平滑后DR007相对90天前的方向打分，下降记 +1，缺值依次用一周SHIBOR和一个月国债利率。八类分数取平均，得到扩散指数。',
      },
      {
        title: '信用方向因子',
        figures: [16, 18],
        note: '月度中长期贷款先做滚动12个月求和，再做同比得到信贷脉冲。脉冲相对三个月前上升为信用扩张，下降为信用收缩。',
      },
      {
        title: '增长方向因子',
        figures: [19, 23],
        note: '官方制造业、官方非制造业、财新制造业PMI分别做滚动12个月均值及同比。三条脉冲各按相对三个月前的方向记 ±1，合计大于0为上行。信号时点用三项中最晚的公布时间。',
      },
      {
        title: '历史阶段',
        figures: [24, 26],
        note: '三因子方向匹配相应阶段，未匹配时延续上一期阶段。研报样本中完整轮动约3–4年，单一阶段平均约99天。',
      },
    ],
  },
  {
    id: 'allocation',
    label: '多资产配置',
    topics: [
      {
        title: '大类资产',
        figures: [27, 29],
        note: '按阶段对照股票、商品、黄金和债券的历史收益。原报告的回测仓位见图表28，配置时钟见图表42。',
      },
      {
        title: '风格轮动',
        figures: [30, 33],
        note: '前三个阶段使用成长风格，后三个阶段使用价值风格。图表同时比较大小盘与行业中性样本。',
      },
      {
        title: '行业轮动',
        figures: [34, 41],
        note: '按各阶段历史占优行业配置，权重见图表40。配置路径随消费、制造、资源及防御行业的阶段表现变化。',
      },
      {
        title: '配置时钟、风险预算与FOF',
        figures: [42, 45],
        note: '风险预算组合以3%为目标波动率，按月调整。阶段1、阶段2–3、阶段4、阶段5–6的权益配置分别偏成长、制造、周期和红利。FOF版本使用风格或行业FOF、广发7–10年国开债及黄金ETF。',
      },
    ],
  },
  {
    id: 'fiscal',
    label: '财政与时钟停滞',
    topics: [
      {
        title: '时钟停滞与资产表现',
        figures: [46, 47],
        note: '美国投资时钟作为对照，用于观察复苏、过热、滞胀和衰退四种环境下的资产表现。',
      },
      {
        title: '财政脉冲与过渡阶段',
        figures: [48, 53],
        note: '广义财政赤字综合一般公共预算与政府性基金预算收支，以标准化赤字率观察财政力度。阶段7是宽货币、弱信用、弱增长与财政扩张并存的过渡情景。',
      },
    ],
  },
  {
    id: 'forecast',
    label: '周期推演',
    topics: [
      {
        title: '宏观一致预期',
        figures: [54, 54],
        note: '研报以彭博调查的三个月SHIBOR、M2同比和实际GDP同比，分别观察货币、信用与增长方向。',
      },
      {
        title: '向量自回归（VAR）',
        figures: [55, 56],
        note: '用货币方向因子、中长期贷款脉冲和PMI脉冲的联合滞后项预测三条序列，再把预测方向映射为六阶段路径。橙色虚线和黄色区块为报告时点的推演。',
      },
      {
        title: '资产隐含周期概率',
        figures: [57, 57],
        note: '以真实六阶段为标签，以万得全A、国证成长、国证价值、7–10年国债净价、南华商品和黄金的滚动季度收益为特征，使用逻辑回归得到各阶段概率。',
      },
    ],
  },
  {
    id: 'appendix',
    label: '行业与因子明细',
    topics: [
      {
        title: '一级行业与因子表现',
        figures: [58, 59],
        note: '对照六阶段下的中信一级行业收益，以及估值、盈利、动量、反转、杠杆与资金流等因子表现。',
      },
    ],
  },
] as const;
