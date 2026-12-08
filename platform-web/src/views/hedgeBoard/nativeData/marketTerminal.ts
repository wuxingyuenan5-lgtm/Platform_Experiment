import {
  marketDetailCatalog,
  type CatalogMarketId,
  type CatalogGroup,
} from './marketDetailCatalog';

export type TerminalMarketId = 'macro' | 'us' | 'global' | 'aShare' | 'gold' | 'crypto';

export type TerminalTone = 'positive' | 'negative' | 'neutral' | 'accent';

export interface OverviewCard {
  id: string;
  category?: string;
  symbol: string;
  label: string;
  change: string;
  price?: string;
  spark: number[];
  tone?: TerminalTone;
}

export interface BreadthCard {
  id: string;
  title: string;
  value: string;
  tag: string;
  delta: string;
}

export interface VolatilityCard {
  id: string;
  title: string;
  value: string;
  badge: string;
  badgeTone?: TerminalTone;
  description: string;
  ranges: string;
}

export interface TerminalTableColumn {
  key: string;
  label: string;
  align?: 'left' | 'right' | 'center';
}

export interface TerminalTableRow {
  observationDate?: string;
  frequency?: string;
  asOf?: string;
  source?: string;
  sourceUrl?: string;
  dataStatus?: string;
  qualityFlags?: string[];
  currency?: string;
  priceKind?: string;
  id: string;
  name: string;
  symbol: string;
  tvSymbol?: string;
  spark: number[];
  price: string;
  d1: string;
  ytd: string;
  qtd: string;
  w1: string;
  m1: string;
  y1: string;
  high: string;
  d10: string;
  d20: string;
  d50: string;
  d200: string;
  x2050: string;
  x50200: string;
}

export interface TerminalTableGroup {
  label: string;
  rows: TerminalTableRow[];
}

export interface RotationListItem {
  id: string;
  symbol: string;
  label: string;
}

export interface RotationSection {
  id: string;
  title: string;
  items: RotationListItem[];
}

export interface RotationHeatmapRow {
  id: string;
  symbol: string;
  label: string;
  d1: string;
  w1: string;
  m1: string;
  ytd: string;
  y1: string;
  observationDate?: string;
  source?: string;
  sourceUrl?: string;
  dataStatus?: string;
}

export interface MarketTerminalPageConfig {
  id: TerminalMarketId;
  label: string;
  headline?: string;
  summary?: string;
  note?: string;
  updatedAt: string;
  overviewChip?: string;
  overviewCards?: OverviewCard[];
  moverCards?: OverviewCard[];
  breadthSubtitle?: string;
  breadthCards?: BreadthCard[];
  volatilityCards?: VolatilityCard[];
  detailColumns: TerminalTableColumn[];
  detailGroups: TerminalTableGroup[];
  detailViewButtons?: string[];
  rotationButtonLabel?: string;
  rotationList?: RotationListItem[];
  rotationSections?: RotationSection[];
  rotationHeatmap?: RotationHeatmapRow[];
}

const detailColumns: TerminalTableColumn[] = [
  { key: 'name', label: '名称 / 代码' },
  { key: 'spark', label: '90日', align: 'center' },
  { key: 'price', label: '最新观测', align: 'right' },
  { key: 'd1', label: '1D', align: 'center' },
  { key: 'ytd', label: 'YTD', align: 'center' },
  { key: 'qtd', label: 'QTD', align: 'center' },
  { key: 'w1', label: '1周', align: 'center' },
  { key: 'm1', label: '1月', align: 'center' },
  { key: 'y1', label: '1年', align: 'center' },
  { key: 'high', label: '距52周高', align: 'center' },
  { key: 'd10', label: '10日均线', align: 'center' },
  { key: 'd20', label: '20日均线', align: 'center' },
  { key: 'd50', label: '50日均线', align: 'center' },
  { key: 'd200', label: '200日均线', align: 'center' },
  { key: 'x2050', label: '20/50均线', align: 'center' },
];

function row(
  id: string,
  name: string,
  symbol: string,
  price: string,
  d1: string,
  ytd: string,
  qtd: string,
  w1: string,
  m1: string,
  y1: string,
  high: string,
  spark: number[],
  arrows: Partial<Pick<TerminalTableRow, 'd10' | 'd20' | 'd50' | 'd200' | 'x2050' | 'x50200'>> = {},
  extras: Partial<Pick<TerminalTableRow, 'tvSymbol'>> = {},
): TerminalTableRow {
  const signal = (value: string | undefined, span: number, fallback: '▲' | '▼') => {
    if (value && value !== '?') return value;
    const anchorIndex = Math.max(0, spark.length - 1 - span);
    return spark.at(-1)! >= spark[anchorIndex] ? '▲' : '▼';
  };

  return {
    id,
    name,
    symbol,
    price,
    d1,
    ytd,
    qtd,
    w1,
    m1,
    y1,
    high,
    spark,
    tvSymbol: extras.tvSymbol,
    d10: signal(arrows.d10, 1, '▼'),
    d20: signal(arrows.d20, 3, '▼'),
    d50: signal(arrows.d50, 6, '▲'),
    d200: signal(arrows.d200, 10, '▲'),
    x2050: signal(arrows.x2050, 16, '▲'),
    x50200: signal(arrows.x50200, 23, '▲'),
  };
}

function overview(
  id: string,
  symbol: string,
  label: string,
  change: string,
  spark: number[],
  tone?: TerminalTone,
  price?: string,
  category?: string,
): OverviewCard {
  return { id, symbol, label, change, spark, tone, price, category };
}

function buildCatalogDetailGroups(marketId: CatalogMarketId): TerminalTableGroup[] {
  return marketDetailCatalog[marketId].map((group) => ({
    label: group.label,
    rows: group.rows.map((item) => buildCatalogRow(item)),
  }));
}

function buildCatalogRow(item: CatalogGroup['rows'][number]): TerminalTableRow {
  return {
    id: item.id,
    name: item.name,
    symbol: item.symbol,
    tvSymbol: item.tvSymbol,
    price: '—',
    d1: '—',
    ytd: '—',
    qtd: '—',
    w1: '—',
    m1: '—',
    y1: '—',
    high: '—',
    spark: [],
    d10: '—',
    d20: '—',
    d50: '—',
    d200: '—',
    x2050: '—',
    x50200: '—',
  };
}

const usOverviewCards: OverviewCard[] = [
  overview(
    'spy',
    'SPY',
    '标普 500',
    '-1.45%',
    [
      13, 14, 11, 8, 13, 13, 16, 12, 11, 9, 6, 6, 4, 3, 1, 4, 2, 14, 13, 15, 21, 14, 11, 4, 6, 12,
      9, 10, 16,
    ],
    'negative',
  ),
  overview(
    'qqq',
    'QQQ',
    '纳斯达克',
    '-3.29%',
    [
      14, 16, 13, 11, 15, 16, 18, 14, 13, 12, 8, 8, 6, 5, 2, 1, 3, 15, 11, 14, 21, 12, 10, 2, 7, 10,
      3, 4, 14,
    ],
    'negative',
  ),
  overview(
    'iwm',
    'IWM',
    '罗素 2000',
    '-0.96%',
    [
      11, 13, 13, 11, 17, 19, 21, 15, 13, 11, 7, 7, 6, 7, 8, 6, 9, 6, 14, 12, 11, 14, 7, 5, 4, 6, 8,
      1, 3,
    ],
    'negative',
  ),
  overview('dji', 'DJI', '道琼斯工业指数', '—', [], 'neutral'),
];

