<template>
  <section class="research-module" :class="{ 'research-module--gold': unified }" :id="moduleId">
    <HedgeBoardSubnav
      v-if="!standalone"
      :sections="navigationSections"
      :module-label="moduleLabel"
      :unified="unified"
      :resolve-title="resolveSectionTitle"
      @jump="$emit('jump', $event)"
    />

    <div v-if="formula" class="formula-strip">
      <div>
        <span>核心公式</span>
        <strong>{{ formula.title }}</strong>
      </div>
    </div>

    <section
      v-for="section in sections"
      :id="section.id"
      :key="section.id"
      class="chart-section"
      :class="{
        'chart-section--gold': unified,
        'chart-section--macro': moduleId === 'macro',
        'market-detail-section-shell': isMarketDetailSection(section),
      }"
    >
      <div
        v-if="!hideHeadings"
        class="chart-section__heading"
        :class="{ 'market-detail-section-heading': isMarketDetailSection(section) }"
      >
        <div>
          <h4>{{
            section.widgets.length === 1 && isMarketDetailSection(section)
              ? MARKET_DETAIL_TITLE
              : resolveSectionTitle(section.id, section.title)
          }}</h4>
        </div>
        <button
          v-if="isCollapsibleSection(section)"
          type="button"
          class="section-toggle market-detail-section-toggle"
          :aria-expanded="isMarketDetailExpanded(section.id)"
          :aria-controls="`${section.id}-content`"
          @click="toggleMarketDetailSection(section.id)"
        >
          {{ isMarketDetailExpanded(section.id) ? '收起' : '展开' }}
        </button>
      </div>

      <nav
        v-if="section.id === 'gold-flows'"
        class="commodity-capital-tabs"
        aria-label="资金面分类"
      >
        <button
          v-for="tab in commodityCapitalTabs"
          :key="tab.key"
          type="button"
          :aria-pressed="capitalTab === tab.key"
          @click="selectCapitalTab(tab.key)"
          >{{ tab.label }}</button
        >
      </nav>

      <nav
        v-if="section.id === 'crypto-etf'"
        class="commodity-capital-tabs"
        aria-label="资金面分类"
      >
        <button
          v-for="tab in cryptoCapitalTabs"
          :key="tab.key"
          type="button"
          :aria-pressed="cryptoCapitalTab === tab.key"
          @click="cryptoCapitalTab = tab.key"
          >{{ tab.label }}</button
        >
      </nav>

      <OilProductsResearch
        v-if="section.id === 'gold-flows' && capitalTab === 'oil-products'"
        id="gold-flows-content"
      />
      <div
        v-else-if="!isCollapsibleSection(section) || isMarketDetailExpanded(section.id)"
        :id="`${section.id}-content`"
        class="widget-grid"
        :class="`widget-grid--${section.layout ?? 'three'}`"
      >
        <slot name="leading-chart"></slot>
        <template
          v-for="(
            { widget, id, group, options, secondary, firstSecondary, wide }, widgetIndex
          ) in widgetEntries(section)"
          :key="`${section.id}-${id}`"
        >
          <div v-if="firstSecondary" class="macro-detail-more">
            <button
              type="button"
              class="section-toggle"
              :aria-expanded="macroMoreOpen"
              @click="macroMoreOpen = !macroMoreOpen"
              >更多指标</button
            >
          </div>
          <h5
            v-if="
              !hideHeadings &&
              widget.region &&
              (widgetIndex === 0 ||
                orderedWidgets(section)[widgetIndex - 1].region !== widget.region)
            "
            class="research-region-heading"
            >{{ widget.region }}</h5
          >
          <ChartExpand
            v-if="!secondary || macroMoreOpen"
            :title="group?.title ?? resolveWidgetTitle(widget.localKey, widget.title)"
            :enabled="widget.kind !== 'external-link'"
            :kind="widget.localKey?.endsWith('-market-detail-table') ? 'table' : 'chart'"
            class="widget-card"
            :class="{
              'widget-card--local-chart': widget.kind === 'local-chart',
              'widget-card--reference': widget.kind === 'external-link',
              'widget-card--expandable': widget.kind !== 'external-link',
              'widget-card--wide':
                wide ||
                widget.localKey === 'macro-economic-pulse' ||
                widget.localKey === 'macro-global-m2' ||
                widget.localKey === 'macro-fed-balance-structure' ||
                widget.localKey === 'macro-fed-assets' ||
                widget.localKey === 'macro-fed-hawk-dove' ||
                widget.localKey === 'macro-treasury-details' ||
                widget.localKey === 'macro-rate-corridor' ||
                widget.localKey === 'macro-corporate-yields' ||
                widget.localKey === 'etf-weekly-flows',
              'widget-card--fomc': ['macro-fedwatch', 'macro-polymarket-fed'].includes(
                widget.localKey || '',
              ),
              'widget-card--stretch-table': ['crypto-treasuries', 'crypto-eth-reserves'].includes(
                widget.localKey || '',
              ),
              'widget-card--halving': widget.localKey === 'crypto-halving-cycles',
              'widget-card--correlations': widget.localKey === 'crypto-correlations',
              'widget-card--etf-premium': widget.localKey === 'crypto-etf-premium',
              'widget-card--gold-fill-plot': ['gold-open-interest', 'gold-shfe-curve'].includes(
                widget.localKey ?? '',
              ),
              'widget-card--stablecoin-cap': widget.localKey === 'crypto-stablecoins',
              'widget-card--stablecoin-fx': widget.localKey === 'crypto-cny-usdt',
              'widget-card--iv-term': widget.localKey === 'crypto-atm-iv-term',
              'widget-card--option-distribution': widget.localKey === 'crypto-options-distribution',
            }"
          >
            <div
              v-if="group || !shouldHideWidgetHeader(section.id, widget)"
              class="widget-card__header"
            >
              <div class="widget-card__header-main" :class="{ 'macro-detail-card-heading': group }">
                <div class="widget-card__title-row">
                  <h5>{{ group?.title ?? resolveWidgetTitle(widget.localKey, widget.title) }}</h5>
                </div>
                <div
                  v-if="group"
                  class="macro-detail-card-views"
                  role="group"
                  :aria-label="group.title"
                >
                  <button
                    v-for="option in options"
                    :key="option.key"
                    type="button"
                    :aria-pressed="widget.localKey === option.key"
                    @click="selectedMacroViews[id] = option.key"
                    >{{ option.label }}</button
                  >
                </div>
                <p
                  v-if="
                    widget.subtitle &&
                    (group ||
                      widget.region === '中国' ||
                      widget.region === '日本' ||
                      widget.region === '欧元区' ||
                      widget.region === '全球' ||
                      [
                        'macro-nfci-details',
                        'macro-us-confidence',
                        'macro-soma-bills',
                        'macro-treasury-issuance',
                        'macro-financial-stress',
                        'macro-fed-hawk-dove',
                      ].includes(widget.localKey || ''))
                  "
                  class="research-definition"
                  >{{ widget.subtitle }}</p
                >
                <div class="widget-card__actions">
                  <button
                    v-if="widget.deferUntilExpanded"
                    type="button"
                    class="widget-card__defer-toggle"
                    :aria-expanded="isDeferredWidgetExpanded(section.id, widget)"
                    @click="toggleDeferredWidget(section.id, widget)"
                  >
                    {{ isDeferredWidgetExpanded(section.id, widget) ? '收起' : '展开加载' }}
                  </button>
                  <a
                    v-if="resolveWidgetSourceLink(widget)"
                    class="widget-card__link"
                    :href="resolveWidgetSourceLink(widget)"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {{ widget.sourceLinkLabel ?? '参考网页 ↗' }}
                  </a>
                  <a
                    v-for="link in widget.referenceLinks ?? []"
                    :key="link.href"
                    class="widget-card__link"
                    :href="link.href"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {{ link.label }} ↗
                  </a>
                </div>
              </div>
            </div>

            <component
              :is="widgetErrorBoundary"
              :key="widget.localKey ?? widget.title"
              :widget-title="widget.title"
            >
              <div
                v-if="widget.deferUntilExpanded && !isDeferredWidgetExpanded(section.id, widget)"
                class="deferred-widget-placeholder"
              >
                <strong>默认折叠</strong>
                <span>点击“展开加载”后读取 CFTC 周度持仓历史</span>
              </div>
              <div v-else-if="widget.kind === 'external-link'" class="external-reference-card">
                <p>{{ widget.subtitle }}</p>
              </div>
              <VisibleChart v-else :height="widget.height" fit-content>
                <component
                  :is="
                    (widget.kind === 'local-chart' && widget.localKey) ||
                    widget.localKey?.endsWith('-market-detail-table')
                      ? localChartWidget
                      : tradingViewWidget
                  "
                  :widget="widget"
                />
              </VisibleChart>
            </component>
          </ChartExpand>
          <MacroBreakdown
            v-if="
              section.id === 'macro-growth' &&
              ((macroDetailGroup === 'cn' && id === 'macro-cn-inflation') ||
                (macroDetailGroup === 'us' && id === 'macro-us-consumption'))
            "
            :key="macroDetailGroup"
            :us="macroDetailGroup === 'us'"
          />
        </template>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
  import { computed, defineAsyncComponent, type Component } from 'vue';
  import { useRoute, useRouter } from 'vue-router';
  import { useResearchViewState } from '../composables/researchWorkspace';
  import HedgeBoardSubnav from './HedgeBoardSubnav.vue';
  import VisibleChart from './VisibleChart';
  import ChartExpand from './ChartExpand.vue';
  import { getMacroDetailLayout, type DetailChartGroup } from '../macro/detailLayout';
  import { MARKET_DETAIL_TITLE } from '../nativeData/marketDetailCatalog';
  import {
    commodityCapitalTabs,
    cryptoCapitalTabs,
    type ChartSection,
    type LocalWidgetKey,
    type WidgetConfig,
  } from '../nativeData/dashboardClean';

  const MacroBreakdown = defineAsyncComponent(() => import('../macro/MacroBreakdown.vue'));
  const OilProductsResearch = defineAsyncComponent(() => import('./OilProductsResearch.vue'));
  const props = defineProps<{
    standalone?: boolean;
    hideHeadings?: boolean;
    macroDetailGroup?: string;
    moduleId: string;
    moduleLabel: string;
    formula?: {
      title: string;
      description: string;
    };
    sections: readonly ChartSection[];
    trailingNavigationSections?: ReadonlyArray<{ id: string; title: string }>;
    unified: boolean;
    resolveSectionTitle: (sectionId: string, fallback: string) => string;
    shouldHideWidgetHeader: (sectionId: string, widget: WidgetConfig) => boolean;
    resolveWidgetTitle: (localKey: LocalWidgetKey | undefined, fallback: string) => string;
    resolveWidgetSourceLink: (widget: WidgetConfig) => string | undefined;
    localChartWidget: Component;
    tradingViewWidget: Component;
    widgetErrorBoundary: Component;
  }>();

  type CommodityCapitalTab = (typeof commodityCapitalTabs)[number]['key'];
  const route = useRoute();
  const router = useRouter();
  const savedCapitalTab = useResearchViewState<CommodityCapitalTab>('commodity-capital-tab', 'etf');
  const capitalTab = computed(
    () =>
      commodityCapitalTabs.find((tab) => tab.key === route.query.subsection)?.key ??
      savedCapitalTab.value,
  );

  function selectCapitalTab(tab: CommodityCapitalTab) {
    savedCapitalTab.value = tab;
    void router.replace({ query: { ...route.query, subsection: tab } });
  }
  const cryptoCapitalTab = useResearchViewState<(typeof cryptoCapitalTabs)[number]['key']>(
    'crypto-capital-tab',
    'etf',
  );

  function orderedWidgets(section: ChartSection) {
    if (section.id === 'crypto-onchain-toolbox') return section.widgets;
    const widgets =
      section.id === 'gold-flows'
        ? section.widgets.filter((widget) => widget.capitalCategory === capitalTab.value)
        : section.id === 'crypto-etf'
        ? section.widgets.filter((widget) => widget.capitalCategory === cryptoCapitalTab.value)
        : section.widgets;
    return [
      ...widgets.filter((widget) => widget.localKey === 'etf-weekly-flows'),
      ...widgets.filter(
        (widget) => widget.kind !== 'external-link' && widget.localKey !== 'etf-weekly-flows',
      ),
      ...widgets.filter((widget) => widget.kind === 'external-link'),
    ];
  }

  interface WidgetEntry {
    id: string;
    widget: WidgetConfig;
    group?: DetailChartGroup;
    options?: Array<{ key: LocalWidgetKey; label: string; widget: WidgetConfig }>;
    secondary?: boolean;
    firstSecondary?: boolean;
    wide?: boolean;
  }

  const selectedMacroViews = useResearchViewState<Record<string, LocalWidgetKey>>(
    'macro-chart-views',
    {},
  );
  const macroMoreOpen = useResearchViewState('macro-more-open', false);

  const inlineChartGroups: Record<string, DetailChartGroup> = {
    'macro-liquidity': {
      title: '美联储资产负债表',
      views: [
        ['macro-fed-balance-structure', '美联储负债端结构'],
        ['macro-fed-assets', '美联储资产端结构'],
      ],
    },
    'gold-flows': {
      title: 'SPDR GLD 持仓与资金流',
      views: [
        ['spdr-daily-flow', '每日持仓变化'],
        ['spdr-holdings-vs-price', '持仓总量'],
      ],
    },
    'gold-derivatives': {
      title: '黄金持仓驱动',
      views: [
        ['gold-cot-drivers', '持仓与金价'],
        ['cftc-positioning', '分类持仓明细'],
      ],
    },
  };

  function widgetEntries(section: ChartSection): WidgetEntry[] {
    const widgets = orderedWidgets(section);
    const layout = getMacroDetailLayout(section.id, props.macroDetailGroup ?? '');
    const inlineGroup = inlineChartGroups[section.id];
    if (!layout && !inlineGroup) return widgets.map((widget) => ({ id: widget.title, widget }));

    const remaining = new Map(widgets.map((widget) => [widget.localKey, widget]));
    const take = (key: LocalWidgetKey) => {
      const widget = remaining.get(key);
      remaining.delete(key);
      return widget;
    };
    function groupEntry(group: DetailChartGroup): WidgetEntry[] {
      const options = group.views.flatMap(([key, label]) => {
        const widget = take(key);
        return widget ? [{ key, label, widget }] : [];
      });
      if (!options.length) return [];
      const id = options[0].key;
      const active = options.find(({ key }) => key === selectedMacroViews.value[id]) ?? options[0];
      return [{ id, widget: active.widget, group, options }];
    }
    if (!layout) {
      const [grouped] = groupEntry(inlineGroup);
      if (!grouped) return widgets.map((widget) => ({ id: widget.title, widget }));
      grouped.wide = section.id === 'gold-derivatives';
      return widgets.flatMap((widget): WidgetEntry[] => {
        if (widget.localKey === grouped.id) return [grouped];
        return remaining.has(widget.localKey) ? [{ id: widget.title, widget }] : [];
      });
    }
    const primary = layout.primary.flatMap((item): WidgetEntry[] => {
      if (typeof item !== 'string') return groupEntry(item);
      const widget = take(item);
      return widget ? [{ id: item, widget }] : [];
    });
    if (primary.length === 1) primary[0].wide = true;
    const secondary = (layout.secondaryGroups ?? []).flatMap(groupEntry);
    for (const widget of remaining.values()) {
      secondary.push({ id: widget.localKey ?? widget.title, widget });
    }
    if (layout.showAllIndicators) return [...primary, ...secondary];

    return [
      ...primary,
      ...secondary.map((entry, index) => ({
        ...entry,
        secondary: true,
        firstSecondary: index === 0,
      })),
    ];
  }

  const navigationSections = computed(() => [
    ...props.sections,
    ...(props.trailingNavigationSections ?? []),
  ]);

  const expandedMarketDetailSectionIds = useResearchViewState<string[]>(
    'sections',
    props.sections.map((section) => section.id),
  );
  const expandedDeferredWidgetIds = useResearchViewState<string[]>(
    'deferred-widgets',
    props.sections.flatMap((section) =>
      section.widgets
        .filter((widget) => widget.deferUntilExpanded)
        .map((widget) => deferredWidgetId(section.id, widget)),
    ),
  );

  function deferredWidgetId(sectionId: string, widget: WidgetConfig) {
    return `${sectionId}-${widget.localKey ?? widget.title}`;
  }

  function isDeferredWidgetExpanded(sectionId: string, widget: WidgetConfig) {
    return expandedDeferredWidgetIds.value.includes(deferredWidgetId(sectionId, widget));
  }

  function toggleDeferredWidget(sectionId: string, widget: WidgetConfig) {
    const id = deferredWidgetId(sectionId, widget);
    expandedDeferredWidgetIds.value = isDeferredWidgetExpanded(sectionId, widget)
      ? expandedDeferredWidgetIds.value.filter((item) => item !== id)
      : [...expandedDeferredWidgetIds.value, id];
  }

  function isCollapsibleSection(section: ChartSection) {
    return isMarketDetailSection(section) || section.id === 'gold-research-analysts';
  }

  function isMarketDetailSection(section: ChartSection) {
    return section.widgets.some((widget) => widget.localKey?.endsWith('-market-detail-table'));
  }

  function isMarketDetailExpanded(sectionId: string) {
    return expandedMarketDetailSectionIds.value.includes(sectionId);
  }

  function toggleMarketDetailSection(sectionId: string) {
    expandedMarketDetailSectionIds.value = isMarketDetailExpanded(sectionId)
      ? expandedMarketDetailSectionIds.value.filter((id) => id !== sectionId)
      : [...expandedMarketDetailSectionIds.value, sectionId];
  }

  defineEmits<{
    (event: 'jump', sectionId: string): void;
  }>();
