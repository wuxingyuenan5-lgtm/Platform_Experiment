const fs = require('fs');
const path = require('path');
const assert = require('assert');

const viewRoot = path.join(__dirname, '..', 'src', 'views', 'hedgeBoard');
const hedgeBoardPagePath = path.join(viewRoot, 'index.vue');
const marketTerminalPagePath = path.join(viewRoot, 'components', 'MarketTerminalPage.vue');
const hedgeBoardSubnavPath = path.join(viewRoot, 'components', 'HedgeBoardSubnav.vue');
const hedgeResearchModulePath = path.join(viewRoot, 'components', 'HedgeResearchModule.vue');
const terminalDetailPanelPath = path.join(viewRoot, 'components', 'TerminalDetailPanel.vue');
const goldMarketDetailPath = path.join(viewRoot, 'components', 'GoldMarketDetailPanel.vue');
const macroMarketDetailPath = path.join(viewRoot, 'components', 'MacroMarketDetailPanel.vue');
const cryptoMarketDetailPath = path.join(viewRoot, 'components', 'CryptoMarketDetailPanel.vue');
const localChartWidgetPath = path.join(viewRoot, 'charts', 'LocalChartWidget.ts');
const dualAxisChartPath = path.join(viewRoot, 'charts', 'DualAxisChart.ts');
const widgetErrorBoundaryPath = path.join(viewRoot, 'components', 'WidgetErrorBoundary.ts');
const metricStripPath = path.join(viewRoot, 'components', 'MetricStrip.ts');
const reserveRankingPath = path.join(viewRoot, 'components', 'ReserveRanking.ts');
const marketDetailCatalogPath = path.join(viewRoot, 'nativeData', 'marketDetailCatalog.ts');
const dashboardCleanPath = path.join(viewRoot, 'nativeData', 'dashboardClean.ts');
const toolGroupSectionPath = path.join(
  viewRoot,
  'tradingTools',
  'components',
  'ToolGroupSection.vue',
);
const tradingToolCatalogPath = path.join(viewRoot, 'tradingTools', 'data', 'catalog.ts');
const tradingToolsPagePath = path.join(viewRoot, 'tradingTools', 'index.vue');
const aSharePagePath = path.join(viewRoot, 'aShare', 'index.vue');
const aShareResearchComposablePath = path.join(viewRoot, 'aShare', 'useAShareResearch.ts');
const aShareWatchlistLocalStatePath = path.join(viewRoot, 'aShare', 'aShareWatchlistLocalState.ts');
const accountWatchlistApiPath = path.join(
  __dirname,
  '..',
  'src',
  'api',
  'platform',
  'researchWatchlist.ts',
);
const vibeStockPoolPath = path.join(viewRoot, 'aShare', 'components', 'VibeStockPoolSection.vue');
const aShareMarketOverviewParityPath = path.join(
  viewRoot,
  'aShare',
  'components',
  'AShareMarketOverviewParitySection.vue',
);
const aSharePageContentPath = path.join(viewRoot, 'aShare', 'ASharePageContent.vue');
const macroExpectationPath = path.join(viewRoot, 'macro', 'MacroExpectationPanel.vue');
const hedgeBoardPageComposablePath = path.join(viewRoot, 'composables', 'useHedgeBoardPage.ts');
const routePath = path.join(__dirname, '..', 'src', 'router', 'routes', 'modules', 'hedge.ts');