const usMoverCards: OverviewCard[] = [
  overview(
    'us-soxx',
    'SOXX',
    '半导体',
    '-7.88%',
    [
      16, 18, 16, 16, 19, 21, 20, 17, 17, 15, 11, 12, 11, 11, 11, 7, 5, 7, 15, 11, 12, 15, 9, 8, 4,
      9, 8, 3, 7,
    ],
    'negative',
    '$603.39',
    '行业',
  ),
  overview('us-gdx', 'GDX', '黄金矿业', '—', [], 'neutral', undefined, '行业'),
  overview('us-xlv', 'XLV', '医疗保健', '—', [], 'neutral', undefined, '板块'),
  overview('us-xlf', 'XLF', '金融', '—', [], 'neutral', undefined, '板块'),
];

const usBreadthCards: BreadthCard[] = [
  { id: 'us-b20', title: '20日参与度', value: '53.7%', tag: '适中', delta: '▲2.98' },
  { id: 'us-b50', title: '50日参与度', value: '58.8%', tag: '适中', delta: '▲4.77' },
  { id: 'us-b200', title: '200日参与度', value: '60.6%', tag: '适中', delta: '▲3.38' },
];

const usVolatilityCards: VolatilityCard[] = [
  {
    id: 'vix',
    title: 'VIX',
    value: '19.5',
    badge: '波动常见',
    badgeTone: 'neutral',
    description: '未来 30 天指数整体波动预期',
    ranges: '区间: <12 偏低 · 12-20 常见 · 20-30 紧张 · 30+ 偏极端',
  },
  {
    id: 'dspx',
    title: 'DSPX',
    value: '42.1',
    badge: '分化偏高',
    badgeTone: 'negative',
    description: '未来 30 天个股分化程度',
    ranges: '区间: <27 偏低 · 27-33 常见 · 33-35 抬升 · 35+ 偏高',
  },
  {
    id: 'cor1m',
    title: 'COR1M',
    value: '8.1',
    badge: '同步性很低',
    badgeTone: 'accent',
    description: '未来 1 个月成分股同步性',
    ranges: '区间: <10 很低 · 10-25 常见 · 25-30 抬升 · 30+ 偏高',
  },
  {
    id: 'move',
    title: 'MOVE',
    value: '68.8',
    badge: '债市波动偏低',
    badgeTone: 'accent',
    description: '未来 30 天债券市场波动预期',
    ranges: '区间: <80 偏低 · 80-100 常见 · 100-130 抬升 · 130+ 偏高',
  },
];

const usRotationHeatmap: RotationHeatmapRow[] = [
  {
    id: 'us-heat-xlk',
    symbol: 'XLK',
    label: '科技',
    d1: '-4.1%',
    w1: '-0.9%',
    m1: '+2.1%',
    ytd: '+27.9%',
    y1: '+49.0%',
  },
  {
    id: 'us-heat-xlv',
    symbol: 'XLV',
    label: '医疗',
    d1: '+1.4%',
    w1: '+1.0%',
    m1: '+1.5%',
    ytd: '-1.7%',
    y1: '+13.8%',
  },
  {
    id: 'us-heat-xlf',
    symbol: 'XLF',
    label: '金融',
    d1: '+0.3%',
    w1: '-0.3%',
    m1: '+3.7%',
    ytd: '-1.6%',
    y1: '+4.5%',
  },
  {
    id: 'us-heat-xly',
    symbol: 'XLY',
    label: '非必需消费',
    d1: '-1.0%',
    w1: '-1.5%',
    m1: '-4.5%',
    ytd: '-4.7%',
    y1: '+5.5%',
  },
  {
    id: 'us-heat-xlc',
    symbol: 'XLC',
    label: '通讯服务',
    d1: '+0.4%',
    w1: '-1.8%',
    m1: '-7.1%',
    ytd: '-8.9%',
    y1: '+1.9%',
  },
  {
    id: 'us-heat-xli',
    symbol: 'XLI',
    label: '工业',
    d1: '-2.0%',
    w1: '-0.8%',
    m1: '+3.7%',
    ytd: '+14.8%',
    y1: '+22.8%',
  },
  {
    id: 'us-heat-xlp',
    symbol: 'XLP',
    label: '必需消费',
    d1: '+1.9%',
    w1: '+0.1%',
    m1: '-1.3%',
    ytd: '+7.8%',
    y1: '+2.9%',
  },
  {
    id: 'us-heat-xle',
    symbol: 'XLE',
    label: '能源',
    d1: '+0.7%',
    w1: '-0.4%',
    m1: '-8.5%',
    ytd: '+21.8%',
    y1: '+28.3%',
  },
  {
    id: 'us-heat-xlu',
    symbol: 'XLU',
    label: '公用事业',
    d1: '+0.8%',
    w1: '+1.4%',
    m1: '-0.6%',
    ytd: '+5.6%',
    y1: '+10.5%',
  },
  {
    id: 'us-heat-xlre',
    symbol: 'XLRE',
    label: '房地产',
    d1: '+1.4%',
    w1: '+1.5%',
    m1: '+0.2%',
    ytd: '+10.6%',
    y1: '+5.6%',
  },
  {
    id: 'us-heat-xlb',
    symbol: 'XLB',
    label: '材料',
    d1: '-1.4%',
    w1: '-2.2%',
    m1: '+1.1%',
    ytd: '+12.2%',
    y1: '+16.1%',
  },
];

