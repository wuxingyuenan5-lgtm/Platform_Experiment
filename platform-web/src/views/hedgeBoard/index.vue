<template>
  <PageWrapper :title="pageTitle">
    <div class="hedge-board">
      <section class="strategy-top-toolbar">
        <div class="strategy-top-toolbar__left">
          <CompactSegmentTabs
            :items="hedgeBoardTabs"
            :model-value="activeCategory"
            @update:model-value="selectBoardCategory"
          />
        </div>
      </section>

      <ResearchWorkspace
        :pages="pages"
        :active="workspaceView"
        :sidebar-active="isMacroDetail ? 'macro-details' : activeView"
        :label="boardLabel"
      >
        <div v-if="isMacroDetail" class="macro-detail-navigation">
          <nav class="macro-detail-tabs" aria-label="宏观详情分类">
            <RouterLink
              v-for="item in macroDetailPages"
              :key="item.key"
              :to="{
                path: route.path,
                query: {
                  ...route.query,
                  view: 'macro-details',
                  section: item.key,
                  subsection: undefined,
                },
              }"
              :aria-current="activeView === item.key ? 'page' : undefined"
              >{{ item.label
              }}<small v-if="item.key === 'expectations'" class="pending-detail"
                >待开发</small
              ></RouterLink
            >
          </nav>
          <nav
            v-if="detailGroups.length"
            class="macro-detail-tabs macro-detail-subtabs"
            aria-label="宏观详情子分类"
          >
            <RouterLink
              v-for="item in detailGroups"
              :key="item.key"
              :to="{
                path: route.path,
                query: {
                  ...route.query,
                  view: 'macro-details',
                  section: activeView,
                  subsection: item.key,
                },
              }"
              :aria-current="activeDetailGroup === item.key ? 'page' : undefined"
              >{{ item.label }}</RouterLink
            >
          </nav>
        </div>
        <template
          v-if="
            activeCategory === 'macro' &&
            activeView === 'macro-liquidity' &&
            activeDetailGroup === 'global'
          "
        >
          <LiquidityDashboard />
          <GlobalMoneyPanel />
        </template>
        <ChinaLiquidityPanel
          v-if="
            activeCategory === 'macro' &&
            activeView === 'macro-liquidity' &&
            activeDetailGroup === 'cn'
          "
        />
        <EconomicCalendarPanel v-if="activeCategory === 'macro' && activeView === 'macro-market'" />
        <nav
          v-if="activeView === 'gold-derivatives'"
          class="macro-detail-tabs gold-derivative-tabs"
          aria-label="商品衍生品分类"
        >
          <RouterLink
            v-for="tab in commodityDerivativeTabs"
            :key="tab.key"
            :to="{ query: { view: 'gold-derivatives', subsection: tab.key } }"
            :aria-current="derivativeTab === tab.key ? 'page' : undefined"
            >{{ tab.label }}</RouterLink
          >
        </nav>
        <div v-if="activeCategory === 'macro' && activeView === 'cycles'" class="cycle-navigation">
          <h2>周期分析 <small class="pending-detail">待开发</small></h2>
          <nav aria-label="周期分析分类">
            <RouterLink
              v-for="item in macroCycleViews"
              :key="item.key"
              :to="{
                query: {
                  view: 'cycles',
                  section: 'macro',
                  subsection: item.key === 'economy' ? undefined : item.key,
                },
              }"
              :aria-current="
                cycleSection === 'macro' && cycleMode === item.key ? 'page' : undefined
              "
              >{{ item.label }}</RouterLink
            >
            <RouterLink
              v-for="section in cycleMarkets"
              :key="section.key"
              :to="{ query: { view: 'cycles', section: section.key } }"
              :aria-current="cycleSection === section.key ? 'page' : undefined"
              >{{ section.label }}</RouterLink
            >
            <RouterLink
              :to="{ query: { view: 'cycles', section: 'china-six-cycle' } }"
              :aria-current="cycleSection === 'china-six-cycle' ? 'page' : undefined"
            >
              中国经济六周期<small class="pending-detail">待开发</small>
            </RouterLink>
          </nav>
        </div>
        <template v-if="activeCategory === 'us'">
          <nav
            v-if="usSections.length"
            class="macro-detail-tabs us-section-tabs"
            aria-label="研究视图"
          >
            <RouterLink
              v-for="section in usSections"
              :key="section.key"
              :to="{ path: route.path, query: { view: activeView, section: section.key } }"
              :aria-current="usSection === section.key ? 'page' : undefined"
              >{{ section.label }}</RouterLink
            >
          </nav>
          <UsMarketOverview
            v-if="activeView === 'overview' && activeTerminalConfig"
            :config="activeTerminalConfig"
            :market-tabs="terminalTabs"
          />
          <AiIndustryPanel v-else-if="activeView === 'ai'" />
          <UsOptionsStressPanel v-else-if="activeView === 'options-stress'" />
          <template v-else-if="activeView === 'leadership'">
            <UsThemesWorkspace v-if="usSection === 'themes'" />
            <UsMarketWorkspace v-else-if="usSection === 'industry'" pool="sectors" />
            <template v-else>
              <EquityObservatoryPanel market="us" view="valuation" embedded>
                <template #valuation="{ charts }">
                  <IndexValuationPanel :charts="charts" market="us" />
                </template>
              </EquityObservatoryPanel>
              <details class="us-valuation-reference">
                <summary>历史参考 · 全球宽基估值快照</summary>
                <IndexValuationSnapshot />
              </details>
            </template>
          </template>
          <UsEarningsWorkspace v-else-if="activeView === 'earnings'" />
        </template>
        <MarketTerminalPage
          v-else-if="activeView === 'global' && activeTerminalConfig"
          :config="activeTerminalConfig"
          :market-tabs="terminalTabs"
          view="details"
        />
        <MarketIndustryResearch
          v-else-if="activeCategory === 'gold' && activeView === 'industry'"
        />
        <MacroNarrativePanel
          v-else-if="activeCategory === 'macro' && activeView === 'narratives'"
        />
        <CrossAssetScreener
          v-else-if="activeCategory === 'macro' && activeView === 'cross-asset-screening'"
        />
        <ViewpointTrackingPanel
          v-else-if="activeCategory === 'macro' && activeView === 'viewpoints'"
        />
        <MacroExpectationPanel v-else-if="activeView === 'expectations'" initially-expanded />
        <WealthInformationPanel v-else-if="activeView === 'wealth'" initially-expanded />
        <template v-else-if="activeView === 'cycles' && cycleSection !== 'crypto'">
          <MacroCyclePanel
            v-if="cycleSection === 'macro'"
            :key="cycleMode + ':' + String(route.query.subsection ?? '')"
            :mode="cycleMode"
            :initial-condition="route.query.subsection === 'drivers' ? 'gold' : undefined"
            :initial-rotation-tab="
              route.query.subsection === 'relationships' ? 'relationships' : undefined
            "
            hide-heading
          />
          <ChinaSixCyclePanel v-else-if="cycleSection === 'china-six-cycle'" />
          <template v-else-if="cycleSection === 'us'">
            <nav class="macro-detail-tabs us-cycle-tabs" aria-label="美股周期分析视图">
              <RouterLink
                v-for="tab in usCycleTabs"
                :key="tab.key"
                :to="{
                  query: {
                    view: 'cycles',
                    section: 'us',
                    subsection: tab.key === 'seasonality' ? undefined : tab.key,
                  },
                }"
                :aria-current="usCycleView === tab.key ? 'page' : undefined"
                >{{ tab.label }}</RouterLink
              >
            </nav>
            <MarketSeasonalityPanel v-if="usCycleView === 'seasonality'" market="us" />
            <HistoryRiskPanel v-else-if="usCycleView === 'risk'" />
            <Sp500ResearchPanel v-else section="drivers" />
          </template>
          <MarketSeasonalityPanel v-else :key="cycleSection" :market="cycleSection" />
        </template>
        <HedgeResearchModule
          v-else
          :key="workspaceView"
          :hide-headings="isMacroDetail || activeView === 'cycles'"
          :module-id="activeModule.id"
          :module-label="activeModule.label"
          :formula="activeView === pages[0].key ? activeModule.formula : undefined"
          :sections="detailSections"
          :macro-detail-group="isMacroDetail ? activeDetailGroup : undefined"
          standalone
          :unified="useUnifiedResearchUi"
          :resolve-section-title="getSectionTitle"
          :should-hide-widget-header="shouldHideWidgetHeader"
          :resolve-widget-title="getWidgetTitle"
          :resolve-widget-source-link="getWidgetSourceLink"
          :local-chart-widget="LocalChartWidget"
          :trading-view-widget="TradingViewWidget"
          :widget-error-boundary="WidgetErrorBoundary"
        >
          <template #leading-chart>
            <EconomicIndicators
              v-if="activeView === 'macro-rates' && activeDetailGroup === 'cn'"
              topic="bond-spread"
            />
          </template>
        </HedgeResearchModule>
        <MarketSeasonalityPanel
          v-if="activeView === 'cycles' && cycleSection === 'crypto'"
          market="crypto"
        />
        <template v-if="isMacroDetail">
          <EconomicIndicators
            v-if="activeView === 'macro-liquidity' && activeDetailGroup === 'cn'"
            topic="deposits"
          />
          <ChinaEconomyDetails
            v-else-if="activeView === 'macro-growth' && activeDetailGroup === 'cn'"
          />
        </template>
        <VisibleChart
          v-if="activeCategory === 'crypto' && activeView === 'crypto-market'"
          class="crypto-market-structure"
          :height="240"
          fit-content
        >
          <CryptoSectorRotation />
        </VisibleChart>
      </ResearchWorkspace>
    </div>
  </PageWrapper>
