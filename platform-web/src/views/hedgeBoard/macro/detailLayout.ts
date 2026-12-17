import type { LocalWidgetKey } from '../nativeData/dashboardClean';

type ChartView = [key: LocalWidgetKey, label: string];

export interface DetailChartGroup {
  title: string;
  views: ChartView[];
}

interface DetailLayout {
  primary: Array<LocalWidgetKey | DetailChartGroup>;
  secondaryGroups?: DetailChartGroup[];
  showAllIndicators?: boolean;
}

const detailLayouts: Record<string, DetailLayout> = {
  'macro-growth:us': {
    primary: [
      'macro-economic-pulse',
      {
        title: '美国就业',
        views: [
          ['macro-us-unemployment', '失业率'],
          ['macro-us-employment', '非农与ADP'],
          ['macro-us-claims', '失业金申领'],
          ['macro-us-job-openings', '职位空缺'],
        ],
      },
      {
        title: '美国经济活动',
        views: [
          ['macro-growth-production', 'GDP与工业生产'],
          ['macro-us-pmi', 'ISM PMI'],
          ['macro-gdp-now', 'GDPNow'],
        ],
      },
      {
        title: '美国 CPI 与 PCE 通胀',
        views: [
          ['macro-actual-inflation', '同比'],
          ['macro-actual-inflation-momentum', '季调环比'],
          ['macro-inflation-nowcast', 'Nowcast'],
          ['macro-market-inflation', '市场隐含'],
          ['macro-inflation-expectations', '消费者调查'],
        ],
      },
      {
        title: '美国消费',
        views: [
          ['macro-us-consumption', '实际消费水平'],
          ['macro-us-real-retail', '实际核心零售水平'],
        ],
      },
    ],
  },
  'macro-growth:cn': {
    showAllIndicators: true,
    primary: [
      {
        title: '中国经济活动与消费',
        views: [
          ['macro-cn-growth', 'GDP与工业生产'],
          ['macro-cn-retail', '社会消费品零售'],
          ['macro-cn-pmi', '景气调查'],
        ],
      },
      {
        title: '中国 CPI 与 PPI',
        views: [
          ['macro-cn-inflation', '总览'],
          ['macro-cn-price-details', 'CPI 分项'],
          ['macro-cn-ppi-details', 'PPI 分项'],
        ],
      },
      {
        title: '中国就业',
        views: [
          ['macro-cn-labor', '中国城镇就业'],
          ['macro-cn-youth-labor', '中国分年龄就业'],
        ],
      },
      {
        title: '中国投资与房地产',
        views: [
          ['macro-cn-investment', '投资结构'],
          ['macro-cn-property', '房地产周期'],
        ],
      },
    ],
  },
  'macro-growth:other': {
    primary: [
      {
        title: '主要经济体 PMI',
        views: [
          ['macro-global-manufacturing-pmi', '制造业'],
          ['macro-global-services-pmi', '服务业'],
        ],
      },
      {
        title: '海外增长与就业',
        views: [
          ['macro-europe-growth', '欧元区'],
          ['macro-japan-growth', '日本'],
        ],
      },
      'macro-bdi',
      {
        title: '海外通胀',
        views: [
          ['macro-europe-inflation', '欧元区'],
          ['macro-japan-inflation', '日本'],
        ],
      },
    ],
  },
  'macro-risk-appetite:volatility': {
    showAllIndicators: true,
    primary: [
      {
        title: '波动率',
        views: [
          ['macro-vix', 'VIX'],
          ['macro-move', 'MOVE'],
          ['macro-vxeem', 'VXEEM'],
        ],
      },
      {
        title: '信用市场',
        views: [
          ['macro-risk-ig-oas', '投资级 OAS'],
          ['macro-risk-hy-oas', '高收益 OAS'],
          ['macro-risk-credit-ratio', 'HYG / LQD'],
        ],
      },
      {
        title: '美国金融状况',
        views: [
          ['macro-financial-stress', '圣路易斯联储金融压力指数'],
          ['macro-nfci', 'NFCI 总指数'],
          ['macro-nfci-details', 'NFCI 分项'],
        ],
      },
    ],
  },
  'macro-fx:': {
    primary: [
      {
        title: '美元指数与主要汇率',
        views: [
          ['macro-dxy', 'DXY · 美元指数'],
          ['macro-major-fx', 'EUR/USD、GBP/USD、AUD/USD'],
          ['macro-yen-fx', 'USD/JPY'],
        ],
      },
      'macro-rmb-fx',
      'macro-jp10y',
      {
        title: '欧洲国债收益率与利差',
        views: [
          ['macro-europe-yields', '10年收益率'],
          ['macro-europe-spreads', '相对德国利差'],
        ],
      },
      {
        title: '跨币种融资',
        views: [
          ['macro-cross-currency-basis', '跨币种基差'],
          ['macro-fx-swap-points', 'FX Swap 点'],
        ],
      },
    ],
  },
};

export function getMacroDetailLayout(sectionId: string, region: string) {
  return detailLayouts[`${sectionId}:${region}`];
}