const globalDetailGroups: TerminalTableGroup[] = [
  {
    label: '发达市场',
    rows: [
      row(
        'global-ewa',
        '澳大利亚',
        'EWA',
        '27.91',
        '-0.39%',
        '+6.57%',
        '-0.64%',
        '-2.28%',
        '-3.59%',
        '+7.22%',
        '-8.4%',
        [
          13, 11, 12, 12, 12, 13, 13, 13, 13, 12, 13, 13, 12, 13, 12, 12, 13, 11, 12, 12, 12, 14,
          13, 13,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewc',
        '加拿大',
        'EWC',
        '57.29',
        '-0.66%',
        '+6.23%',
        '+3.82%',
        '-1.00%',
        '-2.40%',
        '+26.41%',
        '-3.8%',
        [
          13, 11, 12, 12, 12, 13, 13, 12, 14, 12, 13, 13, 12, 14, 13, 13, 13, 12, 13, 13, 15, 17,
          17, 15,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewq',
        '法国',
        'EWQ',
        '44.84',
        '+0.20%',
        '-0.33%',
        '+2.26%',
        '-2.12%',
        '-2.35%',
        '+7.04%',
        '-7.3%',
        [
          13, 11, 12, 12, 11, 13, 12, 12, 13, 12, 12, 12, 11, 13, 12, 12, 12, 11, 12, 12, 12, 13,
          13, 12,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewg',
        '德国',
        'EWG',
        '40.55',
        '-1.05%',
        '-4.59%',
        '+0.87%',
        '-2.34%',
        '-7.31%',
        '-1.46%',
        '-9.2%',
        [
          13, 11, 12, 12, 11, 12, 11, 11, 12, 11, 11, 11, 10, 12, 11, 11, 11, 10, 10, 10, 9, 11, 10,
          10,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewh',
        '香港',
        'EWH',
        '21.15',
        '+0.14%',
        '-0.47%',
        '-9.03%',
        '-0.61%',
        '-9.38%',
        '+5.43%',
        '-14.2%',
        [
          13, 11, 12, 12, 11, 13, 12, 12, 12, 10, 10, 11, 10, 12, 11, 11, 10, 9, 9, 10, 10, 11, 11,
          10,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewi',
        '意大利',
        'EWI',
        '58.85',
        '-0.94%',
        '+8.32%',
        '+7.96%',
        '-2.89%',
        '-0.93%',
        '+24.76%',
        '-3.8%',
        [
          13, 11, 12, 12, 12, 14, 13, 13, 15, 13, 14, 14, 13, 14, 13, 14, 14, 13, 13, 13, 16, 17,
          18, 16,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewj',
        '日本',
        'EWJ',
        '92.61',
        '-0.15%',
        '+14.70%',
        '+7.09%',
        '-3.79%',
        '-0.31%',
        '+27.84%',
        '-5.0%',
        [
          13, 11, 12, 12, 13, 14, 14, 13, 15, 14, 15, 14, 13, 15, 14, 14, 15, 13, 14, 14, 17, 18,
          19, 17,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewn',
        '荷兰',
        'EWN',
        '67.62',
        '-0.43%',
        '+18.57%',
        '+15.45%',
        '-4.55%',
        '+0.43%',
        '+25.69%',
        '-5.0%',
        [
          13, 11, 12, 12, 13, 15, 15, 14, 17, 15, 17, 16, 15, 16, 15, 16, 16, 15, 16, 16, 18, 19,
          20, 18,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ews',
        '新加坡',
        'EWS',
        '29.65',
        '+0.07%',
        '+7.78%',
        '+4.11%',
        '-0.47%',
        '+0.82%',
        '+16.37%',
        '-1.2%',
        [
          13, 11, 12, 12, 12, 14, 13, 13, 14, 13, 14, 13, 13, 14, 13, 13, 14, 13, 14, 13, 15, 16,
          16, 15,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewp',
        '西班牙',
        'EWP',
        '58.36',
        '-1.14%',
        '+8.25%',
        '+6.22%',
        '-1.10%',
        '+0.99%',
        '+35.44%',
        '-2.5%',
        [
          13, 11, 12, 12, 12, 14, 13, 13, 14, 13, 14, 13, 13, 14, 13, 14, 14, 13, 14, 14, 17, 19,
          20, 17,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewl',
        '瑞士',
        'EWL',
        '62.19',
        '+1.15%',
        '+3.72%',
        '+4.52%',
        '+1.40%',
        '-1.08%',
        '+15.70%',
        '-5.1%',
        [
          13, 11, 12, 12, 12, 13, 13, 12, 14, 12, 13, 13, 13, 14, 13, 13, 14, 12, 13, 13, 14, 16,
          16, 15,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewu',
        '英国',
        'EWU',
        '45.45',
        '-0.26%',
        '+3.34%',
        '-1.94%',
        '-0.02%',
        '-4.15%',
        '+15.71%',
        '-7.1%',
        [
          13, 11, 12, 12, 12, 13, 13, 12, 13, 11, 12, 12, 11, 13, 12, 12, 12, 11, 11, 12, 13, 14,
          14, 13,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
    ],
  },
  {
    label: '新兴市场',
    rows: [
      row(
        'global-argt',
        '阿根廷',
        'ARGT',
        '90.73',
        '-1.97%',
        '-0.74%',
        '-2.66%',
        '-6.56%',
        '-1.89%',
        '+6.98%',
        '-12.7%',
        [
          12, 11, 12, 12, 11, 12, 12, 12, 12, 11, 11, 11, 10, 11, 10, 11, 11, 10, 10, 10, 10, 12,
          12, 11,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewz',
        '巴西',
        'EWZ',
        '33.85',
        '-0.88%',
        '+6.55%',
        '-11.78%',
        '+0.36%',
        '-7.23%',
        '+22.78%',
        '-19.4%',
        [
          13, 11, 12, 12, 12, 13, 13, 12, 12, 11, 11, 12, 11, 12, 11, 11, 11, 10, 10, 11, 12, 14,
          14, 12,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ech',
        '智利',
        'ECH',
        '39.35',
        '-1.25%',
        '-2.60%',
        '-3.05%',
        '-3.22%',
        '-5.11%',
        '+27.51%',
        '-17.8%',
        [
          13, 11, 12, 12, 11, 12, 11, 12, 12, 10, 11, 11, 10, 11, 11, 11, 11, 9, 10, 10, 13, 14, 15,
          13,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-mchi',
        '中国',
        'MCHI',
        '51.43',
        '-0.73%',
        '-14.38%',
        '-8.16%',
        '-2.54%',
        '-8.32%',
        '-7.38%',
        '-23.7%',
        [13, 11, 12, 12, 9, 11, 9, 11, 10, 9, 9, 9, 8, 10, 9, 9, 9, 7, 7, 8, 6, 8, 7, 7],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-inda',
        '印度',
        'INDA',
        '49.63',
        '+1.14%',
        '-8.18%',
        '+6.25%',
        '+0.10%',
        '+2.22%',
        '-9.76%',
        '-11.4%',
        [
          13, 11, 12, 12, 10, 12, 11, 11, 13, 11, 12, 12, 11, 13, 12, 12, 13, 11, 12, 12, 10, 12,
          11, 11,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-eido',
        '印尼',
        'EIDO',
        '11.74',
        '-3.77%',
        '-37.22%',
        '-25.60%',
        '-5.55%',
        '-8.99%',
        '-31.66%',
        '-39.1%',
        [12, 11, 11, 12, 6, 8, 5, 8, 5, 3, 3, 5, 3, 4, 3, 4, 3, 2, 2, 3, -2, -1, -3, -1],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewm',
        '马来西亚',
        'EWM',
        '26.97',
        '+0.71%',
        '-1.43%',
        '-5.86%',
        '-2.00%',
        '-7.00%',
        '+13.22%',
        '-12.0%',
        [
          13, 11, 12, 12, 11, 13, 12, 12, 12, 11, 11, 11, 10, 12, 11, 11, 11, 9, 10, 10, 11, 12, 12,
          11,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-eww',
        '墨西哥',
        'EWW',
        '73.79',
        '-1.26%',
        '+6.43%',
        '-3.38%',
        '-4.58%',
        '-6.43%',
        '+23.64%',
        '-9.6%',
        [
          13, 11, 12, 12, 12, 13, 13, 12, 13, 12, 12, 12, 11, 12, 11, 12, 12, 10, 11, 11, 13, 14,
          15, 13,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ephe',
        '菲律宾',
        'EPHE',
        '24.38',
        '-2.09%',
        '-2.17%',
        '-1.89%',
        '-4.39%',
        '-0.85%',
        '-9.06%',
        '-14.2%',
        [
          12, 11, 12, 12, 11, 12, 11, 12, 12, 11, 11, 11, 10, 11, 11, 11, 11, 10, 11, 11, 9, 10, 9,
          10,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-epol',
        '波兰',
        'EPOL',
        '37.99',
        '-1.91%',
        '+7.96%',
        '+4.14%',
        '-4.43%',
        '-6.08%',
        '+24.27%',
        '-7.8%',
        [
          12, 11, 12, 12, 12, 13, 13, 12, 14, 13, 13, 13, 12, 13, 12, 13, 13, 11, 12, 12, 14, 16,
          16, 14,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-rsx',
        '俄罗斯（MOEX 指数）',
        'IMOEX',
        '5.62',
        '0.00%',
        '0.00%',
        '0.00%',
        '0.00%',
        '0.00%',
        '0.00%',
        '0.0%',
        [
          13, 11, 12, 12, 11, 13, 12, 12, 13, 11, 12, 12, 11, 13, 12, 12, 13, 11, 12, 12, 11, 13,
          12, 12,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-eza',
        '南非',
        'EZA',
        '62.18',
        '-2.74%',
        '-9.62%',
        '-9.65%',
        '-6.83%',
        '-10.93%',
        '+17.56%',
        '-23.9%',
        [12, 11, 12, 12, 10, 11, 10, 11, 10, 9, 9, 10, 8, 9, 8, 9, 8, 7, 7, 8, 9, 10, 10, 9],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewy',
        '韩国',
        'EWY',
        '197.26',
        '+2.63%',
        '+102.90%',
        '+56.28%',
        '-10.01%',
        '-1.69%',
        '+172.57%',
        '-10.7%',
        [
          13, 12, 12, 12, 24, 25, 30, 22, 32, 31, 34, 30, 30, 31, 30, 31, 31, 29, 30, 30, 50, 51,
          59, 46,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-ewt',
        '中国台湾',
        'EWT',
        '104.72',
        '-0.49%',
        '+64.84%',
        '+46.01%',
        '-4.79%',
        '+2.53%',
        '+82.73%',
        '-7.2%',
        [
          13, 11, 12, 12, 19, 20, 23, 18, 26, 25, 28, 24, 24, 25, 24, 25, 26, 24, 25, 25, 34, 36,
          39, 32,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-thd',
        '泰国',
        'THD',
        '69.21',
        '-0.10%',
        '+15.99%',
        '+0.45%',
        '-4.29%',
        '-4.91%',
        '+35.63%',
        '-7.8%',
        [
          13, 11, 12, 12, 13, 15, 15, 13, 15, 13, 14, 14, 13, 14, 13, 14, 14, 12, 13, 13, 16, 18,
          19, 16,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-tur',
        '土耳其',
        'TUR',
        '39.56',
        '-1.12%',
        '+14.93%',
        '+2.25%',
        '-3.42%',
        '+3.21%',
        '+28.94%',
        '-10.1%',
        [
          13, 11, 12, 12, 13, 14, 14, 13, 15, 13, 14, 14, 13, 14, 13, 14, 15, 13, 14, 14, 17, 18,
          19, 17,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-vnm',
        '越南',
        'VNM',
        '18.37',
        '+0.99%',
        '-3.72%',
        '+5.51%',
        '+0.11%',
        '-2.65%',
        '+35.67%',
        '-7.5%',
        [
          13, 11, 12, 12, 11, 12, 11, 12, 13, 12, 13, 12, 12, 13, 12, 12, 13, 11, 12, 12, 16, 17,
          18, 15,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
    ],
  },
  {
    label: '多国组合',
    rows: [
      row(
        'global-efa',
        '发达市场(除美国)',
        'EFA',
        '102.26',
        '-0.20%',
        '+6.49%',
        '+3.70%',
        '-2.06%',
        '-2.73%',
        '+16.79%',
        '-3.5%',
        [
          13, 11, 12, 12, 12, 13, 13, 13, 14, 12, 13, 13, 12, 14, 13, 13, 13, 12, 12, 13, 14, 15,
          15, 14,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-eem',
        '新兴市场',
        'EEM',
        '67.25',
        '+0.12%',
        '+22.92%',
        '+17.51%',
        '-5.00%',
        '-1.68%',
        '+40.22%',
        '-6.0%',
        [
          13, 11, 12, 12, 14, 15, 16, 14, 18, 16, 18, 16, 16, 17, 16, 16, 17, 15, 16, 16, 20, 22,
          23, 20,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-iemg',
        '新兴市场核心',
        'IEMG',
        '81.45',
        '+0.16%',
        '+21.17%',
        '+15.89%',
        '-4.88%',
        '-2.54%',
        '+36.78%',
        '-5.8%',
        [
          13, 11, 12, 12, 14, 15, 16, 14, 17, 16, 17, 16, 15, 17, 16, 16, 16, 15, 15, 16, 19, 21,
          22, 19,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-vea',
        '发达市场',
        'VEA',
        '70.28',
        '+0.16%',
        '+12.50%',
        '+7.89%',
        '-2.81%',
        '-2.09%',
        '+25.79%',
        '-4.0%',
        [
          13, 11, 12, 12, 13, 14, 14, 13, 15, 14, 15, 14, 13, 15, 14, 14, 15, 13, 14, 14, 16, 18,
          18, 16,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-vwo',
        '新兴市场',
        'VWO',
        '58.97',
        '-0.66%',
        '+9.69%',
        '+8.78%',
        '-2.96%',
        '-2.09%',
        '+20.08%',
        '-4.1%',
        [
          13, 11, 12, 12, 12, 14, 14, 13, 15, 13, 15, 14, 13, 14, 14, 14, 14, 13, 13, 14, 15, 17,
          17, 15,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-vigi',
        '全球(除美国)分红',
        'VIGI',
        '92.77',
        '+0.22%',
        '+1.44%',
        '+3.53%',
        '-0.47%',
        '-1.39%',
        '+5.19%',
        '-4.0%',
        [
          13, 11, 12, 12, 12, 13, 12, 12, 13, 12, 13, 13, 12, 13, 13, 13, 13, 12, 12, 12, 12, 14,
          13, 13,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
      row(
        'global-aia',
        '亚洲50',
        'AIA',
        '139.88',
        '+0.65%',
        '+43.45%',
        '+30.24%',
        '-6.22%',
        '-0.67%',
        '+71.99%',
        '-7.3%',
        [
          13, 11, 12, 12, 17, 18, 19, 16, 22, 20, 22, 20, 19, 21, 20, 20, 21, 19, 20, 20, 28, 29,
          32, 27,
        ],
        { d10: '?', d20: '?', d50: '?', d200: '?', x2050: '?', x50200: '?' },
      ),
    ],
  },
];

const globalRotationHeatmap: RotationHeatmapRow[] = [
  {
    id: 'global-heat-ewa',
    symbol: 'EWA',
    label: '澳大利亚',
    d1: '-0.39%',
    w1: '-2.28%',
    m1: '-3.59%',
    ytd: '+6.57%',
    y1: '+7.22%',
  },
  {
    id: 'global-heat-ewc',
    symbol: 'EWC',
    label: '加拿大',
    d1: '-0.66%',
    w1: '-1.00%',
    m1: '-2.40%',
    ytd: '+6.23%',
    y1: '+26.41%',
  },
  {
    id: 'global-heat-ewq',
    symbol: 'EWQ',
    label: '法国',
    d1: '+0.20%',
    w1: '-2.12%',
    m1: '-2.35%',
    ytd: '-0.33%',
    y1: '+7.04%',
  },
  {
    id: 'global-heat-ewg',
    symbol: 'EWG',
    label: '德国',
    d1: '-1.05%',
    w1: '-2.34%',
    m1: '-7.31%',
    ytd: '-4.59%',
    y1: '-1.46%',
  },
  {
    id: 'global-heat-ewh',
    symbol: 'EWH',
    label: '香港',
    d1: '+0.14%',
    w1: '-0.61%',
    m1: '-9.38%',
    ytd: '-0.47%',
    y1: '+5.43%',
  },
  {
    id: 'global-heat-ewi',
    symbol: 'EWI',
    label: '意大利',
    d1: '-0.94%',
    w1: '-2.89%',
    m1: '-0.93%',
    ytd: '+8.32%',
    y1: '+24.76%',
  },
  {
    id: 'global-heat-ewj',
    symbol: 'EWJ',
    label: '日本',
    d1: '-0.15%',
    w1: '-3.79%',
    m1: '-0.31%',
    ytd: '+14.70%',
    y1: '+27.84%',
  },
  {
    id: 'global-heat-ewn',
    symbol: 'EWN',
    label: '荷兰',
    d1: '-0.43%',
    w1: '-4.55%',
    m1: '+0.43%',
    ytd: '+18.57%',
    y1: '+25.69%',
  },
  {
    id: 'global-heat-ews',
    symbol: 'EWS',
    label: '新加坡',
    d1: '+0.07%',
    w1: '-0.47%',
    m1: '+0.82%',
    ytd: '+7.78%',
    y1: '+16.37%',
  },
  {
    id: 'global-heat-ewp',
    symbol: 'EWP',
    label: '西班牙',
    d1: '-1.14%',
    w1: '-1.10%',
    m1: '+0.99%',
    ytd: '+8.25%',
    y1: '+35.44%',
  },
  {
    id: 'global-heat-ewl',
    symbol: 'EWL',
    label: '瑞士',
    d1: '+1.15%',
    w1: '+1.40%',
    m1: '-1.08%',
    ytd: '+3.72%',
    y1: '+15.70%',
  },
  {
    id: 'global-heat-ewu',
    symbol: 'EWU',
    label: '英国',
    d1: '-0.26%',
    w1: '-0.02%',
    m1: '-4.15%',
    ytd: '+3.34%',
    y1: '+15.71%',
  },
  {
    id: 'global-heat-argt',
    symbol: 'ARGT',
    label: '阿根廷',
    d1: '-1.97%',
    w1: '-6.56%',
    m1: '-1.89%',
    ytd: '-0.74%',
    y1: '+6.98%',
  },
  {
    id: 'global-heat-ewz',
    symbol: 'EWZ',
    label: '巴西',
    d1: '-0.88%',
    w1: '+0.36%',
    m1: '-7.23%',
    ytd: '+6.55%',
    y1: '+22.78%',
  },
  {
    id: 'global-heat-ech',
    symbol: 'ECH',
    label: '智利',
    d1: '-1.25%',
    w1: '-3.22%',
    m1: '-5.11%',
    ytd: '-2.60%',
    y1: '+27.51%',
  },
  {
    id: 'global-heat-mchi',
    symbol: 'MCHI',
    label: '中国',
    d1: '-0.73%',
    w1: '-2.54%',
    m1: '-8.32%',
    ytd: '-14.38%',
    y1: '-7.38%',
  },
  {
    id: 'global-heat-inda',
    symbol: 'INDA',
    label: '印度',
    d1: '+1.14%',
    w1: '+0.10%',
    m1: '+2.22%',
    ytd: '-8.18%',
    y1: '-9.76%',
  },
  {
    id: 'global-heat-eido',
    symbol: 'EIDO',
    label: '印尼',
    d1: '-3.77%',
    w1: '-5.55%',
    m1: '-8.99%',
    ytd: '-37.22%',
    y1: '-31.66%',
  },
  {
    id: 'global-heat-ewm',
    symbol: 'EWM',
    label: '马来西亚',
    d1: '+0.71%',
    w1: '-2.00%',
    m1: '-7.00%',
    ytd: '-1.43%',
    y1: '+13.22%',
  },
  {
    id: 'global-heat-eww',
    symbol: 'EWW',
    label: '墨西哥',
    d1: '-1.26%',
    w1: '-4.58%',
    m1: '-6.43%',
    ytd: '+6.43%',
    y1: '+23.64%',
  },
  {
    id: 'global-heat-ephe',
    symbol: 'EPHE',
    label: '菲律宾',
    d1: '-2.09%',
    w1: '-4.39%',
    m1: '-0.85%',
    ytd: '-2.17%',
    y1: '-9.06%',
  },
  {
    id: 'global-heat-epol',
    symbol: 'EPOL',
    label: '波兰',
    d1: '-1.91%',
    w1: '-4.43%',
    m1: '-6.08%',
    ytd: '+7.96%',
    y1: '+24.27%',
  },
  {
    id: 'global-heat-rsx',
    symbol: 'IMOEX',
    label: '俄罗斯（MOEX 指数）',
    d1: '0.00%',
    w1: '0.00%',
    m1: '0.00%',
    ytd: '0.00%',
    y1: '0.00%',
  },
  {
    id: 'global-heat-eza',
    symbol: 'EZA',
    label: '南非',
    d1: '-2.74%',
    w1: '-6.83%',
    m1: '-10.93%',
    ytd: '-9.62%',
    y1: '+17.56%',
  },
  {
    id: 'global-heat-ewy',
    symbol: 'EWY',
    label: '韩国',
    d1: '+2.63%',
    w1: '-10.01%',
    m1: '-1.69%',
    ytd: '+102.90%',
    y1: '+172.57%',
  },
  {
    id: 'global-heat-ewt',
    symbol: 'EWT',
    label: '中国台湾',
    d1: '-0.49%',
    w1: '-4.79%',
    m1: '+2.53%',
    ytd: '+64.84%',
    y1: '+82.73%',
  },
  {
    id: 'global-heat-thd',
    symbol: 'THD',
    label: '泰国',
    d1: '-0.10%',
    w1: '-4.29%',
    m1: '-4.91%',
    ytd: '+15.99%',
    y1: '+35.63%',
  },
  {
    id: 'global-heat-tur',
    symbol: 'TUR',
    label: '土耳其',
    d1: '-1.12%',
    w1: '-3.42%',
    m1: '+3.21%',
    ytd: '+14.93%',
    y1: '+28.94%',
  },
  {
    id: 'global-heat-vnm',
    symbol: 'VNM',
    label: '越南',
    d1: '+0.99%',
    w1: '+0.11%',
    m1: '-2.65%',
    ytd: '-3.72%',
    y1: '+35.67%',
  },
  {
    id: 'global-heat-efa',
    symbol: 'EFA',
    label: '发达市场(除美国)',
    d1: '-0.20%',
    w1: '-2.06%',
    m1: '-2.73%',
    ytd: '+6.49%',
    y1: '+16.79%',
  },
  {
    id: 'global-heat-eem',
    symbol: 'EEM',
    label: '新兴市场',
    d1: '+0.12%',
    w1: '-5.00%',
    m1: '-1.68%',
    ytd: '+22.92%',
    y1: '+40.22%',
  },
  {
    id: 'global-heat-iemg',
    symbol: 'IEMG',
    label: '新兴市场核心',
    d1: '+0.16%',
    w1: '-4.88%',
    m1: '-2.54%',
    ytd: '+21.17%',
    y1: '+36.78%',
  },
  {
    id: 'global-heat-vea',
    symbol: 'VEA',
    label: '发达市场',
    d1: '+0.16%',
    w1: '-2.81%',
    m1: '-2.09%',
    ytd: '+12.50%',
    y1: '+25.79%',
  },
  {
    id: 'global-heat-vwo',
    symbol: 'VWO',
    label: '新兴市场',
    d1: '-0.66%',
    w1: '-2.96%',
    m1: '-2.09%',
    ytd: '+9.69%',
    y1: '+20.08%',
  },
  {
    id: 'global-heat-vigi',
    symbol: 'VIGI',
    label: '全球(除美国)分红',
    d1: '+0.22%',
    w1: '-0.47%',
    m1: '-1.39%',
    ytd: '+1.44%',
    y1: '+5.19%',
  },
  {
    id: 'global-heat-aia',
    symbol: 'AIA',
    label: '亚洲50',
    d1: '+0.65%',
    w1: '-6.22%',
    m1: '-0.67%',
    ytd: '+43.45%',
    y1: '+71.99%',
  },
];

const aShareOverviewCards: OverviewCard[] = [
  overview(
    'a-csi300',
    '沪深300',
    '核心宽基',
    '-0.62%',
    [
      16, 15, 14, 14, 15, 17, 18, 18, 17, 16, 15, 14, 13, 13, 12, 11, 10, 11, 12, 14, 15, 16, 15,
      14, 13, 12, 11, 10, 9,
    ],
    'negative',
  ),
  overview(
    'a-csi1000',
    '中证1000',
    '中小盘成长',
    '-0.28%',
    [
      15, 15, 16, 17, 16, 15, 14, 13, 12, 12, 11, 10, 10, 11, 12, 13, 13, 14, 13, 12, 11, 10, 9, 10,
      11, 12, 11, 10, 9,
    ],
    'negative',
  ),
  overview(
    'a-cyb',
    '创业板指',
    '成长风格',
    '-1.14%',
    [
      18, 17, 16, 15, 16, 17, 16, 15, 14, 13, 12, 11, 10, 9, 10, 11, 12, 13, 12, 11, 10, 9, 8, 9,
      10, 9, 8, 7, 6,
    ],
    'negative',
  ),
  overview(
    'a-kc50',
    '科创50',
    '硬科技成长',
    '-0.94%',
    [
      17, 16, 15, 15, 14, 14, 15, 16, 15, 14, 13, 12, 12, 11, 10, 10, 11, 12, 13, 12, 11, 10, 9, 10,
      11, 10, 9, 8, 7,
    ],
    'negative',
  ),
];

const aShareMoverCards: OverviewCard[] = [
  overview(
    'a-ai',
    '931071',
    'AI',
    '+1.86%',
    [
      8, 8, 9, 10, 11, 12, 12, 11, 10, 9, 8, 8, 7, 8, 9, 10, 11, 12, 13, 12, 11, 10, 11, 12, 13, 14,
      13, 12, 11,
    ],
    'positive',
    '8,412',
    '主题',
  ),
  overview(
    'a-gold-stock',
    '931238',
    '金股',
    '-2.44%',
    [
      17, 16, 15, 14, 13, 14, 15, 14, 13, 12, 11, 10, 9, 9, 8, 7, 8, 9, 10, 9, 8, 7, 6, 7, 8, 7, 6,
      5, 4,
    ],
    'negative',
    '5,276',
    '主题',
  ),
  overview(
    'a-medicine',
    '932082',
    '医药',
    '-1.72%',
    [
      16, 15, 15, 14, 13, 12, 12, 11, 10, 9, 9, 8, 7, 8, 9, 10, 11, 10, 9, 8, 8, 7, 6, 6, 5, 4, 4,
      3, 3,
    ],
    'negative',
    '6,188',
    '主题',
  ),
  overview(
    'a-robot',
    'H30590',
    '机器人',
    '+2.08%',
    [
      6, 7, 8, 9, 10, 10, 11, 12, 13, 12, 11, 10, 11, 12, 13, 14, 14, 15, 16, 15, 14, 13, 14, 15,
      16, 17, 18, 18, 19,
    ],
    'positive',
    '3,914',
    '主题',
  ),
];

const aShareBreadthCards: BreadthCard[] = [
  { id: 'a-b20', title: '20日参与度', value: '48.6%', tag: '适中', delta: '▲1.42' },
  { id: 'a-b50', title: '50日参与度', value: '44.9%', tag: '偏弱', delta: '▲0.77' },
  { id: 'a-b200', title: '200日参与度', value: '57.2%', tag: '适中', delta: '▲0.15' },
];

const aShareVolatilityCards: VolatilityCard[] = [
  {
    id: 'a-vix50',
    title: 'iVX50',
    value: '17.8',
    badge: '波动常见',
    badgeTone: 'neutral',
    description: '50ETF 期权隐含波动率',
    ranges: '区间: <15 偏低 · 15-22 常见 · 22-30 紧张 · 30+ 偏高',
  },
  {
    id: 'a-advdec',
    title: 'ADV/DEC',
    value: '1.24',
    badge: '扩散修复',
    badgeTone: 'accent',
    description: '上涨家数相对下跌家数的扩散比',
    ranges: '区间: <0.8 偏弱 · 0.8-1.2 中性 · 1.2-1.8 修复 · 1.8+ 亢奋',
  },
  {
    id: 'a-style',
    title: 'Small/Large',
    value: '1.08',
    badge: '小盘略强',
    badgeTone: 'accent',
    description: '中小盘相对权重风格表现',
    ranges: '区间: <0.95 权重强 · 0.95-1.05 均衡 · 1.05+ 小盘强',
  },
  {
    id: 'a-cn10y',
    title: 'CN10Y',
    value: '2.21',
    badge: '利率偏低',
    badgeTone: 'neutral',
    description: '10 年国债收益率环境',
    ranges: '区间: <2.3 偏低 · 2.3-2.7 中性 · 2.7+ 偏高',
  },
];

const goldOverviewCards: OverviewCard[] = [
  overview(
    'gold-xau',
    'XAUUSD',
    '现货黄金',
    '+0.80%',
    [
      10, 11, 12, 13, 12, 11, 12, 13, 14, 15, 14, 13, 14, 15, 16, 16, 17, 18, 19, 18, 19, 20, 21,
      22,
    ],
    'positive',
  ),
  overview(
    'gold-gld',
    'GLD',
    '黄金 ETF',
    '+0.70%',
    [8, 9, 10, 10, 11, 11, 12, 13, 12, 12, 13, 14, 14, 15, 16, 16, 17, 17, 18, 19, 19, 20, 21, 21],
    'positive',
  ),
  overview(
    'gold-slv',
    'SLV',
    '白银',
    '+1.20%',
    [7, 8, 9, 10, 10, 11, 12, 13, 12, 11, 12, 13, 14, 15, 15, 16, 17, 18, 18, 19, 20, 21, 22, 22],
    'positive',
  ),
  overview(
    'gold-gdx',
    'GDX',
    '金矿股',
    '-0.40%',
    [
      14, 14, 15, 16, 15, 14, 13, 12, 13, 14, 15, 14, 13, 12, 13, 14, 15, 16, 17, 16, 15, 16, 17,
      16,
    ],
    'negative',
  ),
];

const goldMoverCards: OverviewCard[] = [
  overview(
    'gold-m1',
    'XAUUSD',
    '黄金',
    '+0.80%',
    [
      10, 11, 12, 13, 12, 11, 12, 13, 14, 15, 14, 13, 14, 15, 16, 16, 17, 18, 19, 18, 19, 20, 21,
      22,
    ],
    'positive',
    '$2,332.4',
    '贵金属',
  ),
  overview(
    'gold-m2',
    'SLV',
    '白银',
    '+1.20%',
    [7, 8, 9, 10, 10, 11, 12, 13, 12, 11, 12, 13, 14, 15, 15, 16, 17, 18, 18, 19, 20, 21, 22, 22],
    'positive',
    '$29.74',
    '贵金属',
  ),
  overview(
    'gold-m3',
    'HG1!',
    '铜',
    '+0.50%',
    [8, 8, 9, 10, 11, 12, 12, 13, 14, 15, 15, 16, 16, 17, 18, 18, 19, 20, 19, 20, 21, 22, 22, 21],
    'positive',
    '$4.46',
    '工业金属',
  ),
  overview(
    'gold-m4',
    'USOIL',
    'WTI 原油',
    '-0.70%',
    [
      16, 17, 18, 18, 17, 16, 15, 14, 13, 12, 12, 13, 14, 15, 15, 16, 17, 18, 18, 19, 20, 19, 18,
      17,
    ],
    'negative',
    '$81.60',
    '能源',
  ),
];

const goldBreadthCards: BreadthCard[] = [
  { id: 'gold-b20', title: '20日参与度', value: '62.4%', tag: '偏强', delta: '▲3.10' },
  { id: 'gold-b50', title: '50日参与度', value: '58.9%', tag: '适中', delta: '▲2.44' },
  { id: 'gold-b200', title: '200日参与度', value: '66.1%', tag: '偏强', delta: '▲1.82' },
];

const goldVolatilityCards: VolatilityCard[] = [
  {
    id: 'gold-gvz',
    title: 'GVZ',
    value: '14.8',
    badge: '黄金波动常见',
    badgeTone: 'neutral',
    description: '未来 30 天黄金隐含波动率',
    ranges: '区间: <12 偏低 · 12-18 常见 · 18-24 抬升 · 24+ 偏高',
  },
  {
    id: 'gold-ovx',
    title: 'OVX',
    value: '31.6',
    badge: '油价波动偏高',
    badgeTone: 'negative',
    description: '未来 30 天原油隐含波动率',
    ranges: '区间: <25 偏低 · 25-32 常见 · 32-40 紧张 · 40+ 偏高',
  },
  {
    id: 'gold-real',
    title: 'Real10Y',
    value: '1.92',
    badge: '实际利率偏高',
    badgeTone: 'negative',
    description: '美国 10 年实际利率对黄金的约束',
    ranges: '区间: <1.2 偏松 · 1.2-1.8 中性 · 1.8+ 偏紧',
  },
  {
    id: 'gold-dxy',
    title: 'DXY',
    value: '105.4',
    badge: '美元仍强',
    badgeTone: 'accent',
    description: '美元强弱决定黄金顺风还是逆风',
    ranges: '区间: <102 偏弱 · 102-105 中性 · 105+ 偏强',
  },
];

const goldRotationHeatmap: RotationHeatmapRow[] = [
  {
    id: 'gold-heat-precious',
    symbol: 'PREC',
    label: '贵金属',
    d1: '+0.9%',
    w1: '+1.8%',
    m1: '+4.2%',
    ytd: '+14.1%',
    y1: '+20.3%',
  },
  {
    id: 'gold-heat-miners',
    symbol: 'MINER',
    label: '金矿股',
    d1: '-0.5%',
    w1: '+0.7%',
    m1: '+3.8%',
    ytd: '+8.9%',
    y1: '+13.6%',
  },
  {
    id: 'gold-heat-energy',
    symbol: 'ENERGY',
    label: '能源',
    d1: '-0.7%',
    w1: '+1.8%',
    m1: '+3.9%',
    ytd: '+12.6%',
    y1: '+7.8%',
  },
  {
    id: 'gold-heat-copper',
    symbol: 'COPPER',
    label: '工业金属',
    d1: '+0.5%',
    w1: '-1.3%',
    m1: '+2.1%',
    ytd: '+10.4%',
    y1: '+17.8%',
  },
  {
    id: 'gold-heat-soft',
    symbol: 'SOFT',
    label: '农产品',
    d1: '+0.2%',
    w1: '+0.4%',
    m1: '-0.8%',
    ytd: '+4.7%',
    y1: '+5.1%',
  },
  {
    id: 'gold-heat-dollar',
    symbol: 'DXY',
    label: '美元',
    d1: '+0.1%',
    w1: '+0.6%',
    m1: '+1.7%',
    ytd: '+3.2%',
    y1: '+4.0%',
  },
];

const cryptoOverviewCards: OverviewCard[] = [
  overview(
    'crypto-btc',
    'BTC',
    '比特币',
    '+1.50%',
    [9, 10, 10, 11, 12, 12, 13, 14, 13, 14, 15, 16, 16, 17, 18, 18, 19, 20, 21, 21, 22, 23, 24, 24],
    'positive',
  ),
  overview(
    'crypto-eth',
    'ETH',
    '以太坊',
    '+1.10%',
    [8, 8, 9, 10, 10, 11, 12, 12, 13, 14, 14, 15, 15, 16, 17, 17, 18, 19, 20, 20, 21, 22, 22, 23],
    'positive',
  ),
  overview(
    'crypto-sol',
    'SOL',
    'Solana',
    '+2.60%',
    [6, 7, 8, 9, 9, 10, 11, 12, 12, 13, 14, 15, 15, 16, 17, 18, 18, 19, 20, 21, 22, 22, 23, 24],
    'positive',
  ),
  overview(
    'crypto-total3',
    'TOTAL3',
    '除 BTC/ETH 外',
    '+2.10%',
    [7, 8, 8, 9, 10, 11, 11, 12, 13, 14, 14, 15, 15, 16, 17, 18, 18, 19, 20, 20, 21, 22, 23, 23],
    'positive',
  ),
];

const cryptoMoverCards: OverviewCard[] = [
  overview(
    'crypto-btc-m',
    'BTC',
    '比特币',
    '+1.50%',
    [9, 10, 10, 11, 12, 12, 13, 14, 13, 14, 15, 16, 16, 17, 18, 18, 19, 20, 21, 21, 22, 23, 24, 24],
    'positive',
    '$62,840',
    '主流币',
  ),
  overview(
    'crypto-eth-m',
    'ETH',
    '以太坊',
    '+1.10%',
    [8, 8, 9, 10, 10, 11, 12, 12, 13, 14, 14, 15, 15, 16, 17, 17, 18, 19, 20, 20, 21, 22, 22, 23],
    'positive',
    '$3,438',
    '主流币',
  ),
  overview(
    'crypto-sol-m',
    'SOL',
    'Solana',
    '+2.60%',
    [6, 7, 8, 9, 9, 10, 11, 12, 12, 13, 14, 15, 15, 16, 17, 18, 18, 19, 20, 21, 22, 22, 23, 24],
    'positive',
    '$146.3',
    '高 Beta',
  ),
  overview(
    'crypto-coin-m',
    'COIN',
    'Coinbase',
    '+1.70%',
    [7, 8, 8, 9, 10, 10, 11, 12, 13, 13, 14, 15, 15, 16, 16, 17, 18, 19, 19, 20, 21, 22, 22, 23],
    'positive',
    '$224.6',
    '股票代理',
  ),
];

const cryptoBreadthCards: BreadthCard[] = [
  { id: 'crypto-b20', title: '20日参与度', value: '61.8%', tag: '偏强', delta: '▲4.16' },
  { id: 'crypto-b50', title: '50日参与度', value: '57.1%', tag: '适中', delta: '▲2.84' },
  { id: 'crypto-b200', title: '200日参与度', value: '63.9%', tag: '偏强', delta: '▲1.77' },
];

const cryptoVolatilityCards: VolatilityCard[] = [
  {
    id: 'crypto-bvol',
    title: 'BVOL',
    value: '47.2',
    badge: '波动偏高',
    badgeTone: 'negative',
    description: '未来 30 天 BTC 隐含波动率',
    ranges: '区间: <35 偏低 · 35-45 常见 · 45-60 偏高 · 60+ 极端',
  },
  {
    id: 'crypto-ethbtc',
    title: 'ETH/BTC',
    value: '0.0547',
    badge: '扩散修复',
    badgeTone: 'accent',
    description: 'ETH 相对 BTC 的风险扩散斜率',
    ranges: '区间: <0.05 弱扩散 · 0.05-0.06 中性 · 0.06+ 扩散强',
  },
  {
    id: 'crypto-btcd',
    title: 'BTC.D',
    value: '54.8',
    badge: '主导率回落',
    badgeTone: 'accent',
    description: '资金是否从 BTC 向长尾扩散',
    ranges: '区间: >57 集中 · 54-57 中性 · <54 扩散',
  },
  {
    id: 'crypto-coinbeta',
    title: 'COIN β',
    value: '1.84',
    badge: '高 Beta 激活',
    badgeTone: 'negative',
    description: '交易所股相对 BTC 的弹性',
    ranges: '区间: <1.2 偏低 · 1.2-1.6 常见 · 1.6+ 偏高',
  },
];

const cryptoRotationHeatmap: RotationHeatmapRow[] = [
  {
    id: 'crypto-heat-btc',
    symbol: 'BTC',
    label: 'BTC',
    d1: '+1.5%',
    w1: '+3.8%',
    m1: '+8.2%',
    ytd: '+46.7%',
    y1: '+112.5%',
  },
  {
    id: 'crypto-heat-defi',
    symbol: 'DEFI',
    label: 'DeFi',
    d1: '+0.9%',
    w1: '+2.5%',
    m1: '+5.2%',
    ytd: '+28.1%',
    y1: '+61.4%',
  },
  {
    id: 'crypto-heat-rwa',
    symbol: 'RWA',
    label: 'RWA',
    d1: '+1.4%',
    w1: '+4.9%',
    m1: '+9.6%',
    ytd: '+34.8%',
    y1: '+72.6%',
  },
  {
    id: 'crypto-heat-meme',
    symbol: 'MEME',
    label: 'Meme',
    d1: '+3.7%',
    w1: '+9.4%',
    m1: '+14.8%',
    ytd: '+55.7%',
    y1: '+132.6%',
  },
  {
    id: 'crypto-heat-cex',
    symbol: 'CEX',
    label: 'CEX Beta',
    d1: '+2.1%',
    w1: '+6.4%',
    m1: '+13.2%',
    ytd: '+43.6%',
    y1: '+96.8%',
  },
  {
    id: 'crypto-heat-stable',
    symbol: 'STABLE',
    label: '稳定币/支付',
    d1: '+0.3%',
    w1: '+1.2%',
    m1: '+2.8%',
    ytd: '+18.9%',
    y1: '+39.7%',
  },
];

export const marketTerminalConfigs: Record<TerminalMarketId, MarketTerminalPageConfig> = {
  macro: {
    id: 'macro',
    label: '宏观',
    headline: '市场总览',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 05:00 CST',
    detailColumns,
    detailGroups: buildCatalogDetailGroups('macro'),
  },
  us: {
    id: 'us',
    label: '美股',
    headline: '美股市场看板',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 05:00 CST',
    overviewChip: 'SPY 基准距52周高点: -3.53%',
    overviewCards: usOverviewCards,
    moverCards: usMoverCards,
    breadthSubtitle: '标普500成分股中站上对应均线的占比',
    breadthCards: usBreadthCards,
    volatilityCards: usVolatilityCards,
    detailColumns,
    detailGroups: buildCatalogDetailGroups('us'),
    rotationButtonLabel: '板块轮动',
    rotationHeatmap: usRotationHeatmap,
  },
  global: {
    id: 'global',
    label: '全球',
    headline: '全球市场看板',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 05:00 CST',
    detailColumns,
    detailGroups: globalDetailGroups,
    rotationButtonLabel: '区域轮动',
    rotationHeatmap: globalRotationHeatmap,
  },
  aShare: {
    id: 'aShare',
    label: 'A股',
    headline: 'A股市场看板',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 15:30 CST',
    overviewChip: '沪深300 基准距52周高点: -8.60%',
    overviewCards: aShareOverviewCards,
    moverCards: aShareMoverCards,
    breadthSubtitle: 'A股核心宽基成分股中站上对应均线的占比',
    breadthCards: aShareBreadthCards,
    volatilityCards: aShareVolatilityCards,
    detailColumns,
    detailGroups: buildCatalogDetailGroups('aShare'),
    rotationButtonLabel: undefined,
  },
  gold: {
    id: 'gold',
    label: '商品',
    headline: '商品市场看板',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 05:00 CST',
    overviewChip: 'XAUUSD 基准距52周高点: -2.10%',
    overviewCards: goldOverviewCards,
    moverCards: goldMoverCards,
    breadthSubtitle: '8种商品连续期货中高于对应日均线的占比；按同日有效样本计算',
    breadthCards: goldBreadthCards,
    volatilityCards: goldVolatilityCards,
    detailColumns,
    detailGroups: buildCatalogDetailGroups('gold'),
    rotationButtonLabel: '板块轮动',
    rotationHeatmap: goldRotationHeatmap,
  },
  crypto: {
    id: 'crypto',
    label: '加密',
    headline: '加密市场看板',
    summary: '',
    note: '',
    updatedAt: '2026年6月24日 05:00 CST',
    overviewChip: 'BTC 基准距52周高点: -6.10%',
    overviewCards: cryptoOverviewCards,
    moverCards: cryptoMoverCards,
    breadthSubtitle:
      'BTC、ETH、SOL、BNB、XRP、DOGE、HYPE中高于对应日均线的占比；按同日有效样本计算',
    breadthCards: cryptoBreadthCards,
    volatilityCards: cryptoVolatilityCards,
    detailColumns,
    detailGroups: buildCatalogDetailGroups('crypto'),
    rotationButtonLabel: '板块轮动',
    rotationHeatmap: cryptoRotationHeatmap,
  },
};