</template>

<script setup lang="ts">
  import { computed, defineAsyncComponent, watch } from 'vue';
  import { RouterLink, useRoute, useRouter } from 'vue-router';
  import ResearchWorkspace from './components/ResearchWorkspace.vue';
  import VisibleChart from './components/VisibleChart';
  import { PageWrapper } from '@/components/Page';
  import CompactSegmentTabs from '@/views/strategy/shared/CompactSegmentTabs.vue';
  import { commodityDerivativeTabs, marketCycleWidgets } from './nativeData/dashboardClean';
  import { macroCycleViews } from './macro/cycleViews';
  import WidgetErrorBoundary from './components/WidgetErrorBoundary';
  import { macroDetailGroups, macroDetailWidgets } from './macro/detailGroups';
  import { useHedgeBoardPage } from './composables/useHedgeBoardPage';

  const LocalChartWidget = defineAsyncComponent(() => import('./charts/LocalChartWidget'));
  const HedgeResearchModule = defineAsyncComponent(
    () => import('./components/HedgeResearchModule.vue'),
  );
  const EconomicCalendarPanel = defineAsyncComponent(
    () => import('./components/EconomicCalendarPanel.vue'),
  );

  const WealthInformationPanel = defineAsyncComponent(
    () => import('./components/WealthInformationPanel.vue'),
  );
  const TradingViewWidget = defineAsyncComponent(() => import('./components/TradingViewWidget'));

  const MarketTerminalPage = defineAsyncComponent(
    () => import('./components/MarketTerminalPage.vue'),
  );
  const MarketIndustryResearch = defineAsyncComponent(
    () => import('./components/MarketIndustryResearch.vue'),
  );
  const CryptoSectorRotation = defineAsyncComponent(
    () => import('./components/CryptoSectorRotation.vue'),
  );

  const {
    activeCategory,
    activeModule,
    activeTerminalConfig,
    getSectionTitle,
    getWidgetSourceLink,
    getWidgetTitle,
    hedgeBoardTabs,
    pageTitle,
    selectBoardCategory,
    shouldHideWidgetHeader,
    terminalTabs,
    useUnifiedResearchUi,
    visibleSections,
  } = useHedgeBoardPage();

  const MacroExpectationPanel = defineAsyncComponent(
    () => import('./macro/MacroExpectationPanel.vue'),
  );
  const ChinaEconomyDetails = defineAsyncComponent(() => import('./macro/ChinaEconomyDetails.vue'));
  const EconomicIndicators = defineAsyncComponent(() => import('./macro/EconomicIndicators.vue'));
  const MacroNarrativePanel = defineAsyncComponent(() => import('./macro/MacroNarrativePanel.vue'));
  const MacroCyclePanel = defineAsyncComponent(() => import('./macro/MacroCyclePanel.vue'));
  const ChinaSixCyclePanel = defineAsyncComponent(() => import('./macro/ChinaSixCyclePanel.vue'));
  const ViewpointTrackingPanel = defineAsyncComponent(
    () => import('./components/ViewpointTrackingPanel.vue'),
  );
  const CrossAssetScreener = defineAsyncComponent(() => import('./macro/CrossAssetScreener.vue'));
  const EquityObservatoryPanel = defineAsyncComponent(
    () => import('./components/EquityObservatoryPanel.vue'),
  );
  const IndexValuationPanel = defineAsyncComponent(
    () => import('./components/IndexValuationPanel.vue'),
  );
  const UsMarketWorkspace = defineAsyncComponent(() => import('./usMarket/UsMarketWorkspace.vue'));
  const UsMarketOverview = defineAsyncComponent(() => import('./usMarket/UsMarketOverview.vue'));
  const IndexValuationSnapshot = defineAsyncComponent(
    () => import('./components/IndexValuationSnapshot.vue'),
  );
  const UsEarningsWorkspace = defineAsyncComponent(
    () => import('./usMarket/UsEarningsWorkspace.vue'),
  );
  const Sp500ResearchPanel = defineAsyncComponent(
    () => import('./components/Sp500ResearchPanel.vue'),
  );
  const UsThemesWorkspace = defineAsyncComponent(() => import('./usMarket/UsThemesWorkspace.vue'));
  const HistoryRiskPanel = defineAsyncComponent(() => import('./components/HistoryRiskPanel.vue'));
  const MarketSeasonalityPanel = defineAsyncComponent(
    () => import('./components/MarketSeasonalityPanel.vue'),
  );
  const AiIndustryPanel = defineAsyncComponent(() => import('./ai/AiIndustryPanel.vue'));
  const UsOptionsStressPanel = defineAsyncComponent(
    () => import('./components/UsOptionsStressPanel.vue'),
  );
  const ChinaLiquidityPanel = defineAsyncComponent(() => import('./macro/ChinaLiquidityPanel.vue'));
  const LiquidityDashboard = defineAsyncComponent(() => import('./macro/LiquidityDashboard.vue'));
  const GlobalMoneyPanel = defineAsyncComponent(() => import('./macro/GlobalMoneyPanel.vue'));
  const route = useRoute();
  const router = useRouter();
  const cycleMarkets = [
    { key: 'gold', label: '商品' },
    { key: 'crypto', label: '加密' },
    { key: 'us', label: '美股' },
    { key: 'cn', label: 'A股' },
  ] as const;
  const cycleSection = computed(() =>
    route.query.section === 'china-six-cycle'
      ? 'china-six-cycle'
      : cycleMarkets.find((section) => section.key === route.query.section)?.key ?? 'macro',
  );
  const cycleMode = computed(() =>
    route.query.subsection === 'relationships'
      ? 'rotation'
      : macroCycleViews.find((item) => item.key === route.query.subsection)?.key ?? 'economy',
  );
  const usCycleTabs = [
    { key: 'seasonality', label: '季节性' },
    { key: 'risk', label: '回撤与修复' },
    { key: 'attribution', label: '标普500回报归因' },
  ] as const;
  const usCycleView = computed(
    () => usCycleTabs.find((tab) => tab.key === route.query.subsection)?.key ?? 'seasonality',
  );
  const cycleWidgetSection = computed(() =>
    cycleSection.value === 'crypto'
      ? {
          id: 'cycles-crypto',
          title: '',
          eyebrow: '',
          description: '',
          layout: 'hero' as const,
          widgets: marketCycleWidgets.crypto,
        }
      : null,
  );
  watch(
    () => [activeCategory.value, route.query.view, route.query.subsection],
    ([category, view, subsection]) => {
      if (category === 'gold' && view === 'oil-products') {
        void router.replace({ query: { view: 'gold-flows', subsection: 'oil-products' } });
      } else if (category === 'macro' && view === 'narratives' && subsection === 'rotation') {
        void router.replace({
          query: { view: 'cycles', section: 'macro', subsection: 'relationships' },
        });
      }
    },
    { immediate: true },
  );
  watch(
    () => [activeCategory.value, route.query.view, route.query.section, route.query.subsection],
    ([category, view, section, subsection]) => {
      if (category !== 'us') return;
      if (
        view === 'leadership' &&
        (section === 'relative' || (section === 'indices' && subsection === 'style'))
      ) {
        void router.replace({
          path: route.path,
          query: { ...route.query, section: 'themes', subsection: undefined, themePanel: 'style' },
        });
        return;
      }
      const history = view === 'structure' && section === 'history';
      if (history || (view === 'earnings' && section === 'attribution')) {
        void router.replace({
          path: '/hedge-board/macro',
          query: {
            view: 'cycles',
            section: 'us',
            subsection: history ? 'risk' : 'attribution',
          },
        });
      }
    },
    { immediate: true },
  );

  const boardLabel = computed(
    () =>
      ({
        macro: '宏观研究',
        gold: '商品研究',
        crypto: '加密研究',
        us: '美股研究',
        aShare: 'A股研究',
      }[activeCategory.value]),
  );
  const macroDetailPages = computed(() => [
    ...visibleSections.value
      .filter((section) => !['macro-market', 'macro-inflation'].includes(section.id))
      .map((section) => ({ key: section.id, label: getSectionTitle(section.id, section.title) })),
    { key: 'expectations', label: 'polymarket' },
  ]);
  const pages = computed(() => {
    if (activeCategory.value === 'macro')
      return [
        { key: 'macro-market', label: '市场总览' },
        { key: 'narratives', label: '宏观主题' },
        { key: 'macro-details', label: '宏观详情' },
        { key: 'cycles', label: '周期分析', pending: true },
        { key: 'cross-asset-screening', label: '跨资产筛选', pending: true },
        { key: 'viewpoints', label: '观点跟踪', pending: true },
        { key: 'global', label: '全球市场' },
      ];
    if (activeCategory.value === 'us')
      return [
        { key: 'overview', label: '市场总览' },
        { key: 'leadership', label: '市场结构' },
        { key: 'ai', label: 'AI 产业深度研究', path: '/hedge-board/us?view=ai' },
        { key: 'earnings', label: '盈利预期' },
        { key: 'options-stress', label: '期权与流动性压力' },
      ];
    const sectionPages = visibleSections.value.map((section) => ({
      key: section.id,
      label: getSectionTitle(section.id, section.title),
    }));
    if (activeCategory.value === 'gold') {
      sectionPages.splice(1, 0, { key: 'industry', label: '行业研究' });
    }
    return [
      ...sectionPages,
      ...(activeCategory.value === 'crypto'
        ? [{ key: 'wealth', label: '理财信息', pending: true }]
        : []),
    ];
  });
  const activeView = computed(() => {
    const value = String(route.query.view || '');
    if (activeCategory.value === 'us') {
      if (value === 'valuation' || (value === 'earnings' && route.query.section === 'indices'))
        return 'leadership';
      if (value === 'themes') return 'leadership';
      if (value === 'structure' && ['options', 'replay'].includes(String(route.query.section)))
        return 'options-stress';
    }
    if (activeCategory.value === 'macro') {
      if (value === 'macro-details') {
        const requested = String(route.query.section || '');
        const section = requested === 'macro-inflation' ? 'macro-growth' : requested;
        return macroDetailPages.value.some((page) => page.key === section)
          ? section
          : macroDetailPages.value[0].key;
      }
      // Existing bookmarked detail links still open the same content.
      if (value === 'macro-inflation') return 'macro-growth';
      if (macroDetailPages.value.some((page) => page.key === value)) return value;
    }
    return pages.value.some((page) => page.key === value) ? value : pages.value[0].key;
  });
  const usSections = computed(() => {
    if (activeCategory.value !== 'us') return [];
    if (activeView.value === 'leadership')
      return [
        { key: 'indices', label: '大盘估值' },
        { key: 'industry', label: '行业研究' },
        { key: 'themes', label: '主题研究' },
      ];
    return [];
  });
  const usSection = computed(() => {
    if (!usSections.value.length) return undefined;
    const section = route.query.section;
    if (section === 'rotation') return 'industry';
    if (route.query.view === 'themes' && !section) return 'themes';
    return usSections.value.find((item) => item.key === section)?.key ?? 'indices';
  });
  const detailGroups = computed(() =>
    isMacroDetail.value ? macroDetailGroups[activeView.value] || [] : [],
  );
  const activeDetailGroup = computed(() => {
    const requested = String(route.query.subsection || '');
    return (
      detailGroups.value.find((group) => group.key === requested)?.key ||
      detailGroups.value[0]?.key ||
      ''
    );
  });
  const derivativeTab = computed(() =>
    route.query.subsection === 'options' ? 'options' : 'inventory',
  );
  const workspaceView = computed(() =>
    activeView.value === 'cycles'
      ? 'cycles:' + cycleSection.value
      : isMacroDetail.value
      ? `${activeView.value}:${activeDetailGroup.value}`
      : activeView.value === 'gold-derivatives'
      ? `gold-derivatives:${derivativeTab.value}`
      : usSection.value
      ? `${activeView.value}:${usSection.value}`
      : activeView.value,
  );
  const detailSections = computed(() =>
    activeView.value === 'cycles' && cycleWidgetSection.value
      ? [cycleWidgetSection.value]
      : visibleSections.value
          .filter((section) => section.id === activeView.value)
          .map((section) => ({
            ...section,
            widgets: isMacroDetail.value
              ? macroDetailWidgets(section, visibleSections.value, activeDetailGroup.value)
              : section.id === 'gold-derivatives'
              ? section.widgets.filter((widget) => widget.capitalCategory === derivativeTab.value)
              : section.widgets,
          })),
  );
  const isMacroDetail = computed(
    () =>
      activeCategory.value === 'macro' &&
      macroDetailPages.value.some((page) => page.key === activeView.value),
  );
