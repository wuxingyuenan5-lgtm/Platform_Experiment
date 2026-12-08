import { researchModules, type WidgetConfig } from '@/views/hedgeBoard/nativeData/dashboardClean';
import type { SeriesInfo } from '@/api/workspace';

export interface ModuleOption {
  path: string;
  title: string;
  widget?: WidgetConfig;
  series?: SeriesInfo;
  broadView?: 'flow' | 'details' | 'ratio';
  broadIndex?: string;
  permissions: string[];
}
// Each entry renders one chart (possibly with linked panes), never a route page.
const singleChartKeys = new Set<string>([
  'macro-fed-balance-structure',
  'macro-fed-assets',
  'macro-cn-rates',
  'macro-cn-policy-rates',
  'macro-cn-money-stock',
  'macro-cn-reserves',
  'macro-cn-rrr',
  'macro-cn-investment',
  'macro-cn-property',
  'macro-cn-trade',
  'macro-cn-fiscal',
  'macro-cn-profits',
  'macro-cn-labor',
  'macro-cn-youth-labor',
  'macro-cn-price-details',
  'macro-cn-ppi-details',
  'macro-cn-confidence',
  'macro-cn-fx',
  'macro-cn-treasury',
  'macro-cn-growth',
  'macro-cn-pmi',
  'macro-cn-credit',
  'macro-cn-inflation',
  'macro-cn-risk-leverage',
  'macro-cn-risk-volatility',
  'macro-corporate-yields',
  'macro-inflation-nowcast',
  'macro-inflation-expectations',
  'macro-gdp-now',
  'macro-lending-standards',
  'spdr-daily-flow',
  'china-gold-etf-flow',
  'spdr-holdings-vs-price',
  'central-bank-holders',
  'gold-vs-real',
  'macro-treasury-issuance',
  'macro-nfci',
  'macro-vix',
  'macro-nyfed-repo',
  'macro-discount-window',
  'macro-bank-balance-sheets',
  'macro-money-fund-assets',
  'macro-cp-outstanding',
  'macro-central-bank-swaps',
  'macro-offshore-dollar-credit',
  'macro-soma-bills',
  'macro-soma-bills-change',
  'macro-broad-dollar',
  'macro-financial-stress',
  'macro-primary-dealer-positions',
  'macro-dxy',
  'macro-major-fx',
  'macro-yen-fx',
  'macro-rmb-fx',
  'macro-other-fx',
  'macro-europe-yields',
  'macro-europe-spreads',
  'macro-jp10y',
  'macro-risk-ig-oas',
  'macro-move',
  'macro-vxeem',
  'macro-us-consumption',
  'macro-cn-retail',
  'macro-us-real-retail',
  'macro-us-consumption-momentum',
  'macro-us-employment',
  'macro-us-unemployment',
  'macro-us-profit-expectations',
  'gold-gvz',
  'crypto-strc',
  'crypto-deribit-metrics',
  'crypto-dvol',
  'crypto-eth-reserves',
  'gold-shfe-curve',
  'gold-shfe-iv',
  'gold-borrow-fee',
  'crypto-coinbase-premium',
  'crypto-margin-rate',
  'crypto-address-distribution',
  'crypto-treasuries',
  'crypto-strategy-holdings',
  'gold-comex-inventory',
  'crypto-fear-greed',
  'crypto-funding',
  'macro-global-m2',
  'macro-global-m2-yoy',
  'macro-us-pmi',
  'macro-growth-production',
  'macro-growth-labor',
  'macro-growth-activity',
  'macro-actual-inflation',
  'macro-upstream-inflation',
  'macro-market-inflation',
  'macro-rate-corridor',
  'macro-risk-hy-oas',
  'macro-real-yield',
  'macro-risk-credit-ratio',
  'cftc-gold-net',
  'cftc-gold-percentile',
  'cftc-silver-net',
  'cftc-silver-percentile',
  'cftc-copper-net',
  'cftc-copper-percentile',
  'cftc-wti-net',
  'cftc-wti-percentile',
  'cftc-natural-gas-net',
  'cftc-natural-gas-percentile',
  'crypto-binance-eth-combined',
  'crypto-binance-open-interest',
  'macro-net-liquidity',
  'btc-etf-flow',
  'crypto-eth-etf-flow',
  'btc-treasury-flow',
  'crypto-coinbase-premium',
]);
// Keep the individually saved workbench cards resolvable after the rates page consolidation.
const rateWorkbenchWidgets: WidgetConfig[] = [
  {
    localKey: 'macro-treasury-yields',
    kind: 'local-chart',
    title: '美债收益率曲线走势',
    subtitle: '各期限国债收益率 · %',
    height: 420,
  },
  {
    localKey: 'macro-treasury-spreads',
    kind: 'local-chart',
    title: '美债期限利差',
    subtitle: '同日观测 · bp',
    height: 360,
  },
  {
    localKey: 'macro-cp-rates',
    kind: 'local-chart',
    title: '90天 AA 商业票据利率',
    subtitle: '金融／非金融企业 · %',
    height: 360,
  },
  {
    localKey: 'macro-real-yield',
    kind: 'local-chart',
    title: '美国10年实际利率',
    subtitle: '10年期通胀保值国债实际收益率 · FRED DFII10',
    height: 360,
  },
  {
    localKey: 'macro-funding-spreads',
    kind: 'local-chart',
    title: '美元资金面 · SOFR−EFFR / SOFR−IORB',
    subtitle: '同日利差 · bp；2021年起准备金利率为IORB',
    height: 360,
    sourceUrl: 'https://www.newyorkfed.org/markets/reference-rates/sofr',
  },
  {
    localKey: 'macro-treasury-realized-volatility',
    kind: 'local-chart',
    title: '10年国债收益率相对变化波动率',
    subtitle: '20个日变化的样本标准差 × √252 · 年化%',
    height: 360,
  },
];