const hedgeBoardSource = fs.readFileSync(hedgeBoardPagePath, 'utf8');
const marketTerminalPageSource = fs.readFileSync(marketTerminalPagePath, 'utf8');
const hedgeBoardSubnavSource = fs.readFileSync(hedgeBoardSubnavPath, 'utf8');
const hedgeResearchModuleSource = fs.readFileSync(hedgeResearchModulePath, 'utf8');
const terminalDetailPanelSource = fs.readFileSync(terminalDetailPanelPath, 'utf8');
const goldMarketDetailSource = fs.readFileSync(goldMarketDetailPath, 'utf8');
const macroMarketDetailSource = fs.readFileSync(macroMarketDetailPath, 'utf8');
const cryptoMarketDetailSource = fs.readFileSync(cryptoMarketDetailPath, 'utf8');
const localChartWidgetSource = fs.readFileSync(localChartWidgetPath, 'utf8');
const dualAxisChartSource = fs.readFileSync(dualAxisChartPath, 'utf8');
const widgetErrorBoundarySource = fs.readFileSync(widgetErrorBoundaryPath, 'utf8');
const metricStripSource = fs.readFileSync(metricStripPath, 'utf8');
const reserveRankingSource = fs.readFileSync(reserveRankingPath, 'utf8');
const marketDetailCatalogSource = fs.readFileSync(marketDetailCatalogPath, 'utf8');
const dashboardSource = fs.readFileSync(dashboardCleanPath, 'utf8');
const tradingToolCatalogSource = fs.readFileSync(tradingToolCatalogPath, 'utf8');
const tradingToolsPageSource = fs.readFileSync(tradingToolsPagePath, 'utf8');
const aSharePageSource = fs.readFileSync(aSharePagePath, 'utf8');
const aShareResearchComposableSource = fs.readFileSync(aShareResearchComposablePath, 'utf8');
const aShareWatchlistLocalStateSource = fs.readFileSync(aShareWatchlistLocalStatePath, 'utf8');
const accountWatchlistApiSource = fs.readFileSync(accountWatchlistApiPath, 'utf8');
const vibeStockPoolSource = fs.readFileSync(vibeStockPoolPath, 'utf8');
const aShareMarketOverviewParitySource = fs.readFileSync(aShareMarketOverviewParityPath, 'utf8');
const aSharePageContentSource = fs.readFileSync(aSharePageContentPath, 'utf8');
const macroExpectationSource = fs.readFileSync(macroExpectationPath, 'utf8');
const hedgeBoardPageComposableSource = fs.readFileSync(hedgeBoardPageComposablePath, 'utf8');
const routeSource = fs.readFileSync(routePath, 'utf8');
const poolApiSource = fs.readFileSync(
  path.join(__dirname, '..', 'src', 'api', 'platform', 'aShareStockPool.ts'),
  'utf8',
);
const poolStateSource = fs.readFileSync(path.join(viewRoot, 'aShare', 'useStockPool.ts'), 'utf8');

assert(fs.existsSync(marketTerminalPagePath), 'Expected MarketTerminalPage component to exist.');
assert(fs.existsSync(hedgeBoardSubnavPath), 'Expected HedgeBoardSubnav component to exist.');
assert(fs.existsSync(hedgeResearchModulePath), 'Expected HedgeResearchModule component to exist.');
assert(fs.existsSync(terminalDetailPanelPath), 'Expected TerminalDetailPanel component to exist.');
assert(fs.existsSync(localChartWidgetPath), 'Expected LocalChartWidget formal owner to exist.');
assert(fs.existsSync(dualAxisChartPath), 'Expected DualAxisChart formal owner to exist.');
assert(fs.existsSync(widgetErrorBoundaryPath), 'Expected WidgetErrorBoundary component to exist.');
assert(fs.existsSync(metricStripPath), 'Expected MetricStrip component to exist.');
assert(fs.existsSync(reserveRankingPath), 'Expected ReserveRanking component to exist.');
assert(fs.existsSync(marketDetailCatalogPath), 'Expected market detail catalog to exist.');
assert(fs.existsSync(toolGroupSectionPath), 'Expected ToolGroupSection component to exist.');
assert(fs.existsSync(aSharePagePath), 'Expected dedicated A-share research page to exist.');
assert(
  fs.existsSync(aShareWatchlistLocalStatePath),
  'Expected A-share watchlist local state adapter to exist.',
);
assert(
  fs.existsSync(accountWatchlistApiPath),
  'Expected account research watchlist API client to exist.',
);
assert(fs.existsSync(macroExpectationPath), 'Expected macro expectation panel to exist.');