</script>

<style lang="less" src="./hedgeBoard.less"></style>

<style scoped lang="less">
  .crypto-market-structure {
    margin-top: 16px;
  }

  .pending-detail {
    margin-left: 4px;
    color: var(--strategy-text-3);
    font-size: 10px;
  }

  .us-valuation-reference {
    margin-top: 12px;
    padding: 12px 16px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);

    summary {
      cursor: pointer;
    }
  }

  .us-section-tabs,
  .gold-derivative-tabs,
  .us-cycle-tabs {
    margin-bottom: 12px;
    padding: 5px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);
  }

  .cycle-navigation {
    color: var(--strategy-text-1, #17364d);

    h2 {
      margin: 0 0 18px;
      font-size: 16px;
    }

    nav {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 12px 0;
    }

    a {
      padding: 5px 9px;
      border: 1px solid #d9e4ee;
      border-radius: 6px;
      background: white;
      color: inherit;
      font-size: 12px;
    }

    a[aria-current='page'] {
      background: #edf4ff;
      color: #165dff;
    }

    a:focus-visible {
      outline: 2px solid var(--strategy-accent, #165dff);
      outline-offset: 2px;
    }
  }

  .macro-detail-navigation {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 24px;
    margin-bottom: 16px;
    padding: 6px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);
  }

  .macro-detail-subtabs {
    margin-left: auto;
  }

  .macro-detail-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;

    a {
      padding: 8px 14px;
      border-radius: 7px;
      color: var(--strategy-text-2);
      font-size: 13px;
    }

    a[aria-current='page'] {
      background: var(--strategy-accent-soft);
      color: var(--strategy-accent-strong);
      font-weight: 600;
    }

    a:focus-visible {
      outline: 2px solid var(--strategy-accent);
      outline-offset: 2px;
    }
  }
</style>