export function moduleCatalog(permissions: readonly string[], series: SeriesInfo[] = []) {
  const out: ModuleOption[] = [];
  if (!permissions.includes('research.read') && !permissions.includes('*')) return out;
  for (const module of researchModules) {
    const base = module.id === 'aShare' ? 'a-share' : module.id;
    for (const section of module.sections)
      for (const widget of section.widgets)
        if (
          widget.kind === 'local-chart' &&
          widget.localKey &&
          singleChartKeys.has(widget.localKey)
        )
          out.push({
            path: `/hedge-board/${base}?view=${section.id}&workbenchWidget=${widget.localKey}`,
            title: `${module.label} · ${widget.title}`,
            widget,
            permissions: ['research.read'],
          });
  }
  for (const widget of rateWorkbenchWidgets) {
    out.push({
      path: `/hedge-board/macro?view=macro-rates&workbenchWidget=${widget.localKey}`,
      title: `宏观 · ${widget.title}`,
      widget,
      permissions: ['research.read'],
    });
  }
  for (const [key, label] of [
    ['hs300', '沪深300'],
    ['sse50', '上证50'],
    ['csi500', '中证500'],
    ['csi1000', '中证1000'],
    ['chinext', '创业板'],
    ['star50', '科创50'],
  ])
    for (const [view, name] of [
      ['flow', 'ETF净申赎图'],
      ['details', 'ETF资金统计表'],
      ['ratio', '头部ETF市值占比图'],
    ] as const)
      out.push({
        path: `/hedge-board/a-share?view=capital&section=etf&workbenchWidget=broad-${view}&workbenchIndex=${key}`,
        title: `A股 · ${label} · ${name}`,
        broadView: view,
        broadIndex: key,
        permissions: ['research.read'],
      });
  for (const item of series)
    out.push({
      path: 'series:' + item.id,
      title: `${item.group} · ${item.name}`,
      series: item,
      permissions: ['research.read'],
    });
  return [...new Map(out.map((m) => [m.path, m])).values()];
}