</script>

<style scoped lang="less">
  @import '../../strategy/shared/strategy-theme.less';
  @import './marketDetailSection.less';

  @container research-section (max-width: 1440px) {
    .widget-grid--three {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @container research-section (max-width: 960px) {
    .widget-card--etf-premium {
      grid-column: 1 / -1;
    }

    .widget-grid--three,
    .widget-grid--two {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @container research-section (max-width: 960px) {
    .chart-section--macro .widget-grid--two,
    .chart-section--macro .widget-grid--three,
    #gold-derivatives-content {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (max-width: 768px) {
    .formula-strip,
    .chart-section {
      padding: 12px;
      border-radius: 14px;
    }

    .formula-strip {
      grid-template-columns: 1fr;
    }
  }

  .research-module {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .external-reference-card {
    padding: 8px 18px 16px;
    color: var(--hedge-cool-muted, #6d8293);
    font-size: 13px;
    line-height: 1.65;
  }

  .external-reference-card p {
    margin: 0 0 10px;
    color: var(--hedge-cool-text, #18313c);
    font-size: 14px;
    font-weight: 650;
  }

  .research-module--gold {
    padding: 0;
    border: none;
    background: transparent;
    box-shadow: none;
  }

  .formula-strip,
  .chart-section,
  .widget-card {
    border: 1px solid var(--hedge-cool-border, rgb(193 207 220 / 88%));
    background: linear-gradient(180deg, rgb(255 255 255 / 95%), rgb(243 248 252 / 96%)), #fff;
    box-shadow: 0 18px 45px rgb(31 41 55 / 5%);
  }

  .widget-card--fomc {
    background: var(--strategy-surface, #fff);
  }

  .widget-card--halving,
  .widget-card--correlations {
    grid-column: 1 / -1;
  }

  .widget-card--etf-premium {
    grid-column: 1 / -1;
  }

  .formula-strip,
  .chart-section {
    padding: 16px;
    border-radius: 16px;
  }

  .formula-strip {
    display: grid;
    grid-template-columns: 280px minmax(0, 1fr);
    gap: 18px;
    background: linear-gradient(135deg, rgb(226 236 244 / 96%), rgb(248 251 253 / 98%));
  }

  .formula-strip span {
    display: block;
    color: var(--hedge-cool-muted, #6d8293);
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.14em;
  }

  .formula-strip strong,
  .chart-section__heading h4,
  .widget-card__header h5 {
    color: var(--hedge-cool-text, #18313c);
  }

  .formula-strip strong {
    display: block;
    margin-top: 6px;
    font-size: 18px;
    font-weight: 800;
  }

  .chart-section {
    container: research-section / inline-size;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .chart-section__heading h4 {
    margin: 0;
    font-size: 18px;
    font-weight: 800;
  }

  .chart-section__heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }

  .section-toggle {
    min-height: 32px;
    padding: 5px 12px;
    border: 1px solid rgb(109 130 147 / 28%);
    border-radius: 999px;
    background: #fff;
    color: var(--hedge-cool-muted, #526b7d);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }

  .section-toggle:hover,
  .section-toggle:focus-visible {
    border-color: rgb(22 93 255 / 42%);
    outline: none;
    background: rgb(22 93 255 / 6%);
    color: #165dff;
  }

  .widget-grid {
    display: grid;
    gap: 16px;
    align-items: start;
  }

  .chart-section--macro .widget-grid {
    align-items: stretch;
  }

  .chart-section--macro .widget-card {
    :deep(.chart-expand__surface:not([aria-modal='true'])) {
      display: flex;
      flex-direction: column;
      height: 100%;

      .visible-chart,
      .local-widget-stack {
        display: flex;
        flex: 1;
        flex-direction: column;
        min-width: 0;
      }

      .source-series-plot {
        flex: 1 0 auto;
      }

      .source-series-footer {
        margin-top: auto;
      }
    }
  }

  .commodity-capital-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    padding: 6px;
    border: 1px solid var(--strategy-border);
    border-radius: 10px;
    background: var(--strategy-surface);
  }

  .commodity-capital-tabs button {
    padding: 7px 11px;
    border: 1px solid transparent;
    border-radius: 7px;
    background: var(--strategy-surface);
    color: var(--strategy-text-2);
    font-size: 13px;
    cursor: pointer;
  }

  .commodity-capital-tabs button[aria-pressed='true'] {
    background: var(--strategy-accent-soft);
    color: var(--strategy-accent);
  }

  .commodity-capital-tabs button:focus-visible {
    outline: 2px solid var(--strategy-accent);
    outline-offset: 2px;
  }

  #gold-flows-content,
  #gold-derivatives-content {
    align-items: stretch;
  }

  #gold-flows-content .widget-card,
  #gold-derivatives-content .widget-card {
    :deep(.chart-expand__surface:not([aria-modal='true'])) {
      display: flex;
      flex-direction: column;
      height: 100%;
    }

    :deep(.visible-chart),
    :deep(.macro-series-chart) {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-width: 0;
    }

    :deep(.source-series-footer) {
      margin-top: auto;
    }

    :deep(.distribution-scroll) {
      flex: 1;
      min-height: 330px;
      max-height: 520px !important;
    }
  }

  .widget-card--gold-fill-plot :deep(.chart-expand__surface:not(:modal) .source-series-plot) {
    flex: 1 0 auto;
    min-height: 340px;
    max-height: none;
    aspect-ratio: auto;
  }

  .widget-card--stretch-table {
    display: flex;
    position: relative;
    flex-direction: column;
    align-self: stretch;
    min-height: 450px;

    :deep(.chart-expand__surface:not([aria-modal='true'])) {
      display: flex;
      position: absolute;
      flex-direction: column;
      height: 100%;
      inset: 0;
    }

    :deep(.visible-chart),
    :deep(.macro-chart-views-shell),
    :deep(.local-widget-stack) {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-height: 0;
    }

    :deep(.distribution-scroll) {
      flex: 1;
      height: 0;
      min-height: 330px;
      max-height: none !important;
    }
  }

  .widget-card--stablecoin-cap {
    :deep(.source-series-summary) {
      grid-template-columns: repeat(auto-fit, minmax(112px, 1fr));
    }

    :deep(.source-series-summary .source-series-legend) {
      padding: 8px;
    }
  }

  .widget-card--stablecoin-fx {
    align-self: stretch;

    :deep(.chart-expand__surface:not(:modal)) {
      display: flex;
      flex-direction: column;
      height: 100%;

      .visible-chart,
      .macro-series-chart {
        display: flex;
        flex: 1;
        flex-direction: column;
        min-width: 0;
      }

      .source-series-plot--compact-time {
        flex: 1 0 auto;
        height: 350px;
        max-height: none;
        aspect-ratio: auto;
      }
    }
  }

  .widget-grid--hero {
    grid-template-columns: minmax(0, 1fr);
  }

  .research-region-heading {
    grid-column: 1 / -1;
    margin: 8px 0 0;
    font-size: 17px;
    font-weight: 600;
  }

  .research-definition {
    flex: 1 1 100%;
    order: 2;
    margin: 0;
    color: #627488;
    font-size: 12px;
    line-height: 1.6;
  }

  .widget-grid--two {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  @media (max-width: 840px) {
    #gold-flows-content.widget-grid--two {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  .widget-grid--three {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .widget-card {
    min-width: 0;
    overflow: hidden;
    border-radius: 14px;
  }

  .widget-card__header {
    padding: 18px 20px 0;
  }

  .widget-card--expandable .widget-card__header-main {
    padding-right: 40px;
  }

  .widget-card__header-main {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .widget-card--local-chart .widget-card__header-main {
    display: flex;
    flex-wrap: wrap;
    align-items: start;
    padding-bottom: 12px;
  }

  .widget-card--local-chart .widget-card__title-row {
    flex: 1 1 190px;
    text-align: left;
  }

  .widget-card__title-row h5 {
    margin: 0;
    font-size: 15px;
    font-weight: 800;
  }

  .widget-card--local-chart .widget-card__title-row h5 {
    font-size: 16px;
    line-height: 1.35;
  }

  .widget-card__actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 6px;
  }

  .macro-detail-card-heading {
    align-items: center;
    gap: 8px 12px;

    .research-definition {
      flex: 1 1 100%;
      margin: 0;
    }
  }

  .macro-detail-card-views {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;

    button {
      padding: 5px 10px;
      border: 1px solid #dbe4ea;
      border-radius: 7px;
      background: var(--strategy-surface, #fff);
      color: inherit;
      font-size: 12px;
      line-height: 18px;
      cursor: pointer;
    }

    button[aria-pressed='true'] {
      border-color: var(--strategy-accent-ring, #b8ceff);
      background: var(--strategy-accent-soft, #edf4ff);
      color: var(--strategy-accent, #165dff);
    }
  }

  .macro-detail-more {
    grid-column: 1 / -1;
  }

  .widget-card__defer-toggle {
    display: inline-flex;
    align-items: center;
    min-height: 28px;
    padding: 4px 9px;
    border: 1px solid rgb(22 93 255 / 28%);
    border-radius: 999px;
    background: rgb(22 93 255 / 5%);
    color: #165dff;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }

  .widget-card__defer-toggle:hover,
  .widget-card__defer-toggle:focus-visible {
    border-color: rgb(22 93 255 / 52%);
    outline: none;
    background: rgb(22 93 255 / 10%);
  }

  .deferred-widget-placeholder {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 116px;
    padding: 18px;
    color: var(--hedge-cool-muted, #6d8293);
    font-size: 12px;
    text-align: center;
    gap: 7px;
  }

  .deferred-widget-placeholder strong {
    color: var(--hedge-cool-text, #18313c);
    font-size: 14px;
  }

  .widget-card__link {
    display: inline-flex;
    align-items: center;
    min-height: 28px;
    padding: 4px 9px;
    transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
    border: 1px solid rgb(109 130 147 / 28%);
    border-radius: 999px;
    color: var(--hedge-cool-muted, #526b7d);
    font-size: 12px;
    font-weight: 700;
    text-decoration: none;
  }

  .widget-card__link:hover,
  .widget-card__link:focus-visible {
    border-color: rgb(22 93 255 / 42%);
    outline: none;
    background: rgb(22 93 255 / 6%);
    color: #165dff;
  }

  .widget-card--local-chart .widget-card__actions {
    flex: 0 1 auto;
  }

  #crypto-external-research-content {
    align-items: stretch;
  }

  #crypto-external-research-content .widget-card--iv-term :deep(.iv-panel .source-series-plot) {
    height: 470px;
    min-height: 0;
    max-height: none;
    aspect-ratio: auto;
  }

  #crypto-external-research-content :deep(.source-series-summary .source-series-legend) {
    min-height: 96px;
  }

  .chart-section--gold {
    padding: 16px;
    border-radius: 16px;
    background: linear-gradient(180deg, rgb(255 255 255 / 98%), rgb(243 248 252 / 98%)), #fff;
    box-shadow: 0 16px 36px rgb(31 41 55 / 4%);
  }

  .widget-card--wide {
    grid-column: 1 / -1;
  }

  .widget-card--reference {
    box-shadow: none;
  }
</style>