assert(
  hedgeBoardSource.includes('<MarketTerminalPage') &&
    hedgeBoardSource.includes("import('./components/MarketTerminalPage.vue')"),
  'Hedge board terminal categories must use MarketTerminalPage.',
);
assert(
  hedgeBoardSource.includes('<HedgeResearchModule') &&
    /const HedgeResearchModule = defineAsyncComponent\(\s*\(\) => import\('\.\/components\/HedgeResearchModule\.vue'\)/.test(
      hedgeBoardSource,
    ),
  'Hedge board page must lazy-load HedgeResearchModule for research section rendering.',
);
assert(
  tradingToolsPageSource.includes('<ToolGroupSection') &&
    tradingToolsPageSource.includes("ToolGroupSection from './components/ToolGroupSection.vue'"),
  'The dedicated tool library must render its groups through ToolGroupSection.',
);
const lazyChartWidget =
  /const LocalChartWidget = defineAsyncComponent\(\s*\(\) => import\('\.\/charts\/LocalChartWidget'\)/.test(
    hedgeBoardSource,
  );
assert(
  lazyChartWidget &&
    hedgeBoardSource.includes(':local-chart-widget="LocalChartWidget"') &&
    localChartWidgetSource.includes('return h(GoldMarketDetailPanel') &&
    localChartWidgetSource.includes('return h(MacroMarketDetailPanel') &&
    localChartWidgetSource.includes('return h(CryptoMarketDetailPanel') &&
    goldMarketDetailSource.includes('<TerminalDetailPanel') &&
    macroMarketDetailSource.includes('<TerminalDetailPanel') &&
    cryptoMarketDetailSource.includes('<TerminalDetailPanel'),
  'Hedge board local detail widgets must delegate through domain detail panels to TerminalDetailPanel.',
);
assert(
  goldMarketDetailSource.includes('prepareCommodityMarketDetail') &&
    goldMarketDetailSource.includes('prepareCommodityMarketDetail(config.detailGroups)'),
  'Commodity Market Detail must clear static values until a validated Native source supplies each row.',
);
assert(
  hedgeBoardSource.includes(
    "import WidgetErrorBoundary from './components/WidgetErrorBoundary';",
  ) &&
    hedgeBoardSource.includes(':widget-error-boundary="WidgetErrorBoundary"') &&
    !hedgeBoardSource.includes('const WidgetErrorBoundary = defineComponent'),
  'Hedge board must delegate widget error isolation to the external component.',
);
assert(
  widgetErrorBoundarySource.includes("name: 'WidgetErrorBoundary'") &&
    widgetErrorBoundarySource.includes('widgetTitle') &&
    widgetErrorBoundarySource.includes('onErrorCaptured') &&
    widgetErrorBoundarySource.includes('return false') &&
    widgetErrorBoundarySource.includes("class: 'local-empty'") &&
    widgetErrorBoundarySource.includes("minHeight: '160px'") &&
    widgetErrorBoundarySource.includes('“${props.widgetTitle}”暂不可用。'),
  'WidgetErrorBoundary must preserve the original error isolation, root class and fallback copy.',
);
assert(
  lazyChartWidget &&
    (!localChartWidgetSource.includes("import DualAxisChart from './DualAxisChart';") ||
      (dualAxisChartSource.includes("import MetricStrip from '../components/MetricStrip';") &&
        dualAxisChartSource.includes('h(MetricStrip'))) &&
    !localChartWidgetSource.includes('BTC_ETF_FLOW_ROWS'),
  'Hedge board chart owners must delegate metric strip rendering to MetricStrip.',
);
assert(
  metricStripSource.includes("name: 'MetricStrip'") &&
    metricStripSource.includes('type: Array as PropType<Array<[string, string]>>') &&
    metricStripSource.includes("class: 'metric-strip'") &&
    metricStripSource.includes('props.metrics.map') &&
    metricStripSource.includes("h('article'") &&
    metricStripSource.includes('key: `${label}-${value}`') &&
    metricStripSource.includes("h('span', label)") &&
    metricStripSource.includes("h('strong', value)"),
  'MetricStrip must preserve its prop type, root class, item hierarchy and stable key.',
);
assert(
  lazyChartWidget &&
    localChartWidgetSource.includes("'central-bank-holders': {") &&
    localChartWidgetSource.includes("'central-bank-buyers': {") &&
    localChartWidgetSource.includes('return renderExternalGoldResearch(key);') &&
    localChartWidgetSource.includes('当前无法取得 WGC 的可下载数据。') &&
    localChartWidgetSource.includes('SPDR 单只基金持仓不能替代全球 ETF 或央行统计。'),
  'Hedge board local chart owner must keep unavailable WGC cards explicit without substituting SPDR or static reserve snapshots.',
);
assert(
  reserveRankingSource.includes("name: 'ReserveRanking'") &&
    reserveRankingSource.includes('type: Array as PropType<ReserveRankingRow[]>') &&
    reserveRankingSource.includes("class: 'reserve-module'") &&
    reserveRankingSource.includes('Math.max(...props.rows.map') &&
    reserveRankingSource.includes('key: `${row.label}-${row.value}`') &&
    reserveRankingSource.includes("row.value >= 0 ? '#148b6a' : '#dc2626'") &&
    reserveRankingSource.includes(
      "minWidth: props.diverging && row.value < 0 ? '12px' : undefined",
    ) &&
    reserveRankingSource.includes("formatSigned(row.value) + ' 吨'"),
  'ReserveRanking must preserve props, scaling, tones, item key and displayed value.',
);
assert(
  !hedgeBoardSource.includes("from './nativeData/dashboard'") &&
    !hedgeBoardSource.includes('tradingTools/data/marketTools') &&
    !hedgeBoardSource.includes('tradingTools/data/cryptoTools'),
  'Hedge board must not re-import legacy dashboard or individual trading-tool data files.',
);
assert(
  !hedgeBoardSource.includes('<nav class="module-subnav"') &&
    !hedgeBoardSource.includes('.module-subnav'),
  'Hedge board page must not inline research subnav markup or styles.',
);
assert(
  !hedgeBoardSource.includes('class="research-module"') &&
    !hedgeBoardSource.includes('class="chart-section"') &&
    !hedgeBoardSource.includes('class="widget-card"'),
  'Hedge board page must not inline research module, chart section, or widget card markup.',
);
assert(
  hedgeBoardSubnavSource.includes('module-subnav') &&
    hedgeBoardSubnavSource.includes('defineEmits'),
  'HedgeBoardSubnav must own research subnav rendering and jump event.',
);
assert(
  /\.module-subnav__title-row strong\s*\{[\s\S]*?color:\s*#111827;[\s\S]*?font-size:\s*13px;[\s\S]*?\}/m.test(
    hedgeBoardSubnavSource,
  ) &&
    /\.module-subnav__index\s*\{[\s\S]*?color:\s*#8091a2;[\s\S]*?font-size:\s*13px;[\s\S]*?\}/m.test(
      hedgeBoardSubnavSource,
    ),
  'HedgeBoardSubnav must keep 13px hierarchy with a muted index.',
);
assert(
  hedgeResearchModuleSource.includes('HedgeBoardSubnav') &&
    hedgeResearchModuleSource.includes('widget-card') &&
    hedgeResearchModuleSource.includes('chart-section'),
  'HedgeResearchModule must own research module section and widget rendering.',
);
assert(
  /\.widget-card--local-chart \.widget-card__header-main\s*\{[\s\S]*?display:\s*flex;[\s\S]*?flex-wrap:\s*wrap;/.test(
    hedgeResearchModuleSource,
  ) &&
    /\.widget-card--local-chart \.widget-card__title-row\s*\{[\s\S]*?flex:\s*1 1 190px;[\s\S]*?text-align:\s*left;/.test(
      hedgeResearchModuleSource,
    ) &&
    /\.widget-card--local-chart \.widget-card__title-row h5\s*\{[\s\S]*?font-size:\s*16px;/.test(
      hedgeResearchModuleSource,
    ) &&
    /\.widget-card__actions\s*\{[\s\S]*?justify-content:\s*flex-end;/.test(
      hedgeResearchModuleSource,
    ),
  'Local chart headers must wrap with left-aligned titles and right-aligned source actions.',
);

assert(
  !terminalDetailPanelSource.includes('<h3>{{ title }}</h3>') &&
    !terminalDetailPanelSource.includes('.market-terminal__panel-head h3'),
  'TerminalDetailPanel must not render a repeated market-detail title inside widgets.',
);
assert(
  marketDetailCatalogSource.includes("name: '中证 2000'") &&
    marketDetailCatalogSource.includes("label: '板块'") &&
    !marketDetailCatalogSource.includes("label: '板块与主题'"),
  'A-share market detail must preserve CSI 2000 and use the unified board label.',
);
assert(
  !hedgeBoardSource.includes('chart-shell__link-overlay') &&
    !hedgeBoardSource.includes('etf-weekly-panel__link') &&
    hedgeBoardPageComposableSource.includes("'etf-weekly-flows': ETF_REFERENCE_URL") &&
    hedgeResearchModuleSource.includes('widget.referenceLinks ?? []'),
  'ETF source links must be provided through the widget header owner, not chart overlays.',
);
assert(
  tradingToolCatalogSource.includes("await import('./marketTools')") &&
    !tradingToolCatalogSource.includes('tradingToolCategoryMap,'),
  'Trading tool catalog must lazy-load marketTools instead of statically importing generated data.',
);
assert(
  routeSource.includes("component: () => import('@/views/hedgeBoard/tradingTools/index.vue')") &&
    ![hedgeBoardSource, hedgeBoardPageComposableSource, routeSource].some((source) =>
      source.includes('data/marketTools'),
    ) &&
    tradingToolsPageSource.includes('route.query.category') &&
    tradingToolsPageSource.includes('tradingToolCategoryMap[category.value].groups'),
  'Keep generated links inside the lazy tool library route and render the URL-selected category.',
);

assert(
  routeSource.includes("import('@/views/hedgeBoard/aShare/index.vue')") &&
    routeSource.includes("import('@/views/hedgeBoard/macro/index.vue')"),
  'A-share and macro routes must use the upgraded research pages.',
);
assert(
  aSharePageContentSource.includes('<AShareMarketOverviewSection') &&
    aSharePageContentSource.includes('<AShareLegacyTerminalSection') &&
    !aSharePageContentSource.includes('<StockSnapshotSection') &&
    aSharePageContentSource.includes('<VibeStockPoolSection') &&
    poolApiSource.includes("const root = '/research/a-share'") &&
    poolApiSource.includes('researchRequest') &&
    !vibeStockPoolSource.includes('/vibe-research/api/') &&
    vibeStockPoolSource.includes('matrixPoints') &&
    vibeStockPoolSource.includes('heatColor') &&
    !vibeStockPoolSource.includes('localStorage'),
  'A-share page must orchestrate the market overview, market detail and functional stock pool without the removed one-click stock data section.',
);
assert(
  marketTerminalPageSource.includes('detailSectionId') &&
    aSharePageContentSource.includes('AShareLegacyTerminalSection'),
  'A-share market detail must reuse the shared market terminal with a navigable section anchor.',
);
assert(
  !aSharePageSource.includes('window.scrollTo') &&
    !marketTerminalPageSource.includes('/vibe-research/') &&
    !aShareMarketOverviewParitySource.includes('/vibe-research/') &&
    !vibeStockPoolSource.includes('/vibe-research/'),
  'A-share pages must read Platform snapshots and must not force scroll or call the reference service.',
);
assert(
  aShareMarketOverviewParitySource.includes('百亿成交股') &&
    aShareMarketOverviewParitySource.includes('百亿成交 · 历史统计') &&
    !aShareMarketOverviewParitySource.includes('百亿股占比'),
  'Current A-share overview must keep threshold stock detail and history statistics without obsolete ratio fields.',
);
assert(
  aShareResearchComposableSource.includes('getAShareDashboard') &&
    aShareResearchComposableSource.includes('if (active) {') &&
    aShareResearchComposableSource.includes('return active;') &&
    aShareResearchComposableSource.includes('controller?.signal.aborted') &&
    !aShareResearchComposableSource.includes('localStorage') &&
    !aShareResearchComposableSource.includes('getAccountResearchWatchlist'),
  'A-share page state must share in-flight dashboard reads and keep personal focus in its account-owned composable.',
);
assert(
  aShareWatchlistLocalStateSource.includes('export function normalizeStockCode') &&
    aShareWatchlistLocalStateSource.includes(
      'if (stored === null) return [...DEFAULT_WATCHLIST]',
    ) &&
    !aShareWatchlistLocalStateSource.includes('!Array.isArray(payload) || !payload.length') &&
    aShareWatchlistLocalStateSource.includes(
      "const WATCHLIST_STORAGE_KEY = 'vg_a_share_watchlist_v1'",
    ) &&
    aShareWatchlistLocalStateSource.includes(
      "const WATCHLIST_DIRTY_STORAGE_KEY = 'vg_a_share_watchlist_dirty_v1'",
    ) &&
    aShareWatchlistLocalStateSource.includes('export function normalizeWatchlistItems') &&
    aShareWatchlistLocalStateSource.includes('export function readWatchlist') &&
    aShareWatchlistLocalStateSource.includes('export function writeWatchlist') &&
    aShareWatchlistLocalStateSource.includes('export function readWatchlistDirty') &&
    aShareWatchlistLocalStateSource.includes('export function writeWatchlistDirty'),
  'A-share local watchlist adapter must preserve code normalization, empty persistence, storage keys and dirty state.',
);
assert(
  poolApiSource.includes('expectedVersion') &&
    poolStateSource.includes('savePoolFocus(codes, focusVersion)') &&
    poolStateSource.includes('cause.status === 409') &&
    poolStateSource.includes('current !== generation') &&
    poolStateSource.includes("'research.write'") &&
    !poolStateSource.includes('localStorage') &&
    aSharePageSource.includes('<StockResearchDrawer') &&
    !aSharePageSource.includes('AShareWatchlistSection'),
  'Account focus must use versioned writes, account change guards and conflict feedback; shared edits require research.write and stock clicks open details.',
);
assert(
  aSharePageSource.includes('refreshAShareResearch()') &&
    aSharePageSource.includes('if (producing.value || !canProduce.value) return;') &&
    aSharePageSource.includes('await refreshAll()') &&
    !vibeStockPoolSource.includes('fetch(') &&
    !poolApiSource.includes('/sync'),
  'A-share refresh must call the real producer once, reload every section and use the shared API boundary for pool operations.',
);
assert(
  aSharePageSource.includes('<StockResearchDrawer') &&
    !/\bAI\b|人工智能|智能分析|AI建议|买卖建议/i.test(aSharePageSource),
  'Current A-share stock detail remains an objective, non-recommendation drawer flow.',
);
assert(
  macroExpectationSource.includes('市场隐含概率') &&
    macroExpectationSource.includes('probabilityHistory(event.history)') &&
    !macroExpectationSource.includes('买卖建议'),
  'Macro page must present probability curves without trading recommendations.',
);

assert(
  hedgeBoardSource.split(/\r?\n/).length <= 4200,
  'Hedge board page exceeded the current lightweight budget; split a component before adding more inline code.',
);
assert(
  aSharePageSource.split(/\r?\n/).length <= 400,
  'A-share orchestrator exceeded its lightweight budget; move behavior into a component or composable.',
);
console.log('Hedge board layout checks passed.');
